from __future__ import annotations

import hashlib
import json
import sqlite3
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

from news_from_ai.features.observation import (
    MCP_ACCEPTANCE_SCHEMA,
    PRODUCTION_OBSERVATION_SCHEMA,
    build_production_observation,
    compare_candidate_replays,
    read_source_run_metrics,
    summarize_production_observations,
    validate_mcp_acceptance,
    validate_production_observation,
)

DATE = "2026-07-11"


def _candidate_payload(business_date: str = DATE) -> dict[str, object]:
    return {
        "schemaVersion": "1.0",
        "date": business_date,
        "generatedAt": f"{business_date}T12:00:00Z",
        "stats": {
            "candidateCount": 2,
            "databaseMatchedCount": 2,
            "fallbackCount": 0,
            "matchRate": 1.0,
        },
        "candidates": [
            {
                "id": "candidate-1",
                "candidateRef": f"{business_date}:candidate-1",
                "title": "AI product release",
                "url": "https://example.com/news/1",
                "source": "Official",
                "sourceHeat": 10,
                "summaryOriginal": "Summary one",
                "contentExcerpt": "Content one",
                "duplicateGroupId": "event-1",
                "multiSources": ["official", "hacker-news"],
                "firstSeenAt": f"{business_date}T08:00:00Z",
                "evidence": [
                    {"type": "source", "url": "https://example.com/news/1"},
                    {"type": "official", "url": "https://example.org/official/1"},
                ],
            },
            {
                "id": "candidate-2",
                "candidateRef": f"{business_date}:candidate-2",
                "title": "Second report",
                "url": "https://example.com/news/2",
                "source": "Hacker News",
                "sourceHeat": 900,
                "summaryOriginal": "Summary two",
                "duplicateGroupId": "event-1",
                "multiSources": ["official", "hacker-news"],
                "firstSeenAt": f"{business_date}T09:00:00Z",
                "evidence": [
                    {"type": "source", "url": "https://example.com/news/2"},
                ],
            },
        ],
    }


def _validation_result(business_date: str = DATE) -> dict[str, object]:
    return {
        "status": "passed",
        "selection": {
            "finalCount": 2,
            "mergedEvents": [{"eventGroupId": "event-1"}],
            "supplementalEvidence": [
                {
                    "candidateRef": f"{business_date}:candidate-1",
                    "type": "official",
                    "url": "https://example.org/official/1",
                }
            ],
        },
        "quality": {
            "manualRevision": "minor",
            "factIssues": [],
            "evidenceIssues": [],
            "duplicateIssues": [],
            "presentationIssues": [],
            "missingData": [],
        },
        "outputs": {
            "dailyBrief": "daily.md",
            "presentation": "daily.pptx",
        },
    }


def _source_metrics() -> dict[str, object]:
    return {
        "available": True,
        "successCount": 2,
        "failureCount": 0,
        "crawledCount": 8,
        "failedSources": [],
    }


def test_public_observation_schemas_match_runtime() -> None:
    examples = Path(__file__).parents[1] / "examples"
    production_schema = json.loads(
        (examples / "production-observation.schema.json").read_text(encoding="utf-8")
    )
    mcp_schema = json.loads(
        (examples / "mcp-dialogue-acceptance.schema.json").read_text(encoding="utf-8")
    )

    assert production_schema == PRODUCTION_OBSERVATION_SCHEMA
    assert mcp_schema == MCP_ACCEPTANCE_SCHEMA


def test_build_observation_collects_data_content_and_source_metrics() -> None:
    record = build_production_observation(
        DATE,
        candidate_payload=_candidate_payload(),
        validation_result=_validation_result(),
        sources=_source_metrics(),
        warnings=["firstSeen time was truncated"],
    )

    assert validate_production_observation(record) == []
    assert record["data"]["candidateCount"] == 2
    assert record["data"]["summaryCoverage"] == 1.0
    assert record["data"]["contentCoverage"] == 0.5
    assert record["data"]["externalEvidenceCoverage"] == 0.5
    assert record["data"]["hackerNewsCount"] == 2
    assert record["data"]["maxHackerNewsHeat"] == 900
    assert record["data"]["eventGroupCount"] == 1
    assert record["content"]["researchedCandidateCount"] == 1
    assert record["content"]["dailyBriefReady"] is True


