from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import date as date_type
from datetime import timedelta
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from news_from_ai.features.candidates.contract import validate_candidate_payload
from news_from_ai.features.candidates.privacy import find_candidate_privacy_issues
from news_from_ai.storage.news_store.dedup import normalize_url

OBSERVATION_SCHEMA_VERSION = "1.0"
MCP_ACCEPTANCE_SCHEMA_VERSION = "1.0"

_HEX_256_RE = re.compile(r"^[0-9a-f]{64}$")
_MCP_TOOLS = {
    "list_candidates",
    "get_candidate",
    "get_candidate_evidence",
    "get_recent_selected",
    "get_topic_history",
    "get_user_preferences",
}
_MCP_CASES = {
    "normal_query",
    "source_filter",
    "topic_filter",
    "candidate_lookup",
    "evidence_lookup",
    "recent_selected",
    "topic_history",
    "user_preferences",
    "empty_data",
    "invalid_date",
    "invalid_id",
    "oversized_limit",
    "database_locked",
    "database_missing",
    "database_corrupt",
    "incomplete_fields",
    "legacy_database_location",
    "injection_style_input",
}
_ERROR_CASES = {
    "empty_data",
    "invalid_date",
    "invalid_id",
    "oversized_limit",
    "database_locked",
    "database_missing",
    "database_corrupt",
    "incomplete_fields",
    "injection_style_input",
}

PRODUCTION_OBSERVATION_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://news-from-ai.local/schemas/production-observation.v1.json",
    "title": "News From AI Production Observation",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "schemaVersion",
        "date",
        "outcome",
        "externalReason",
        "sources",
        "data",
        "content",
        "warnings",
    ],
    "properties": {
        "schemaVersion": {"const": OBSERVATION_SCHEMA_VERSION},
        "date": {"type": "string", "format": "date"},
        "outcome": {
            "type": "string",
            "enum": ["success", "degraded", "external_failure", "product_failure"],
        },
        "externalReason": {
            "oneOf": [
                {"type": "string", "minLength": 1, "maxLength": 1000},
                {"type": "null"},
            ]
        },
        "sources": {"$ref": "#/$defs/sources"},
        "data": {"$ref": "#/$defs/data"},
        "content": {
            "oneOf": [
                {"$ref": "#/$defs/content"},
                {"type": "null"},
            ]
        },
        "warnings": {
            "type": "array",
            "maxItems": 200,
            "items": {"type": "string", "maxLength": 1000},
        },
    },
    "$defs": {
        "sources": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "available",
                "successCount",
                "failureCount",
                "crawledCount",
                "failedSources",
            ],
            "properties": {
                "available": {"type": "boolean"},
                "successCount": {"type": "integer", "minimum": 0},
                "failureCount": {"type": "integer", "minimum": 0},
                "crawledCount": {"type": "integer", "minimum": 0},
                "failedSources": {
                    "type": "array",
                    "maxItems": 200,
                    "uniqueItems": True,
                    "items": {"type": "string", "minLength": 1, "maxLength": 200},
                },
            },
        },
        "data": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "candidateCount",
                "schemaErrorCount",
                "privacyErrorCount",
                "databaseMatchedCount",
                "fallbackCount",
                "matchRate",
                "summaryCoverage",
                "contentCoverage",
                "externalEvidenceCoverage",
                "hackerNewsCount",
                "maxHackerNewsHeat",
                "eventGroupCount",
                "duplicateUrlCount",
                "timeWarningCount",
            ],
            "properties": {
                "candidateCount": {"type": "integer", "minimum": 0, "maximum": 500},
                "schemaErrorCount": {"type": "integer", "minimum": 0},
                "privacyErrorCount": {"type": "integer", "minimum": 0},
                "databaseMatchedCount": {"type": "integer", "minimum": 0},
                "fallbackCount": {"type": "integer", "minimum": 0},
                "matchRate": {"type": "number", "minimum": 0, "maximum": 1},
                "summaryCoverage": {"type": "number", "minimum": 0, "maximum": 1},
                "contentCoverage": {"type": "number", "minimum": 0, "maximum": 1},
                "externalEvidenceCoverage": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                },
                "hackerNewsCount": {"type": "integer", "minimum": 0},
                "maxHackerNewsHeat": {
                    "oneOf": [
                        {"type": "number", "minimum": 0},
                        {"type": "null"},
                    ]
                },
                "eventGroupCount": {"type": "integer", "minimum": 0},
                "duplicateUrlCount": {"type": "integer", "minimum": 0},
                "timeWarningCount": {"type": "integer", "minimum": 0},
            },
        },
        "content": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "status",
                "finalCount",
                "mergedEventCount",
                "researchedCandidateCount",
                "supplementalReferenceCount",
                "manualRevision",
                "factIssueCount",
                "highSeverityFactIssueCount",
                "evidenceIssueCount",
                "duplicateIssueCount",
                "presentationIssueCount",
                "dailyBriefReady",
                "presentationReady",
                "degradationReasons",
            ],
            "properties": {
                "status": {"type": "string", "enum": ["passed", "failed", "blocked"]},
                "finalCount": {"type": "integer", "minimum": 0, "maximum": 10},
                "mergedEventCount": {"type": "integer", "minimum": 0},
                "researchedCandidateCount": {"type": "integer", "minimum": 0},
                "supplementalReferenceCount": {"type": "integer", "minimum": 0},
                "manualRevision": {
                    "type": "string",
                    "enum": ["none", "minor", "major", "not_completed"],
                },
                "factIssueCount": {"type": "integer", "minimum": 0},
                "highSeverityFactIssueCount": {"type": "integer", "minimum": 0},
                "evidenceIssueCount": {"type": "integer", "minimum": 0},
                "duplicateIssueCount": {"type": "integer", "minimum": 0},
                "presentationIssueCount": {"type": "integer", "minimum": 0},
                "dailyBriefReady": {"type": "boolean"},
                "presentationReady": {"type": "boolean"},
                "degradationReasons": {
                    "type": "array",
                    "maxItems": 200,
                    "items": {"type": "string", "maxLength": 1000},
                },
            },
        },
    },
}

