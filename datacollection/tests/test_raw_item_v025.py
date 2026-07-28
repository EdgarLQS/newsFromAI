"""Tests for backward-compatible RawItem v0.25 fields."""

from __future__ import annotations

from typing import Any

import pytest

from news_from_ai.models.raw import RawItem


def test_raw_item_new_fields_exist_with_defaults() -> None:
    """New v0.25 fields default to None on new RawItem instances."""
    item = RawItem(
        source_id="test",
        source_name="Test",
        source_type="rss",
        source_tier="core",
        lang="en",
        title="Test",
        url="https://example.com",
        summary="Test summary",
        published_at=None,
        crawled_at="2026-07-02T08:00:00Z",
    )
    assert item.source_rank is None
    assert item.source_heat is None
    assert item.observed_at is None
    assert item.external_id is None
    assert item.source_role == "primary"


def test_raw_item_new_fields_roundtrip() -> None:
    """New fields roundtrip correctly through to_dict and from_dict."""
    item = RawItem(
        source_id="test",
        source_name="Test",
        source_type="rss",
        source_tier="core",
        lang="en",
        title="Test",
        url="https://example.com",
        summary="Test summary",
        published_at=None,
        crawled_at="2026-07-02T08:00:00Z",
        source_rank=1,
        source_heat=85.0,
        observed_at="2026-07-02T07:30:00Z",
        external_id="guid-123",
        source_role="research",
    )
    data = item.to_dict()
    restored = RawItem.from_dict(data)
    assert restored.source_rank == 1
    assert restored.source_heat == 85.0
    assert restored.observed_at == "2026-07-02T07:30:00Z"
    assert restored.external_id == "guid-123"
    assert restored.source_role == "research"


def test_raw_item_new_fields_validate_accepts() -> None:
    """RawItem.validate accepts the new fields."""
    data = {
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "lang": "en",
        "title": "Test",
        "url": "https://example.com",
        "summary": "Test summary",
        "published_at": None,
        "crawled_at": "2026-07-02T08:00:00Z",
        "source_rank": 3,
        "source_heat": 92.5,
        "observed_at": "2026-07-02T08:05:00Z",
        "external_id": "guid-123",
    }
    validated = RawItem.validate(data)
    assert validated["source_rank"] == 3
    assert validated["source_heat"] == 92.5
    assert validated["observed_at"] == "2026-07-02T08:05:00Z"
    assert validated["external_id"] == "guid-123"


def test_raw_item_source_role_rejects_unknown_value() -> None:
    with pytest.raises(ValueError, match="source_role"):
        RawItem.validate(_base_raw_dict(source_role="unknown"))


def test_raw_item_new_fields_none_in_validate() -> None:
    """RawItem.validate accepts None for the new fields."""
    data = {
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "lang": "en",
        "title": "Test",
        "url": "https://example.com",
        "summary": "Test summary",
        "published_at": None,
        "crawled_at": "2026-07-02T08:00:00Z",
        "source_rank": None,
        "source_heat": None,
        "observed_at": None,
        "external_id": None,
    }
    validated = RawItem.validate(data)
    assert validated["source_rank"] is None
    assert validated["source_heat"] is None
    assert validated["observed_at"] is None
    assert validated["external_id"] is None


def test_raw_item_from_dict_old_data_missing_new_fields() -> None:
    """Old raw.json data without v0.25 fields loads with defaults (None)."""
    old_data = {
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "lang": "en",
        "title": "Old Article",
        "url": "https://example.com/old",
        "summary": "Article without v0.25 fields",
        "published_at": None,
        "crawled_at": "2026-07-01T08:00:00Z",
        "error": None,
        "authors": [],
        "tags": [],
        "content_text": None,
        "external_links": [],
        "image_candidates": [],
        "external_id": None,
    }
    item = RawItem.from_dict(old_data)
    assert item.source_rank is None
    assert item.source_heat is None
    assert item.observed_at is None
    assert item.title == "Old Article"
    assert item.external_id is None


def test_raw_item_validate_old_data_missing_new_fields() -> None:
    """RawItem.validate works with old dicts missing v0.25 fields."""
    old_data = {
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "lang": "en",
        "title": "Old Article",
        "url": "https://example.com/old",
        "summary": "Article without v0.25 fields",
        "published_at": None,
        "crawled_at": "2026-07-01T08:00:00Z",
        "authors": [],
        "tags": [],
    }
    validated = RawItem.validate(old_data)
    assert validated["source_rank"] is None
    assert validated["source_heat"] is None
    assert validated["observed_at"] is None


def test_raw_item_source_rank_accepts_int() -> None:
    """source_rank accepts integer values (including 0)."""
    item = RawItem(
        source_id="test",
        source_name="Test",
        source_type="api",
        source_tier="core",
        lang="en",
        title="Test",
        url="https://example.com",
        summary="Test summary",
        published_at=None,
        crawled_at="2026-07-02T08:00:00Z",
        source_rank=0,
    )
    assert item.source_rank == 0
    data = item.to_dict()
    restored = RawItem.from_dict(data)
    assert restored.source_rank == 0


def test_raw_item_source_heat_accepts_float() -> None:
    """source_heat accepts float values."""
    item = RawItem(
        source_id="test",
        source_name="Test",
        source_type="api",
        source_tier="core",
        lang="en",
        title="Test",
        url="https://example.com",
        summary="Test summary",
        published_at=None,
        crawled_at="2026-07-02T08:00:00Z",
        source_heat=0.0,
    )
    assert item.source_heat == 0.0
    data = item.to_dict()
    restored = RawItem.from_dict(data)
    assert restored.source_heat == 0.0


def test_raw_item_validate_rejects_bad_source_rank() -> None:
    """RawItem.validate rejects invalid source_rank types."""
    with pytest.raises(TypeError, match="expected int or None"):
        RawItem.validate(
            _base_raw_dict(source_rank=[1, 2, 3])
        )
    with pytest.raises(TypeError, match="expected int or None"):
        RawItem.validate(
            _base_raw_dict(source_rank="not-a-number")
        )


def test_raw_item_validate_rejects_bad_source_heat() -> None:
    """RawItem.validate rejects invalid source_heat types."""
    with pytest.raises(TypeError, match="expected float or None"):
        RawItem.validate(
            _base_raw_dict(source_heat={"bad": "value"})
        )
    with pytest.raises(TypeError, match="expected float or None"):
        RawItem.validate(
            _base_raw_dict(source_heat="not-a-float")
        )


def test_raw_item_validate_accepts_string_number_coercion() -> None:
    """RawItem.validate coerces valid numeric strings to int/float."""
    validated = RawItem.validate(
        _base_raw_dict(source_rank="42", source_heat="3.14")
    )
    assert validated["source_rank"] == 42
    assert validated["source_heat"] == 3.14


def _base_raw_dict(
    source_rank: Any = None,
    source_heat: Any = None,
    observed_at: Any = None,
    source_role: Any = "primary",
) -> dict[str, Any]:
    return {
        "source_id": "test", "source_name": "Test", "source_type": "rss",
        "source_tier": "core", "lang": "en", "title": "Test",
        "url": "https://example.com", "summary": "Test",
        "published_at": None, "crawled_at": "2026-07-02T08:00:00Z",
        "source_rank": source_rank, "source_heat": source_heat,
        "observed_at": observed_at,
        "external_id": "guid-raw",
        "source_role": source_role,
    }