def test_runtime_metrics_read_is_read_only(tmp_path: Path) -> None:
    db_path = tmp_path / "runtime_status.db"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """CREATE TABLE source_run_logs (
                id INTEGER PRIMARY KEY,
                source_id TEXT,
                run_at TEXT,
                success INTEGER,
                crawled_count INTEGER
            )"""
        )
        conn.executemany(
            "INSERT INTO source_run_logs VALUES (?, ?, ?, ?, ?)",
            [
                (1, "official", f"{DATE}T08:00:00Z", 1, 5),
                (2, "hacker-news", f"{DATE}T08:30:00Z", 0, 0),
                (3, "hacker-news", f"{DATE}T09:00:00Z", 1, 3),
            ],
        )
    before = hashlib.sha256(db_path.read_bytes()).hexdigest()

    metrics, warnings = read_source_run_metrics(db_path, DATE)

    after = hashlib.sha256(db_path.read_bytes()).hexdigest()
    assert warnings == []
    assert metrics == {
        "available": True,
        "successCount": 2,
        "failureCount": 0,
        "crawledCount": 8,
        "failedSources": [],
    }
    assert before == after


def test_replay_compare_detects_semantic_and_byte_drift() -> None:
    first = _candidate_payload()
    second = deepcopy(first)
    candidates = second["candidates"]
    assert isinstance(candidates, list)
    assert isinstance(candidates[0], dict)
    candidates[0]["firstSeenAt"] = f"{DATE}T08:01:00Z"
    first_bytes = json.dumps(first, indent=2).encode()
    second_bytes = json.dumps(second, indent=2).encode()

    comparison = compare_candidate_replays(
        first,
        second,
        first_bytes=first_bytes,
        second_bytes=second_bytes,
    )

    assert comparison["semanticEqual"] is False
    assert comparison["byteEqual"] is False
    assert comparison["comparisons"]["firstSeen"] is False
    assert comparison["passed"] is False


def test_summary_passes_seven_consecutive_successful_days() -> None:
    records = []
    start = date.fromisoformat(DATE)
    for offset in range(7):
        business_date = (start + timedelta(days=offset)).isoformat()
        record = build_production_observation(
            business_date,
            candidate_payload=_candidate_payload(business_date),
            validation_result=_validation_result(business_date),
            sources=_source_metrics(),
        )
        records.append(record)

    summary = summarize_production_observations(records)

    assert summary["windowPassed"] is True
    assert summary["maxConsecutiveSuccessfulDays"] == 7
    assert summary["ready"] is True


def _mcp_record() -> dict[str, object]:
    hash_value = "a" * 64
    calls = [
        ("normal_query", "list_candidates", True, None, False, False),
        ("source_filter", "list_candidates", True, None, False, False),
        ("topic_filter", "list_candidates", True, None, False, False),
        ("candidate_lookup", "get_candidate", True, None, False, False),
        ("evidence_lookup", "get_candidate_evidence", True, None, False, False),
        ("recent_selected", "get_recent_selected", True, None, False, False),
        ("topic_history", "get_topic_history", True, None, False, False),
        ("user_preferences", "get_user_preferences", True, None, False, False),
        ("empty_data", "list_candidates", False, "not_found", False, True),
        ("invalid_date", "list_candidates", False, "invalid_argument", True, True),
        ("invalid_id", "get_candidate", False, "invalid_argument", False, True),
        ("database_locked", "get_recent_selected", False, "database_locked", False, True),
        ("database_missing", "get_recent_selected", False, "not_found", False, True),
    ]
    return {
        "schemaVersion": "1.0",
        "sessionId": "mcp-acceptance-1",
        "databaseHashBefore": hash_value,
        "databaseHashAfter": hash_value,
        "calls": [
            {
                "case": case,
                "tool": tool,
                "ok": ok,
                "errorCode": error_code,
                "responseShapeStable": True,
                "parameterLimitVerified": parameter_limit,
                "safeErrorVerified": safe_error,
                "notes": "",
            }
            for case, tool, ok, error_code, parameter_limit, safe_error in calls
        ],
        "notes": "",
    }


def test_mcp_acceptance_requires_hash_stability_and_coverage() -> None:
    record = _mcp_record()
    assert validate_mcp_acceptance(record) == []

    record["databaseHashAfter"] = "b" * 64
    calls = record["calls"]
    assert isinstance(calls, list)
    assert isinstance(calls[-1], dict)
    calls[-1]["safeErrorVerified"] = False

    issues = validate_mcp_acceptance(record)

    assert any(issue["field"] == "databaseHashAfter" for issue in issues)
    assert any(issue["field"].endswith("safeErrorVerified") for issue in issues)
