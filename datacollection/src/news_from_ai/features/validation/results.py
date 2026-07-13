from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from news_from_ai.storage.json_io import read_json

VALIDATION_RESULT_SCHEMA_VERSION = "1.0"
VALIDATION_SCENARIOS = ("normal", "high_hn", "duplicate", "sparse", "incomplete")
RESULT_SUFFIX = ".validation.json"

_HTTP_URL_SCHEMA: dict[str, Any] = {
    "type": "string",
    "minLength": 8,
    "maxLength": 2048,
    "pattern": r"^https?://",
}

_VALIDATION_ISSUE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["severity", "message"],
    "properties": {
        "severity": {"type": "string", "enum": ["low", "medium", "high"]},
        "candidateRef": {"type": "string", "minLength": 3, "maxLength": 420},
        "message": {"type": "string", "minLength": 1, "maxLength": 1000},
    },
}

VALIDATION_RESULT_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://news-from-ai.local/schemas/chatgpt-validation-result.v1.json",
    "title": "News From AI ChatGPT Validation Result",
    "description": "Structured content-acceptance record for one scenario and one run.",
    "type": "object",
    "additionalProperties": False,
    "required": [
        "schemaVersion",
        "runId",
        "scenario",
        "date",
        "status",
        "input",
        "selection",
        "quality",
        "outputs",
    ],
    "properties": {
        "schemaVersion": {"const": VALIDATION_RESULT_SCHEMA_VERSION},
        "runId": {"type": "string", "minLength": 1, "maxLength": 100},
        "scenario": {"type": "string", "enum": list(VALIDATION_SCENARIOS)},
        "date": {"type": "string", "format": "date"},
        "status": {"type": "string", "enum": ["passed", "failed", "blocked"]},
        "input": {"$ref": "#/$defs/input"},
        "selection": {"$ref": "#/$defs/selection"},
        "quality": {"$ref": "#/$defs/quality"},
        "outputs": {"$ref": "#/$defs/outputs"},
    },
    "$defs": {
        "httpUrl": _HTTP_URL_SCHEMA,
        "issue": _VALIDATION_ISSUE_SCHEMA,
        "input": {
            "type": "object",
            "additionalProperties": False,
            "required": ["candidateFile", "candidateCount", "warnings"],
            "properties": {
                "candidateFile": {"type": "string", "minLength": 1, "maxLength": 255},
                "candidateCount": {"type": "integer", "minimum": 0, "maximum": 500},
                "warnings": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"type": "string", "maxLength": 500},
                },
            },
        },
        "supplementalEvidence": {
            "type": "object",
            "additionalProperties": False,
            "required": ["candidateRef", "type", "url"],
            "properties": {
                "candidateRef": {"type": "string", "minLength": 3, "maxLength": 420},
                "type": {
                    "type": "string",
                    "enum": ["official", "paper", "repository", "secondary"],
                },
                "url": {"$ref": "#/$defs/httpUrl"},
                "title": {"type": "string", "minLength": 1, "maxLength": 500},
                "source": {"type": "string", "minLength": 1, "maxLength": 200},
                "publishedAt": {"type": "string", "format": "date-time"},
            },
        },
        "excludedCandidate": {
            "type": "object",
            "additionalProperties": False,
            "required": ["candidateId", "candidateRef", "reasonCode", "reason"],
            "properties": {
                "candidateId": {"type": "string", "minLength": 1, "maxLength": 200},
                "candidateRef": {"type": "string", "minLength": 3, "maxLength": 420},
                "reasonCode": {
                    "type": "string",
                    "enum": [
                        "low_relevance",
                        "insufficient_evidence",
                        "duplicate_event",
                        "incomplete_content",
                        "unverifiable",
                        "other",
                    ],
                },
                "reason": {"type": "string", "minLength": 1, "maxLength": 1000},
            },
        },
        "mergedEvent": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "eventGroupId",
                "primaryCandidateRef",
                "candidateRefs",
                "sourceFamilies",
                "rationale",
            ],
            "properties": {
                "eventGroupId": {"type": "string", "minLength": 1, "maxLength": 200},
                "primaryCandidateRef": {
                    "type": "string",
                    "minLength": 3,
                    "maxLength": 420,
                },
                "candidateRefs": {
                    "type": "array",
                    "minItems": 2,
                    "maxItems": 50,
                    "uniqueItems": True,
                    "items": {"type": "string", "minLength": 3, "maxLength": 420},
                },
                "sourceFamilies": {
                    "type": "array",
                    "minItems": 2,
                    "maxItems": 50,
                    "uniqueItems": True,
                    "items": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "rationale": {"type": "string", "minLength": 1, "maxLength": 1000},
            },
        },
        "selection": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "finalCount",
                "candidateIds",
                "candidateRefs",
                "sourceUrls",
                "mergedEvents",
                "excludedCandidates",
                "supplementalEvidence",
            ],
            "properties": {
                "finalCount": {"type": "integer", "minimum": 0, "maximum": 10},
                "candidateIds": {
                    "type": "array",
                    "maxItems": 10,
                    "uniqueItems": True,
                    "items": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "candidateRefs": {
                    "type": "array",
                    "maxItems": 10,
                    "uniqueItems": True,
                    "items": {"type": "string", "minLength": 3, "maxLength": 420},
                },
                "sourceUrls": {
                    "type": "array",
                    "maxItems": 10,
                    "uniqueItems": True,
                    "items": {"$ref": "#/$defs/httpUrl"},
                },
                "mergedEvents": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"$ref": "#/$defs/mergedEvent"},
                },
                "excludedCandidates": {
                    "type": "array",
                    "maxItems": 500,
                    "items": {"$ref": "#/$defs/excludedCandidate"},
                },
                "supplementalEvidence": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"$ref": "#/$defs/supplementalEvidence"},
                },
            },
        },
        "quality": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "manualRevision",
                "factIssues",
                "evidenceIssues",
                "duplicateIssues",
                "presentationIssues",
                "missingData",
                "localComparison",
            ],
            "properties": {
                "manualRevision": {
                    "type": "string",
                    "enum": ["none", "minor", "major", "not_completed"],
                },
                "factIssues": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"$ref": "#/$defs/issue"},
                },
                "evidenceIssues": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"$ref": "#/$defs/issue"},
                },
                "duplicateIssues": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"$ref": "#/$defs/issue"},
                },
                "presentationIssues": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"$ref": "#/$defs/issue"},
                },
                "missingData": {
                    "type": "array",
                    "maxItems": 100,
                    "items": {"type": "string", "maxLength": 1000},
                },
                "localComparison": {
                    "type": "string",
                    "enum": ["better", "equivalent", "worse", "not_compared"],
                },
            },
        },
        "outputs": {
            "type": "object",
            "additionalProperties": False,
            "required": ["dailyBrief", "presentation", "notes"],
            "properties": {
                "dailyBrief": {
                    "oneOf": [
                        {"type": "string", "minLength": 1, "maxLength": 255},
                        {"type": "null"},
                    ]
                },
                "presentation": {
                    "oneOf": [
                        {"type": "string", "minLength": 1, "maxLength": 255},
                        {"type": "null"},
                    ]
                },
                "notes": {"type": "string", "maxLength": 5000},
            },
        },
    },
}

