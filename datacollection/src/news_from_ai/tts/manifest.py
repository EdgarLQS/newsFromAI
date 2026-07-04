"""Audio manifest: tracks TTS segment generation status.

Manifest Schema:
{
  "date": "2026-06-24",
  "generated_at": "2026-06-24T04:00:00Z",
  "script_parts_hash": "sha256-hex",
  "overall_status": "success | partial | failed",
  "segments": [
    {
      "slide": 1,
      "title": "开场",
      "text_length": 42,
      "est_s": 10,
      "audio_path": "audio/part_001.mp3",
      "status": "success | failed | pending",
      "error": null
    }
  ]
}
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from news_from_ai.storage.json_io import read_json, write_json_atomic

# Type aliases for status enums (using string literals for JSON compatibility)


class SegmentStatus:
    """Segment status constants."""

    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"


class OverallStatus:
    """Overall manifest status constants."""

    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"


@dataclass
class ManifestSegment:
    """Single segment in the audio manifest."""

    slide: int
    title: str
    text_length: int
    est_s: int
    audio_path: str
    status: str  # SegmentStatus constant (str)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "slide": self.slide,
            "title": self.title,
            "text_length": self.text_length,
            "est_s": self.est_s,
            "audio_path": self.audio_path,
            "status": self.status,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManifestSegment:
        return cls(
            slide=data["slide"],
            title=data["title"],
            text_length=data["text_length"],
            est_s=data["est_s"],
            audio_path=data["audio_path"],
            status=data["status"],
            error=data.get("error"),
        )


@dataclass
class AudioManifest:
    """Audio generation manifest for a single date."""

    date: str
    generated_at: str
    script_parts_hash: str
    overall_status: str  # OverallStatus constant (str)
    segments: list[ManifestSegment] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        sorted_segments = sorted(self.segments, key=lambda s: s.slide)
        return {
            "date": self.date,
            "generated_at": self.generated_at,
            "script_parts_hash": self.script_parts_hash,
            "overall_status": self.overall_status,
            "segments": [seg.to_dict() for seg in sorted_segments],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AudioManifest:
        segments = [
            ManifestSegment.from_dict(seg) for seg in data.get("segments", [])
        ]
        return cls(
            date=data["date"],
            generated_at=data["generated_at"],
            script_parts_hash=data["script_parts_hash"],
            overall_status=data["overall_status"],
            segments=segments,
        )


def write_manifest(path: Path, manifest: AudioManifest) -> None:
    """Write manifest to JSON file. Segments are sorted by slide ascending."""
    write_json_atomic(path, manifest.to_dict())


def read_manifest(path: Path) -> AudioManifest:
    """Read manifest from JSON file."""
    data = read_json(path)
    return AudioManifest.from_dict(data)
