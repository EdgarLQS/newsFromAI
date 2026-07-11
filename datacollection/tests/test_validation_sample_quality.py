from __future__ import annotations

from news_from_ai.features.validation.samples import (
    DateMetrics,
    _is_normal_candidate,
    _measure_date,
)
from news_from_ai.models.candidate import (
    CandidateCategory,
    CandidateFile,
    CandidateItem,
)


def _candidate(
    candidate_id: str,
    *,
    repeat_count: int,
    multi_sources: list[str],
) -> CandidateItem:
    return CandidateItem(
        id=candidate_id,
        cluster_id=f"cluster-{candidate_id}",
        category="ai",
        title=f"Title {candidate_id}",
        summary=f"Summary {candidate_id}",
        source_id="source-a",
        source_name="Example Source",
        source_type="rss",
        source_tier="primary",
        url=f"https://example.com/{candidate_id}",
        published_at="2026-07-01T08:00:00Z",
        first_seen="2026-07-01T09:00:00Z",
        repeat_count=repeat_count,
        multi_sources=multi_sources,
        event_status="new",
        freshness_status="fresh",
        score=80,
        score_breakdown={"content_quality": 5, "trend": 0, "interest": 0},
        priority_label="high",
    )


def _exported(candidate: CandidateItem) -> dict[str, object]:
    return {
        "id": candidate.id,
        "title": candidate.title,
        "url": candidate.url,
        "source": candidate.source_name,
        "firstSeenAt": candidate.first_seen,
        "summaryOriginal": candidate.summary,
        "contentExcerpt": "Complete extracted content.",
        "evidence": [{"type": "source", "url": candidate.url}],
    }


def test_repeat_count_alone_is_not_a_multi_source_duplicate() -> None:
    repeated = _candidate(
        "repeat-only",
        repeat_count=5,
        multi_sources=["source-a"],
    )
    multi_source = _candidate(
        "multi-source",
        repeat_count=1,
        multi_sources=["source-a", "source-b"],
    )
    candidate_file = CandidateFile(
        date="2026-07-01",
        generated_at="2026-07-01T12:00:00Z",
        stats={"total": 2},
        categories={
            "ai": CandidateCategory(
                name="AI",
                description="AI news",
                order=1,
                items=[repeated, multi_source],
            )
        },
    )

    metrics = _measure_date(
        candidate_file,
        {"candidates": [_exported(repeated), _exported(multi_source)]},
        (),
    )

    assert metrics.duplicate_count == 1
    assert metrics.duplicate_ratio == 0.5


def _metrics(**overrides: object) -> DateMetrics:
    values: dict[str, object] = {
        "date": "2026-07-01",
        "candidate_count": 10,
        "database_available": True,
        "database_match_rate": 0.8,
        "summary_coverage": 0.8,
        "content_coverage": 0.8,
        "external_evidence_coverage": 0.0,
        "hn_count": 0,
        "max_hn_heat": 0.0,
        "duplicate_count": 0,
        "duplicate_ratio": 0.0,
        "incomplete_count": 2,
        "incomplete_ratio": 0.2,
        "warning_count": 0,
    }
    values.update(overrides)
    return DateMetrics(**values)  # type: ignore[arg-type]


def test_normal_candidate_accepts_the_documented_boundary() -> None:
    assert _is_normal_candidate(_metrics())


def test_normal_candidate_rejects_the_uploaded_false_positive() -> None:
    uploaded_normal = _metrics(
        candidate_count=13,
        database_match_rate=0.5385,
        summary_coverage=1.0,
        content_coverage=0.0,
        incomplete_count=13,
        incomplete_ratio=1.0,
        warning_count=6,
    )

    assert not _is_normal_candidate(uploaded_normal)


def test_normal_candidate_requires_each_quality_gate() -> None:
    assert not _is_normal_candidate(_metrics(database_available=False))
    assert not _is_normal_candidate(_metrics(database_match_rate=0.7999))
    assert not _is_normal_candidate(_metrics(summary_coverage=0.7999))
    assert not _is_normal_candidate(_metrics(content_coverage=0.7999))
    assert not _is_normal_candidate(_metrics(incomplete_ratio=0.2001))
    assert not _is_normal_candidate(_metrics(candidate_count=4))
