"""Tests for v0.25 score_breakdown trend/interest extension."""

from __future__ import annotations

from typing import Any

from news_from_ai.config.loader import load_config
from news_from_ai.curation.scorer import score_item


def test_score_breakdown_includes_trend_interest() -> None:
    """score_breakdown includes optional trend and interest sub-scores."""
    config = load_config("config.yaml")
    _score, breakdown, _label = score_item(
        config,
        source_tier="core",
        event_status="new_event",
        freshness="fresh",
        multi_sources=["a", "b"],
        summary="A test article summary for testing purposes",
        trend_score=2,
        interest_score=3,
    )
    assert "trend" in breakdown
    assert "interest" in breakdown
    assert breakdown["trend"] == 2
    assert breakdown["interest"] == 3


def test_score_breakdown_without_trend_interest() -> None:
    """Calling score_item without trend/interest still works (backward compat)."""
    config = load_config("config.yaml")
    _score, breakdown, _label = score_item(
        config,
        source_tier="core",
        event_status="new_event",
        freshness="fresh",
        multi_sources=["a", "b"],
        summary="A test article summary for testing purposes",
    )
    assert "trend" not in breakdown
    assert "interest" not in breakdown


def test_trend_interest_does_not_affect_total_score() -> None:
    """trend/interest sub-scores do not change the total score."""
    config = load_config("config.yaml")

    # Baseline — no trend/interest
    score1, _b1, _l1 = score_item(
        config,
        source_tier="core",
        event_status="new_event",
        freshness="fresh",
        multi_sources=["a", "b"],
        summary="A test article summary for testing purposes",
    )
    # With trend/interest — total should be same
    score2, _b2, _l2 = score_item(
        config,
        source_tier="core",
        event_status="new_event",
        freshness="fresh",
        multi_sources=["a", "b"],
        summary="A test article summary for testing purposes",
        trend_score=5,
        interest_score=5,
    )
    assert score1 == score2


def test_trend_interest_different_values() -> None:
    """trend and interest can have different values."""
    config = load_config("config.yaml")
    _score, breakdown, _label = score_item(
        config,
        source_tier="core",
        event_status="new_event",
        freshness="fresh",
        multi_sources=["a", "b"],
        summary="A test article summary for testing purposes",
        trend_score=0,
        interest_score=5,
    )
    assert breakdown["trend"] == 0
    assert breakdown["interest"] == 5


def test_old_candidate_item_backward_compat() -> None:
    """Old-style score_breakdown (without trend/interest) loads via from_dict."""
    from news_from_ai.models.candidate import CandidateItem

    old_data = {
        "id": "test-001",
        "cluster_id": "cluster-test",
        "category": "llm",
        "title": "Test",
        "summary": "Test",
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "url": "https://test.com",
        "published_at": "2026-07-01T08:00:00Z",
        "first_seen": "2026-07-01",
        "repeat_count": 0,
        "multi_sources": [],
        "event_status": "new_event",
        "freshness_status": "fresh",
        "score": 6,
        "score_breakdown": {
            "tier": 1, "event": 3, "multi_source": 0,
            "freshness": 1, "content_quality": 0,
        },
        "priority_label": "high",
    }
    item = CandidateItem.from_dict(old_data)
    assert item.score_breakdown["trend"] == 0  # backward compat default
    assert item.score_breakdown["interest"] == 0
    assert item.score == 6


def test_score_sort_stability_with_trend_interest() -> None:
    """Score-breakdown sort key is not affected by trend/interest fields."""
    config = load_config("config.yaml")
    # Both items have the same score, sort should work
    _score1, b1, _l1 = score_item(
        config, "core", "new_event", "fresh", ["a", "b"],
        summary="A test article summary for testing purposes",
        trend_score=1, interest_score=2,
    )
    _score2, b2, _l2 = score_item(
        config, "core", "new_event", "fresh", ["a", "b"],
        summary="A test article summary for testing purposes",
        trend_score=3, interest_score=4,
    )
    # Total score is same, breakdown differs only by trend/interest
    assert b1["tier"] == b2["tier"]
    assert b1["event"] == b2["event"]
    assert b1["multi_source"] == b2["multi_source"]
    assert b1["freshness"] == b2["freshness"]
    assert b1["content_quality"] == b2["content_quality"]


def test_negative_trend_interest_accepted() -> None:
    """Negative trend/interest values are accepted (informational, not clamped)."""
    config = load_config("config.yaml")
    score, breakdown, label = score_item(
        config, "core", "new_event", "fresh", ["a", "b"],
        summary="Negative test",
        trend_score=-5, interest_score=-3,
    )
    # total score unaffected by trend/interest
    score_no_extras, _b2, _l2 = score_item(
        config, "core", "new_event", "fresh", ["a", "b"],
        summary="Negative test",
    )
    assert score == score_no_extras
    assert breakdown["trend"] == -5
    assert breakdown["interest"] == -3


def test_candidate_from_dict_missing_score_breakdown() -> None:
    """CandidateItem.from_dict handles entirely missing score_breakdown."""
    from news_from_ai.models.candidate import CandidateItem

    data = _candidate_base_dict()
    del data["score_breakdown"]
    item = CandidateItem.from_dict(data)
    assert item.score_breakdown == {"content_quality": 0, "trend": 0, "interest": 0}


def test_candidate_from_dict_none_score_breakdown() -> None:
    """CandidateItem.from_dict handles None score_breakdown."""
    from news_from_ai.models.candidate import CandidateItem

    data = _candidate_base_dict()
    data["score_breakdown"] = None
    item = CandidateItem.from_dict(data)
    assert item.score_breakdown == {"content_quality": 0, "trend": 0, "interest": 0}


def _candidate_base_dict() -> dict[str, Any]:
    return {
        "id": "test-001",
        "cluster_id": "cluster-test",
        "category": "llm",
        "title": "Test",
        "summary": "Test",
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "url": "https://test.com",
        "published_at": "2026-07-01T08:00:00Z",
        "first_seen": "2026-07-01",
        "repeat_count": 0,
        "multi_sources": [],
        "event_status": "new_event",
        "freshness_status": "fresh",
        "score": 6,
        "score_breakdown": {
            "tier": 1, "event": 3, "multi_source": 0,
            "freshness": 1, "content_quality": 0,
        },
        "priority_label": "high",
    }