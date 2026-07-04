"""Tests for v0.25 Hacker News API Source Adapter."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

from news_from_ai.acquisition.adapter import SourceAdapter, get_adapter


def test_hn_source_type() -> None:
    """HnSourceAdapter.source_type is "api"."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    assert HnSourceAdapter.source_type == "api"


def test_hn_implements_adapter() -> None:
    """HnSourceAdapter is a concrete SourceAdapter subclass."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    assert issubclass(HnSourceAdapter, SourceAdapter)
    assert HnSourceAdapter.source_type == "api"


def test_hn_registered() -> None:
    """HnSourceAdapter is registered in the adapter registry."""
    cls = get_adapter("api")
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    assert cls is HnSourceAdapter


def test_hn_empty_config(tmp_path: Any) -> None:
    """No API sources configured returns empty list."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    config: dict[str, Any] = {"acquisition": {"api": {"enabled": True, "sources": []}}}
    runtime_db = str(tmp_path / "runtime.db")
    items = HnSourceAdapter().collect(config, runtime_db)
    assert items == []


def test_hn_empty_config_disabled(tmp_path: Any) -> None:
    """API section disabled returns empty list."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    config: dict[str, Any] = {"acquisition": {"api": {"enabled": False, "sources": []}}}
    runtime_db = str(tmp_path / "runtime.db")
    items = HnSourceAdapter().collect(config, runtime_db)
    assert items == []


def test_hn_empty_config_missing_api(tmp_path: Any) -> None:
    """Missing api section returns empty list."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    config: dict[str, Any] = {"acquisition": {}}
    runtime_db = str(tmp_path / "runtime.db")
    items = HnSourceAdapter().collect(config, runtime_db)
    assert items == []


def test_hn_collect_success(tmp_path: Any) -> None:
    """Normal collection with mocked Hacker News API returns RawItems."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter
    from news_from_ai.models.raw import RawItem

    mock_top_ids = [1001, 1002, 1003]
    mock_items: dict[int, dict[str, Any]] = {
        1001: {
            "id": 1001,
            "title": "A new AI framework",
            "url": "https://example.com/ai-framework",
            "score": 120,
            "by": "alice",
            "time": 1720000000,
            "type": "story",
            "descendants": 45,
        },
        1002: {
            "id": 1002,
            "title": "Rust in production at scale",
            "url": "https://rust-lang.org/blog/production",
            "score": 85,
            "by": "bob",
            "time": 1720000100,
            "type": "story",
            "descendants": 30,
        },
        1003: {
            "id": 1003,
            "title": "Machine learning for everyone",
            "url": "https://ml.example.com/tutorial",
            "score": 200,
            "by": "carol",
            "time": 1720000200,
            "type": "story",
            "descendants": 60,
        },
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hacker-news-api",
                        "name": "Hacker News API",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResponse:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        for item_id, item_data in mock_items.items():
            if url.endswith(f"/item/{item_id}.json"):
                return MockResponse(item_data)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    assert len(items) == 3
    for item in items:
        assert isinstance(item, RawItem)
        assert item.source_type == "api"
        assert item.source_id == "hacker-news-api"
        assert item.source_name == "Hacker News API"
        assert item.source_tier == "core"
        assert item.lang == "en"
        assert item.title
        assert item.url
        assert item.source_rank is not None
        assert isinstance(item.source_rank, int)
        assert item.source_heat is not None
        assert isinstance(item.source_heat, int)
        assert item.observed_at is not None


def test_hn_domain_constraint(tmp_path: Any) -> None:
    """Domain constraint filters out non-matching URLs."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = [2001, 2002]
    mock_items: dict[int, dict[str, Any]] = {
        2001: {
            "id": 2001,
            "title": "A new AI framework",
            "url": "https://techcrunch.com/ai-news",
            "score": 50,
            "by": "alice",
            "time": 1720000000,
            "type": "story",
            "descendants": 10,
        },
        2002: {
            "id": 2002,
            "title": "Rust in production",
            "url": "https://example.com/random",
            "score": 30,
            "by": "bob",
            "time": 1720000100,
            "type": "story",
            "descendants": 5,
        },
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hacker-news-api",
                        "name": "Hacker News API",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                        "domain_pattern": r"techcrunch\.com",
                    }
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResponse:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        for item_id, item_data in mock_items.items():
            if url.endswith(f"/item/{item_id}.json"):
                return MockResponse(item_data)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    # Only techcrunch.com URL should pass the domain constraint
    assert len(items) == 1
    assert "techcrunch.com" in items[0].url