MCP_ACCEPTANCE_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://news-from-ai.local/schemas/mcp-dialogue-acceptance.v1.json",
    "title": "News From AI MCP Dialogue Acceptance",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "schemaVersion",
        "sessionId",
        "databaseHashBefore",
        "databaseHashAfter",
        "calls",
        "notes",
    ],
    "properties": {
        "schemaVersion": {"const": MCP_ACCEPTANCE_SCHEMA_VERSION},
        "sessionId": {"type": "string", "minLength": 1, "maxLength": 100},
        "databaseHashBefore": {
            "type": "string",
            "pattern": r"^[0-9a-f]{64}$",
        },
        "databaseHashAfter": {
            "type": "string",
            "pattern": r"^[0-9a-f]{64}$",
        },
        "calls": {
            "type": "array",
            "minItems": 10,
            "maxItems": 100,
            "items": {"$ref": "#/$defs/call"},
        },
        "notes": {"type": "string", "maxLength": 5000},
    },
    "$defs": {
        "call": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "case",
                "tool",
                "ok",
                "errorCode",
                "responseShapeStable",
                "parameterLimitVerified",
                "safeErrorVerified",
                "notes",
            ],
            "properties": {
                "case": {"type": "string", "enum": sorted(_MCP_CASES)},
                "tool": {"type": "string", "enum": sorted(_MCP_TOOLS)},
                "ok": {"type": "boolean"},
                "errorCode": {
                    "oneOf": [
                        {
                            "type": "string",
                            "enum": [
                                "invalid_argument",
                                "invalid_candidate_batch",
                                "not_found",
                                "database_locked",
                                "database_error",
                                "internal_error",
                            ],
                        },
                        {"type": "null"},
                    ]
                },
                "responseShapeStable": {"type": "boolean"},
                "parameterLimitVerified": {"type": "boolean"},
                "safeErrorVerified": {"type": "boolean"},
                "notes": {"type": "string", "maxLength": 1000},
            },
        }
    },
}

