"""Tests for v0.26 cross-day trend detection."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from news_from_ai.curation.clusters import assign_cluster
from news_from_ai.curation.deduper import GroupedRaw
from news_from_ai.models.raw import RawItem
from news_from_ai.serve.api.trend import _handle_get_trend
from news_from_ai.storage.paths import DatePaths
from news_from_ai.storage.sqlite import connect
from news_from_ai.trend.compute import compute_trend_index
from news_from_ai.trend.schema import (
    TREND_COOLING,
    TREND_EMERGING,
    TREND_RISING,
    TREND_STEADY,
    TrendEntry,
    TrendIndex,
)


def _setup_cluster_db(
    tmp_path: Path, rows: list[dict[str, Any]]
) -> str:
    """Create a story_clusters.db with test data and return its path."""
    db_path = str(tmp_path / "story_clusters.db")
    with connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS story_clusters (
                cluster_id TEXT PRIMARY KEY,
                subject TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                last_update TEXT NOT NULL,
                total_mentions INTEGER DEFAULT 1,
                status TEXT DEFAULT 'active'
            );
            """
        )
        for row in rows:
            conn.execute(
                """
                INSERT INTO story_clusters
                    (cluster_id, subject, first_seen, last_update, total_mentions)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    row["cluster_id"],
                    row["subject"],
                    row["first_seen"],
                    row["last_update"],
                    row["total_mentions"],
                ),
            )
    return db_path


def _setup_seen_db(
    tmp_path: Path, rows: list[dict[str, Any]]
) -> str:
    """Create a seen_titles.db with test data and return its path."""
    db_path = str(tmp_path / "seen_titles.db")
    with connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS seen_titles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title_hash TEXT NOT NULL,
                title_clean TEXT NOT NULL,
                title_original TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                source_id TEXT,
                source_url TEXT,
                count INTEGER DEFAULT 1,
                cluster_id TEXT
            );
            """
        )
        for row in rows:
            conn.execute(
                """
                INSERT INTO seen_titles
                    (title_hash, title_clean, title_original, first_seen,
                     last_seen, source_id, count, cluster_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row.get("title_hash", "abc"),
                    row.get("title_clean", row.get("subject", "test")),
                    row.get("title_original", row.get("subject", "test")),
                    row["first_seen"],
                    row["last_seen"],
                    row.get("source_id", "test-source"),
                    row.get("count", 1),
                    row["cluster_id"],
                ),
            )
    return db_path


# ─── TrendEntry ─────────────────────────────────────────────


def test_trend_entry_defaults() -> None:
    """TrendEntry creates with sensible defaults."""
    entry = TrendEntry(
        cluster_id="c1",
        subject="Test",
        first_seen="2026-07-01",
        last_update="2026-07-02",
        total_mentions=5,
        source_count=2,
        trend_state=TREND_EMERGING,
        trend_score=0,
        interest_score=3,
    )
    assert entry.cluster_id == "c1"
    assert entry.trend_state == TREND_EMERGING
    assert entry.daily_counts == []


def test_trend_entry_roundtrip() -> None:
    """TrendEntry serializes and deserializes correctly."""
    entry = TrendEntry(
        cluster_id="c1", subject="Test", first_seen="2026-07-01",
        last_update="2026-07-02", total_mentions=5, source_count=2,
        trend_state=TREND_RISING, trend_score=3, interest_score=4,
        daily_counts=[{"day": "2026-07-02", "mentions": 3}],
    )
    data = entry.to_dict()
    restored = TrendEntry.from_dict(data)
    assert restored.cluster_id == "c1"
    assert restored.trend_state == TREND_RISING
    assert restored.trend_score == 3
    assert restored.daily_counts == [{"day": "2026-07-02", "mentions": 3}]


# ─── TrendIndex ─────────────────────────────────────────────


def test_trend_index_empty() -> None:
    """Empty trend index has zero counts."""
    idx = TrendIndex(date="2026-07-02", generated_at="2026-07-02T12:00:00Z")
    assert idx.summary["total"] == 0
    assert idx.clusters == []


def test_trend_index_roundtrip() -> None:
    """TrendIndex serializes and deserializes correctly."""
    idx = TrendIndex(
        date="2026-07-02",
        generated_at="2026-07-02T12:00:00Z",
        clusters=[
            TrendEntry(
                "c1", "Test", "2026-07-01", "2026-07-02",
                5, 2, TREND_EMERGING, 0, 3,
            ),
        ],
    )
    data = idx.to_dict()
    restored = TrendIndex.from_dict(data)
    assert restored.date == "2026-07-02"
    assert len(restored.clusters) == 1
    assert restored.clusters[0].cluster_id == "c1"


# ─── Trend State Detection ──────────────────────────────────


def _c_row(
    cluster_id: str, subject: str, first: str, last: str, mentions: int
) -> dict[str, Any]:
    return {
        "cluster_id": cluster_id,
        "subject": subject,
        "first_seen": first,
        "last_update": last,
        "total_mentions": mentions,
    }


def _s_row(
    cluster_id: str, first: str, last: str, count: int,
    source_id: str = "hn", subject: str = "",
) -> dict[str, Any]:
    return {
        "cluster_id": cluster_id,
        "first_seen": first,
        "last_seen": last,
        "count": count,
        "source_id": source_id,
        "subject": subject,
    }


def _raw_item(source_id: str, source_name: str, title: str, url: str) -> RawItem:
    return RawItem(
        source_id=source_id,
        source_name=source_name,
        source_type="rss",
        source_tier="primary",
        lang="en",
        title=title,
        url=url,
        summary=title,
        published_at=None,
        crawled_at="2026-07-02T08:00:00Z",
    )


def test_emerging_cluster(tmp_path: Path) -> None:
    """A cluster first seen today is marked emerging."""
    clusters_db = _setup_cluster_db(tmp_path, [
        _c_row("c1", "New AI Model", "2026-07-02", "2026-07-02", 1),
    ])
    seen_db = _setup_seen_db(tmp_path, [
        _s_row("c1", "2026-07-02", "2026-07-02", 1, "hn"),
    ])
    idx = compute_trend_index("2026-07-02", clusters_db, seen_db)
    assert len(idx.clusters) == 1
    assert idx.clusters[0].trend_state == TREND_EMERGING
    assert idx.summary["emerging"] == 1


def test_rising_cluster(tmp_path: Path) -> None:
    """A cluster with increasing mentions across days is marked rising."""
    clusters_db = _setup_cluster_db(tmp_path, [
        _c_row("c2", "Growing Story", "2026-06-30", "2026-07-02", 10),
    ])
    seen_db = _setup_seen_db(tmp_path, [
        _s_row("c2", "2026-06-30", "2026-07-02", 6, "hn"),
        _s_row("c2", "2026-07-01", "2026-07-01", 3, "techcrunch"),
        _s_row("c2", "2026-06-30", "2026-06-30", 1, "verge"),
    ])
    idx = compute_trend_index("2026-07-02", clusters_db, seen_db)
    rising = [c for c in idx.clusters if c.trend_state == TREND_RISING]
    assert len(rising) == 1
    assert rising[0].cluster_id == "c2"


def test_steady_cluster(tmp_path: Path) -> None:
    """A cluster with stable daily mentions is marked steady."""
    clusters_db = _setup_cluster_db(tmp_path, [
        _c_row("c3", "Steady Topic", "2026-06-28", "2026-07-02", 8),
    ])
    seen_db = _setup_seen_db(tmp_path, [
        _s_row("c3", "2026-07-02", "2026-07-02", 2, "hn"),
        _s_row("c3", "2026-07-01", "2026-07-01", 3, "techcrunch"),
        _s_row("c3", "2026-06-30", "2026-06-30", 3, "verge"),
    ])
    idx = compute_trend_index("2026-07-02", clusters_db, seen_db)
    steady = [c for c in idx.clusters if c.trend_state == TREND_STEADY]
    assert len(steady) >= 1


def test_cooling_cluster(tmp_path: Path) -> None:
    """A cluster last updated 3+ days ago is marked cooling."""
    clusters_db = _setup_cluster_db(tmp_path, [
        _c_row("c4", "Old News", "2026-06-25", "2026-06-28", 15),
    ])
    seen_db = _setup_seen_db(tmp_path, [
        _s_row("c4", "2026-06-28", "2026-06-28", 5, "hn"),
    ])
    idx = compute_trend_index("2026-07-02", clusters_db, seen_db)
    cooling = [c for c in idx.clusters if c.trend_state == TREND_COOLING]
    assert len(cooling) == 1
    assert cooling[0].trend_score < 0


def test_empty_databases(tmp_path: Path) -> None:
    """No clusters in empty database returns empty index."""
    clusters_db = _setup_cluster_db(tmp_path, [])
    seen_db = _setup_seen_db(tmp_path, [])
    idx = compute_trend_index("2026-07-02", clusters_db, seen_db)
    assert len(idx.clusters) == 0
    assert idx.summary["total"] == 0


def test_summary_counts_match(tmp_path: Path) -> None:
    """Summary counts reflect actual cluster states."""
    clusters_db = _setup_cluster_db(tmp_path, [
        _c_row("c1", "New", "2026-07-02", "2026-07-02", 1),
        _c_row("c2", "Old", "2026-06-25", "2026-06-28", 5),
    ])
    seen_db = _setup_seen_db(tmp_path, [
        _s_row("c1", "2026-07-02", "2026-07-02", 1, "hn"),
        _s_row("c2", "2026-06-28", "2026-06-28", 5, "hn"),
    ])
    idx = compute_trend_index("2026-07-02", clusters_db, seen_db)
    assert idx.summary["total"] == 2
    assert idx.summary["emerging"] + idx.summary["cooling"] == 2


def test_cluster_source_count(tmp_path: Path) -> None:
    """Cluster source count reflects distinct sources."""
    clusters_db = _setup_cluster_db(tmp_path, [
        _c_row("c5", "Multi Source", "2026-07-01", "2026-07-02", 3),
    ])
    seen_db = _setup_seen_db(tmp_path, [
        _s_row("c5", "2026-07-02", "2026-07-02", 1, "source-a"),
        _s_row("c5", "2026-07-02", "2026-07-02", 1, "source-b"),
        _s_row("c5", "2026-07-01", "2026-07-01", 1, "source-a"),
    ])
    idx = compute_trend_index("2026-07-02", clusters_db, seen_db)
    assert len(idx.clusters) == 1
    assert idx.clusters[0].source_count == 2  # source-a and source-b


def test_assign_cluster_preserves_daily_history(tmp_path: Path) -> None:
    seen_db = str(tmp_path / "seen_titles.db")
    clusters_db = str(tmp_path / "story_clusters.db")
    first = _raw_item("hn", "Hacker News", "OpenAI launches GPT-5", "https://example.com/1")
    second = _raw_item(
        "techcrunch",
        "TechCrunch",
        "OpenAI launches GPT-5",
        "https://example.com/2",
    )
    group_day_one = GroupedRaw(
        primary=first,
        items=[first],
        normalized_title="openai launches gpt 5",
        title_hash=123,
    )
    group_day_two = GroupedRaw(
        primary=second,
        items=[second],
        normalized_title="openai launches gpt 5",
        title_hash=123,
    )

    assign_cluster(group_day_one, "2026-07-01", seen_db, clusters_db)
    assign_cluster(group_day_two, "2026-07-02", seen_db, clusters_db)

    idx = compute_trend_index("2026-07-02", clusters_db, seen_db)

    assert len(idx.clusters) == 1
    entry = idx.clusters[0]
    assert entry.source_count == 2
    assert {row["day"] for row in entry.daily_counts} == {"2026-07-01", "2026-07-02"}


def test_trend_api_returns_trend_index(tmp_path: Path) -> None:
    root = tmp_path / "root"
    out = root / "output" / "2026-07-02"
    out.mkdir(parents=True)
    (out / "trend_index.json").write_text(
        json.dumps(
            {
                "date": "2026-07-02",
                "summary": {
                    "total": 0,
                    "emerging": 0,
                    "rising": 0,
                    "steady": 0,
                    "cooling": 0,
                },
                "clusters": [],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    class Handler:
        def __init__(self, paths: Any) -> None:
            self.paths = paths

    status, payload = _handle_get_trend(Handler(DatePaths(root=root, date="2026-07-02")))

    assert status == 200
    assert payload["date"] == "2026-07-02"
