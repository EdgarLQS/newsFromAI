from __future__ import annotations

from datetime import UTC, datetime
from typing import Any


def freshness_status(published_at: str, crawled_at: str) -> str:
    published = _parse_dt(published_at)
    crawled = _parse_dt(crawled_at)
    age_hours = max((crawled - published).total_seconds() / 3600, 0)
    if age_hours < 6:
        return "fresh"
    if age_hours <= 24:
        return "today"
    if age_hours <= 48:
        return "yesterday"
    return "older"


def score_item(
    config: dict[str, Any],
    source_tier: str,
    event_status: str,
    freshness: str,
    multi_sources: list[str],
    summary: str = "",
    trend_score: int | None = None,
    interest_score: int | None = None,
) -> tuple[int, dict[str, int], str]:
    scoring = config.get("curation", {}).get("scoring", {})
    tier_score = scoring.get("tier", {}).get(source_tier, 0)
    event_score = scoring.get("event", {}).get(event_status, 0)
    source_count = len(set(multi_sources))
    if source_count >= 3:
        multi_score = scoring.get("multi_source", {}).get("three_or_more", 3)
    elif source_count == 2:
        multi_score = scoring.get("multi_source", {}).get("two", 2)
    else:
        multi_score = 0
    freshness_score = scoring.get("freshness", {}).get(freshness, 0)
    # content_quality: <30 → -1, 30-99 → 0, >=100 → +1
    summary_len = len(summary)
    if summary_len < 30:
        quality_score = -1
    elif summary_len >= 100:
        quality_score = 1
    else:
        quality_score = 0
    raw_total = tier_score + event_score + multi_score + freshness_score + quality_score
    total = max(0, min(10, raw_total))
    label = "high" if total >= 5 else "medium" if total >= 2 else "low"
    breakdown: dict[str, int] = {
        "tier": tier_score,
        "event": event_score,
        "multi_source": multi_score,
        "freshness": freshness_score,
        "content_quality": quality_score,
    }

    # v0.25 optional sub-scores (informational, excluded from total)
    if trend_score is not None:
        breakdown["trend"] = trend_score
    if interest_score is not None:
        breakdown["interest"] = interest_score

    return total, breakdown, label


def _parse_dt(value: str) -> datetime:
    if not value:
        return datetime.now(UTC)
    raw = value.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(raw)
    except ValueError:
        return datetime.now(UTC)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)
