from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from news_from_ai.storage.sqlite import connect
from news_from_ai.trend.schema import (
    TREND_COOLING,
    TREND_EMERGING,
    TREND_RISING,
    TREND_STEADY,
    TrendEntry,
    TrendIndex,
)

logger = logging.getLogger(__name__)


def compute_trend_index(
    date: str,
    clusters_db: str | Path,
    seen_db: str | Path,
    window_days: int = 7,
) -> TrendIndex:
    """Compute cross-day trend states from cluster and seen-title databases.

    Args:
        date: The anchor date (YYYY-MM-DD) to compute trends for.
        clusters_db: Path to story_clusters.db.
        seen_db: Path to seen_titles.db.
        window_days: How many days back to consider for trend analysis.

    Returns:
        A populated TrendIndex with cluster entries and summary counts.
    """
    clusters = _fetch_clusters(clusters_db)
    use_event_history = _has_table(seen_db, "seen_title_events")

    entries: list[TrendEntry] = []
    summary_counts = {
        TREND_EMERGING: 0,
        TREND_RISING: 0,
        TREND_STEADY: 0,
        TREND_COOLING: 0,
    }

    for row in clusters:
        cluster_id: str = row["cluster_id"]
        subject: str = row["subject"]
        first_seen: str = row["first_seen"]
        last_update: str = row["last_update"]
        total_mentions: int = int(row["total_mentions"] or 0)

        # Count distinct source names from seen_titles for this cluster
        source_count = _cluster_source_count(seen_db, cluster_id, use_event_history)

        # Daily mention counts for the window
        daily = _cluster_daily_counts(seen_db, cluster_id, date, window_days, use_event_history)
        trend_state, trend_score, interest_score = _classify_trend(
            first_seen=first_seen,
            last_update=last_update,
            total_mentions=total_mentions,
            daily_counts=daily,
            anchor_date=date,
        )
        summary_counts[trend_state] = summary_counts.get(trend_state, 0) + 1

        entries.append(TrendEntry(
            cluster_id=cluster_id,
            subject=subject,
            first_seen=first_seen,
            last_update=last_update,
            total_mentions=total_mentions,
            source_count=source_count,
            trend_state=trend_state,
            trend_score=trend_score,
            interest_score=interest_score,
            daily_counts=daily,
        ))

    # Sort: emerging first, then rising, then steady, then cooling
    _state_rank = {TREND_EMERGING: 0, TREND_RISING: 1, TREND_STEADY: 2, TREND_COOLING: 3}
    entries.sort(key=lambda e: (_state_rank.get(e.trend_state, 99), -e.trend_score))

    now = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    return TrendIndex(
        date=date,
        generated_at=now,
        clusters=entries,
        summary={
            "total": len(entries),
            **summary_counts,
        },
    )


def _fetch_clusters(clusters_db: str | Path) -> list[dict[str, Any]]:
    """Fetch active story clusters (excluding those that have been split/merged away)."""
    with connect(clusters_db) as conn:
        rows = conn.execute(
            """
            SELECT cluster_id, subject, first_seen, last_update, total_mentions
            FROM story_clusters
            WHERE status IS NULL OR status = 'active'
            ORDER BY last_update DESC
            """,
        ).fetchall()
    return [dict(r) for r in rows]


def _cluster_source_count(
    seen_db: str | Path,
    cluster_id: str,
    use_event_history: bool,
) -> int:
    """Count distinct source_ids that have contributed to a cluster."""
    table = "seen_title_events" if use_event_history else "seen_titles"
    with connect(seen_db) as conn:
        row = conn.execute(
            f"""
            SELECT COUNT(DISTINCT source_id) AS cnt
            FROM {table}
            WHERE cluster_id = ? AND source_id IS NOT NULL AND source_id != ''
            """,
            (cluster_id,),
        ).fetchone()
    return int(row["cnt"]) if row else 0