_OBSERVATION_VALIDATOR = Draft202012Validator(
    PRODUCTION_OBSERVATION_SCHEMA,
    format_checker=FormatChecker(),
)
_MCP_VALIDATOR = Draft202012Validator(MCP_ACCEPTANCE_SCHEMA)


def read_source_run_metrics(
    db_path: str | Path,
    business_date: str,
) -> tuple[dict[str, Any], list[str]]:
    """Read latest per-source runs for one UTC date without creating or modifying SQLite."""
    path = Path(db_path)
    empty = {
        "available": False,
        "successCount": 0,
        "failureCount": 0,
        "crawledCount": 0,
        "failedSources": [],
    }
    if not path.is_file():
        return empty, ["runtime_status.db is missing; source metrics are unavailable"]

    uri = f"file:{path.resolve().as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            """SELECT source_id, run_at, success, crawled_count
               FROM source_run_logs
               WHERE run_at >= ? AND run_at < ?
               ORDER BY source_id, run_at, id""",
            (
                f"{business_date}T00:00:00Z",
                f"{(date_type.fromisoformat(business_date) + timedelta(days=1)).isoformat()}T00:00:00Z",
            ),
        ).fetchall()
    except (sqlite3.Error, ValueError):
        return empty, ["runtime source metrics could not be read safely"]
    finally:
        if "conn" in locals():
            conn.close()

    latest: dict[str, sqlite3.Row] = {}
    crawled_count = 0
    for row in rows:
        source_id = str(row["source_id"] or "").strip()
        if not source_id:
            continue
        latest[source_id] = row
        crawled_count += max(0, int(row["crawled_count"] or 0))
    failed = sorted(source for source, row in latest.items() if not bool(row["success"]))
    return {
        "available": True,
        "successCount": sum(1 for row in latest.values() if bool(row["success"])),
        "failureCount": len(failed),
        "crawledCount": crawled_count,
        "failedSources": failed,
    }, []


def build_production_observation(
    business_date: str,
    *,
    candidate_payload: dict[str, Any] | None,
    validation_result: dict[str, Any] | None = None,
    sources: dict[str, Any] | None = None,
    warnings: list[str] | tuple[str, ...] = (),
    outcome: str = "success",
    external_reason: str | None = None,
) -> dict[str, Any]:
    """Build one deterministic, read-only daily observation record."""
    warning_list = [str(value) for value in warnings]
    data = _candidate_metrics(candidate_payload, warning_list)
    content = _content_metrics(validation_result)
    resolved_outcome = outcome
    candidate_date_mismatch = (
        candidate_payload is not None
        and candidate_payload.get("date") != business_date
    )
    if candidate_date_mismatch:
        warning_list.append("candidate batch date does not match observation date")
        resolved_outcome = "product_failure"
    elif data["schemaErrorCount"] or data["privacyErrorCount"]:
        resolved_outcome = "product_failure"
    elif content is not None and content["status"] == "failed":
        resolved_outcome = "product_failure"
    elif outcome == "success" and (
        content is None
        or content["status"] == "blocked"
        or not (sources or {}).get("available")
    ):
        resolved_outcome = "degraded"

    return {
        "schemaVersion": OBSERVATION_SCHEMA_VERSION,
        "date": business_date,
        "outcome": resolved_outcome,
        "externalReason": external_reason,
        "sources": sources or {
            "available": False,
            "successCount": 0,
            "failureCount": 0,
            "crawledCount": 0,
            "failedSources": [],
        },
        "data": data,
        "content": content,
        "warnings": warning_list,
    }


def validate_production_observation(payload: dict[str, Any]) -> list[dict[str, str]]:
    issues = _validator_issues(_OBSERVATION_VALIDATOR, payload)
    data = payload.get("data")
    if isinstance(data, dict):
        count = data.get("candidateCount")
        matched = data.get("databaseMatchedCount")
        fallback = data.get("fallbackCount")
        if (
            isinstance(count, int)
            and isinstance(matched, int)
            and isinstance(fallback, int)
        ):
            if matched + fallback != count:
                issues.append({
                    "field": "data",
                    "message": "databaseMatchedCount plus fallbackCount must equal candidateCount",
                })
    if payload.get("outcome") == "success" and isinstance(data, dict):
        if not data.get("candidateCount"):
            issues.append({
                "field": "data.candidateCount",
                "message": "successful observation requires candidates",
            })
        if data.get("schemaErrorCount") or data.get("privacyErrorCount"):
            issues.append({
                "field": "outcome",
                "message": "successful observation cannot contain schema or privacy errors",
            })
        sources = payload.get("sources")
        if not isinstance(sources, dict) or not sources.get("available"):
            issues.append({
                "field": "sources.available",
                "message": "successful observation requires source metrics",
            })
        content = payload.get("content")
        if not isinstance(content, dict) or content.get("status") != "passed":
            issues.append({
                "field": "content",
                "message": "successful observation requires passed content acceptance",
            })
        elif not content.get("dailyBriefReady") or not content.get("presentationReady"):
            issues.append({
                "field": "content",
                "message": "successful observation requires daily brief and presentation",
            })
    if payload.get("outcome") == "external_failure" and not payload.get("externalReason"):
        issues.append({
            "field": "externalReason",
            "message": "external failure requires a reason",
        })
    for issue in find_candidate_privacy_issues(payload):
        issues.append({
            "field": str(issue.get("path") or "privacy"),
            "message": str(issue.get("message") or "privacy issue"),
        })
    return _sort_issues(issues)


def compare_candidate_replays(
    first_payload: dict[str, Any],
    second_payload: dict[str, Any],
    *,
    first_bytes: bytes | None = None,
    second_bytes: bytes | None = None,
) -> dict[str, Any]:
    """Compare semantic and optional byte stability for two candidate exports."""
    first_issues = validate_candidate_payload(first_payload)
    second_issues = validate_candidate_payload(second_payload)
    canonical_first = _canonical_bytes(first_payload)
    canonical_second = _canonical_bytes(second_payload)
    semantic_equal = canonical_first == canonical_second
    byte_equal = None
    if first_bytes is not None and second_bytes is not None:
        byte_equal = first_bytes == second_bytes
    comparisons = {
        "candidateRefs": _candidate_values(first_payload, "candidateRef")
        == _candidate_values(second_payload, "candidateRef"),
        "eventGroups": _candidate_values(first_payload, "duplicateGroupId")
        == _candidate_values(second_payload, "duplicateGroupId"),
        "sourceFamilies": _candidate_values(first_payload, "multiSources")
        == _candidate_values(second_payload, "multiSources"),
        "firstSeen": _candidate_values(first_payload, "firstSeenAt")
        == _candidate_values(second_payload, "firstSeenAt"),
        "stats": first_payload.get("stats") == second_payload.get("stats"),
    }
    return {
        "schemaVersion": "1.0",
        "date": first_payload.get("date"),
        "sameDate": first_payload.get("date") == second_payload.get("date"),
        "semanticEqual": semantic_equal,
        "byteEqual": byte_equal,
        "firstSemanticHash": hashlib.sha256(canonical_first).hexdigest(),
        "secondSemanticHash": hashlib.sha256(canonical_second).hexdigest(),
        "firstByteHash": hashlib.sha256(first_bytes).hexdigest() if first_bytes is not None else None,
        "secondByteHash": hashlib.sha256(second_bytes).hexdigest() if second_bytes is not None else None,
        "comparisons": comparisons,
        "inputIssues": {"first": first_issues, "second": second_issues},
        "passed": (
            not first_issues
            and not second_issues
            and semantic_equal
            and (byte_equal is not False)
            and all(comparisons.values())
        ),
    }


def summarize_production_observations(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate the seven-consecutive or ten-day/seven-success observation window."""
    rows: list[tuple[date_type, dict[str, Any], list[dict[str, str]]]] = []
    reasons: list[str] = []
    for index, record in enumerate(records):
        issues = validate_production_observation(record)
        try:
            parsed_date = date_type.fromisoformat(str(record.get("date") or ""))
        except ValueError:
            reasons.append(f"record {index + 1}: invalid date")
            continue
        if issues:
            reasons.append(f"{parsed_date.isoformat()}: observation record is invalid")
        rows.append((parsed_date, record, issues))
    rows.sort(key=lambda row: row[0])
    dates = [row[0] for row in rows]
    duplicate_dates = sorted({day for day in dates if dates.count(day) > 1})
    if duplicate_dates:
        reasons.append(
            "duplicate observation dates: "
            + ", ".join(day.isoformat() for day in duplicate_dates)
        )

    success_dates = {
        day
        for day, record, issues in rows
        if not issues and record.get("outcome") == "success"
    }
    max_consecutive = 0
    current = 0
    previous: date_type | None = None
    for day in sorted(success_dates):
        current = current + 1 if previous is not None and day == previous + timedelta(days=1) else 1
        max_consecutive = max(max_consecutive, current)
        previous = day

    successful = len(success_dates)
    total = len(rows)
    window_passed = max_consecutive >= 7 or (total >= 10 and successful >= 7)
    if not window_passed:
        reasons.append("production observation window is incomplete")

    low_match_dates: list[str] = []
    high_fact_dates: list[str] = []
    for day, record, issues in rows:
        if issues or record.get("outcome") != "success":
            continue
        data = record.get("data")
        if isinstance(data, dict) and data.get("candidateCount"):
            if float(data.get("matchRate") or 0) < 0.8:
                low_match_dates.append(day.isoformat())
        content = record.get("content")
        if isinstance(content, dict) and content.get("highSeverityFactIssueCount"):
            high_fact_dates.append(day.isoformat())
    if low_match_dates:
        reasons.append(f"match rate below 80%: {', '.join(low_match_dates)}")
    if high_fact_dates:
        reasons.append(f"high-severity fact issues: {', '.join(high_fact_dates)}")

    return {
        "schemaVersion": "1.0",
        "totalDays": total,
        "successfulDays": successful,
        "maxConsecutiveSuccessfulDays": max_consecutive,
        "successRate": round(successful / total, 6) if total else 0.0,
        "windowPassed": window_passed,
        "matchRateGatePassed": not low_match_dates,
        "factGatePassed": not high_fact_dates,
        "ready": not reasons,
        "reasons": reasons,
    }


