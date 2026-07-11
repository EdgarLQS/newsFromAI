from __future__ import annotations

import hashlib
import json
from pathlib import Path

from news_from_ai.mcp.server import (
    get_candidate,
    get_candidate_evidence,
    get_recent_selected,
    get_topic_history,
    get_user_preferences,
    list_candidates,
)
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    ClusterMember,
    DailyIntegration,
    IntegrationItem,
    NewsItem,
    Source,
    StoryCluster,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths

DATE = "2026-07-11"


def _write_candidate_file(root: Path) -> None:
    paths = date_paths(DATE, root)
    paths.ensure_data_dir()
    payload = {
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
                    "cluster_id": "cluster-models",
                    "category": "models",
                    "title": "OpenAI model announcement",
                    "summary": "A new reasoning model was announced.",
                    "source_id": "official-source",
                    "source_name": "Official Source",
                    "source_type": "rss",
                    "source_tier": "primary",
                    "url": "https://example.com/model",
                    "published_at": "2026-07-11T08:00:00Z",
                    "first_seen": "2026-07-11T08:05:00Z",
                    "repeat_count": 1,
                    "multi_sources": ["official-source"],
                    "event_status": "new",
                    "freshness_status": "fresh",
                    "score": 99,
                    "score_breakdown": {"content_quality": 5, "trend": 5, "interest": 5},
                    "priority_label": "high",
                    "lang": "en",
                    "display_title": "derived",
                    "display_summary": "derived",
                    "translation_status": "success",
                    "tags": ["OpenAI", "models"],
                    "authors": ["Example Author"],
                    "has_materials": True,
                    "content_excerpt": "Model details.",
                    "external_links": ["https://github.com/example/model"],
                    "image_candidates": [],
                }],
            }
        },
    }
    paths.candidate_json.write_text(json.dumps(payload), encoding="utf-8")


def _setup_db(root: Path) -> Path:
    db_path = root / "dbstore" / "news_store.db"
    db_path.parent.mkdir(parents=True)
    repo = SQLiteNewsRepository(db_path)
    repo.initialize()
    repo.add_source(Source(
        id="official-source",
        name="Official Source",
        type="rss",
        tier="primary",
        lang="en",
    ))
    item = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key(
            "official-source",
            "OpenAI model announcement",
            "2026-07-11T08:00:00Z",
            "https://example.com/model",
        ),
        source_id="official-source",
        source_name="Official Source",
        source_type="rss",
        source_tier="primary",
        lang="en",
        title="OpenAI model announcement",
        url="https://example.com/model",
        summary="A new reasoning model was announced.",
        published_at="2026-07-11T08:00:00Z",
        crawled_at="2026-07-11T08:04:00Z",
        observed_at="2026-07-11T08:05:00Z",
        tags=["OpenAI", "models"],
        external_links=["https://github.com/example/model"],
    ))
    integration = repo.add_or_update_daily_integration(DailyIntegration(
        business_date=DATE,
        status="open",
        version=1,
    ))
    repo.add_story_cluster(StoryCluster(
        cluster_id="cluster-models",
        subject="Model launches",
    ))
    repo.add_cluster_member(ClusterMember(
        cluster_id="cluster-models",
        news_item_id=item.id,
    ))
    repo.add_integration_item(IntegrationItem(
        integration_id=integration.id,
        news_item_id=item.id,
        decision="added",
        origin="selection_workbench",
    ))
    repo.close()
    return db_path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_list_candidates_is_structured_bounded_and_read_only(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path)
    db_path = _setup_db(tmp_path)
    before = _sha256(db_path)

    result = list_candidates(
        date=DATE,
        limit=1,
        source="Official",
        topic="OpenAI",
        root=str(tmp_path),
    )

    assert result["ok"] is True
    assert result["data"]["returned"] == 1
    assert result["data"]["candidates"][0]["idScope"] == "global"
    assert result["data"]["candidates"][0]["match"]["method"] == "dedup_key"
    assert _sha256(db_path) == before


def test_candidate_and_evidence_require_date_scope(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path)

    candidate = get_candidate(
        date=DATE,
        candidate_id=f"{DATE}:candidate-1",
        root=str(tmp_path),
    )
    evidence = get_candidate_evidence(
        date=DATE,
        candidate_id="candidate-1",
        root=str(tmp_path),
    )

    assert candidate["ok"] is True
    assert candidate["data"]["candidate"]["candidateRef"] == f"{DATE}:candidate-1"
    assert evidence["ok"] is True
    assert evidence["data"]["evidence"][0]["url"] == "https://example.com/model"


def test_structured_tools_reject_invalid_parameters_without_leaking_sql(tmp_path: Path) -> None:
    result = list_candidates(date="bad-date", limit=1000, root=str(tmp_path))
    injection = get_topic_history(topic="' OR 1=1 --", root=str(tmp_path))

    assert result == {
        "ok": False,
        "error": {
            "code": "invalid_argument",
            "message": "limit 必须是 1 到 100 之间的整数",
        },
    }
    assert injection["ok"] is False
    assert injection["error"]["code"] == "not_found"
    assert "SELECT" not in json.dumps(injection)
    assert str(tmp_path) not in json.dumps(injection)


def test_selected_history_topic_history_and_preferences(tmp_path: Path) -> None:
    _setup_db(tmp_path)

    recent = get_recent_selected(days=7, limit=10, root=str(tmp_path))
    history = get_topic_history(topic="Model", days=7, limit=10, root=str(tmp_path))
    preferences = get_user_preferences(root=str(tmp_path))

    assert recent["ok"] is True
    assert recent["data"]["items"][0]["date"] == DATE
    assert history["ok"] is True
    assert history["data"]["items"][0]["clusterSubject"] == "Model launches"
    assert preferences["ok"] is True
    assert preferences["data"]["interestWeights"] == {}
