from __future__ import annotations

import pytest

from news_from_ai.config.loader import ConfigError, load_config, validate_config


def test_load_config_accepts_project_config() -> None:
    config = load_config("config.yaml")
    assert config["acquisition"]["rss"]["feeds"][0]["id"] == "techcrunch-ai"
    assert config["schedule"]["daily_time"] == "12:00"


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
        "curation": {"categories": [{"id": "llm", "name": "LLM", "keywords": []}]},
    }
    with pytest.raises(ConfigError):
        validate_config(config)


def test_validate_config_rejects_missing_category_keywords() -> None:
    config = {
        "acquisition": {
            "rss": {
                "feeds": [
                    {
                        "id": "ok",
                        "name": "OK",
                        "type": "rss",
                        "tier": "core",
                        "url": "https://example.com/rss",
                    }
                ]
            }
        },
        "curation": {"categories": [{"id": "llm", "name": "LLM"}]},
    }
    with pytest.raises(ConfigError):
        validate_config(config)


def test_validate_config_rejects_invalid_schedule_time() -> None:
    config = {
        "acquisition": {
            "rss": {
                "feeds": [
                    {
                        "id": "ok",
                        "name": "OK",
                        "type": "rss",
                        "tier": "core",
                        "url": "https://example.com/rss",
                    }
                ]
            }
        },
        "curation": {"categories": [{"id": "llm", "name": "LLM", "keywords": []}]},
        "schedule": {"daily_time": "25:00"},
    }
    with pytest.raises(ConfigError):
        validate_config(config)
