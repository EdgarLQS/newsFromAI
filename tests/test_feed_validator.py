"""feed validator 单元测试"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from news_from_ai.acquisition.feed_validator import (
    FeedValidationResult,
    _check_entry,
    validate_feed,
    validate_feeds_from_config,
)


def _mock_response(content: bytes, status_code: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.content = content
    resp.status_code = status_code
    resp.raise_for_status.return_value = None
    return resp


_VALID_FEED = b"""<?xml version="1.0"?>
<rss version="2.0">
  <channel>
    <title>Test Feed</title>
    <item>
      <title>Test Article</title>
      <link>https://example.com/article</link>
      <pubDate>Mon, 23 Jun 2026 08:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""

_EMPTY_FEED = b"""<?xml version="1.0"?>
<rss version="2.0">
  <channel>
    <title>Empty Feed</title>
  </channel>
</rss>
"""

_NO_TITLE_FEED = b"""<?xml version="1.0"?>
<rss version="2.0">
  <channel>
    <title>Test Feed</title>
    <item>
      <link>https://example.com/article</link>
    </item>
  </channel>
</rss>
"""

_NO_DATE_FEED = b"""<?xml version="1.0"?>
<rss version="2.0">
  <channel>
    <title>Test Feed</title>
    <item>
      <title>No Date Article</title>
      <link>https://example.com/article</link>
    </item>
  </channel>
</rss>
"""


@patch("news_from_ai.acquisition.feed_validator.requests.get")
def test_validate_feed_success(mock_get: MagicMock) -> None:
    mock_get.return_value = _mock_response(_VALID_FEED)
    result = validate_feed("https://example.com/feed.xml")
    assert result.ok is True
    assert result.accessible is True
    assert result.entry_count == 1
    assert result.sample_entry is not None
    assert result.sample_entry["has_title"] is True
    assert result.sample_entry["has_link"] is True
    assert result.sample_entry["has_date"] is True
    assert result.error is None


@patch("news_from_ai.acquisition.feed_validator.requests.get")
def test_validate_feed_invalid_url(mock_get: MagicMock) -> None:
    mock_get.side_effect = Exception("Connection refused")
    result = validate_feed("https://invalid.example.com/feed.xml")
    assert result.ok is False
    assert result.accessible is False
    assert result.error == "Connection refused"
    assert result.entry_count == 0


@patch("news_from_ai.acquisition.feed_validator.requests.get")
def test_validate_feed_empty_entries(mock_get: MagicMock) -> None:
    mock_get.return_value = _mock_response(_EMPTY_FEED)
    result = validate_feed("https://example.com/empty.xml")
    assert result.ok is False
    assert result.accessible is True
    assert result.entry_count == 0
    assert result.sample_entry is None


@patch("news_from_ai.acquisition.feed_validator.requests.get")
def test_validate_feed_missing_title(mock_get: MagicMock) -> None:
    mock_get.return_value = _mock_response(_NO_TITLE_FEED)
    result = validate_feed("https://example.com/notitle.xml")
    assert result.ok is False
    assert result.accessible is True
    assert result.entry_count == 1
    assert result.sample_entry is not None
    assert result.sample_entry["has_title"] is False
    assert result.sample_entry["has_link"] is True


@patch("news_from_ai.acquisition.feed_validator.requests.get")
def test_validate_feed_missing_date(mock_get: MagicMock) -> None:
    """缺少 published/updated 的 feed 应判定为不可用（影响 freshness 排序）。"""
    mock_get.return_value = _mock_response(_NO_DATE_FEED)
    result = validate_feed("https://example.com/nodate.xml")
    assert result.ok is False
    assert result.accessible is True
    assert result.entry_count == 1
    assert result.sample_entry is not None
    assert result.sample_entry["has_title"] is True
    assert result.sample_entry["has_link"] is True
    assert result.sample_entry["has_date"] is False


def test_check_entry_fields() -> None:
    entry = {"title": "Test", "link": "https://example.com", "published": "Mon, 23 Jun 2026"}
    result = _check_entry(entry)
    assert result["has_title"] is True
    assert result["has_link"] is True
    assert result["has_date"] is True


def test_check_entry_missing_fields() -> None:
    entry: dict[str, str] = {}
    result = _check_entry(entry)
    assert result["has_title"] is False
    assert result["has_link"] is False
    assert result["has_date"] is False


def test_check_entry_with_updated() -> None:
    """`updated` 字段也应该满足 has_date。"""
    entry = {"title": "Test", "link": "https://example.com", "updated": "Mon, 23 Jun 2026"}
    result = _check_entry(entry)
    assert result["has_date"] is True


def test_validation_result_summary_lines_ok() -> None:
    result = FeedValidationResult(
        url="https://example.com/feed",
        accessible=True,
        bozo=False,
        bozo_exception=None,
        entry_count=5,
        sample_entry={"has_title": True, "has_link": True, "has_date": True},
    )
    lines = result.summary_lines()
    assert any("✅" in line for line in lines)
    assert any("Entries: 5" in line for line in lines)


def test_validation_result_summary_lines_failed() -> None:
    result = FeedValidationResult(
        url="https://example.com/feed",
        accessible=False,
        bozo=False,
        bozo_exception=None,
        entry_count=0,
        sample_entry=None,
        error="Connection timeout",
    )
    lines = result.summary_lines()
    assert any("❌" in line for line in lines)
    assert any("Connection timeout" in line for line in lines)


@patch("news_from_ai.acquisition.feed_validator.requests.get")
def test_validate_feeds_from_config(mock_get: MagicMock) -> None:
    mock_get.return_value = _mock_response(_VALID_FEED)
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
                        "enabled": True,
                        "url": "https://example.com/feed.xml",
                        "lang": "en",
                    }
                ],
            }
        }
    }
    results = validate_feeds_from_config(config)
    assert len(results) == 1
    source, result = results[0]
    assert source["id"] == "test-feed"
    assert result.ok is True
