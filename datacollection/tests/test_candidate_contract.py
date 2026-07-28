from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.features.candidates.contract import (
    CANDIDATE_BATCH_SCHEMA,
    validate_candidate_payload,
)
from news_from_ai.features.candidates.service import build_candidate_export
from news_from_ai.storage.paths import date_paths

DATE = "2026-07-11"


def _legacy_payload() -> dict[str, object]:
    return {
        "schemaVersion": "1.0",
        "date": DATE,
        "generatedAt": "2026-07-11T12:00:00Z",
        "candidates": [{
            "id": "legacy-1",
            "title": "Legacy v1 candidate",
            "url": "https://example.com/legacy",
            "source": "Example",
            "firstSeenAt": "2026-07-11T12:00:00Z",
        }],
    }


def _write_candidate_file(
    root: Path,
    *,
    generated_at: str = "invalid",
    source_role: str | None = None,
) -> None:
    paths = date_paths(DATE, root)
    paths.ensure_data_dir()
    payload = {
        "date": DATE,
        "generated_at": generated_at,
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
                    "title": "Model &amp; tooling announcement",
                    "summary": "Summary &amp; evidence",
                    "source_id": "official-source",
                    "source_name": "Official Source",
                    "source_type": "rss",
                    "source_tier": "primary",
                    "url": "https://example.com/model?utm_source=test",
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
                    "display_title": "derived title",
                    "display_summary": "derived summary",
                    "translation_status": "success",
                    "tags": ["model"],
                    "authors": ["Candidate Author"],
                    "has_materials": True,
                    "content_excerpt": "Candidate excerpt",
                    "external_links": ["https://example.com/paper"],
                    "image_candidates": [],
                }],
            }
        },
    }
    if source_role is not None:
        payload["categories"]["models"]["items"][0]["source_role"] = source_role
    paths.candidate_json.write_text(json.dumps(payload), encoding="utf-8")


def test_public_schema_matches_runtime_schema() -> None:
    schema_path = Path(__file__).parents[1] / "examples" / "chatgpt-candidates.schema.json"
    public_schema = json.loads(schema_path.read_text(encoding="utf-8"))

    assert public_schema == CANDIDATE_BATCH_SCHEMA


def test_schema_accepts_legacy_v1_fixture() -> None:
    assert validate_candidate_payload(_legacy_payload()) == []


def test_schema_rejects_future_version_and_unknown_fields() -> None:
    payload = _legacy_payload()
    payload["schemaVersion"] = "2.0"
    payload["unexpected"] = True

    issues = validate_candidate_payload(payload)

    assert any(issue["field"] == "schemaVersion" for issue in issues)
    assert any(issue["field"] == "$" for issue in issues)


def test_export_marks_fallback_ids_as_batch_scoped_and_reports_match_rate(
    tmp_path: Path,
) -> None:
    _write_candidate_file(tmp_path)

    result = build_candidate_export(date_paths(DATE, tmp_path))

    assert result.payload["stats"] == {
        "candidateCount": 1,
        "databaseMatchedCount": 0,
        "fallbackCount": 1,
        "matchRate": 0.0,
    }
    candidate = result.payload["candidates"][0]
    assert candidate["candidateRef"] == f"{DATE}:candidate-1"
    assert candidate["idScope"] == "batch"
    assert candidate["match"] == {"method": "fallback", "databaseMatched": False}
    assert candidate["title"] == "Model & tooling announcement"
    assert candidate["summaryOriginal"] == "Summary & evidence"
    assert candidate["sourceRole"] == "primary"


def test_export_preserves_source_role_in_public_payload(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path, source_role="research")

    result = build_candidate_export(date_paths(DATE, tmp_path))

    assert result.payload["candidates"][0]["sourceRole"] == "research"


def test_invalid_generated_at_has_deterministic_replay_value(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path)

    first = build_candidate_export(date_paths(DATE, tmp_path))
    second = build_candidate_export(date_paths(DATE, tmp_path))

    assert first.payload == second.payload
    assert first.payload["generatedAt"] == f"{DATE}T00:00:00Z"
