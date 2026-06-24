"""Audio rendering: TTS synthesis + audio merge."""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.paths import DatePaths
from news_from_ai.tts.client import TTSClient, TTSError
from news_from_ai.tts.manifest import (
    AudioManifest,
    ManifestSegment,
    OverallStatus,
    SegmentStatus,
    read_manifest,
    write_manifest,
)
from news_from_ai.tts.preprocess import preprocess_for_tts

logger = logging.getLogger(__name__)

# Type for TTS client factory (allows injection of fake clients in tests)
TTSClientFactory = Callable[[dict[str, Any], str], Any]


def compute_script_parts_hash(path: Path) -> str:
    """Compute SHA256 hash of script_parts.json raw content."""
    content = path.read_bytes()
    return hashlib.sha256(content).hexdigest()


def _resolve_api_key(config: dict[str, Any]) -> str | None:
    """Resolve TTS API key from environment, falling back to LLM key."""
    tts_config = config.get("tts", {})
    api_key_env = tts_config.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY")
    api_key = os.environ.get(api_key_env)
    if api_key:
        return api_key
    # Fallback to LLM API key
    llm_config = config.get("llm", {})
    llm_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    return os.environ.get(llm_key_env)


def _concat_mp3_files(audio_dir: Path, output_path: Path, segments: list[ManifestSegment]) -> None:
    """Concatenate segment MP3 files into a single audio.mp3.

    MP3 files from the same TTS engine use identical encoding parameters,
    so simple byte concatenation works correctly.

    Raises:
        FileNotFoundError: If any segment MP3 file is missing.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("wb") as out_f:
        for seg in segments:
            part_path = audio_dir / f"part_{seg.slide:03d}.mp3"
            if not part_path.exists():
                raise FileNotFoundError(f"分段文件不存在: {part_path}")
            out_f.write(part_path.read_bytes())


def _default_tts_client_factory(config: dict[str, Any], api_key: str) -> TTSClient:
    return TTSClient(config, api_key)


def render_audio_for_date(
    config: dict[str, Any],
    paths: DatePaths,
    force: bool = False,
    dry_run: bool = False,
    tts_client_factory: TTSClientFactory = _default_tts_client_factory,
) -> dict[str, Any]:
    """Render audio for a given date.

    Args:
        config: Full configuration from config.yaml.
        paths: DatePaths for the target date.
        force: If True, clean old artifacts and regenerate all.
        dry_run: If True, only check prerequisites and estimate duration.
        tts_client_factory: Factory for TTS client (for test injection).

    Returns:
        Result dict with overall_status, segment_count, estimated_total_s, error.
    """
    # --- Prerequisite checks ---

    # 1. script_parts.json exists
    if not paths.script_parts_json.exists():
        return {
            "overall_status": "failed",
            "error": f"script_parts.json 不存在: {paths.script_parts_json}，请先生成播报文稿",
            "segment_count": 0,
            "estimated_total_s": 0,
        }

    # 2. TTS config present
    tts_config = config.get("tts", {})
    if not tts_config.get("enabled", False):
        return {
            "overall_status": "failed",
            "error": "TTS 未启用，请在 config.yaml 中设置 tts.enabled: true",
            "segment_count": 0,
            "estimated_total_s": 0,
        }

    # 3. API key available
    api_key = _resolve_api_key(config)
    if not api_key:
        return {
            "overall_status": "failed",
            "error": (
                "TTS API Key 缺失。请在 .env 中设置"
                " NEWS_FROM_AI_TTS_API_KEY 或 NEWS_FROM_AI_LLM_API_KEY"
            ),
            "segment_count": 0,
            "estimated_total_s": 0,
        }

    # 4. Output directory writable
    try:
        paths.ensure_output_dir()
    except OSError as exc:
        return {
            "overall_status": "failed",
            "error": f"输出目录不可写: {exc}",
            "segment_count": 0,
            "estimated_total_s": 0,
        }

    # --- Load script parts ---
    script_parts = read_json(paths.script_parts_json)
    current_hash = compute_script_parts_hash(paths.script_parts_json)
    estimated_total_s = sum(part.get("est_s", 10) for part in script_parts)

    # --- Dry run ---
    if dry_run:
        return {
            "overall_status": "dry_run",
            "segment_count": len(script_parts),
            "estimated_total_s": estimated_total_s,
            "script_parts_hash": current_hash,
            "error": None,
        }

    # --- Clean stale final audio (will be recreated only if all succeed) ---
    paths.audio_mp3.unlink(missing_ok=True)

    # --- Force: clean old artifacts ---
    if force:
        if paths.audio_dir.exists():
            shutil.rmtree(paths.audio_dir)
        if paths.audio_manifest_json.exists():
            paths.audio_manifest_json.unlink()

    # --- Load existing manifest (for incremental retry) ---
    existing_manifest: AudioManifest | None = None
    hash_changed = False

    if paths.audio_manifest_json.exists():
        existing_manifest = read_manifest(paths.audio_manifest_json)
        if existing_manifest.script_parts_hash != current_hash:
            hash_changed = True
            logger.info("script_parts_hash 已变更，将全量重新生成")
            # Clean old segments
            if paths.audio_dir.exists():
                shutil.rmtree(paths.audio_dir)

    # --- Create TTS client ---
    client = tts_client_factory(config, api_key)

    # --- Ensure audio directory ---
    paths.ensure_audio_dir()

    # --- Generate segments ---
    segments: list[ManifestSegment] = []

    for part in script_parts:
        slide = part["slide"]
        title = part.get("title", f"第 {slide} 段")
        text = part.get("text", "")
        est_s = part.get("est_s", 10)
        audio_path_rel = f"audio/part_{slide:03d}.mp3"
        part_path = paths.audio_part_path(slide)

        # Check if we can skip (incremental retry)
        if not hash_changed and existing_manifest is not None:
            existing_seg = next(
                (s for s in existing_manifest.segments if s.slide == slide), None
            )
            if (
                existing_seg is not None
                and existing_seg.status == SegmentStatus.SUCCESS
                and part_path.exists()
            ):
                logger.info(f"跳过已成功分段 slide={slide}")
                segments.append(existing_seg)
                continue

        # Preprocess text
        preprocessed = preprocess_for_tts(text)

        # Synthesize
        try:
            audio_data = client.synthesize(preprocessed)
            part_path.write_bytes(audio_data)
            segments.append(
                ManifestSegment(
                    slide=slide,
                    title=title,
                    text_length=len(text),
                    est_s=est_s,
                    audio_path=audio_path_rel,
                    status=SegmentStatus.SUCCESS,
                    error=None,
                )
            )
            logger.info(f"已生成音频: {audio_path_rel} ({len(text)} 字)")
        except TTSError as exc:
            logger.error(f"TTS 失败 slide={slide}: {exc}")
            segments.append(
                ManifestSegment(
                    slide=slide,
                    title=title,
                    text_length=len(text),
                    est_s=est_s,
                    audio_path=audio_path_rel,
                    status=SegmentStatus.FAILED,
                    error=str(exc),
                )
            )

    # --- Sort segments by slide ---
    segments.sort(key=lambda s: s.slide)

    # --- Determine overall status ---
    success_count = sum(1 for s in segments if s.status == SegmentStatus.SUCCESS)
    failed_count = sum(1 for s in segments if s.status == SegmentStatus.FAILED)

    if failed_count > 0:
        overall_status = OverallStatus.PARTIAL
        # 确保 partial 时不会残留旧最终音频
        paths.audio_mp3.unlink(missing_ok=True)
    else:
        overall_status = OverallStatus.SUCCESS

    # --- Write manifest ---
    generated_at = (
        datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )
    manifest = AudioManifest(
        date=paths.date,
        generated_at=generated_at,
        script_parts_hash=current_hash,
        overall_status=overall_status,
        segments=segments,
    )
    write_manifest(paths.audio_manifest_json, manifest)
    logger.info(f"Manifest 已写入: {paths.audio_manifest_json}")

    # --- Merge if all segments succeeded ---
    if overall_status == OverallStatus.SUCCESS:
        try:
            success_segments = [s for s in segments if s.status == SegmentStatus.SUCCESS]
            _concat_mp3_files(paths.audio_dir, paths.audio_mp3, success_segments)
            logger.info(f"已合并音频: {paths.audio_mp3}")
        except (OSError, FileNotFoundError) as exc:
            logger.error(f"音频合并失败: {exc}")
            overall_status = OverallStatus.PARTIAL
            manifest.overall_status = overall_status
            paths.audio_mp3.unlink(missing_ok=True)
            write_manifest(paths.audio_manifest_json, manifest)
            return {
                "overall_status": "partial",
                "segment_count": len(segments),
                "estimated_total_s": estimated_total_s,
                "error": f"分段已生成，但合并失败: {exc}",
            }

    return {
        "overall_status": overall_status,
        "segment_count": len(segments),
        "estimated_total_s": estimated_total_s,
        "success_count": success_count,
        "failed_count": failed_count,
        "error": None if overall_status == OverallStatus.SUCCESS else f"{failed_count} 段失败",
    }
