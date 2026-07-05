"""Core path utilities - re-exports from storage.paths with v0.14.7 additions."""

from __future__ import annotations

from pathlib import Path

from news_from_ai.storage.paths import DatePaths, date_paths


def user_preferences_json_path(root: str | Path = ".") -> Path:
    """Get path to user preferences file."""
    return Path(root) / "output" / "datacollection" / "user_preferences.json"


__all__ = ["DatePaths", "date_paths", "user_preferences_json_path"]