def validate_mcp_acceptance(payload: dict[str, Any]) -> list[dict[str, str]]:
    issues = _validator_issues(_MCP_VALIDATOR, payload)
    before = str(payload.get("databaseHashBefore") or "")
    after = str(payload.get("databaseHashAfter") or "")
    if _HEX_256_RE.match(before) and _HEX_256_RE.match(after) and before != after:
        issues.append({
            "field": "databaseHashAfter",
            "message": "database hash changed during read-only MCP acceptance",
        })

    calls = payload.get("calls")
    if isinstance(calls, list):
        tools = {str(call.get("tool")) for call in calls if isinstance(call, dict)}
        missing_tools = sorted(_MCP_TOOLS - tools)
        if missing_tools:
            issues.append({
                "field": "calls",
                "message": f"missing structured MCP tools: {', '.join(missing_tools)}",
            })
        cases = {str(call.get("case")) for call in calls if isinstance(call, dict)}
        required_cases = {
            "normal_query",
            "empty_data",
            "invalid_date",
            "invalid_id",
            "database_locked",
            "database_missing",
        }
        missing_cases = sorted(required_cases - cases)
        if missing_cases:
            issues.append({
                "field": "calls",
                "message": f"missing representative cases: {', '.join(missing_cases)}",
            })
        if not any(
            isinstance(call, dict) and call.get("parameterLimitVerified")
            for call in calls
        ):
            issues.append({
                "field": "calls",
                "message": "at least one parameter-limit case must be verified",
            })
        for index, call in enumerate(calls):
            if not isinstance(call, dict):
                continue
            if not call.get("responseShapeStable"):
                issues.append({
                    "field": f"calls.{index}.responseShapeStable",
                    "message": "response shape must be stable",
                })
            if (
                call.get("case") in _ERROR_CASES
                and not call.get("ok")
                and not call.get("safeErrorVerified")
            ):
                issues.append({
                    "field": f"calls.{index}.safeErrorVerified",
                    "message": "error case must verify safe output",
                })
    for issue in find_candidate_privacy_issues(payload):
        issues.append({
            "field": str(issue.get("path") or "privacy"),
            "message": str(issue.get("message") or "privacy issue"),
        })
    return _sort_issues(issues)


