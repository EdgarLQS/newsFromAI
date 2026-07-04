"""SQLite-based translation cache for LLM results and daily quota tracking."""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path

from news_from_ai.storage.sqlite import connect


def compute_cache_key(model: str, title: str, summary: str) -> str:
    """Compute cache key from model, title, and first 100 chars of summary."""
    key_str = f"{model}:{title}:{summary[:100]}"
    return hashlib.sha256(key_str.encode()).hexdigest()[:16]


class TranslationCache:
    """SQLite cache for translation results."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        """Initialize cache table."""
        with connect(self.db_path) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS translation_cache (
                    cache_key TEXT PRIMARY KEY,
                    model TEXT NOT NULL,
                    title TEXT NOT NULL,
                    display_title TEXT NOT NULL,
                    display_summary TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_cache_created ON translation_cache(created_at);
                """
            )

    def get(self, cache_key: str) -> dict[str, str] | None:
        """Get cached translation result."""
        with connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT display_title, display_summary FROM translation_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if row:
                return {
                    "display_title": row["display_title"],
                    "display_summary": row["display_summary"],
                }
            return None

    def set(
        self,
        cache_key: str,
        model: str,
        title: str,
        display_title: str,
        display_summary: str,
    ) -> None:
        """Store translation result in cache."""
        with connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO translation_cache
                (cache_key, model, title, display_title, display_summary, created_at)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (cache_key, model, title, display_title, display_summary),
            )

    def cleanup_expired(self, ttl_days: int) -> int:
        """Remove cache entries older than ttl_days. Returns number of deleted entries."""
        with connect(self.db_path) as conn:
            result = conn.execute(
                "DELETE FROM translation_cache WHERE created_at < datetime('now', ?)",
                (f"-{ttl_days} days",),
            )
            return result.rowcount

    def clear_all(self) -> int:
        """Remove all cache entries. Returns number of deleted entries."""
        with connect(self.db_path) as conn:
            result = conn.execute("DELETE FROM translation_cache")
            return result.rowcount


class TranslationQuota:
    """Persistent daily API call quota tracker.

    Uses the same SQLite DB as TranslationCache so it survives process restarts,
    force-runs, and CLI re-runs. Counts are keyed by date string (YYYY-MM-DD),
    making daily_limit a true per-day quota regardless of how many times the
    pipeline is re-executed.
    """

    def __init__(self, db_path: str | Path, daily_limit: int) -> None:
        self.db_path = Path(db_path)
        self.daily_limit = daily_limit
        self._today = datetime.now().strftime("%Y-%m-%d")
        self._init_db()

    def _init_db(self) -> None:
        with connect(self.db_path) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS translation_quota (
                    date TEXT NOT NULL,
                    count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (date)
                );
                """
            )

    @property
    def today_calls(self) -> int:
        """Number of API calls already made today."""
        with connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT count FROM translation_quota WHERE date = ?",
                (self._today,),
            ).fetchone()
            return row["count"] if row else 0

    @property
    def remaining(self) -> int:
        """Remaining API calls today."""
        return self.daily_limit - self.today_calls

    def record_call(self, count: int = 1) -> None:
        """Record API call(s) for today. Multi-step increments."""
        with connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO translation_quota (date, count) VALUES (?, ?)
                ON CONFLICT(date) DO UPDATE SET count = count + ?
                """,
                (self._today, count, count),
            )

    def try_reserve(self, count: int = 1) -> bool:
        """Atomically reserve count API calls within daily_limit.

        Uses a conditional UPDATE to ensure the quota is not exceeded
        even under concurrent access (multiple processes or threads).
        Returns True if the reservation succeeded (budget available),
        False if the quota is exhausted.
        """
        with connect(self.db_path) as conn:
            # Ensure a row exists for today
            conn.execute(
                "INSERT OR IGNORE INTO translation_quota (date, count) VALUES (?, 0)",
                (self._today,),
            )
            # Atomically increment only if still within daily_limit
            cursor = conn.execute(
                "UPDATE translation_quota SET count = count + ? "
                "WHERE date = ? AND count + ? <= ?",
                (count, self._today, count, self.daily_limit),
            )
            return cursor.rowcount > 0


def cleanup_expired_cache(db_path: str | Path, ttl_days: int) -> int:
    """Convenience function to cleanup expired cache entries."""
    cache = TranslationCache(db_path)
    return cache.cleanup_expired(ttl_days)
