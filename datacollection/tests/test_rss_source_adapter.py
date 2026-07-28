"""Tests for RssSourceAdapter."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest

from news_from_ai.acquisition.adapter import SourceAdapter, get_adapter, register_adapter


def test_rss_adapter_source_type() -> None:
    """RssSourceAdapter has source_type 'rss' and implements SourceAdapter."""
    from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter

    assert RssSourceAdapter.source_type == "rss"
    assert issubclass(RssSourceAdapter, SourceAdapter)


def test_rss_adapter_can_instantiate() -> None:
    """RssSourceAdapter can be instantiated."""
    from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter

    adapter = RssSourceAdapter()
    assert adapter.source_type == "rss"


def test_rss_adapter_register() -> None:
    """RssSourceAdapter can be registered in the adapter registry."""
    from news_from_ai.acquisition.adapter import _adapters
    from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter

    # Save previous state so we don't break sibling tests
    previous = _adapters.get("rss")
    try:
        register_adapter(RssSourceAdapter)
        retrieved = get_adapter("rss")
        assert retrieved is RssSourceAdapter
    finally:
        if previous is not None:
            _adapters["rss"] = previous
        else:
            _adapters.pop("rss", None)


def test_rss_adapter_rejects_bad_entry() -> None:
    """RssSourceAdapter._validate_raw_entry rejects entries with missing title/link."""
    from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter

    adapter = RssSourceAdapter()

    # Empty title
    with pytest.raises(ValueError, match="缺少有效 title"):
        adapter._validate_raw_entry({"title": "", "link": "https://example.com"}, "test-src")

    # Missing link
    with pytest.raises(ValueError, match="缺少有效 link"):
        adapter._validate_raw_entry({"title": "Hello"}, "test-src")


def test_rss_adapter_builds_raw_item() -> None:
    """RssSourceAdapter._validate_and_build_raw produces a valid RawItem."""
    from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter
    from news_from_ai.models.raw import RawItem

    adapter = RssSourceAdapter()
    data = {
        "source_id": "test-feed",
        "source_name": "Test Feed",
        "source_type": "rss",
        "source_tier": "core",
        "lang": "en",
        "title": "Test Article",
        "url": "https://example.com/article",
        "summary": "A test article summary",
        "published_at": None,
        "crawled_at": "2026-07-02T08:00:00Z",
        "error": None,
    }
    result = adapter._validate_and_build_raw(data)
    assert isinstance(result, RawItem)
    assert result.title == "Test Article"
    assert result.source_id == "test-feed"


def test_rss_adapter_empty_feed_list() -> None:
    """RssSourceAdapter returns empty list when no RSS feeds are configured."""
    from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter

    adapter = RssSourceAdapter()
    config = {"acquisition": {"rss": {"enabled": True, "feeds": []}}}
    result = adapter.collect(config, ":memory:")
    assert result == []


@patch("news_from_ai.acquisition.rss_fetcher.requests.get")
@patch("news_from_ai.acquisition.rss_fetcher.feedparser.parse")
@patch("news_from_ai.acquisition.rss_fetcher.record_source_run")
def test_rss_adapter_single_feed(
    mock_record: Any,
    mock_parse: Any,
    mock_get: Any,
) -> None:
    """RssSourceAdapter collects items from a single RSS feed."""
    from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter

    # Mock HTTP response
    mock_response = mock_get.return_value
    mock_response.raise_for_status.return_value = None
    mock_response.content = b"<xml>mock</xml>"

    # Mock feedparser result with one entry
    mock_parsed = mock_parse.return_value
    mock_parsed.bozo_exception = None
    mock_parsed.entries = [
        {
            "title": "Test Article",
            "link": "https://example.com/article",
            "summary": "This is a test article summary for testing",
            "published_parsed": (2026, 7, 2, 8, 0, 0),
        }
    ]

    adapter = RssSourceAdapter()
    config = {
        "acquisition": {
            "rss": {
                "enabled": True,
                "feeds": [
                    {
                        "id": "test-feed",
                        "name": "Test Feed",
                        "type": "rss",
                        "tier": "core",
                        "source_role": "benchmark",
                        "enabled": True,
                        "url": "https://example.com/feed",
                        "lang": "en",
                    }
                ],
            }
        }
    }
    results = adapter.collect(config, ":memory:")
    assert len(results) == 1
    assert results[0].source_id == "test-feed"
    assert results[0].title == "Test Article"
    assert results[0].source_type == "rss"
    assert results[0].source_role == "benchmark"


@patch("news_from_ai.acquisition.rss_fetcher.requests.get")
@patch("news_from_ai.acquisition.rss_fetcher.feedparser.parse")
@patch("news_from_ai.acquisition.rss_fetcher.record_source_run")
def test_rss_adapter_source_failure_isolation(
    mock_record: Any,
    mock_parse: Any,
    mock_get: Any,
) -> None:
    """A failing source doesn't prevent other sources from being collected."""

    from news_from_ai.acquisition.rss_fetcher import RssSourceAdapter

    # First source raises, second returns normally
    mock_get.side_effect = [
        Exception("Connection error"),
        mock_get.return_value,
    ]
    mock_get.return_value.raise_for_status.return_value = None
    mock_get.return_value.content = b"<xml>mock</xml>"

    mock_parsed = mock_parse.return_value
    mock_parsed.bozo_exception = None
    mock_parsed.entries = [
        {
            "title": "Good Article",
            "link": "https://example.com/good",
            "summary": "A great article summary for testing",
        },
    ]

    adapter = RssSourceAdapter()
    config = {
        "acquisition": {
            "rss": {
                "enabled": True,
                "feeds": [
                    {
                        "id": "failing-feed",
                        "name": "Failing Feed",
                        "type": "rss",
                        "tier": "core",
                        "enabled": True,
                        "url": "https://example.com/fail",
                        "lang": "en",
                    },
                    {
                        "id": "good-feed",
                        "name": "Good Feed",
                        "type": "rss",
                        "tier": "supplementary",
                        "enabled": True,
                        "url": "https://example.com/good",
                        "lang": "en",
                    },
                ],
            }
        }
    }
    results = adapter.collect(config, ":memory:")
    # Should have 2 items: one error item from failing source, one real item from good source
    assert len(results) == 2
    error_items = [i for i in results if i.error is not None]
    good_items = [i for i in results if i.error is None]
    assert len(error_items) == 1
    assert error_items[0].source_id == "failing-feed"
    assert len(good_items) == 1
    assert good_items[0].source_id == "good-feed"
