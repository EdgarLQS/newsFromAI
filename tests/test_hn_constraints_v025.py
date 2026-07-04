"""Constraint tests for the Hacker News API source adapter."""
from __future__ import annotations

import re
from typing import Any

import pytest

from news_from_ai.acquisition.hn_fetcher import (
    _coerce_max_items,
    _get_json_limited,
    _url_domain_matches,
)


def test_hn_domain_pattern_matches_hostname_only() -> None:
    """Domain filters should not match path or query text."""
    pattern = re.compile(r"techcrunch\.com", re.IGNORECASE)

    assert _url_domain_matches("https://techcrunch.com/article", pattern)
    assert not _url_domain_matches("https://example.com/techcrunch.com/article", pattern)


def test_hn_max_items_is_bounded() -> None:
    """Malformed or excessive max_items values are normalized."""
    assert _coerce_max_items("5") == 5
    assert _coerce_max_items("not-a-number") == 30
    assert _coerce_max_items(-10) == 0
    assert _coerce_max_items(10_000) == 30


def test_hn_json_response_size_is_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    """Oversized JSON payloads are rejected even when Content-Length is absent."""

    class MockResponse:
        headers: dict[str, str] = {}

        def raise_for_status(self) -> None:
            pass

        def json(self) -> Any:
            return {"payload": "x" * 2_000}

    monkeypatch.setattr(
        "news_from_ai.acquisition.hn_fetcher.requests.get",
        lambda url, timeout=30: MockResponse(),
    )

    with pytest.raises(ValueError, match="Response JSON too large"):
        _get_json_limited("https://example.test/item.json", max_bytes=100)
