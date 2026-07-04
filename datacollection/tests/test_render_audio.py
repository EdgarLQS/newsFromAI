"""Tests for audio rendering logic."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

from news_from_ai.storage.paths import DatePaths
from news_from_ai.tts.client import TTSError
from news_from_ai.tts.manifest import OverallStatus, read_manifest
from news_from_ai.tts.render_audio import (
    compute_script_parts_hash,
    render_audio_for_date,
)


def _write_script_parts(path: Path, parts: list[dict[str, Any]]) -> str:
    """Write script_parts.json and return its hash."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(parts, ensure_ascii=False)
    path.write_text(content, encoding="utf-8")
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _make_config() -> dict[str, Any]:
    return {
        "tts": {
            "enabled": True,
            "base_url": "https://api.siliconflow.cn/v1",
            "model": "FunAudioLLM/CosyVoice2-0.5B",
            "voice": "alex",
            "timeout": 60,
            "max_retries": 2,
        }
    }


def _sample_parts() -> list[dict[str, Any]]:
    return [
        {"slide": 1, "title": "开场", "text": "大家好，欢迎收听今日 AI 资讯速览。", "est_s": 10},
        {"slide": 2, "title": "新闻一", "text": "最新消息：OpenAI 发布 GPT-5。", "est_s": 15},
        {"slide": 3, "title": "结束语", "text": "以上就是今日 AI 资讯速览的全部内容。", "est_s": 8},
    ]


class FakeTTSClient:
    """Fake TTS client that returns predictable bytes."""

    def __init__(self) -> None:
        self.call_count = 0

    def synthesize(self, text: str) -> bytes:
        self.call_count += 1
        return b"fake-mp3-data"


def test_compute_script_parts_hash(tmp_path: Path) -> None:
    parts_path = tmp_path / "script_parts.json"
    parts = _sample_parts()
    hash1 = _write_script_parts(parts_path, parts)
    hash2 = compute_script_parts_hash(parts_path)
    assert hash1 == hash2


def test_dry_run_reports_segment_count(tmp_path: Path) -> None:
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    parts_path = paths.script_parts_json
    _write_script_parts(parts_path, _sample_parts())

    config = _make_config()

    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        result = render_audio_for_date(
            config, paths, dry_run=True, tts_client_factory=lambda c, k: FakeTTSClient()
        )

    assert result["overall_status"] == "dry_run"
    assert result["segment_count"] == 3
    assert "estimated_total_s" in result


def test_missing_script_parts_fails(tmp_path: Path) -> None:
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    config = _make_config()

    result = render_audio_for_date(
        config, paths, tts_client_factory=lambda c, k: FakeTTSClient()
    )

    assert result["overall_status"] == "failed"
    assert "script_parts.json" in result["error"]


def test_full_success(tmp_path: Path) -> None:
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    _write_script_parts(paths.script_parts_json, _sample_parts())
    config = _make_config()

    fake_client = FakeTTSClient()

    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        result = render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: fake_client
        )

    assert result["overall_status"] == "success"
    assert fake_client.call_count == 3
    assert paths.audio_manifest_json.exists()
    assert paths.audio_mp3.exists()  # Concat should have created it

    manifest = read_manifest(paths.audio_manifest_json)
    assert manifest.overall_status == OverallStatus.SUCCESS
    assert len(manifest.segments) == 3
    assert all(seg.status == "success" for seg in manifest.segments)


def test_partial_failure(tmp_path: Path) -> None:
    """When one segment fails, overall status is partial."""
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    _write_script_parts(paths.script_parts_json, _sample_parts())
    config = _make_config()

    class FailOnSlide2(FakeTTSClient):
        def synthesize(self, text: str) -> bytes:
            self.call_count += 1
            if "GPT-5" in text:
                raise TTSError("TTS API timeout")
            return b"fake-mp3-data"

    fake_client = FailOnSlide2()

    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        result = render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: fake_client
        )

    assert result["overall_status"] == "partial"
    assert paths.audio_manifest_json.exists()
    assert not paths.audio_mp3.exists()  # P1: partial 不应残留旧 audio.mp3

    manifest = read_manifest(paths.audio_manifest_json)
    assert manifest.overall_status == OverallStatus.PARTIAL
    failed_segs = [s for s in manifest.segments if s.status == "failed"]
    assert len(failed_segs) == 1
    assert failed_segs[0].slide == 2


def test_incremental_retry_skips_success(tmp_path: Path) -> None:
    """Incremental retry skips already-successful segments."""
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    _write_script_parts(paths.script_parts_json, _sample_parts())
    config = _make_config()

    # First run: all succeed
    fake_client = FakeTTSClient()
    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: fake_client
        )

    first_call_count = fake_client.call_count
    assert first_call_count == 3

    # Second run (incremental): should skip all 3
    fake_client2 = FakeTTSClient()
    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        result = render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: fake_client2
        )

    assert fake_client2.call_count == 0  # All skipped
    assert result["overall_status"] == "success"


def test_hash_change_triggers_full_regen(tmp_path: Path) -> None:
    """When script_parts_hash changes, all segments are regenerated."""
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    config = _make_config()

    # First run
    _write_script_parts(paths.script_parts_json, _sample_parts())
    fake_client = FakeTTSClient()
    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: fake_client
        )

    # Modify script_parts (changes hash)
    new_parts = _sample_parts()
    new_parts[0]["text"] = "修改后的开场白"
    _write_script_parts(paths.script_parts_json, new_parts)

    # Second run: should regenerate all
    fake_client2 = FakeTTSClient()
    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        result = render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: fake_client2
        )

    assert fake_client2.call_count == 3  # All regenerated
    assert result["overall_status"] == "success"


def test_force_cleans_old_artifacts(tmp_path: Path) -> None:
    """--force removes old segments, manifest, and audio.mp3 before regenerating."""
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    config = _make_config()

    # First run
    _write_script_parts(paths.script_parts_json, _sample_parts())
    fake_client = FakeTTSClient()
    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: fake_client
        )

    # Create a fake audio.mp3
    paths.audio_mp3.write_bytes(b"old-audio")

    # Second run with force
    fake_client2 = FakeTTSClient()
    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        result = render_audio_for_date(
            config, paths, force=True, tts_client_factory=lambda c, k: fake_client2
        )

    assert fake_client2.call_count == 3  # All regenerated
    assert result["overall_status"] == "success"


def test_hash_change_partial_cleans_stale_audio_mp3(tmp_path: Path) -> None:
    """P1: hash change + partial must clean old audio.mp3."""
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    config = _make_config()

    # First run: all succeed -> audio.mp3 created
    _write_script_parts(paths.script_parts_json, _sample_parts())
    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: FakeTTSClient()
        )
    assert paths.audio_mp3.exists()

    # Modify script_parts (changes hash)
    new_parts = _sample_parts()
    new_parts[0]["text"] = "修改后的开场白"
    _write_script_parts(paths.script_parts_json, new_parts)

    # Second run: fail on slide 2 -> partial, audio.mp3 must be gone
    class FailOnSlide2(FakeTTSClient):
        def synthesize(self, text: str) -> bytes:
            self.call_count += 1
            if "GPT-5" in text:
                raise TTSError("TTS API timeout")
            return b"fake-mp3-data"

    fail_client = FailOnSlide2()
    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        result = render_audio_for_date(
            config, paths, tts_client_factory=lambda c, k: fail_client
        )

    assert result["overall_status"] == "partial"
    assert not paths.audio_mp3.exists()  # old audio.mp3 must be cleaned
