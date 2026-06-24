"""Tests for audio manifest data model."""

from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.tts.manifest import (
    AudioManifest,
    ManifestSegment,
    OverallStatus,
    SegmentStatus,
    read_manifest,
    write_manifest,
)


def test_segment_status_values() -> None:
    assert SegmentStatus.PENDING == "pending"
    assert SegmentStatus.SUCCESS == "success"
    assert SegmentStatus.FAILED == "failed"


def test_overall_status_values() -> None:
    assert OverallStatus.SUCCESS == "success"
    assert OverallStatus.PARTIAL == "partial"
    assert OverallStatus.FAILED == "failed"


def test_manifest_to_dict() -> None:
    manifest = AudioManifest(
        date="2026-06-24",
        generated_at="2026-06-24T04:00:00Z",
        script_parts_hash="abc123",
        overall_status=OverallStatus.SUCCESS,
        segments=[
            ManifestSegment(
                slide=1,
                title="开场",
                text_length=42,
                est_s=10,
                audio_path="audio/part_001.mp3",
                status=SegmentStatus.SUCCESS,
                error=None,
            ),
        ],
    )
    d = manifest.to_dict()
    assert d["date"] == "2026-06-24"
    assert d["generated_at"] == "2026-06-24T04:00:00Z"
    assert d["script_parts_hash"] == "abc123"
    assert d["overall_status"] == "success"
    assert len(d["segments"]) == 1
    assert d["segments"][0]["slide"] == 1
    assert d["segments"][0]["status"] == "success"
    assert d["segments"][0]["error"] is None


def test_write_and_read_manifest(tmp_path: Path) -> None:
    manifest_path = tmp_path / "audio_manifest.json"
    manifest = AudioManifest(
        date="2026-06-24",
        generated_at="2026-06-24T04:00:00Z",
        script_parts_hash="abc123",
        overall_status=OverallStatus.PARTIAL,
        segments=[
            ManifestSegment(
                slide=1,
                title="开场",
                text_length=42,
                est_s=10,
                audio_path="audio/part_001.mp3",
                status=SegmentStatus.SUCCESS,
                error=None,
            ),
            ManifestSegment(
                slide=2,
                title="新闻一",
                text_length=100,
                est_s=25,
                audio_path="audio/part_002.mp3",
                status=SegmentStatus.FAILED,
                error="TTS API timeout",
            ),
        ],
    )
    write_manifest(manifest_path, manifest)
    loaded = read_manifest(manifest_path)

    assert loaded.date == "2026-06-24"
    assert loaded.generated_at == "2026-06-24T04:00:00Z"
    assert loaded.script_parts_hash == "abc123"
    assert loaded.overall_status == OverallStatus.PARTIAL
    assert len(loaded.segments) == 2
    assert loaded.segments[0].status == SegmentStatus.SUCCESS
    assert loaded.segments[1].status == SegmentStatus.FAILED
    assert loaded.segments[1].error == "TTS API timeout"


def test_manifest_segments_sorted_by_slide(tmp_path: Path) -> None:
    manifest_path = tmp_path / "audio_manifest.json"
    manifest = AudioManifest(
        date="2026-06-24",
        generated_at="2026-06-24T04:00:00Z",
        script_parts_hash="abc123",
        overall_status=OverallStatus.SUCCESS,
        segments=[
            ManifestSegment(
                slide=3,
                title="第三条",
                text_length=50,
                est_s=15,
                audio_path="audio/part_003.mp3",
                status=SegmentStatus.SUCCESS,
                error=None,
            ),
            ManifestSegment(
                slide=1,
                title="第一条",
                text_length=42,
                est_s=10,
                audio_path="audio/part_001.mp3",
                status=SegmentStatus.SUCCESS,
                error=None,
            ),
        ],
    )
    write_manifest(manifest_path, manifest)
    loaded = read_manifest(manifest_path)
    assert loaded.segments[0].slide == 1
    assert loaded.segments[1].slide == 3


def test_manifest_json_is_valid(tmp_path: Path) -> None:
    """Verify the written JSON can be parsed by standard json.load."""
    manifest_path = tmp_path / "audio_manifest.json"
    manifest = AudioManifest(
        date="2026-06-24",
        generated_at="2026-06-24T04:00:00Z",
        script_parts_hash="abc123",
        overall_status=OverallStatus.SUCCESS,
        segments=[],
    )
    write_manifest(manifest_path, manifest)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert "date" in data
    assert "generated_at" in data
    assert "script_parts_hash" in data
    assert "overall_status" in data
    assert "segments" in data
