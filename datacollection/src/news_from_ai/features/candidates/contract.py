from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from news_from_ai.config.defaults import VALID_SOURCE_ROLES

CANDIDATE_SCHEMA_VERSION = "1.0"
MAX_CANDIDATES = 500
MAX_CONTENT_CHARS = 6000
MAX_SUMMARY_CHARS = 2000
MAX_EVIDENCE = 20
MAX_PUBLICATION_HISTORY = 50

_HTTP_URL_SCHEMA: dict[str, Any] = {
    "type": "string",
    "minLength": 8,
    "maxLength": 2048,
    "pattern": r"^https?://",
}

CANDIDATE_BATCH_SCHEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://news-from-ai.local/schemas/chatgpt-candidates.v1.json",
    "title": "News From AI ChatGPT Candidate Batch",
    "description": "Stable v1 contract for deterministic news facts and evidence.",
    "type": "object",
    "additionalProperties": False,
    "required": ["schemaVersion", "date", "generatedAt", "candidates"],
    "properties": {
        "schemaVersion": {"const": CANDIDATE_SCHEMA_VERSION},
        "date": {"type": "string", "format": "date"},
        "generatedAt": {"type": "string", "format": "date-time"},
        "stats": {"$ref": "#/$defs/stats"},
        "candidates": {
            "type": "array",
            "maxItems": MAX_CANDIDATES,
            "items": {"$ref": "#/$defs/candidate"},
        },
    },
    "$defs": {
        "httpUrl": _HTTP_URL_SCHEMA,
        "stats": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "candidateCount",
                "databaseMatchedCount",
                "fallbackCount",
                "matchRate",
            ],
            "properties": {
                "candidateCount": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": MAX_CANDIDATES,
                },
                "databaseMatchedCount": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": MAX_CANDIDATES,
                },
                "fallbackCount": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": MAX_CANDIDATES,
                },
                "matchRate": {"type": "number", "minimum": 0, "maximum": 1},
            },
        },
        "match": {
            "type": "object",
            "additionalProperties": False,
            "required": ["method", "databaseMatched"],
            "properties": {
                "method": {
                    "type": "string",
                    "enum": ["dedup_key", "normalized_url", "fallback"],
                },
                "databaseMatched": {"type": "boolean"},
            },
        },
        "publication": {
            "type": "object",
            "additionalProperties": False,
            "required": ["date", "platform", "url", "publishedAt"],
            "properties": {
                "date": {"type": "string", "format": "date"},
                "platform": {"type": "string", "minLength": 1, "maxLength": 100},
                "url": {"$ref": "#/$defs/httpUrl"},
                "publishedAt": {"type": "string", "format": "date-time"},
            },
        },
        "candidate": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "title", "url", "source", "firstSeenAt"],
            "properties": {
                "id": {"type": "string", "minLength": 1, "maxLength": 200},
                "candidateRef": {"type": "string", "minLength": 3, "maxLength": 420},
                "idScope": {"type": "string", "enum": ["global", "batch"]},
                "match": {"$ref": "#/$defs/match"},
                "title": {"type": "string", "minLength": 1, "maxLength": 500},
                "url": {"$ref": "#/$defs/httpUrl"},
                "source": {"type": "string", "minLength": 1, "maxLength": 200},
                "sourceRole": {
                    "type": "string",
                    "enum": sorted(VALID_SOURCE_ROLES),
                },
                "publishedAt": {"type": "string", "format": "date-time"},
                "authors": {
                    "type": "array",
                    "maxItems": 20,
                    "uniqueItems": True,
                    "items": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "sourceHeat": {"type": "number", "minimum": 0},
                "comments": {"type": "integer", "minimum": 0},
                "language": {
                    "type": "string",
                    "minLength": 2,
                    "maxLength": 35,
                    "pattern": r"^[A-Za-z]{2,8}([_-][A-Za-z0-9]{1,8})*$",
                },
                "summaryOriginal": {
                    "type": "string",
                    "maxLength": MAX_SUMMARY_CHARS,
                },
                "contentExcerpt": {
                    "type": "string",
                    "maxLength": MAX_CONTENT_CHARS,
                },
                "tags": {
                    "type": "array",
                    "maxItems": 30,
                    "uniqueItems": True,
                    "items": {"type": "string", "minLength": 1, "maxLength": 100},
                },
                "duplicateGroupId": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 200,
                },
                "publicationHistory": {
                    "description": "Prior manual publications for this event.",
                    "type": "array",
                    "maxItems": MAX_PUBLICATION_HISTORY,
                    "items": {"$ref": "#/$defs/publication"},
                },
                "multiSources": {
                    "description": (
                        "Ordered unique independent source-family identifiers "
                        "observed for this candidate."
                    ),
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 20,
                    "uniqueItems": True,
                    "items": {"type": "string", "minLength": 1, "maxLength": 200},
                },
                "firstSeenAt": {"type": "string", "format": "date-time"},
                "firstSeenPrecision": {
                    "description": (
                        "Whether firstSeenAt came from an exact timestamp or "
                        "a date-only historical fact."
                    ),
                    "type": "string",
                    "enum": ["date", "datetime"],
                },
                "evidence": {
                    "type": "array",
                    "maxItems": MAX_EVIDENCE,
                    "items": {"$ref": "#/$defs/evidence"},
                },
            },
        },
        "evidence": {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "url"],
            "properties": {
                "type": {
                    "type": "string",
                    "enum": ["source", "official", "paper", "repository", "secondary"],
                },
                "url": {"$ref": "#/$defs/httpUrl"},
                "title": {"type": "string", "minLength": 1, "maxLength": 500},
                "source": {"type": "string", "minLength": 1, "maxLength": 200},
                "publishedAt": {"type": "string", "format": "date-time"},
            },
        },
    },
}

_VALIDATOR = Draft202012Validator(
    CANDIDATE_BATCH_SCHEMA,
    format_checker=FormatChecker(),
)


def validate_candidate_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Return deterministic, user-safe issues for a candidate payload."""
    errors = sorted(
        _VALIDATOR.iter_errors(payload),
        key=lambda error: (
            tuple(str(part) for part in error.absolute_path),
            error.message,
        ),
    )
    issues: list[dict[str, Any]] = []
    for error in errors:
        field = ".".join(str(part) for part in error.absolute_path) or "$"
        issues.append({"field": field, "message": error.message})

    generated_at = _parse_datetime(payload.get("generatedAt"))
    candidates = payload.get("candidates")
    if generated_at is not None and isinstance(candidates, list):
        for index, candidate in enumerate(candidates):
            if not isinstance(candidate, dict):
                continue
            first_seen_at = _parse_datetime(candidate.get("firstSeenAt"))
            if first_seen_at is not None and first_seen_at > generated_at:
                issues.append({
                    "field": f"candidates.{index}.firstSeenAt",
                    "message": "firstSeenAt must not be later than generatedAt",
                })
            if (
                first_seen_at is not None
                and candidate.get("firstSeenPrecision") == "date"
                and (
                    first_seen_at.hour != 0
                    or first_seen_at.minute != 0
                    or first_seen_at.second != 0
                    or first_seen_at.microsecond != 0
                )
            ):
                issues.append({
                    "field": f"candidates.{index}.firstSeenPrecision",
                    "message": "date precision requires firstSeenAt at UTC midnight",
                })

    return sorted(
        issues,
        key=lambda issue: (str(issue.get("field", "")), str(issue.get("message", ""))),
    )


def _parse_datetime(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