def test_hn_invalid_domain_pattern(tmp_path: Any) -> None:
    """Invalid domain_pattern regex is handled gracefully (no crash)."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = [4001]
    mock_items: dict[int, dict[str, Any]] = {
        4001: {
            "id": 4001,
            "title": "Some tech news",
            "url": "https://techcrunch.com/news",
            "score": 40,
            "by": "carol",
            "time": 1720000000,
            "type": "story",
            "descendants": 5,
        },
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hacker-news-api",
                        "name": "Hacker News API",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                        # Deliberately malformed regex
                        "domain_pattern": r"[invalid",
                    }
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResponse:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        for item_id, item_data in mock_items.items():
            if url.endswith(f"/item/{item_id}.json"):
                return MockResponse(item_data)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    # With invalid pattern, no domain filtering should apply (all items pass)
    assert len(items) == 1

    """A failed API call for one source does not prevent other sources from collecting."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = [3001]
    mock_item: dict[str, Any] = {
        "id": 3001,
        "title": "Working story",
        "url": "https://example.com/story",
        "score": 10,
        "by": "alice",
        "time": 1720000000,
        "type": "story",
        "descendants": 0,
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "failing-source",
                        "name": "Failing Source",
                        "type": "api",
                        "tier": "supplementary",
                        "enabled": True,
                        "lang": "en",
                        "url_override": "https://hacker-news.firebaseio.com/v0/bad_endpoint",
                    },
                    {
                        "id": "working-source",
                        "name": "Working Source",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    },
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    call_count = 0

    def mock_get(url: str, **kwargs: Any) -> Any:
        nonlocal call_count
        call_count += 1

        class MockResponse:
            def __init__(self, data: Any, ok: bool = True) -> None:
                self._data = data
                self._ok = ok

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200 if self._ok else 500

            def raise_for_status(self) -> None:
                if not self._ok:
                    raise Exception("Simulated failure")

        if "bad_endpoint" in url:
            return MockResponse([], ok=False)
        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        if url.endswith("/item/3001.json"):
            return MockResponse(mock_item)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    # Both sources ran; failing source produces an error RawItem, working source produces real items
    assert len(items) >= 1
    working_items = [i for i in items if i.source_id == "working-source"]
    failing_items = [i for i in items if i.source_id == "failing-source"]
    assert len(working_items) == 1
    assert working_items[0].title == "Working story"
    assert len(failing_items) == 1
    assert failing_items[0].error is not None


def test_hn_sets_rank_heat_observed(tmp_path: Any) -> None:
    """source_rank, source_heat, observed_at are set based on position and API data."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = [4001]
    mock_items: dict[int, dict[str, Any]] = {
        4001: {
            "id": 4001,
            "title": "Important news",
            "url": "https://example.com/news",
            "score": 350,
            "by": "alice",
            "time": 1720000000,
            "type": "story",
            "descendants": 90,
        },
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hacker-news-api",
                        "name": "Hacker News API",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResponse:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        for item_id, item_data in mock_items.items():
            if url.endswith(f"/item/{item_id}.json"):
                return MockResponse(item_data)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    assert len(items) == 1
    item = items[0]
    # Rank should be 0-indexed position in the top stories list
    assert item.source_rank == 0
    # Heat should come from the score field
    assert item.source_heat == 350
    # observed_at should be a valid ISO timestamp
    assert item.observed_at is not None
    assert "T" in str(item.observed_at)


def test_hn_aggregate_stories_limit(tmp_path: Any) -> None:
    """Only the top N stories are fetched when max_items is configured."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    # Generate 50 mock top story IDs
    mock_top_ids = list(range(5000, 5050))
    mock_items: dict[int, dict[str, Any]] = {}
    for sid in mock_top_ids:
        mock_items[sid] = {
            "id": sid,
            "title": f"Story {sid}",
            "url": f"https://example.com/story/{sid}",
            "score": sid,
            "by": f"user{sid}",
            "time": 1720000000 + sid,
            "type": "story",
            "descendants": sid % 100,
        }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hacker-news-api",
                        "name": "Hacker News API",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                        "max_items": 3,
                    }
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    request_count = 0

    def mock_get(url: str, **kwargs: Any) -> Any:
        nonlocal request_count
        request_count += 1

        class MockResponse:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        for item_id, item_data in mock_items.items():
            if url.endswith(f"/item/{item_id}.json"):
                return MockResponse(item_data)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    # max_items=3 so only 3 stories + 1 topstories request
    assert len(items) == 3
    # First 3 IDs: 5000, 5001, 5002
    assert items[0].source_rank == 0
    assert items[0].title == "Story 5000"
    assert items[1].source_rank == 1
    assert items[1].title == "Story 5001"
    assert items[2].source_rank == 2
    assert items[2].title == "Story 5002"


