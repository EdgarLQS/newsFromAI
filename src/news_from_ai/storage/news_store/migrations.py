"""Schema migration definitions for news_store.

Each migration is a callable(conn) that applies one version's changes.
Migrations are applied in order; the schema_migrations table tracks
which versions have been applied.
"""
from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

# ─── Individual migrations ──────────────────────────────────

MIGRATIONS: list[dict[str, Any]] = []


def _migration(version: int) -> Any:
    """Decorator to register a migration function."""
    def decorator(fn: Any) -> Any:
        MIGRATIONS.append({"version": version, "apply": fn})
        return fn
    return decorator


@_migration(1)
def migration_001(conn: Any) -> None:
    """Create all initial tables."""
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS sources (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            type TEXT NOT NULL DEFAULT '',
            tier TEXT NOT NULL DEFAULT 'secondary',
            lang TEXT NOT NULL DEFAULT 'en',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS collection_runs (
            id TEXT PRIMARY KEY,
            date TEXT NOT NULL,
            started_at TEXT NOT NULL DEFAULT '',
            completed_at TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'running'
        );

        CREATE TABLE IF NOT EXISTS collection_source_results (
            run_id TEXT NOT NULL REFERENCES collection_runs(id),
            source_id TEXT NOT NULL REFERENCES sources(id),
            item_count INTEGER NOT NULL DEFAULT 0,
            error TEXT NOT NULL DEFAULT '',
            started_at TEXT NOT NULL DEFAULT '',
            completed_at TEXT NOT NULL DEFAULT '',
            UNIQUE(run_id, source_id)
        );

        CREATE TABLE IF NOT EXISTS news_items (
            id TEXT PRIMARY KEY,
            dedup_key TEXT NOT NULL UNIQUE,
            source_id TEXT NOT NULL,
            source_name TEXT NOT NULL DEFAULT '',
            source_type TEXT NOT NULL DEFAULT '',
            source_tier TEXT NOT NULL DEFAULT 'secondary',
            lang TEXT NOT NULL DEFAULT 'en',
            title TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL DEFAULT '',
            summary TEXT NOT NULL DEFAULT '',
            published_at TEXT NOT NULL DEFAULT '',
            crawled_at TEXT NOT NULL DEFAULT '',
            authors TEXT NOT NULL DEFAULT '[]',
            tags TEXT NOT NULL DEFAULT '[]',
            content_text TEXT NOT NULL DEFAULT '',
            external_links TEXT NOT NULL DEFAULT '[]',
            image_candidates TEXT NOT NULL DEFAULT '[]',
            source_rank INTEGER,
            source_heat REAL,
            observed_at TEXT NOT NULL DEFAULT '',
            metadata TEXT NOT NULL DEFAULT '{}',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS news_observations (
            run_id TEXT NOT NULL REFERENCES collection_runs(id),
            news_item_id TEXT NOT NULL REFERENCES news_items(id),
            observed_at TEXT NOT NULL DEFAULT '',
            source_rank INTEGER,
            source_heat REAL,
            UNIQUE(run_id, news_item_id)
        );

        CREATE TABLE IF NOT EXISTS story_clusters (
            cluster_id TEXT PRIMARY KEY,
            subject TEXT NOT NULL DEFAULT '',
            first_seen TEXT NOT NULL DEFAULT '',
            last_update TEXT NOT NULL DEFAULT '',
            trend_state TEXT NOT NULL DEFAULT 'steady',
            created_at TEXT NOT NULL DEFAULT '',
            updated_at TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS cluster_members (
            cluster_id TEXT NOT NULL REFERENCES story_clusters(cluster_id),
            news_item_id TEXT NOT NULL REFERENCES news_items(id),
            UNIQUE(cluster_id, news_item_id)
        );

        CREATE TABLE IF NOT EXISTS daily_integrations (
            business_date TEXT PRIMARY KEY,
            id TEXT GENERATED ALWAYS AS ('integration-' || business_date) STORED,
            status TEXT NOT NULL DEFAULT 'open',
            version INTEGER NOT NULL DEFAULT 1,
            current_snapshot_no INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS integration_items (
            integration_date TEXT NOT NULL REFERENCES daily_integrations(business_date),
            news_item_id TEXT NOT NULL REFERENCES news_items(id),
            decision TEXT NOT NULL DEFAULT 'skipped',
            reason TEXT NOT NULL DEFAULT '',
            tags_feedback TEXT NOT NULL DEFAULT '[]',
            origin TEXT NOT NULL DEFAULT 'selection_workbench',
            decided_at TEXT NOT NULL DEFAULT '',
            UNIQUE(integration_date, news_item_id)
        );

        CREATE TABLE IF NOT EXISTS synthesis_runs (
            integration_date TEXT NOT NULL REFERENCES daily_integrations(business_date),
            source_version INTEGER NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            generation_id TEXT NOT NULL DEFAULT '',
            started_at TEXT NOT NULL DEFAULT '',
            completed_at TEXT NOT NULL DEFAULT '',
            error TEXT NOT NULL DEFAULT '',
            UNIQUE(integration_date, source_version)
        );

        CREATE TABLE IF NOT EXISTS artifact_snapshots (
            integration_date TEXT NOT NULL REFERENCES daily_integrations(business_date),
            snapshot_no INTEGER NOT NULL,
            source_version INTEGER NOT NULL DEFAULT 0,
            json_path TEXT NOT NULL DEFAULT '',
            sha256 TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT '',
            UNIQUE(integration_date, snapshot_no)
        );

        CREATE TABLE IF NOT EXISTS legacy_imports (
            source_path TEXT PRIMARY KEY,
            sha256 TEXT NOT NULL DEFAULT '',
            date TEXT NOT NULL DEFAULT '',
            imported_at TEXT NOT NULL DEFAULT ''
        );

        CREATE INDEX IF NOT EXISTS idx_news_items_dedup ON news_items(dedup_key);
        CREATE INDEX IF NOT EXISTS idx_news_items_source ON news_items(source_id);
        CREATE INDEX IF NOT EXISTS idx_news_observations_item ON news_observations(news_item_id);
        CREATE INDEX IF NOT EXISTS idx_cluster_members_item ON cluster_members(news_item_id);
        CREATE INDEX IF NOT EXISTS idx_integration_items_integration
            ON integration_items(integration_date);
        CREATE INDEX IF NOT EXISTS idx_synthesis_runs_integration
            ON synthesis_runs(integration_date);
    """)


# ─── Migration runner ───────────────────────────────────────


def get_applied_versions(conn: Any) -> set[int]:
    """Return the set of already-applied migration version numbers."""
    try:
        rows = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        return {row["version"] for row in rows}
    except Exception:
        return set()


def run_migrations(conn: Any) -> None:
    """Apply all pending migrations in order.

    Safe to call multiple times – already-applied versions are skipped.
    Enables WAL, foreign keys, and busy timeout.
    """
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")

    # Ensure schema_migrations table exists for tracking
    conn.execute("""
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
    """)

    applied = get_applied_versions(conn)

    for migration in MIGRATIONS:
        ver = migration["version"]
        if ver in applied:
            continue
        logger.info("Applying schema migration v%d", ver)
        migration["apply"](conn)
        conn.execute(
            "INSERT OR IGNORE INTO schema_migrations (version) VALUES (?)",
            (ver,),
        )
        conn.commit()

    latest = max(m["version"] for m in MIGRATIONS)
    logger.info("All schema migrations applied (latest: v%d)", latest)