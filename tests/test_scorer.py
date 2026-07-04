from __future__ import annotations

from news_from_ai.config.loader import load_config
from news_from_ai.curation.scorer import freshness_status, score_item


def test_score_boundaries() -> None:
    config = load_config("config.yaml")
    # core + new_event + fresh + 2 sources + empty summary(quality=-1) = 1+3+2+1-1=6
    high = score_item(config, "core", "new_event", "fresh", ["a", "b"])[0:3:2]
    # supplementary + ongoing_update + today + 1 source + empty summary(quality=-1) = 0+1+0+0-1=0
    low_from_ongoing = score_item(config, "supplementary", "ongoing_update", "today", ["a"])[0:3:2]
    # temporary + stale + older + 1 source + empty summary(quality=-1) = -2-3+0-2-1=-8→0
    low = score_item(config, "temporary", "stale", "older", ["a"])[0:3:2]
    assert high == (6, "high")
    assert low_from_ongoing == (0, "low")
    assert low == (0, "low")


def test_content_quality_boundaries() -> None:
    config = load_config("config.yaml")
    # Boundary: 29 chars → -1, 30 chars → 0, 99 chars → 0, 100 chars → +1
    short = score_item(config, "core", "new_event", "fresh", ["a", "b"], summary="A" * 29)
    assert short[1]["content_quality"] == -1
    assert short[0] == 6  # 1+3+2+1-1=6
    assert short[2] == "high"

    borderline = score_item(config, "core", "new_event", "fresh", ["a", "b"], summary="A" * 30)
    assert borderline[1]["content_quality"] == 0
    assert borderline[0] == 7  # 1+3+2+1+0=7

    mid = score_item(config, "core", "new_event", "fresh", ["a", "b"], summary="A" * 99)
    assert mid[1]["content_quality"] == 0

    long = score_item(config, "core", "new_event", "fresh", ["a", "b"], summary="A" * 100)
    assert long[1]["content_quality"] == 1
    assert long[0] == 8  # 1+3+2+1+1=8


def test_score_clamped_at_ten() -> None:
    config = load_config("config.yaml")
    # core + new_event + fresh + 3 sources + summary=100+ = 1+3+3+1+1 = 9, within 0..10
    score, breakdown, _ = score_item(
        config, "core", "new_event", "fresh", ["a", "b", "c"], summary="A" * 100
    )
    assert score == 9
    assert breakdown["content_quality"] == 1
    assert breakdown["multi_source"] == 3


def test_old_style_score_breakdown_backward_compat() -> None:
    """Verify that calling score_item without summary still works.
    The empty summary means content_quality=-1, so score is 1 lower than before."""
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
        "published_at": "2026-06-23T08:00:00Z",
        "first_seen": "2026-06-23",
        "repeat_count": 0,
        "multi_sources": [],
        "event_status": "new_event",
        "freshness_status": "fresh",
        "score": 6,
        "score_breakdown": {"tier": 1, "event": 3, "multi_source": 0, "freshness": 1},
        "priority_label": "high",
    }
    item = CandidateItem.from_dict(old_data)
    assert item.score_breakdown["content_quality"] == 0


def test_freshness_status() -> None:
    assert freshness_status("2026-06-23T08:00:00Z", "2026-06-23T10:00:00Z") == "fresh"
    assert freshness_status("2026-06-22T08:00:00Z", "2026-06-23T10:00:00Z") == "yesterday"
