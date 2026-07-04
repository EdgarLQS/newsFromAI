"""Tests for v0.25 multi-adapter CLI collect dispatch."""

from __future__ import annotations

from typing import Any

from news_from_ai.models.raw import RawItem


def _make_mock_rss_item(source_id: str) -> RawItem:
    return RawItem(
        source_id=source_id,
        source_name="Mock RSS",
        source_type="rss",
        source_tier="core",
        lang="en",
        title="RSS Story",
        url="https://example.com/rss",
        summary="An RSS story",
        published_at="2026-07-02T00:00:00Z",
        crawled_at="2026-07-02T01:00:00Z",
    )


def _make_mock_api_item(source_id: str) -> RawItem:
    return RawItem(
        source_id=source_id,
        source_name="Mock API",
        source_type="api",
        source_tier="core",
        lang="en",
        title="API Story",
        url="https://example.com/api",
        summary="An API story",
        published_at="2026-07-02T00:00:00Z",
        crawled_at="2026-07-02T01:00:00Z",
        source_rank=0,
        source_heat=100,
        observed_at="2026-07-02T01:00:00Z",
    )


def test_collect_from_all_adapters(monkeypatch: Any, tmp_path: Any) -> None:
    """collect() collects from all registered adapter types."""
    from news_from_ai import cli
    from news_from_ai.storage.paths import date_paths

    config: dict[str, Any] = {
        "acquisition": {
            "rss": {"enabled": True, "feeds": []},
            "api": {"enabled": True, "sources": []},
        }
    }

    paths = date_paths("2026-07-02", str(tmp_path))

    # Monkeypatch adapter.collect() calls to return mock items
    rss_called = False
    api_called = False

    def mock_rss_collect(self: Any, cfg: Any, db: Any) -> list[RawItem]:
        nonlocal rss_called
        rss_called = True
        return [_make_mock_rss_item("rss-source")]

    def mock_api_collect(self: Any, cfg: Any, db: Any) -> list[RawItem]:
        nonlocal api_called
        api_called = True
        return [_make_mock_api_item("api-source")]

    # We need to ensure both adapters are registered before the test.
    # Import the modules to trigger registration.
    import news_from_ai.acquisition.hn_fetcher  # noqa: F401
    import news_from_ai.acquisition.rss_fetcher  # noqa: F401

    # Monkeypatch the adapter collect methods
    from news_from_ai.acquisition.adapter import _adapters

    original_rss_collect = _adapters["rss"].collect
    original_api_collect = _adapters["api"].collect
    _adapters["rss"].collect = mock_rss_collect
    _adapters["api"].collect = mock_api_collect

    try:
        cli.collect(config, paths)
    finally:
        _adapters["rss"].collect = original_rss_collect
        _adapters["api"].collect = original_api_collect

    assert rss_called, "RSS adapter was not called"
    assert api_called, "API adapter was not called"

    # Verify the output was written
    import json
    with open(paths.raw_json) as f:
        written = json.load(f)

    assert len(written) == 2
    types_found = {item["source_type"] for item in written}
    assert "rss" in types_found
    assert "api" in types_found


def test_collect_with_error_in_one_adapter(monkeypatch: Any, tmp_path: Any) -> None:
    """Error in one adapter does not prevent other adapters from collecting."""
    from news_from_ai import cli
    from news_from_ai.storage.paths import date_paths

    config: dict[str, Any] = {
        "acquisition": {
            "rss": {"enabled": True, "feeds": []},
            "api": {"enabled": True, "sources": []},
        }
    }

    paths = date_paths("2026-07-02", str(tmp_path))

    rss_called = False
    api_called = False

    def failing_rss_collect(self: Any, cfg: Any, db: Any) -> list[RawItem]:
        nonlocal rss_called
        rss_called = True
        raise RuntimeError("RSS failure")

    def mock_api_collect(self: Any, cfg: Any, db: Any) -> list[RawItem]:
        nonlocal api_called
        api_called = True
        return [_make_mock_api_item("api-source")]

    import news_from_ai.acquisition.hn_fetcher  # noqa: F401
    import news_from_ai.acquisition.rss_fetcher  # noqa: F401
    from news_from_ai.acquisition.adapter import _adapters

    original_rss_collect = _adapters["rss"].collect
    original_api_collect = _adapters["api"].collect
    _adapters["rss"].collect = failing_rss_collect
    _adapters["api"].collect = mock_api_collect

    try:
        cli.collect(config, paths)
    finally:
        _adapters["rss"].collect = original_rss_collect
        _adapters["api"].collect = original_api_collect

    assert rss_called, "RSS adapter was not called despite error"
    assert api_called, "API adapter was not called despite RSS error"

    import json
    with open(paths.raw_json) as f:
        written = json.load(f)

    assert len(written) >= 1
    types_found = {item["source_type"] for item in written}
    assert "api" in types_found


def test_collect_no_adapters_registered(monkeypatch: Any, tmp_path: Any) -> None:
    """collect() handles the case where no adapters are registered."""
    from news_from_ai import cli
    from news_from_ai.storage.paths import date_paths

    config: dict[str, Any] = {"acquisition": {}}
    paths = date_paths("2026-07-02", str(tmp_path))

    # Monkeypatch list_adapters to return empty
    import news_from_ai.acquisition.adapter as adapter_mod
    original_list = adapter_mod.list_adapters
    adapter_mod.list_adapters = lambda: []

    try:
        cli.collect(config, paths)
    finally:
        adapter_mod.list_adapters = original_list

    import json
    with open(paths.raw_json) as f:
        written = json.load(f)

    assert len(written) == 0


def test_collect_uses_external_id_for_dedup_key(monkeypatch: Any, tmp_path: Any) -> None:
    """collect() should forward RawItem.external_id into dedup key generation."""
    from news_from_ai import cli
    from news_from_ai.storage.paths import date_paths

    config: dict[str, Any] = {
        "acquisition": {
            "rss": {"enabled": True, "feeds": []},
        }
    }
    paths = date_paths("2026-07-02", str(tmp_path))

    def mock_rss_collect(self: Any, cfg: Any, db: Any) -> list[RawItem]:
        return [
            RawItem(
                source_id="rss-source",
                source_name="Mock RSS",
                source_type="rss",
                source_tier="core",
                lang="en",
                title="RSS Story",
                url="https://example.com/rss",
                summary="An RSS story",
                published_at="2026-07-02T00:00:00Z",
                crawled_at="2026-07-02T01:00:00Z",
                external_id="guid-123",
            )
        ]

    captured: dict[str, Any] = {}

    def fake_make_dedup_key(
        source_id: str,
        title: str,
        publish_date: str,
        url: str | None = None,
        external_id: str | None = None,
    ) -> str:
        captured["source_id"] = source_id
        captured["title"] = title
        captured["publish_date"] = publish_date
        captured["url"] = url
        captured["external_id"] = external_id
        return "dedup-key-test"

    import news_from_ai.acquisition.rss_fetcher  # noqa: F401
    from news_from_ai.acquisition.adapter import _adapters

    original_collect = _adapters["rss"].collect
    monkeypatch.setattr("news_from_ai.cli.list_adapters", lambda: ["rss"])
    monkeypatch.setattr(
        "news_from_ai.storage.news_store.dedup.make_dedup_key",
        fake_make_dedup_key,
    )
    _adapters["rss"].collect = mock_rss_collect
    try:
        cli.collect(config, paths)
    finally:
        _adapters["rss"].collect = original_collect

    assert captured["external_id"] == "guid-123"
