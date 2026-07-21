from __future__ import annotations

import pytest

from news_from_ai.config.loader import ConfigError, load_config, validate_config


def test_load_config_accepts_project_config() -> None:
    config = load_config("config.yaml")
    assert config["acquisition"]["rss"]["feeds"][0]["id"] == "openai-news"


def test_project_config_separates_automatic_and_manual_official_sources() -> None:
    config = load_config("config.yaml")
    feeds = config["acquisition"]["rss"]["feeds"]
    official = [feed for feed in feeds if feed["tier"] == "core" and feed["enabled"]]
    watchlist = config["acquisition"]["manual_watchlist"]
    assert len(official) == 7
    assert [source["id"] for source in watchlist] == [
        "anthropic-news",
        "mistral-news",
        "microsoft-ai-updates",
    ]


def test_validate_config_rejects_invalid_tier() -> None:
    config = {
        "acquisition": {
            "rss": {
                "feeds": [
                    {
                        "id": "bad",
                        "name": "Bad",
                        "type": "rss",
                        "tier": "gold",
                        "url": "https://example.com/rss",
                    }
                ]
            }
        },
    }
    with pytest.raises(ConfigError):
        validate_config(config)
