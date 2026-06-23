from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from news_from_ai.storage.sqlite import connect


def init_runtime_db(db_path: str | Path) -> None:
    with connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS source_runtime (
                source_id TEXT PRIMARY KEY,
                current_status TEXT NOT NULL DEFAULT 'active',
                last_success_at TEXT,
                last_fail_at TEXT,
                last_error TEXT
            );
            CREATE TABLE IF NOT EXISTS source_run_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_id TEXT NOT NULL,
                run_at TEXT NOT NULL,
                success INTEGER NOT NULL,
                crawled_count INTEGER DEFAULT 0,
                error TEXT,
                FOREIGN KEY (source_id) REFERENCES source_runtime(source_id)
            );
            CREATE INDEX IF NOT EXISTS idx_run_logs_source
                ON source_run_logs(source_id, run_at);
            """
        )


def record_source_run(
    db_path: str | Path,
    source_id: str,
    success: bool,
    crawled_count: int = 0,
    error: str | None = None,
) -> None:
    init_runtime_db(db_path)
    now = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO source_runtime (source_id, current_status)
            VALUES (?, 'active')
            ON CONFLICT(source_id) DO NOTHING
            """,
            (source_id,),
        )
        if success:
            conn.execute(
                """
                UPDATE source_runtime
                SET last_success_at = ?, last_error = NULL
                WHERE source_id = ?
                """,
                (now, source_id),
            )
        else:
            conn.execute(
                """
                UPDATE source_runtime
                SET last_fail_at = ?, last_error = ?
                WHERE source_id = ?
                """,
                (now, error, source_id),
            )
        conn.execute(
            """
            INSERT INTO source_run_logs (source_id, run_at, success, crawled_count, error)
            VALUES (?, ?, ?, ?, ?)
            """,
            (source_id, now, 1 if success else 0, crawled_count, error),
        )
        conn.commit()
