from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

from news_from_ai.features.validation.results import (
    VALIDATION_RESULT_SCHEMA,
    compare_validation_results,
    summarize_validation_bundle,
    validate_result_against_candidates,
    validate_validation_result,
)

DATE = "2026-07-11"


def _candidate_payload() -> dict[str, object]:
    candidates: list[dict[str, object]] = []
    for index in range(1, 7):
        candidate: dict[str, object] = {
            "id": f"candidate-{index}",
            "candidateRef": f"{DATE}:candidate-{index}",
            "title": f"Candidate {index}",
            "url": f"https://example.com/news/{index}",
            "source": f"Source {index}",
            "firstSeenAt": f"{DATE}T0{index}:00:00Z",
            "multiSources": [f"source-family-{index}"],
        }
        candidates.append(candidate)
    candidates[0]["duplicateGroupId"] = "event-1"
    candidates[0]["multiSources"] = ["official"]
    candidates[1]["duplicateGroupId"] = "event-1"
    candidates[1]["multiSources"] = ["techcrunch"]
    return {
        "schemaVersion": "1.0",
        "date": DATE,
        "generatedAt": f"{DATE}T12:00:00Z",
        "candidates": candidates,
    }


def _result_payload(
    scenario: str = "normal",
    *,
    run_id: str = "content-run-1",
    status: str = "passed",
) -> dict[str, object]:
    candidate_payload = _candidate_payload()
    candidates = candidate_payload["candidates"]
    assert isinstance(candidates, list)
    if scenario == "duplicate":
        selected_indexes = [0, 2, 3, 4, 5]
        excluded_indexes = [1]
        merged_events = [{
            "eventGroupId": "event-1",
            "primaryCandidateRef": f"{DATE}:candidate-1",
            "candidateRefs": [f"{DATE}:candidate-1", f"{DATE}:candidate-2"],
            "sourceFamilies": ["official", "techcrunch"],
            "rationale": "Two independent publishers report the same event.",
        }]
    elif status == "passed":
        selected_indexes = [0, 1, 2, 3, 4]
        excluded_indexes = [5]
        merged_events = []
    else:
        selected_indexes = []
        excluded_indexes = list(range(6))
        merged_events = []

    selected = [candidates[index] for index in selected_indexes]
    excluded = [candidates[index] for index in excluded_indexes]
    return {
        "schemaVersion": "1.0",
        "runId": run_id,
        "scenario": scenario,
        "date": DATE,
        "status": status,
        "input": {
            "candidateFile": f"{scenario}-{DATE}.candidates.json",
            "candidateCount": 6,
            "warnings": [],
        },
        "selection": {
            "finalCount": len(selected),
            "candidateIds": [candidate["id"] for candidate in selected],
            "candidateRefs": [candidate["candidateRef"] for candidate in selected],
            "sourceUrls": [candidate["url"] for candidate in selected],
            "mergedEvents": merged_events,
            "excludedCandidates": [{
                "candidateId": candidate["id"],
                "candidateRef": candidate["candidateRef"],
                "reasonCode": "duplicate_event" if scenario == "duplicate" else "other",
                "reason": "Not selected for the final report.",
            } for candidate in excluded],
            "supplementalEvidence": [{
                "candidateRef": selected[0]["candidateRef"],
                "type": "official",
                "url": "https://example.org/official/source",
            }] if selected else [],
        },
        "quality": {
            "manualRevision": "minor" if status == "passed" else "not_completed",
            "factIssues": [],
            "evidenceIssues": [],
            "duplicateIssues": [],
            "presentationIssues": [],
            "missingData": [] if status == "passed" else ["Content acceptance was blocked."],
            "localComparison": "equivalent" if status == "passed" else "not_compared",
        },
        "outputs": {
            "dailyBrief": f"{scenario}-{DATE}.daily-brief.md" if status == "passed" else None,
            "presentation": f"{scenario}-{DATE}.presentation.pptx" if status == "passed" else None,
            "notes": "",
        },
    }


def test_public_schema_matches_runtime_schema() -> None:
    schema_path = Path(__file__).parents[1] / "examples" / "chatgpt-validation-result.schema.json"
    public_schema = json.loads(schema_path.read_text(encoding="utf-8"))

    assert public_schema == VALIDATION_RESULT_SCHEMA


