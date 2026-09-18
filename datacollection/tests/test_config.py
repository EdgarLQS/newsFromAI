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
    assert len(official) == 10
    assert {
        "google-ai-blog",
        "claude-code-releases",
        "codex-releases",
    } <= {feed["id"] for feed in feeds}
    watchlist_ids = {source["id"] for source in watchlist}
    assert {
        "openai-x",
        "codex-x",
        "chatgpt-x",
        "anthropic-x",
        "claude-x",
        "google-gemini-x",
        "cursor-x",
        "huggingface-x",
        "anthropic-news",
    } <= watchlist_ids
    assert all(source.get("platform", "web") in {"x", "web"} for source in watchlist)
    assert {
        "techcrunch-ai",
        "paperswithcode-daily",
        "openai-status",
        "anthropic-status",
        "github-status",
    } <= {feed["id"] for feed in feeds}
    assert {feed["source_role"] for feed in feeds} >= {
        "primary",
        "discovery",
        "benchmark",
        "research",
        "incident",
    }
    domestic_watchlist = {source["id"]: source for source in watchlist}
    assert {
        "qwen-blog",
        "deepseek-official",
        "deepseek-status",
        "kimi-blog",
        "zhipu-releases",
        "zhipu-text-models",
        "doubao-volcengine",
        "baidu-qianfan",
        "tencent-hunyuan",
        "huawei-pangu",
        "minimax-releases",
        "zhipu-devday",
        "tencent-hunyuan-api-updates",
        "minimax-announcements",
    } <= domestic_watchlist.keys()
    assert domestic_watchlist["deepseek-status"]["source_role"] == "incident"
    assert domestic_watchlist["qwen-blog"]["source_role"] == "primary"
    assert domestic_watchlist["zhipu-text-models"]["url"] == (
        "https://docs.bigmodel.cn/cn/guide/models/text"
    )
    assert domestic_watchlist["zhipu-text-models"]["source_role"] == "primary"
    assert {
        "qwen-blog-rss",
        "kimi-k2-releases",
        "glm-releases",
        "deepseek-status",
    } <= {feed["id"] for feed in feeds}
    assert "deepseek-v4-official" in domestic_watchlist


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


def test_validate_config_rejects_invalid_source_role() -> None:
    config = {
        "acquisition": {
            "rss": {
                "feeds": [
                    {
                        "id": "bad-role",
                        "name": "Bad role",
                        "type": "rss",
                        "tier": "supplementary",
                        "source_role": "rumor",
                        "url": "https://example.com/rss",
                    }
                ]
            }
        },
    }
    with pytest.raises(ConfigError, match="source_role"):
        validate_config(config)


def test_validate_config_rejects_invalid_api_source_role() -> None:
    config = {
        "acquisition": {
            "rss": {"feeds": [{
                "id": "valid-rss",
                "name": "Valid RSS",
                "type": "rss",
                "tier": "core",
                "url": "https://example.com/rss",
            }]},
            "api": {"sources": [{
                "id": "bad-api-role",
                "name": "Bad API role",
                "type": "api",
                "tier": "supplementary",
                "source_role": "rumor",
            }]},
        },
    }
    with pytest.raises(ConfigError, match="source_role"):
        validate_config(config)
