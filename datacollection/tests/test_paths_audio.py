"""Tests for audio-related paths in DatePaths."""

from __future__ import annotations

from pathlib import Path

from news_from_ai.storage.paths import DatePaths


def test_audio_dir() -> None:
    paths = DatePaths(root=Path("/project"), date="2026-06-24")
    assert paths.audio_dir == Path("/project/output/datacollection/artifacts_2026-06-24/audio")


def test_audio_manifest_json() -> None:
    paths = DatePaths(root=Path("/project"), date="2026-06-24")
    assert paths.audio_manifest_json == Path(
        "/project/output/datacollection/artifacts_2026-06-24/audio_manifest.json"
    )


def test_audio_mp3() -> None:
    paths = DatePaths(root=Path("/project"), date="2026-06-24")
    assert paths.audio_mp3 == Path("/project/output/datacollection/artifacts_2026-06-24/audio.mp3")


def test_audio_part_path() -> None:
    paths = DatePaths(root=Path("/project"), date="2026-06-24")
    assert paths.audio_part_path(1) == Path(
        "/project/output/datacollection/artifacts_2026-06-24/audio/part_001.mp3"
    )
    assert paths.audio_part_path(42) == Path(
        "/project/output/datacollection/artifacts_2026-06-24/audio/part_042.mp3"
    )


def test_ensure_audio_dir(tmp_path: Path) -> None:
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    paths.ensure_audio_dir()
    assert paths.audio_dir.is_dir()
