from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from news_from_ai.config.defaults import VALID_SOURCE_TIERS, VALID_SOURCE_TYPES


class ConfigError(ValueError):
    """Raised when config.yaml is missing required fields or invalid values."""


def load_config(path: str | Path = "config.yaml") -> dict[str, Any]:
    config_path = Path(path)
    if not config_path.exists():
        raise ConfigError(f"配置文件不存在: {config_path}")

    with config_path.open("r", encoding="utf-8") as fh:
        config = yaml.safe_load(fh) or {}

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


def enabled_rss_feeds(config: dict[str, Any]) -> list[dict[str, Any]]:
    rss = config["acquisition"]["rss"]
    if not rss.get("enabled", True):
        return []
    return [
        feed
        for feed in rss.get("feeds", [])
        if feed.get("enabled", True) and feed.get("type") == "rss"
    ]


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
