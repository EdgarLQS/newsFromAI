"""Tests for v0.30 structured synthesis JSON export."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from news_from_ai.serve.api.synthesis import (
    _build_export_payload,
    _handle_get_synthesis_export,
    _handle_get_synthesis_live,
    _parse_legacy_hn_summary,
)
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    DailyIntegration,
    IntegrationItem,
    NewsItem,
    Source,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths

VALID_SUMMARY = (
    "这是一段用于测试导出的中文摘要内容，说明新闻事实背景影响和后续观察重点，"
    "适合直接播报给听众。"
)


def _news(
    idx: int,
    *,
    title: str | None = None,
    url: str | None = None,
    source: str = "HN",
    summary: str = VALID_SUMMARY,
    metadata: dict[str, Any] | None = None,
    authors: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "title": title if title is not None else f"新闻标题 {idx}",
        "url": url if url is not None else f"https://example.com/news/{idx}",
        "source_name": source,
        "source_id": "hn",
        "summary": summary,
        "published_at": "2026-07-03T08:00:00Z",
        "authors": authors or [],
        "metadata": metadata or {},
    }


def _confirmed(count: int) -> list[dict[str, Any]]:
    return [{"news": _news(i), "item": object()} for i in range(count)]


def _seed_repo(tmp_path: Path, count: int = 5) -> Any:
    paths = date_paths("2026-07-03", tmp_path)
    repo = SQLiteNewsRepository(paths.news_store_db)
    repo.initialize()
    repo.add_source(Source(id="hn", name="Hacker News", type="hn", tier="secondary"))
    di = repo.add_or_update_daily_integration(DailyIntegration(business_date=paths.date))
    for idx in range(count):
        item = repo.add_news_item(NewsItem(
            dedup_key=make_dedup_key("hn", f"Title {idx}", paths.date, url=f"https://example.com/{idx}"),
            source_id="hn",
            source_name="Hacker News",
            source_type="hn",
            source_tier="secondary",
            lang="en",
            title=f"Title {idx}",
            url=f"https://example.com/{idx}",
            summary=VALID_SUMMARY,
            published_at=f"{paths.date}T08:00:00Z",
            crawled_at=f"{paths.date}T08:01:00Z",
            authors=["alice"] if idx == 0 else [],
            metadata={"display_title": f"标题 {idx}", "display_summary": VALID_SUMMARY},
        ))
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item.id,
            decision="added",
        ))
    repo.close()
    return paths


def _write_candidate_file(path: Path, items: list[dict[str, Any]], date: str) -> None:
    path.write_text(
        json.dumps({
            "date": date,
            "categories": {"ai": {"items": items}},
        }, ensure_ascii=False),
        encoding="utf-8",
    )


def test_export_api_returns_plain_json_array(tmp_path: Path) -> None:
    paths = _seed_repo(tmp_path, 5)

    status, payload = _handle_get_synthesis_export(
        SimpleNamespace(paths=paths),
        "/api/synthesis/export?date=2026-07-03",
    )

    assert status == 200
    assert isinstance(payload, list)
    assert len(payload) == 5
    required = {"title", "url", "source", "summary"}
    allowed = required | {"publishedAt", "author", "score", "comments"}
    assert all(required <= set(item) <= allowed for item in payload)
    authored = next(item for item in payload if item.get("author") == "alice")
    assert authored["publishedAt"] == "2026-07-03"


def test_export_and_live_refresh_localized_metadata_from_disk(tmp_path: Path) -> None:
    paths = date_paths("2026-07-03", tmp_path)
    paths.ensure_data_dir()

    items = []
    for idx in range(5):
        items.append({
            "id": f"candidate-{idx + 1}",
            "source_id": "src-1",
            "source_name": "Test Source",
            "source_type": "rss",
            "source_tier": "primary",
            "lang": "en",
            "title": f"Test Article {idx + 1}",
            "summary": "An English summary that should be replaced.",
            "url": f"https://example.com/test/{idx + 1}",
            "published_at": "2026-07-03T08:00:00Z",
            "cluster_id": "cluster-1",
            "authors": ["alice"],
        })
    _write_candidate_file(paths.candidate_json, items, paths.date)
    repo = SQLiteNewsRepository(paths.news_store_db)
    repo.initialize()
    repo.add_source(Source(id="src-1", name="Test Source", type="rss", tier="primary"))
    di = repo.add_or_update_daily_integration(DailyIntegration(business_date=paths.date))
    for item in items:
        news_item = repo.add_news_item(NewsItem(
            dedup_key=make_dedup_key(
                item["source_id"],
                item["title"],
                item["published_at"],
                url=item["url"],
            ),
            source_id=item["source_id"],
            source_name=item["source_name"],
            source_type=item["source_type"],
            source_tier=item["source_tier"],
            lang=item["lang"],
            title=item["title"],
            url=item["url"],
            summary=item["summary"],
            published_at=item["published_at"],
            crawled_at="2026-07-03T08:01:00Z",
            metadata={"candidate_id": item["id"]},
        ))
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=news_item.id,
            decision="added",
        ))
    repo.close()

    _write_candidate_file(paths.localized_candidate_json, [
        {
            **item,
            "display_title": f"测试文章 {idx + 1}",
            "display_summary": VALID_SUMMARY,
            "translation_status": "success",
        }
        for idx, item in enumerate(items)
    ], paths.date)

    live_status, live_payload = _handle_get_synthesis_live(SimpleNamespace(paths=paths))
    export_status, export_payload = _handle_get_synthesis_export(
        SimpleNamespace(paths=paths),
        "/api/synthesis/export?date=2026-07-03",
    )

    assert live_status == 200
    assert live_payload["topics"][0]["items"][0]["display_summary"] == VALID_SUMMARY
    assert export_status == 200
    assert export_payload[0]["summary"] == VALID_SUMMARY


def test_export_accepts_5_and_10_item_boundaries() -> None:
    for count in (5, 10):
        payload, issues = _build_export_payload(_confirmed(count))
        assert issues == []
        assert len(payload) == count


def test_export_rejects_item_count_outside_range() -> None:
    payload, issues = _build_export_payload(_confirmed(4))

    assert payload == []
    assert any(issue["field"] == "items" for issue in issues)


def test_export_rejects_missing_required_fields() -> None:
    payload, issues = _build_export_payload([
        {"news": _news(i, title="" if i == 0 else None), "item": object()}
        for i in range(5)
    ])

    assert payload == []
    assert any(issue["field"] == "title" for issue in issues)


def test_export_rejects_illegal_url_scheme() -> None:
    payload, issues = _build_export_payload([
        {"news": _news(i, url="ftp://example.com/bad" if i == 0 else None), "item": object()}
        for i in range(5)
    ])

    assert payload == []
    assert any(issue["field"] == "url" and "http/https" in issue["message"] for issue in issues)


def test_export_rejects_duplicate_normalized_urls() -> None:
    details = _confirmed(5)
    details[0]["news"]["url"] = "https://example.com/news/dup?utm_source=test#frag"
    details[1]["news"]["url"] = "https://example.com/news/dup"

    payload, issues = _build_export_payload(details)

    assert payload == []
    assert any(issue["field"] == "url" and "重复" in issue["message"] for issue in issues)


def test_export_omits_empty_optional_fields() -> None:
    details = [{"news": _news(i, metadata={}), "item": object()} for i in range(5)]

    payload, issues = _build_export_payload(details)

    assert issues == []
    assert "author" not in payload[0]
    assert "score" not in payload[0]
    assert "comments" not in payload[0]


def test_export_maps_hn_metadata_to_independent_fields() -> None:
    details = _confirmed(5)
    details[0]["news"].update({
        "authors": ["alice", "bob"],
        "source_heat": 123,
        "metadata": {"comments": 45},
    })

    payload, issues = _build_export_payload(details)

    assert issues == []
    assert payload[0]["author"] == "alice、bob"
    assert payload[0]["score"] == 123
    assert payload[0]["comments"] == 45


def test_export_rewrites_statistics_only_summary() -> None:
    details = _confirmed(5)
    details[0]["news"]["summary"] = "123 points by alice | 45 comments"

    payload, issues = _build_export_payload(details)

    assert issues == []
    assert payload[0]["summary"] != "123 points by alice | 45 comments"
    assert "原始摘要" in payload[0]["summary"]


def test_parse_legacy_hn_summary_handles_multiple_legacy_formats() -> None:
    assert _parse_legacy_hn_summary("123 points by alice | 45 comments") == {
        "author": "alice",
        "score": "123",
        "comments": "45",
    }
    assert _parse_legacy_hn_summary("Points: 123 | Comments: 45 | By: alice") == {
        "author": "alice",
        "score": "123",
        "comments": "45",
    }