def _candidate_metrics(
    payload: dict[str, Any] | None,
    warnings: list[str],
) -> dict[str, Any]:
    if payload is None:
        return {
            "candidateCount": 0,
            "schemaErrorCount": 0,
            "privacyErrorCount": 0,
            "databaseMatchedCount": 0,
            "fallbackCount": 0,
            "matchRate": 0.0,
            "summaryCoverage": 0.0,
            "contentCoverage": 0.0,
            "externalEvidenceCoverage": 0.0,
            "hackerNewsCount": 0,
            "maxHackerNewsHeat": None,
            "eventGroupCount": 0,
            "duplicateUrlCount": 0,
            "timeWarningCount": _time_warning_count(warnings),
        }

    schema_issues = validate_candidate_payload(payload)
    privacy_issues = find_candidate_privacy_issues(payload)
    candidates = payload.get("candidates")
    items = [item for item in candidates if isinstance(item, dict)] if isinstance(candidates, list) else []
    count = len(items)
    raw_stats = payload.get("stats")
    stats: dict[str, Any] = raw_stats if isinstance(raw_stats, dict) else {}
    matched = int(stats.get("databaseMatchedCount") or 0)
    fallback = int(stats.get("fallbackCount") or max(0, count - matched))
    match_rate = float(stats.get("matchRate") or (matched / count if count else 0.0))
    hn_heats = [
        float(item["sourceHeat"])
        for item in items
        if _is_hacker_news(item) and isinstance(item.get("sourceHeat"), (int, float))
    ]
    event_groups = {
        str(item.get("duplicateGroupId"))
        for item in items
        if str(item.get("duplicateGroupId") or "").startswith("event-")
    }
    duplicate_urls = 0
    seen_urls: set[str] = set()
    for item in items:
        raw_url = str(item.get("url") or "")
        try:
            normalized = normalize_url(raw_url)
        except ValueError:
            continue
        if normalized in seen_urls:
            duplicate_urls += 1
        else:
            seen_urls.add(normalized)
    return {
        "candidateCount": count,
        "schemaErrorCount": len(schema_issues),
        "privacyErrorCount": len(privacy_issues),
        "databaseMatchedCount": matched,
        "fallbackCount": fallback,
        "matchRate": round(match_rate, 6),
        "summaryCoverage": _coverage(items, "summaryOriginal"),
        "contentCoverage": _coverage(items, "contentExcerpt"),
        "externalEvidenceCoverage": round(
            sum(1 for item in items if _has_external_evidence(item)) / count,
            6,
        ) if count else 0.0,
        "hackerNewsCount": sum(1 for item in items if _is_hacker_news(item)),
        "maxHackerNewsHeat": max(hn_heats) if hn_heats else None,
        "eventGroupCount": len(event_groups),
        "duplicateUrlCount": duplicate_urls,
        "timeWarningCount": _time_warning_count(warnings),
    }


