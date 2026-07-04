from __future__ import annotations

from pathlib import Path
from typing import Any

from news_from_ai.models.raw import RawItem
from news_from_ai.serve.server import _run_collect
from news_from_ai.storage.paths import DatePaths


def _item(source_id: str, source_name: str, title: str) -> RawItem:
    return RawItem(
        source_id=source_id,
        source_name=source_name,
        source_type="rss",
        source_tier="primary",
        lang="en",
        title=title,
        url=f"https://example.com/{source_id}",
        summary=title,
        published_at="2026-07-02T08:00:00Z",
        crawled_at="2026-07-02T09:00:00Z",
    )


def test_run_collect_uses_all_registered_adapters(monkeypatch, tmp_path: Path) -> None:
    paths = DatePaths(root=tmp_path, date="2026-07-02")
    calls: list[str] = []

    class FakeRssAdapter:
        source_type = "rss"

        def collect(self, config: dict[str, Any], runtime_db: str) -> list[RawItem]:
            calls.append("rss")
            return [_item("rss-1", "RSS Source", "RSS headline")]

    class FakeApiAdapter:
        source_type = "api"

        def collect(self, config: dict[str, Any], runtime_db: str) -> list[RawItem]:
            calls.append("api")
            return [_item("api-1", "API Source", "API headline")]

    monkeypatch.setattr("news_from_ai.acquisition.adapter.list_adapters", lambda: ["rss", "api"])
    monkeypatch.setattr(
        "news_from_ai.acquisition.adapter.get_adapter",
        lambda source_type: FakeRssAdapter if source_type == "rss" else FakeApiAdapter,
    )

    _run_collect({}, paths)

    assert calls == ["rss", "api"]
    assert paths.raw_json.exists()
    raw = paths.raw_json.read_text(encoding="utf-8")
    assert "RSS headline" in raw
    assert "API headline" in raw