def _cluster_daily_counts(
    seen_db: str | Path,
    cluster_id: str,
    anchor_date: str,
    window_days: int,
    use_event_history: bool,
) -> list[dict[str, Any]]:
    """Return daily mention counts for a cluster over the window."""
    table = "seen_title_events" if use_event_history else "seen_titles"
    day_field = "observed_at" if use_event_history else "last_seen"
    count_field = "mention_count" if use_event_history else "count"
    with connect(seen_db) as conn:
        rows = conn.execute(
            f"""
            SELECT {day_field} AS day, SUM({count_field}) AS mentions
            FROM {table}
            WHERE cluster_id = ? AND {day_field} <= ?
            GROUP BY {day_field}
            ORDER BY {day_field} DESC
            LIMIT ?
            """,
            (cluster_id, anchor_date, window_days),
        ).fetchall()
    return [{"day": r["day"], "mentions": int(r["mentions"])} for r in rows]


def _classify_trend(
    first_seen: str,
    last_update: str,
    total_mentions: int,
    daily_counts: list[dict[str, Any]],
    anchor_date: str,
) -> tuple[str, int, int]:
    """Classify a cluster into a trend state and compute scores.

    Returns:
        (trend_state, trend_score, interest_score)
    """
    # Emerging: first seen today
    if first_seen == anchor_date:
        return _compute_emerging_scores(total_mentions)

    # Build a quick date-to-mentions map
    day_mentions: dict[str, int] = {}
    for d in daily_counts:
        day_mentions[d["day"]] = d["mentions"]

    # Cooling: last update was 3+ days ago
    if last_update < _shift_date(anchor_date, -3):
        return _compute_cooling_scores(total_mentions, day_mentions, last_update, anchor_date)

    # Rising: check if recent mentions are growing
    is_rising, t_score, i_score = _check_rising(day_mentions, anchor_date)
    if is_rising:
        return (TREND_RISING, t_score, i_score)

    # Default: steady
    return (TREND_STEADY, 0, max(1, total_mentions // 3))


def _compute_emerging_scores(
    total_mentions: int,
) -> tuple[str, int, int]:
    """Compute scores for an emerging cluster."""
    # Higher mentions = more interesting
    interest = min(5, 1 + total_mentions // 5)
    return (TREND_EMERGING, 0, interest)


def _compute_cooling_scores(
    total_mentions: int,
    day_mentions: dict[str, int],
    last_update: str,
    anchor_date: str,
) -> tuple[str, int, int]:
    """Compute scores for a cooling cluster."""
    days_since_update = _days_between(last_update, anchor_date)
    trend_score = -min(5, days_since_update)
    interest = max(0, min(3, total_mentions // 5))
    return (TREND_COOLING, trend_score, interest)


def _check_rising(
    day_mentions: dict[str, int],
    anchor_date: str,
) -> tuple[bool, int, int]:
    """Check if cluster is rising based on recent mention patterns.

    Returns (is_rising, trend_score, interest_score).
    """
    today = day_mentions.get(anchor_date, 0)
    yesterday = day_mentions.get(_shift_date(anchor_date, -1), 0)
    two_days_ago = day_mentions.get(_shift_date(anchor_date, -2), 0)

    # If today has more mentions than yesterday (or yesterday was 0 and today has >0)
    if today > yesterday and today > 0:
        growth = today - yesterday
        score = min(5, 1 + growth)
        interest = min(5, 1 + today)
        return (True, score, interest)

    # If yesterday had more than two days ago (recent growth)
    if yesterday > two_days_ago and yesterday > 0:
        score = min(3, 1 + (yesterday - two_days_ago))
        interest = min(4, 1 + yesterday)
        return (True, score, interest)

    return (False, 0, max(1, today))


def _shift_date(date_str: str, days: int) -> str:
    """Shift a YYYY-MM-DD date by a number of days."""
    dt = datetime.strptime(date_str, "%Y-%m-%d")
    shifted = dt + timedelta(days=days)
    return shifted.strftime("%Y-%m-%d")


def _days_between(earlier: str, later: str) -> int:
    """Return whole days between two YYYY-MM-DD dates."""
    dt_earlier = datetime.strptime(earlier, "%Y-%m-%d")
    dt_later = datetime.strptime(later, "%Y-%m-%d")
    return (dt_later - dt_earlier).days


def _has_table(db_path: str | Path, table_name: str) -> bool:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,),
        ).fetchone()
    return row is not None
