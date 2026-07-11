from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.features.candidates.contract import validate_candidate_payload
from news_from_ai.features.candidates.service import build_candidate_export
from news_from_ai.features.validation.samples import (
    _has_independent_multi_source_signal,
)
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import NewsItem
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths

DATE = "2026-07-03"
GENERATED_AT = "2026-07-03T00:47:04Z"


def _candidate(
    candidate_id: str,
    *,
    title: str,
    source_id: str,
    source_name: str,
    url: str,
    first_seen: str = "2026-07-03T00:00:00Z",
    multi_sources: list[str] | None = None,
) -> dict[str, object]:
    return {
        "id": candidate_id,
        "cluster_id": f"cluster-{candidate_id}",
        "category": "models",
        "title": title,
        "summary": "Summary",
        "source_id": source_id,
        "source_name": source_name,
        "source_type": "rss",
        "source_tier": "primary",
        "url": url,
        "published_at": "2026-07-02T20:00:00Z",
        "first_seen": first_seen,
        "repeat_count": 1,
        "multi_sources": multi_sources or [source_id],
        "event_status": "new",
        "freshness_status": "fresh",
        "score": 90,
        "score_breakdown": {"content_quality": 5, "trend": 5, "interest": 5},
        "priority_label": "high",
        "lang": "en",
        "display_title": "",
        "display_summary": "",
        "translation_status": "pending",
        "tags": [],
        "authors": [],
        "has_materials": False,
        "content_excerpt": "Content",
        "external_links": [],
        "image_candidates": [],
    }


def _write_candidates(root: Path, items: list[dict[str, object]]) -> None:
    paths = date_paths(DATE, root)
    paths.ensure_data_dir()
    paths.candidate_json.write_text(
        json.dumps({
            "date": DATE,
            "generated_at": GENERATED_AT,
            "stats": {"total": len(items)},
            "categories": {
                "models": {
                    "name": "Models",
                    "description": "Model news",
                    "order": 1,
                    "items": items,
                }
            },
        }),
        encoding="utf-8",
    )


def test_temporal_contract_rejects_first_seen_after_generated_at() -> None:
    payload = {
        "schemaVersion": "1.0",
        "date": DATE,
        "generatedAt": GENERATED_AT,
        "candidates": [{
            "id": "candidate-1",
            "title": "Title",
            "url": "https://example.com/item",
            "source": "Example",
            "firstSeenAt": "2026-07-03T00:48:00Z",
        }],
    }

    issues = validate_candidate_payload(payload)

    assert {
        "field": "candidates.0.firstSeenAt",
        "message": "firstSeenAt must not be later than generatedAt",
    } in issues


def test_hn_adapter_aliases_are_not_independent_sources() -> None:
    assert not _has_independent_multi_source_signal({
        "multiSources": ["hacker-news-api", "hacker-news", "HN"]
    })
    assert _has_independent_multi_source_signal({
        "multiSources": ["hacker-news-api", "techcrunch-ai"]
    })


def test_export_clusters_conservative_cross_publisher_event(tmp_path: Path) -> None:
    _write_candidates(tmp_path, [
        _candidate(
            "apple-hn",
            title="Apple sues OpenAI, accuses ex-employees of stealing trade secrets",
            source_id="hacker-news-api",
            source_name="Hacker News API",
            url="https://9to5mac.com/apple-sues-openai",
            multi_sources=["hacker-news-api", "hacker-news"],
        ),
        _candidate(
            "apple-tc",
            title="Apple sues OpenAI over alleged trade secret theft",
            source_id="techcrunch-ai",
            source_name="TechCrunch AI",
            url="https://techcrunch.com/apple-sues-openai",
        ),
        _candidate(
            "other-openai",
            title="OpenAI launches a new family of coding models",
            source_id="techcrunch-ai",
            source_name="TechCrunch AI",
            url="https://techcrunch.com/openai-coding-models",
        ),
    ])

    result = build_candidate_export(date_paths(DATE, tmp_path))
    first, second, third = result.payload["candidates"]

    assert first["duplicateGroupId"] == second["duplicateGroupId"]
    assert first["duplicateGroupId"].startswith(f"event-{DATE}-")
    assert first["multiSources"] == ["hacker-news", "techcrunch"]
    assert second["multiSources"] == ["hacker-news", "techcrunch"]
    assert third["duplicateGroupId"] == "cluster-other-openai"
    assert third["multiSources"] == ["techcrunch"]


def test_export_uses_historical_candidate_time_before_later_database_observation(
    tmp_path: Path,
) -> None:
    title = "Historical replay item"
    url = "https://example.com/historical"
    _write_candidates(tmp_path, [
        _candidate(
            "historical",
            title=title,
            source_id="source-1",
            source_name="Source One",
            url=url,
            first_seen="2026-07-03T00:00:00Z",
        )
    ])

    db_path = tmp_path / "dbstore" / "news_store.db"
    db_path.parent.mkdir(parents=True)
    repo = SQLiteNewsRepository(db_path)
    repo.initialize()
    repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key(
            "source-1",
            title,
            "2026-07-02T20:00:00Z",
            url,
        ),
        source_id="source-1",
        source_name="Source One",
        source_type="rss",
        source_tier="primary",
        lang="en",
        title=title,
        url=url,
        summary="Database summary",
        content_text="Database content",
        published_at="2026-07-02T20:00:00Z",
        crawled_at="2026-07-03T22:38:07Z",
        observed_at="2026-07-03T22:38:07Z",
    ))
    repo.close()

    result = build_candidate_export(date_paths(DATE, tmp_path))

    assert result.payload["candidates"][0]["firstSeenAt"] == "2026-07-03T00:00:00Z"
    assert result.payload["candidates"][0]["firstSeenAt"] <= result.payload["generatedAt"]


def test_export_clamps_database_only_time_to_batch_generation(tmp_path: Path) -> None:
    title = "Late database observation"
    url = "https://example.com/late"
    _write_candidates(tmp_path, [
        _candidate(
            "late",
            title=title,
            source_id="source-2",
            source_name="Source Two",
            url=url,
            first_seen="not-a-time",
        )
    ])

    db_path = tmp_path / "dbstore" / "news_store.db"
    db_path.parent.mkdir(parents=True)
    repo = SQLiteNewsRepository(db_path)
    repo.initialize()
    repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key(
            "source-2",
            title,
            "2026-07-02T20:00:00Z",
            url,
        ),
        source_id="source-2",
        source_name="Source Two",
        source_type="rss",
        source_tier="primary",
        lang="en",
        title=title,
        url=url,
        summary="Database summary",
        content_text="Database content",
        published_at="2026-07-02T20:00:00Z",
        crawled_at="2026-07-03T22:38:07Z",
        observed_at="2026-07-03T22:38:07Z",
    ))
    repo.close()

    result = build_candidate_export(date_paths(DATE, tmp_path))

    assert result.payload["candidates"][0]["firstSeenAt"] == GENERATED_AT
    assert any("已截断为 generatedAt" in warning for warning in result.warnings)
