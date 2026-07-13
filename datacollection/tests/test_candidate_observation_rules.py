from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.features.candidates.service import build_candidate_export
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import CollectionRun, NewsItem, NewsObservation
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths

DATE = "2026-07-11"


def _write_candidate_file(root: Path) -> None:
    paths = date_paths(DATE, root)
    paths.ensure_data_dir()
    paths.candidate_json.write_text(
        json.dumps({
            "date": DATE,
            "generated_at": "2026-07-11T12:00:00Z",
            "stats": {"total": 1},
            "categories": {
                "models": {
                    "name": "Models",
                    "description": "Model news",
                    "order": 1,
                    "items": [{
                        "id": "candidate-1",
                        "cluster_id": "cluster-1",
                        "category": "models",
                        "title": "Observation rule test",
                        "summary": "Candidate summary",
                        "source_id": "source-1",
                        "source_name": "Source One",
                        "source_type": "rss",
                        "source_tier": "primary",
                        "url": "https://example.com/observation",
                        "published_at": "2026-07-11T07:00:00Z",
                        "first_seen": "2026-07-11T09:00:00Z",
                        "repeat_count": 1,
                        "multi_sources": ["source-1"],
                        "event_status": "new",
                        "freshness_status": "fresh",
                        "score": 10,
                        "score_breakdown": {},
                        "priority_label": "normal",
                        "lang": "en",
                        "display_title": "",
                        "display_summary": "",
                        "translation_status": "pending",
                        "tags": [],
                        "authors": [],
                        "has_materials": False,
                        "content_excerpt": "",
                        "external_links": [],
                        "image_candidates": [],
                    }],
                }
            },
        }),
        encoding="utf-8",
    )


def test_export_uses_earliest_observation_and_latest_valid_heat(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path)
    db_path = tmp_path / "dbstore" / "news_store.db"
    db_path.parent.mkdir(parents=True)
    repo = SQLiteNewsRepository(db_path)
    repo.initialize()

    item = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key(
            "source-1",
            "Observation rule test",
            "2026-07-11T07:00:00Z",
            "https://example.com/observation",
        ),
        source_id="source-1",
        source_name="Source One",
        source_type="rss",
        source_tier="primary",
        lang="en",
        title="Observation rule test",
        url="https://example.com/observation",
        summary="Database summary",
        published_at="2026-07-11T07:00:00Z",
        crawled_at="2026-07-11T08:00:00Z",
        observed_at="2026-07-11T08:00:00Z",
        source_heat=5,
    ))
    early_run = repo.add_collection_run(CollectionRun(
        id="run-a",
        date=DATE,
        started_at="2026-07-11T07:30:00Z",
    ))
    late_run = repo.add_collection_run(CollectionRun(
        id="run-z",
        date=DATE,
        started_at="2026-07-11T10:00:00Z",
    ))
    invalid_run = repo.add_collection_run(CollectionRun(
        id="run-invalid",
        date=DATE,
        started_at="2026-07-11T11:00:00Z",
    ))
    repo.add_news_observation(NewsObservation(
        run_id=late_run.id,
        news_item_id=item.id,
        observed_at="2026-07-11T10:05:00Z",
        source_heat=88,
    ))
    repo.add_news_observation(NewsObservation(
        run_id=early_run.id,
        news_item_id=item.id,
        observed_at="2026-07-11T07:35:00Z",
        source_heat=12,
    ))
    repo.add_news_observation(NewsObservation(
        run_id=invalid_run.id,
        news_item_id=item.id,
        observed_at="not-a-time",
        source_heat=999,
    ))
    repo.close()

    result = build_candidate_export(date_paths(DATE, tmp_path))
    exported = result.payload["candidates"][0]

    assert exported["firstSeenAt"] == "2026-07-11T07:35:00Z"
    assert exported["sourceHeat"] == 88
