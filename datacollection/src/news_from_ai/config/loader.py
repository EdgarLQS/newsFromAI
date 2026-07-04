from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from news_from_ai.config.defaults import VALID_SOURCE_TIERS, VALID_SOURCE_TYPES


class ConfigError(ValueError):
    """Raised when config.yaml is missing required fields or invalid values."""


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Deep merge two dictionaries.

    Rules:
    - Dicts are recursively merged
    - Lists are replaced entirely (not merged by index)
    - Override values take precedence
    """
    result = base.copy()

    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            # Recursively merge dicts
            result[key] = deep_merge(result[key], value)
        else:
            # Override everything else (including lists)
            result[key] = value

    return result


def load_config(path: str | Path = "config.yaml", *, merge_local: bool = True) -> dict[str, Any]:
    """Load config from YAML file with optional local override.

    Args:
        path: Path to main config file
        merge_local: If True, also load config.local.yaml if it exists

    Returns:
        Merged config dictionary
    """
    config_path = Path(path)
    if not config_path.exists():
        raise ConfigError(f"配置文件不存在: {config_path}")

    with config_path.open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh) or {}

    # v0.14.6: Merge config.local.yaml if it exists
    if merge_local:
        local_config_path = config_path.parent / "config.local.yaml"
        if local_config_path.exists():
            with local_config_path.open("r", encoding="utf-8") as fh:
                local_config = yaml.safe_load(fh) or {}
            config = deep_merge(config, local_config)

    validate_config(config)
    return config


def validate_config(config: dict[str, Any]) -> None:
    acquisition = _required_dict(config, "acquisition")
    rss = _required_dict(acquisition, "rss")
    feeds = rss.get("feeds")
    if not isinstance(feeds, list) or not feeds:
        raise ConfigError("acquisition.rss.feeds 必须是非空列表")

    seen_ids = set()
    for index, feed in enumerate(feeds):
        if not isinstance(feed, dict):
            raise ConfigError(f"acquisition.rss.feeds[{index}] 必须是对象")
        source_id = _required_str(feed, "id", f"feed[{index}]")
        if source_id in seen_ids:
            raise ConfigError(f"重复的来源 id: {source_id}")
        seen_ids.add(source_id)
        source_type = _required_str(feed, "type", source_id)
        source_tier = _required_str(feed, "tier", source_id)
        _required_str(feed, "name", source_id)
        _required_str(feed, "url", source_id)
        if source_type not in VALID_SOURCE_TYPES:
            raise ConfigError(f"{source_id}.type 非法: {source_type}")
        if source_tier not in VALID_SOURCE_TIERS:
            raise ConfigError(f"{source_id}.tier 非法: {source_tier}")

    curation = _required_dict(config, "curation")
    categories = curation.get("categories")
    if not isinstance(categories, list) or not categories:
        raise ConfigError("curation.categories 必须是非空列表")
    for index, category in enumerate(categories):
        if not isinstance(category, dict):
            raise ConfigError(f"curation.categories[{index}] 必须是对象")
        _required_str(category, "id", f"category[{index}]")
        _required_str(category, "name", f"category[{index}]")
        if "keywords" not in category or not isinstance(category["keywords"], list):
            raise ConfigError(f"category[{index}].keywords 必须是列表")

    schedule = config.get("schedule")
    if schedule is not None:
        if not isinstance(schedule, dict):
            raise ConfigError("schedule 必须是对象")
        daily_time = schedule.get("daily_time", "12:00")
        if not isinstance(daily_time, str) or not daily_time.strip():
            raise ConfigError("schedule.daily_time 必须是非空字符串")
        _validate_time_string(daily_time)


def enabled_rss_feeds(config: dict[str, Any]) -> list[dict[str, Any]]:
    rss = config["acquisition"]["rss"]
    if not rss.get("enabled", True):
        return []
    return [
        feed
        for feed in rss.get("feeds", [])
        if feed.get("enabled", True) and feed.get("type") == "rss"
    ]


def schedule_daily_time(config: dict[str, Any]) -> str:
    schedule = config.get("schedule", {})
    if not isinstance(schedule, dict):
        return "12:00"
    daily_time = schedule.get("daily_time", "12:00")
    if not isinstance(daily_time, str) or not daily_time.strip():
        return "12:00"
    _validate_time_string(daily_time)
    return daily_time


def _required_dict(parent: dict[str, Any], key: str) -> dict[str, Any]:
    value = parent.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"{key} 必须是对象")
    return value


def _required_str(parent: dict[str, Any], key: str, context: str) -> str:
    value = parent.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{context}.{key} 必须是非空字符串")
    return value


def _validate_time_string(value: str) -> None:
    parts = value.split(":")
    if len(parts) != 2:
        raise ConfigError("schedule.daily_time 必须是 HH:MM 格式")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError as exc:
        raise ConfigError("schedule.daily_time 必须是 HH:MM 格式") from exc
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        raise ConfigError("schedule.daily_time 必须是 00:00 到 23:59 之间的时间")