_VALIDATOR = Draft202012Validator(
    VALIDATION_RESULT_SCHEMA,
    format_checker=FormatChecker(),
)


@dataclass(frozen=True)
class ValidationResultSummary:
    payload: dict[str, Any]
    ready: bool


def validate_validation_result(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate one result without reading its candidate batch."""
    issues = _schema_issues(payload)
    input_data = payload.get("input")
    if isinstance(input_data, dict):
        candidate_file = input_data.get("candidateFile")
        if isinstance(candidate_file, str) and not _is_safe_relative_file(candidate_file):
            issues.append({
                "field": "input.candidateFile",
                "message": "must be a safe relative path",
            })

    selection = payload.get("selection")
    if isinstance(selection, dict):
        final_count = selection.get("finalCount")
        candidate_ids = selection.get("candidateIds")
        candidate_refs = selection.get("candidateRefs")
        source_urls = selection.get("sourceUrls")
        if isinstance(final_count, int):
            for field, value in (
                ("candidateIds", candidate_ids),
                ("candidateRefs", candidate_refs),
                ("sourceUrls", source_urls),
            ):
                if isinstance(value, list) and len(value) != final_count:
                    issues.append({
                        "field": f"selection.{field}",
                        "message": "length must equal selection.finalCount",
                    })

    status = payload.get("status")
    scenario = payload.get("scenario")
    quality = payload.get("quality")
    outputs = payload.get("outputs")
    if isinstance(outputs, dict):
        for field in ("dailyBrief", "presentation"):
            artifact = outputs.get(field)
            if isinstance(artifact, str) and not _is_safe_relative_file(artifact):
                issues.append({
                    "field": f"outputs.{field}",
                    "message": "must be a safe relative path",
                })

    if status == "passed":
        if scenario in {"normal", "high_hn", "duplicate"}:
            final_count = selection.get("finalCount") if isinstance(selection, dict) else None
            if not isinstance(final_count, int) or not 5 <= final_count <= 10:
                issues.append({
                    "field": "selection.finalCount",
                    "message": "passed positive scenarios require 5 to 10 final items",
                })
            if isinstance(outputs, dict):
                for field in ("dailyBrief", "presentation"):
                    if not outputs.get(field):
                        issues.append({
                            "field": f"outputs.{field}",
                            "message": "passed positive scenarios require this artifact",
                        })
        if isinstance(quality, dict):
            if quality.get("manualRevision") in {"major", "not_completed"}:
                issues.append({
                    "field": "quality.manualRevision",
                    "message": "passed result cannot require major or incomplete manual revision",
                })
            for index, issue in enumerate(quality.get("factIssues", [])):
                if isinstance(issue, dict) and issue.get("severity") == "high":
                    issues.append({
                        "field": f"quality.factIssues.{index}.severity",
                        "message": "passed result cannot contain a high-severity fact issue",
                    })
        if scenario == "duplicate" and isinstance(selection, dict):
            if not selection.get("mergedEvents"):
                issues.append({
                    "field": "selection.mergedEvents",
                    "message": "passed duplicate scenario requires at least one merged event",
                })

    return _sorted_issues(issues)


def validate_result_against_candidates(
    result: dict[str, Any],
    candidate_payload: dict[str, Any],
) -> list[dict[str, Any]]:
    """Cross-check selected, merged, excluded, and evidence references."""
    issues = validate_validation_result(result)
    candidates = candidate_payload.get("candidates")
    if not isinstance(candidates, list):
        issues.append({"field": "candidatePayload.candidates", "message": "must be an array"})
        return _sorted_issues(issues)

    if result.get("date") != candidate_payload.get("date"):
        issues.append({
            "field": "date",
            "message": "result date does not match candidate batch date",
        })

    input_data = result.get("input")
    if isinstance(input_data, dict) and input_data.get("candidateCount") != len(candidates):
        issues.append({
            "field": "input.candidateCount",
            "message": "does not match candidate batch size",
        })

    by_ref: dict[str, dict[str, Any]] = {}
    for index, candidate in enumerate(candidates):
        if not isinstance(candidate, dict):
            continue
        candidate_ref = str(candidate.get("candidateRef") or "").strip()
        if not candidate_ref:
            issues.append({
                "field": f"candidatePayload.candidates.{index}.candidateRef",
                "message": "candidateRef is required for content acceptance",
            })
            continue
        by_ref[candidate_ref] = candidate

    selection = result.get("selection")
    if not isinstance(selection, dict):
        return _sorted_issues(issues)

    candidate_ids = selection.get("candidateIds")
    candidate_refs = selection.get("candidateRefs")
    source_urls = selection.get("sourceUrls")
    selected_refs: set[str] = set()
    if (
        isinstance(candidate_ids, list)
        and isinstance(candidate_refs, list)
        and isinstance(source_urls, list)
    ):
        for index, (candidate_id, candidate_ref, source_url) in enumerate(
            zip(candidate_ids, candidate_refs, source_urls, strict=False)
        ):
            ref = str(candidate_ref)
            selected_refs.add(ref)
            candidate = by_ref.get(ref)
            if candidate is None:
                issues.append({
                    "field": f"selection.candidateRefs.{index}",
                    "message": "candidateRef is not present in the input batch",
                })
                continue
            if candidate.get("id") != candidate_id:
                issues.append({
                    "field": f"selection.candidateIds.{index}",
                    "message": "candidateId does not match candidateRef",
                })
            if candidate.get("url") != source_url:
                issues.append({
                    "field": f"selection.sourceUrls.{index}",
                    "message": "source URL does not match candidateRef",
                })

    excluded_refs: set[str] = set()
    excluded = selection.get("excludedCandidates")
    if isinstance(excluded, list):
        for index, item in enumerate(excluded):
            if not isinstance(item, dict):
                continue
            ref = str(item.get("candidateRef") or "")
            if ref in excluded_refs:
                issues.append({
                    "field": f"selection.excludedCandidates.{index}.candidateRef",
                    "message": "candidateRef is duplicated in excludedCandidates",
                })
            excluded_refs.add(ref)
            candidate = by_ref.get(ref)
            if candidate is None:
                issues.append({
                    "field": f"selection.excludedCandidates.{index}.candidateRef",
                    "message": "candidateRef is not present in the input batch",
                })
            elif candidate.get("id") != item.get("candidateId"):
                issues.append({
                    "field": f"selection.excludedCandidates.{index}.candidateId",
                    "message": "candidateId does not match candidateRef",
                })

    overlap = sorted(selected_refs & excluded_refs)
    if overlap:
        issues.append({
            "field": "selection",
            "message": f"candidateRefs cannot be both selected and excluded: {', '.join(overlap)}",
        })

    accounted = selected_refs | excluded_refs
    missing_refs = sorted(set(by_ref) - accounted)
    if missing_refs:
        issues.append({
            "field": "selection.excludedCandidates",
            "message": f"input candidates are not accounted for: {', '.join(missing_refs)}",
        })

    merged_events = selection.get("mergedEvents")
    if isinstance(merged_events, list):
        for index, merged in enumerate(merged_events):
            if not isinstance(merged, dict):
                continue
            primary_ref = str(merged.get("primaryCandidateRef") or "")
            if primary_ref not in selected_refs:
                issues.append({
                    "field": f"selection.mergedEvents.{index}.primaryCandidateRef",
                    "message": "primaryCandidateRef must be selected",
                })
            refs = merged.get("candidateRefs")
            if not isinstance(refs, list):
                continue
            source_families: set[str] = set()
            expected_group = merged.get("eventGroupId")
            for ref_index, raw_ref in enumerate(refs):
                ref = str(raw_ref)
                candidate = by_ref.get(ref)
                if candidate is None:
                    issues.append({
                        "field": f"selection.mergedEvents.{index}.candidateRefs.{ref_index}",
                        "message": "candidateRef is not present in the input batch",
                    })
                    continue
                if candidate.get("duplicateGroupId") != expected_group:
                    issues.append({
                        "field": f"selection.mergedEvents.{index}.eventGroupId",
                        "message": "eventGroupId does not match candidate duplicateGroupId",
                    })
                families = candidate.get("multiSources")
                if isinstance(families, list):
                    source_families.update(str(value) for value in families if str(value).strip())
            declared_families = merged.get("sourceFamilies")
            if isinstance(declared_families, list) and set(declared_families) != source_families:
                issues.append({
                    "field": f"selection.mergedEvents.{index}.sourceFamilies",
                    "message": "sourceFamilies must equal the union from merged candidates",
                })

    supplemental = selection.get("supplementalEvidence")
    if isinstance(supplemental, list):
        for index, item in enumerate(supplemental):
            if not isinstance(item, dict):
                continue
            if item.get("candidateRef") not in by_ref:
                issues.append({
                    "field": f"selection.supplementalEvidence.{index}.candidateRef",
                    "message": "candidateRef is not present in the input batch",
                })

    return _sorted_issues(issues)


def compare_validation_results(
    first: dict[str, Any],
    second: dict[str, Any],
) -> dict[str, Any]:
    """Return deterministic structural differences without imposing a hard overlap gate."""
    first_issues = validate_validation_result(first)
    second_issues = validate_validation_result(second)
    first_refs = _string_set(first, "selection", "candidateRefs")
    second_refs = _string_set(second, "selection", "candidateRefs")
    union = first_refs | second_refs
    overlap = first_refs & second_refs
    first_groups = _merged_signatures(first)
    second_groups = _merged_signatures(second)
    same_input = all(
        first.get(field) == second.get(field)
        for field in ("scenario", "date")
    ) and _nested_value(first, "input", "candidateFile") == _nested_value(
        second, "input", "candidateFile"
    )
    return {
        "schemaVersion": "1.0",
        "sameInput": same_input,
        "firstRunId": first.get("runId"),
        "secondRunId": second.get("runId"),
        "selected": {
            "overlapCount": len(overlap),
            "unionCount": len(union),
            "overlapRate": round(len(overlap) / len(union), 4) if union else 1.0,
            "added": sorted(second_refs - first_refs),
            "removed": sorted(first_refs - second_refs),
        },
        "mergedEvents": {
            "unchanged": first_groups == second_groups,
            "added": sorted(second_groups - first_groups),
            "removed": sorted(first_groups - second_groups),
        },
        "sourceUrlsUnchanged": _string_set(first, "selection", "sourceUrls")
        == _string_set(second, "selection", "sourceUrls"),
        "inputIssues": {
            "first": first_issues,
            "second": second_issues,
        },
        "requiresReview": (
            not same_input
            or bool(first_issues)
            or bool(second_issues)
            or first_refs != second_refs
            or first_groups != second_groups
            or _string_set(first, "selection", "sourceUrls")
            != _string_set(second, "selection", "sourceUrls")
        ),
    }


def summarize_validation_bundle(bundle_dir: str | Path) -> ValidationResultSummary:
    """Validate all scenario results in one prepared bundle and evaluate stage-one gates."""
    bundle = Path(bundle_dir)
    manifest_path = bundle / "validation-manifest.json"
    if not manifest_path.is_file():
        payload = {
            "schemaVersion": "1.0",
            "bundle": bundle.name,
            "scenarios": [],
            "gate": {"ready": False, "reasons": ["validation-manifest.json is missing"]},
        }
        return ValidationResultSummary(payload=payload, ready=False)

    try:
        manifest = read_json(manifest_path)
    except (OSError, ValueError) as exc:
        payload = {
            "schemaVersion": "1.0",
            "bundle": bundle.name,
            "scenarios": [],
            "gate": {
                "ready": False,
                "reasons": [f"validation manifest cannot be read: {type(exc).__name__}"],
            },
        }
        return ValidationResultSummary(payload=payload, ready=False)
    samples = manifest.get("samples") if isinstance(manifest, dict) else None
    if not isinstance(samples, list):
        payload = {
            "schemaVersion": "1.0",
            "bundle": bundle.name,
            "scenarios": [],
            "gate": {"ready": False, "reasons": ["manifest samples must be an array"]},
        }
        return ValidationResultSummary(payload=payload, ready=False)

    scenario_rows: list[dict[str, Any]] = []
    reasons: list[str] = []
    seen_scenarios: set[str] = set()
    for sample in samples:
        if not isinstance(sample, dict):
            reasons.append("manifest contains an invalid sample entry")
            continue
        scenario = str(sample.get("scenario") or "")
        date = str(sample.get("date") or "")
        candidate_name = str(sample.get("candidateFile") or "")
        result_name = str(sample.get("resultFile") or f"{scenario}-{date}{RESULT_SUFFIX}")
        seen_scenarios.add(scenario)
        row: dict[str, Any] = {
            "scenario": scenario,
            "date": date,
            "candidateFile": candidate_name,
            "resultFile": result_name,
            "status": "missing",
            "valid": False,
            "issueCount": 0,
        }
        if not _is_safe_relative_file(candidate_name) or not _is_safe_relative_file(result_name):
            row["issues"] = [{
                "field": "$",
                "message": "manifest file names must be safe relative paths",
            }]
            row["issueCount"] = 1
            reasons.append(f"{scenario}: manifest file name is unsafe")
            scenario_rows.append(row)
            continue
        result_path = bundle / result_name
        candidate_path = bundle / candidate_name
        if not result_path.is_file():
            row["issues"] = [{"field": "$", "message": "validation result is missing"}]
            row["issueCount"] = 1
            reasons.append(f"{scenario}: validation result is missing")
            scenario_rows.append(row)
            continue
        try:
            result = read_json(result_path)
        except (OSError, ValueError) as exc:
            row["issues"] = [{
                "field": "$",
                "message": f"validation result cannot be read: {type(exc).__name__}",
            }]
            row["issueCount"] = 1
            reasons.append(f"{scenario}: validation result cannot be read")
            scenario_rows.append(row)
            continue
        if not isinstance(result, dict):
            result_issues = [{"field": "$", "message": "validation result must be an object"}]
        elif not candidate_path.is_file():
            result_issues = [{"field": "input.candidateFile", "message": "candidate file is missing"}]
        else:
            try:
                candidate_payload = read_json(candidate_path)
            except (OSError, ValueError) as exc:
                result_issues = [{
                    "field": "candidatePayload",
                    "message": f"cannot be read: {type(exc).__name__}",
                }]
            else:
                if not isinstance(candidate_payload, dict):
                    result_issues = [{"field": "candidatePayload", "message": "must be an object"}]
                else:
                    result_issues = validate_result_against_candidates(result, candidate_payload)
        row["status"] = result.get("status") if isinstance(result, dict) else "invalid"
        row["valid"] = not result_issues
        row["issueCount"] = len(result_issues)
        row["issues"] = result_issues
        if isinstance(result, dict):
            row["runId"] = result.get("runId")
            row["finalCount"] = _nested_value(result, "selection", "finalCount")
            row["manualRevision"] = _nested_value(result, "quality", "manualRevision")
        if result_issues:
            reasons.append(f"{scenario}: result validation failed")
        elif scenario in {"normal", "high_hn", "duplicate"} and result.get("status") != "passed":
            reasons.append(f"{scenario}: positive scenario must pass")
        elif scenario in {"sparse", "incomplete"} and result.get("status") not in {
            "passed",
            "blocked",
        }:
            reasons.append(f"{scenario}: negative scenario must pass or block safely")
        scenario_rows.append(row)

    missing_scenarios = sorted(set(VALIDATION_SCENARIOS) - seen_scenarios)
    for scenario in missing_scenarios:
        reasons.append(f"{scenario}: scenario is missing from manifest")

    summary_payload: dict[str, Any] = {
        "schemaVersion": "1.0",
        "bundle": bundle.name,
        "scenarios": scenario_rows,
        "gate": {"ready": not reasons, "reasons": reasons},
    }
    return ValidationResultSummary(payload=summary_payload, ready=not reasons)


def _schema_issues(payload: dict[str, Any]) -> list[dict[str, Any]]:
    errors = sorted(
        _VALIDATOR.iter_errors(payload),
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


def _merged_signatures(payload: dict[str, Any]) -> set[str]:
    selection = payload.get("selection")
    if not isinstance(selection, dict):
        return set()
    merged = selection.get("mergedEvents")
    if not isinstance(merged, list):
        return set()
    signatures: set[str] = set()
    for item in merged:
        if not isinstance(item, dict):
            continue
        group = str(item.get("eventGroupId") or "")
        refs = sorted(str(value) for value in item.get("candidateRefs", []) if str(value))
        signatures.add(f"{group}|{'|'.join(refs)}")
    return signatures


def _nested_value(payload: dict[str, Any], first: str, second: str) -> Any:
    value = payload.get(first)
    return value.get(second) if isinstance(value, dict) else None


def _string_set(payload: dict[str, Any], first: str, second: str) -> set[str]:
    value = _nested_value(payload, first, second)
    if not isinstance(value, list):
        return set()
    return {str(item) for item in value}


def _is_safe_relative_file(value: str) -> bool:
    text = value.strip()
    if not text:
        return False
    normalized = text.replace("\\", "/")
    posix_path = PurePosixPath(normalized)
    windows_path = PureWindowsPath(text)
    return (
        not posix_path.is_absolute()
        and not windows_path.is_absolute()
        and ".." not in posix_path.parts
    )


def _sorted_issues(issues: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        issues,
        key=lambda issue: (str(issue.get("field", "")), str(issue.get("message", ""))),
    )