def test_result_rejects_absolute_and_parent_artifact_paths() -> None:
    result = _result_payload()
    input_data = result["input"]
    outputs = result["outputs"]
    assert isinstance(input_data, dict)
    assert isinstance(outputs, dict)
    input_data["candidateFile"] = "../outside.candidates.json"
    outputs["presentation"] = "C:\\private\\report.pptx"

    issues = validate_validation_result(result)

    assert any(issue["field"] == "input.candidateFile" for issue in issues)
    assert any(issue["field"] == "outputs.presentation" for issue in issues)


def test_result_schema_and_candidate_references_pass() -> None:
    result = _result_payload()

    assert validate_validation_result(result) == []
    assert validate_result_against_candidates(result, _candidate_payload()) == []


def test_result_rejects_unknown_and_unaccounted_candidate_refs() -> None:
    result = _result_payload()
    selection = result["selection"]
    assert isinstance(selection, dict)
    candidate_refs = selection["candidateRefs"]
    excluded = selection["excludedCandidates"]
    assert isinstance(candidate_refs, list)
    assert isinstance(excluded, list)
    candidate_refs[0] = f"{DATE}:missing"
    excluded.clear()

    issues = validate_result_against_candidates(result, _candidate_payload())

    assert any("not present in the input batch" in issue["message"] for issue in issues)
    assert any("not accounted for" in issue["message"] for issue in issues)


def test_duplicate_scenario_checks_event_group_and_source_families() -> None:
    result = _result_payload("duplicate")
    selection = result["selection"]
    assert isinstance(selection, dict)
    merged = selection["mergedEvents"]
    assert isinstance(merged, list)
    assert isinstance(merged[0], dict)
    merged[0]["eventGroupId"] = "event-wrong"
    merged[0]["sourceFamilies"] = ["official", "another"]

    issues = validate_result_against_candidates(result, _candidate_payload())

    assert any("duplicateGroupId" in issue["message"] for issue in issues)
    assert any("union from merged candidates" in issue["message"] for issue in issues)


def test_compare_reports_selection_and_merge_differences_without_hard_threshold() -> None:
    first = _result_payload("duplicate", run_id="content-run-1")
    second = deepcopy(first)
    second["runId"] = "content-run-2"
    selection = second["selection"]
    assert isinstance(selection, dict)
    refs = selection["candidateRefs"]
    ids = selection["candidateIds"]
    urls = selection["sourceUrls"]
    assert isinstance(refs, list)
    assert isinstance(ids, list)
    assert isinstance(urls, list)
    refs[-1] = f"{DATE}:candidate-2"
    ids[-1] = "candidate-2"
    urls[-1] = "https://example.com/news/2"

    comparison = compare_validation_results(first, second)

    assert comparison["sameInput"] is True
    assert comparison["selected"]["overlapCount"] == 4
    assert comparison["requiresReview"] is True


def test_bundle_summary_accepts_safe_blocking_for_negative_scenarios(tmp_path: Path) -> None:
    samples = []
    for scenario in ("normal", "high_hn", "duplicate", "sparse", "incomplete"):
        candidate_name = f"{scenario}-{DATE}.candidates.json"
        result_name = f"{scenario}-{DATE}.validation.json"
        samples.append({
            "scenario": scenario,
            "date": DATE,
            "candidateFile": candidate_name,
            "resultFile": result_name,
            "candidateCount": 6,
            "warnings": [],
            "reviewStatus": "pending",
        })
        (tmp_path / candidate_name).write_text(
            json.dumps(_candidate_payload()),
            encoding="utf-8",
        )
        status = "blocked" if scenario in {"sparse", "incomplete"} else "passed"
        (tmp_path / result_name).write_text(
            json.dumps(_result_payload(scenario, status=status)),
            encoding="utf-8",
        )
    (tmp_path / "validation-manifest.json").write_text(
        json.dumps({
            "schemaVersion": "1.0",
            "generatedAt": f"{DATE}T12:00:00Z",
            "samples": samples,
            "unavailable": [],
        }),
        encoding="utf-8",
    )

    summary = summarize_validation_bundle(tmp_path)

    assert summary.ready is True
    assert summary.payload["gate"] == {"ready": True, "reasons": []}
    assert len(summary.payload["scenarios"]) == 5
