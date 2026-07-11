from __future__ import annotations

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
    """Build and privacy-check the public candidate export contract."""
    result = _build_candidate_export(paths)
    issues = find_candidate_privacy_issues(result.payload)
    if issues:
        raise CandidateExportError(issues)
    return result