def test_hn_default_stories_limit(tmp_path: Any) -> None:
    """No max_items set, defaults to 30 stories."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = list(range(6000, 6100))
    mock_items: dict[int, dict[str, Any]] = {}
    for sid in mock_top_ids:
        mock_items[sid] = {
            "id": sid,
            "title": f"Story {sid}",
            "url": f"https://example.com/story/{sid}",
            "score": sid,
            "by": f"user{sid}",
            "time": 1720000000 + sid,
            "type": "story",
            "descendants": sid % 100,
        }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hacker-news-api",
                        "name": "Hacker News API",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResponse:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        for item_id, item_data in mock_items.items():
            if url.endswith(f"/item/{item_id}.json"):
                return MockResponse(item_data)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    # Default max_items=30
    assert len(items) == 30


def test_hn_item_without_url_uses_hn_link(tmp_path: Any) -> None:
    """Item without external URL gets a Hacker News discussion link as its url."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = [7001]
    mock_items: dict[int, dict[str, Any]] = {
        7001: {
            "id": 7001,
            "title": "Ask HN: What are you working on?",
            # No "url" field — this is an Ask HN post
            "score": 45,
            "by": "alice",
            "time": 1720000000,
            "type": "story",
            "descendants": 30,
        },
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hacker-news-api",
                        "name": "Hacker News API",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResponse:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        for item_id, item_data in mock_items.items():
            if url.endswith(f"/item/{item_id}.json"):
                return MockResponse(item_data)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    assert len(items) == 1
    item = items[0]
    # Should fall back to HN discussion link
    assert "news.ycombinator.com/item?id=7001" in item.url


def test_hn_skips_non_integer_story_id(tmp_path: Any) -> None:
    """Non-integer story IDs in the top stories list are skipped."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = [8001, None, "string-id", 8002]
    mock_items: dict[int, dict[str, Any]] = {
        8001: {
            "id": 8001,
            "title": "First valid story",
            "url": "https://example.com/first",
            "score": 50,
            "by": "alice",
            "time": 1720000000,
            "type": "story",
            "descendants": 10,
        },
        8002: {
            "id": 8002,
            "title": "Second valid story",
            "url": "https://example.com/second",
            "score": 30,
            "by": "bob",
            "time": 1720000100,
            "type": "story",
            "descendants": 5,
        },
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hn-test",
                        "name": "HN",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }
    runtime_db = str(tmp_path / "runtime.db")

    request_count = 0

    def mock_get(url: str, **kwargs: Any) -> Any:
        nonlocal request_count
        request_count += 1

        class MockResponse:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResponse(mock_top_ids)
        for item_id, item_data in mock_items.items():
            if url.endswith(f"/item/{item_id}.json"):
                return MockResponse(item_data)
        return MockResponse([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, runtime_db)

    # Only 2 valid items; rank is from enumerate over original list, so
    # 8001 at index 0 -> rank 0, 8002 at index 3 -> rank 3
    assert len(items) == 2
    assert items[0].source_rank == 0
    assert items[0].title == "First valid story"
    assert items[1].source_rank == 3
    assert items[1].title == "Second valid story"


# -- Module-level helper function tests ----------------------------------------


def test_text_strips_html() -> None:
    """_text strips HTML tags and normalizes whitespace."""
    from news_from_ai.acquisition.hn_fetcher import _text

    assert _text("<p>Hello <b>world</b></p>") == "Hello world"
    assert _text("  Hello   world  ") == "Hello world"
    assert _text("") == ""
    assert _text(None) == ""  # type: ignore[arg-type]


def test_text_handles_tag_chars() -> None:
    """_text with no HTML tags returns the string as-is, normalized."""
    from news_from_ai.acquisition.hn_fetcher import _text

    assert _text("Plain text with no tags") == "Plain text with no tags"
    assert _text("   ") == ""


def test_clean_summary_text_truncation() -> None:
    """_clean_summary_text truncates long text at sentence boundary."""
    from news_from_ai.acquisition.hn_fetcher import _clean_summary_text

    long_text = "This is a very long text. " * 50
    result = _clean_summary_text(long_text, max_len=80)
    assert len(result) <= 85  # boundary + "..."
    assert result.endswith("...")

    # Short text is not truncated
    short = "Hello world."
    assert _clean_summary_text(short, max_len=300) == "Hello world."

    # Empty input
    assert _clean_summary_text("") == ""
    assert _clean_summary_text(None) == ""  # type: ignore[arg-type]


def test_clean_summary_text_handles_chinese() -> None:
    """_clean_summary_text respects Chinese sentence boundaries."""
    from news_from_ai.acquisition.hn_fetcher import _clean_summary_text

    text = "这是第一句。这是第二句。这是第三句。"
    result = _clean_summary_text(text, max_len=10)
    # The function always appends "..." after truncation, but should
    # break at the first 。 before max_len
    assert "第一句" in result
    assert result.startswith("这是第一句")


def test_format_utc_timestamp() -> None:
    """_format_utc_timestamp converts Unix timestamps to ISO format."""
    from news_from_ai.acquisition.hn_fetcher import _format_utc_timestamp

    result = _format_utc_timestamp(1720000000)
    assert result.endswith("Z")
    assert "T" in result
    assert result == "2024-07-03T09:46:40Z"

    # Float input — microsecond stripped
    result2 = _format_utc_timestamp(1720000000.5)
    assert result2 == "2024-07-03T09:46:40Z"


def test_format_utc_timestamp_zero() -> None:
    """_format_utc_timestamp handles epoch."""
    from news_from_ai.acquisition.hn_fetcher import _format_utc_timestamp

    result = _format_utc_timestamp(0)
    assert result == "1970-01-01T00:00:00Z"


def test_hn_skips_non_story_types(tmp_path: Any) -> None:
    """Non-story item types (ask, job, poll) are filtered out."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = [9001, 9002, 9003]
    mock_items: dict[int, dict[str, Any]] = {
        9001: {
            "id": 9001, "title": "A real story", "url": "https://example.com/story",
            "score": 10, "by": "alice", "time": 1720000000,
            "type": "story", "descendants": 5,
        },
        9002: {
            "id": 9002, "title": "Ask HN: What are you working?",
            "score": 50, "by": "bob", "time": 1720000100,
            "type": "ask", "descendants": 30,
        },
        9003: {
            "id": 9003, "title": "Show HN: My new project",
            "url": "https://example.com/show", "score": 25,
            "by": "carol", "time": 1720000200, "type": "show", "descendants": 10,
        },
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hn",
                        "name": "HN",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResp:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResp(mock_top_ids)
        for iid, idata in mock_items.items():
            if url.endswith(f"/item/{iid}.json"):
                return MockResp(idata)
        return MockResp([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, str(tmp_path / "runtime.db"))

    assert len(items) == 1
    assert items[0].title == "A real story"
    assert items[0].source_type == "api"


def test_hn_empty_top_stories_list(tmp_path: Any) -> None:
    """Empty top stories list returns zero items (not an error)."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hn",
                        "name": "HN",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResp:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        return MockResp([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, str(tmp_path / "runtime.db"))
    assert items == []


def test_hn_non_list_top_stories_response(tmp_path: Any) -> None:
    """Non-list response from topstories API is handled gracefully."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hn",
                        "name": "HN",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }

    call_count = 0

    def mock_get(url: str, **kwargs: Any) -> Any:
        nonlocal call_count
        call_count += 1

        class MockResp:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        return MockResp({"error": "not a list"})

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, str(tmp_path / "runtime.db"))
    assert items == []
    assert call_count == 1  # only topstories was fetched, no item fetches


def test_hn_item_without_url_and_without_id(tmp_path: Any) -> None:
    """Item with neither url nor id gets an empty-fallback HN link (not a crash)."""
    from news_from_ai.acquisition.hn_fetcher import HnSourceAdapter

    mock_top_ids = [10001]
    mock_items: dict[int, dict[str, Any]] = {
        10001: {
            # No "id" and no "url" field
            "title": "Mystery item",
            "score": 10,
            "by": "anon",
            "time": 1720000000,
            "type": "story",
            "descendants": 0,
        },
    }

    config: dict[str, Any] = {
        "acquisition": {
            "api": {
                "enabled": True,
                "sources": [
                    {
                        "id": "hn",
                        "name": "HN",
                        "type": "api",
                        "tier": "core",
                        "enabled": True,
                        "lang": "en",
                    }
                ],
            }
        }
    }

    def mock_get(url: str, **kwargs: Any) -> Any:
        class MockResp:
            def __init__(self, data: Any) -> None:
                self._data = data

            def json(self) -> Any:
                return self._data

            @property
            def status_code(self) -> int:
                return 200

            def raise_for_status(self) -> None:
                pass

        if url.endswith("/topstories.json"):
            return MockResp(mock_top_ids)
        for iid, idata in mock_items.items():
            if url.endswith(f"/item/{iid}.json"):
                return MockResp(idata)
        return MockResp([])

    with patch("requests.get", side_effect=mock_get):
        items = HnSourceAdapter().collect(config, str(tmp_path / "runtime.db"))

    assert len(items) == 1
    # When both url and id are missing, the fallback uses an empty string
    assert items[0].url == "https://news.ycombinator.com/item?id="
