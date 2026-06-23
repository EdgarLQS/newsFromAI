from __future__ import annotations

from news_from_ai.config.loader import load_config
from news_from_ai.curation.scorer import freshness_status, score_item


def test_score_boundaries() -> None:
    config = load_config("config.yaml")
    high = score_item(config, "core", "new_event", "fresh", ["a", "b"])[0:3:2]
    low_from_ongoing = score_item(config, "supplementary", "ongoing_update", "today", ["a"])[0:3:2]
    low = score_item(config, "temporary", "stale", "older", ["a"])[0:3:2]
    assert high == (7, "high")
    assert low_from_ongoing == (1, "low")
    assert low == (0, "low")


def test_freshness_status() -> None:
    assert freshness_status("2026-06-23T08:00:00Z", "2026-06-23T10:00:00Z") == "fresh"
    assert freshness_status("2026-06-22T08:00:00Z", "2026-06-23T10:00:00Z") == "yesterday"
