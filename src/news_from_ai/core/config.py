"""Core config utilities - re-exports from config.loader with v0.14.7 additions."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from news_from_ai.config.loader import (
    ConfigError,
    deep_merge,
    enabled_rss_feeds,
    load_config,
    schedule_daily_time,
    validate_config,
)


def get_script_generation_config(config: dict[str, Any]) -> dict[str, Any]:
    """Get script_generation section with defaults."""
    cfg = config.get("script_generation", {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "default_target_length": cfg.get("default_target_length", 200),
        "default_purpose": cfg.get("default_purpose", "daily_briefing"),
        "presets": cfg.get("presets", {}),
    }


def get_interests_config(config: dict[str, Any]) -> dict[str, Any]:
    """Get interests configuration section with defaults."""
    cfg = config.get("interests", {})
    if not isinstance(cfg, dict):
        cfg = {}
    return {
        "enabled": cfg.get("enabled", True),
        "preferred_categories": cfg.get("preferred_categories", []),
        "preferred_tags": cfg.get("preferred_tags", {}),
        "blocked_tags": cfg.get("blocked_tags", []),
    }


def user_preferences_path(root: str | Path = ".") -> Path:
    """Get the path to user_preferences.json."""
    return Path(root) / "data" / "user_preferences.json"


__all__ = [
    "ConfigError",
    "deep_merge",
    "get_interests_config",
    "get_script_generation_config",
    "user_preferences_path",
    "load_config",
    "enabled_rss_feeds",
    "schedule_daily_time",
    "validate_config",
]
