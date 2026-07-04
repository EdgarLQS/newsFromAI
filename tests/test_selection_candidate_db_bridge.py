from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from news_from_ai.serve.api.selection import _handle_save_decision
from news_from_ai.storage.json_io import write_json_atomic
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths


def _write_candidate(paths: Any) -> dict[str, Any]:
    item = {
        "id": "candidate-001",
        "source_id": "source-a",
        "source_name": "Source A",
        "source_type": "rss",
        "source_tier": "primary",
        "lang": "en",
        "title": "Candidate bridge article",
        "summary": "This item starts only in candidate.json.",
        "published_at": "2026-07-03T08:00:00Z",
        "crawled_at": "2026-07-03T08:05:00Z",
        "url": "https://example.com/candidate-bridge",
        "tags": ["AI"],
        "cluster_id": "cluster-bridge",
        "cluster_subject": "Bridge Cluster",
    }
    candidate = {
        "date": "2026-07-03",
        "categories": {
            "ai": {
                "id": "ai",
                "name": "AI",
                "items": [item],
            },
        },
    }
    paths.ensure_data_dir()
    write_json_atomic(paths.candidate_json, candidate)
    return item


def test_save_decision_persists_missing_candidate_news_item(tmp_path: Path) -> None:
    paths = date_paths("2026-07-03", tmp_path)
    item = _write_candidate(paths)
    handler = SimpleNamespace(paths=paths, config={})

    status, response = _handle_save_decision(
        handler,
        None,
        {"item_id": "candidate-001", "decision": "added"},
    )

    assert status == 200
    assert response["decision"] == "added"
    assert response["confirmed_count"] == 1

    repo = SQLiteNewsRepository(paths.news_store_db)
    repo.initialize()
    try:
        dedup_key = make_dedup_key(
            source_id="source-a",
            title=str(item["title"]),
            publish_date=str(item["published_at"]),
            url=str(item["url"]),
        )
        news_item = repo.find_news_item_by_dedup_key(dedup_key)
        assert news_item is not None
        integration = repo.get_daily_integration("2026-07-03")
        assert integration is not None
        details = repo.list_integration_items_with_details(integration.id)
        assert len(details) == 1
        assert details[0]["news"]["title"] == "Candidate bridge article"
        assert details[0]["news"]["cluster_id"] == "cluster-bridge"
    finally:
        repo.close()
