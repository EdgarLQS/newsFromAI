from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.features.candidates.contract import validate_candidate_payload
from news_from_ai.features.candidates.service import build_candidate_export
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import CollectionRun, NewsItem, NewsObservation
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths

DATE = "2026-07-11"
GENERATED_AT = "2026-07-11T06:51:16Z"


def _candidate(first_seen: str) -> dict[str, object]:
    return {
        "id": "candidate-1",
        "cluster_id": "cluster-1",
        "category": "models",
        "title": "Precise observation test",
        "summary": "Summary",
        "source_id": "source-1",
        "source_name": "Source One",
        "source_type": "rss",
        "source_tier": "primary",
        "url": "https://example.com/precise",
        "published_at": "2026-07-10T20:00:00Z",
        "first_seen": first_seen,
        "repeat_count": 1,
        "multi_sources": ["source-1"],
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


def _write_candidate(root: Path, first_seen: str) -> None:
    paths = date_paths(DATE, root)
    paths.ensure_data_dir()
    paths.candidate_json.write_text(
        json.dumps({
            "date": DATE,
            "generated_at": GENERATED_AT,
            "stats": {"total": 1},
            "categories": {
                "models": {
                    "name": "Models",
                    "description": "Model news",
                    "order": 1,
                    "items": [_candidate(first_seen)],
                }
            },
        }),
        encoding="utf-8",
    )


def _write_database(root: Path) -> None:
    db_path = root / "dbstore" / "news_store.db"
    db_path.parent.mkdir(parents=True)
    repo = SQLiteNewsRepository(db_path)
    repo.initialize()
    item = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key(
            "source-1",
            "Precise observation test",
            "2026-07-10T20:00:00Z",
            "https://example.com/precise",
        ),
        source_id="source-1",
        source_name="Source One",
        source_type="rss",
        source_tier="primary",
        lang="en",
        title="Precise observation test",
        url="https://example.com/precise",
        summary="Database summary",
        content_text="Database content",
        published_at="2026-07-10T20:00:00Z",
        crawled_at="2026-07-11T06:45:00Z",
        observed_at="2026-07-11T06:45:00Z",
    ))
    run = repo.add_collection_run(CollectionRun(
        id="run-precise",
        date=DATE,
        started_at="2026-07-11T06:39:00Z",
    ))
    repo.add_news_observation(NewsObservation(
        run_id=run.id,
        news_item_id=item.id,
        observed_at="2026-07-11T06:40:27Z",
        source_heat=100,
    ))
    repo.close()


def test_exact_same_day_observation_beats_date_only_candidate_fact(
    tmp_path: Path,
) -> None:
    _write_candidate(tmp_path, DATE)
    _write_database(tmp_path)

    result = build_candidate_export(date_paths(DATE, tmp_path))
    exported = result.payload["candidates"][0]

    assert exported["firstSeenAt"] == "2026-07-11T06:40:27Z"
    assert exported["firstSeenPrecision"] == "datetime"


def test_date_only_fact_wins_when_it_is_from_an_earlier_calendar_day(
    tmp_path: Path,
) -> None:
    _write_candidate(tmp_path, "2026-07-10")
    _write_database(tmp_path)

    result = build_candidate_export(date_paths(DATE, tmp_path))
    exported = result.payload["candidates"][0]

    assert exported["firstSeenAt"] == "2026-07-10T00:00:00Z"
    assert exported["firstSeenPrecision"] == "date"


def test_date_only_fallback_is_explicit_without_database(tmp_path: Path) -> None:
    _write_candidate(tmp_path, DATE)

    result = build_candidate_export(date_paths(DATE, tmp_path))
    exported = result.payload["candidates"][0]

    assert exported["firstSeenAt"] == "2026-07-11T00:00:00Z"
    assert exported["firstSeenPrecision"] == "date"


def test_date_precision_requires_utc_midnight() -> None:
    payload = {
        "schemaVersion": "1.0",
        "date": DATE,
        "generatedAt": GENERATED_AT,
        "candidates": [{
            "id": "candidate-1",
            "title": "Title",
            "url": "https://example.com/item",
            "source": "Example",
            "firstSeenAt": "2026-07-11T06:40:27Z",
            "firstSeenPrecision": "date",
        }],
    }

    issues = validate_candidate_payload(payload)

    assert {
        "field": "candidates.0.firstSeenPrecision",
        "message": "date precision requires firstSeenAt at UTC midnight",
    } in issues