def _content_metrics(result: dict[str, Any] | None) -> dict[str, Any] | None:
    if result is None:
        return None
    raw_selection = result.get("selection")
    raw_quality = result.get("quality")
    raw_outputs = result.get("outputs")
    selection: dict[str, Any] = raw_selection if isinstance(raw_selection, dict) else {}
    quality: dict[str, Any] = raw_quality if isinstance(raw_quality, dict) else {}
    outputs: dict[str, Any] = raw_outputs if isinstance(raw_outputs, dict) else {}
    evidence = selection.get("supplementalEvidence")
    evidence_items = [item for item in evidence if isinstance(item, dict)] if isinstance(evidence, list) else []
    fact_issues = quality.get("factIssues")
    fact_items = [item for item in fact_issues if isinstance(item, dict)] if isinstance(fact_issues, list) else []
    return {
        "status": str(result.get("status") or "failed"),
        "finalCount": int(selection.get("finalCount") or 0),
        "mergedEventCount": len(selection.get("mergedEvents") or []),
        "researchedCandidateCount": len({
            str(item.get("candidateRef")) for item in evidence_items if item.get("candidateRef")
        }),
        "supplementalReferenceCount": len(evidence_items),
        "manualRevision": str(quality.get("manualRevision") or "not_completed"),
        "factIssueCount": len(fact_items),
        "highSeverityFactIssueCount": sum(
            1 for item in fact_items if item.get("severity") == "high"
        ),
        "evidenceIssueCount": len(quality.get("evidenceIssues") or []),
        "duplicateIssueCount": len(quality.get("duplicateIssues") or []),
        "presentationIssueCount": len(quality.get("presentationIssues") or []),
        "dailyBriefReady": bool(outputs.get("dailyBrief")),
        "presentationReady": bool(outputs.get("presentation")),
        "degradationReasons": [str(value) for value in quality.get("missingData") or []],
    }


