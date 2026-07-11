from __future__ import annotations

from news_from_ai.features.candidates.contract import validate_candidate_payload
from news_from_ai.features.candidates.export import (
    CandidateExportError,
    CandidateExportResult,
)
from news_from_ai.features.candidates.export import (
    build_candidate_export as _build_candidate_export,
)
from news_from_ai.features.candidates.privacy import find_candidate_privacy_issues
from news_from_ai.storage.paths import DatePaths


def build_candidate_export(paths: DatePaths) -> CandidateExportResult:
    """Build, privacy-check, and schema-validate the public candidate contract."""
    result = _build_candidate_export(paths)
    issues = find_candidate_privacy_issues(result.payload)
    if issues:
        raise CandidateExportError(issues)
    schema_issues = validate_candidate_payload(result.payload)
    if schema_issues:
        raise CandidateExportError(schema_issues)
    return result
