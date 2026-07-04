from __future__ import annotations

from pathlib import Path

from news_from_ai.curation.deduper import GroupedRaw
from news_from_ai.storage.sqlite import connect


def init_cluster_dbs(seen_db: str | Path, clusters_db: str | Path) -> None:
    with connect(seen_db) as conn:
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
                cluster_id TEXT,
                max_rank INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_hash ON seen_titles(title_hash);
            CREATE INDEX IF NOT EXISTS idx_cluster ON seen_titles(cluster_id);
            CREATE TABLE IF NOT EXISTS seen_title_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cluster_id TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                source_id TEXT,
                source_url TEXT,
                mention_count INTEGER DEFAULT 1
            );
            CREATE INDEX IF NOT EXISTS idx_seen_title_events_cluster
                ON seen_title_events(cluster_id);
            CREATE INDEX IF NOT EXISTS idx_seen_title_events_day
                ON seen_title_events(observed_at);
            """
        )
    with connect(clusters_db) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS story_clusters (
                cluster_id TEXT PRIMARY KEY,
                subject TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                last_update TEXT NOT NULL,
                total_mentions INTEGER DEFAULT 1,
                status TEXT DEFAULT 'active',
                latest_summary TEXT,
                related_keywords TEXT,
                parent_cluster_id TEXT,
                split_reason TEXT
            );
            CREATE TABLE IF NOT EXISTS cluster_members (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                cluster_id TEXT NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                source_id TEXT,
                published_at TEXT,
                entry_type TEXT DEFAULT 'report',
                FOREIGN KEY (cluster_id) REFERENCES story_clusters(cluster_id)
            );
            CREATE TABLE IF NOT EXISTS cluster_overrides (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_title TEXT NOT NULL,
                old_cluster_id TEXT NOT NULL,
                new_cluster_id TEXT NOT NULL,
                reason TEXT,
                applied_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            """
        )


def assign_cluster(
    group: GroupedRaw,
    run_date: str,
    seen_db: str | Path,
    clusters_db: str | Path,
) -> tuple[str, str, str, int]:
    init_cluster_dbs(seen_db, clusters_db)
    title_hash = str(group.title_hash)
    with connect(seen_db) as seen:
        existing = seen.execute(
            """
            SELECT id, cluster_id, first_seen, last_seen, count
            FROM seen_titles
            WHERE title_clean = ? OR title_hash = ?
            ORDER BY last_seen DESC
            LIMIT 1
            """,
            (group.normalized_title, title_hash),
        ).fetchone()
        if existing:
            cluster_id = existing["cluster_id"]
            first_seen = existing["first_seen"]
            repeat_count = int(existing["count"])
            event_status = "repeated" if existing["last_seen"] == run_date else "ongoing_update"
            seen.execute(
                """
                UPDATE seen_titles
                SET last_seen = ?, count = count + ?, source_id = ?, source_url = ?
                WHERE id = ?
                """,
                (
                    run_date,
                    len(group.items),
                    group.primary.source_id,
                    group.primary.url,
                    existing["id"],
                ),
            )
        else:
            cluster_id = f"cluster-{run_date}-{abs(group.title_hash):x}"
            first_seen = run_date
            repeat_count = max(len(group.items) - 1, 0)
            event_status = "new_event"
            seen.execute(
                """
                INSERT INTO seen_titles (
                    title_hash, title_clean, title_original, first_seen, last_seen,
                    source_id, source_url, count, cluster_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    title_hash,
                    group.normalized_title,
                    group.primary.title,
                    run_date,
                    run_date,
                    group.primary.source_id,
                    group.primary.url,
                    len(group.items),
                    cluster_id,
                ),
            )
        seen.execute(
            """
            INSERT INTO seen_title_events (
                cluster_id, observed_at, source_id, source_url, mention_count
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                cluster_id,
                run_date,
                group.primary.source_id,
                group.primary.url,
                len(group.items),
            ),
        )
        seen.commit()

    with connect(clusters_db) as clusters:
        clusters.execute(
            """
            INSERT INTO story_clusters (
                cluster_id, subject, first_seen, last_update, total_mentions,
                latest_summary, related_keywords
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(cluster_id) DO UPDATE SET
                last_update = excluded.last_update,
                total_mentions = total_mentions + excluded.total_mentions,
                latest_summary = excluded.latest_summary
            """,
            (
                cluster_id,
                group.primary.title,
                first_seen,
                run_date,
                len(group.items),
                group.primary.summary,
                group.normalized_title,
            ),
        )
        entry_type = "update" if event_status == "ongoing_update" else "report"
        for item in group.items:
            clusters.execute(
                """
                INSERT INTO cluster_members (
                    cluster_id, title, url, source_id, published_at, entry_type
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (cluster_id, item.title, item.url, item.source_id, item.published_at, entry_type),
            )
        clusters.commit()
    return cluster_id, first_seen, event_status, repeat_count