def _coverage(items: list[dict[str, Any]], field: str) -> float:
    return round(
        sum(1 for item in items if str(item.get(field) or "").strip()) / len(items),
        6,
    ) if items else 0.0


def _has_external_evidence(item: dict[str, Any]) -> bool:
    evidence = item.get("evidence")
    return isinstance(evidence, list) and any(
        isinstance(entry, dict) and entry.get("type") != "source"
        for entry in evidence
    )


def _is_hacker_news(item: dict[str, Any]) -> bool:
    source = str(item.get("source") or "").lower()
    families = item.get("multiSources")
    return "hacker news" in source or (
        isinstance(families, list) and "hacker-news" in families
    )


def _time_warning_count(warnings: list[str]) -> int:
    terms = ("time", "timestamp", "future", "firstseen", "时间", "截断", "未来")
    return sum(1 for warning in warnings if any(term in warning.lower() for term in terms))


def _canonical_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def _candidate_values(payload: dict[str, Any], field: str) -> list[Any]:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list):
        return []
    return [
        candidate.get(field)
        for candidate in candidates
        if isinstance(candidate, dict)
    ]


def _validator_issues(
    validator: Draft202012Validator,
    payload: dict[str, Any],
) -> list[dict[str, str]]:
    errors = sorted(
        validator.iter_errors(payload),
        key=lambda error: (
            tuple(str(part) for part in error.absolute_path),
            error.message,
        ),
    )
    return [
        {
            "field": ".".join(str(part) for part in error.absolute_path) or "$",
            "message": error.message,
        }
        for error in errors
    ]


def _sort_issues(issues: list[dict[str, str]]) -> list[dict[str, str]]:
    return sorted(issues, key=lambda issue: (issue["field"], issue["message"]))
