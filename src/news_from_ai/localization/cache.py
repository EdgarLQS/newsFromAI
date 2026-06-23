"""SQLite-based translation cache for LLM results."""

from __future__ import annotations

import hashlib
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


def cleanup_expired_cache(db_path: str | Path, ttl_days: int) -> int:
    """Convenience function to cleanup expired cache entries."""
    cache = TranslationCache(db_path)
    return cache.cleanup_expired(ttl_days)
