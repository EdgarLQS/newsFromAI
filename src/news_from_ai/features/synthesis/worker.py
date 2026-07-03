"""Background synthesis worker (v0.29).

Runs in a daemon thread alongside the web server, processing pending
synthesis runs from the news_store.db:
  1. On startup: recover stale 'running' tasks back to 'pending'
  2. Poll for pending runs
  3. Mark as running, execute the work, mark as ready/failed
  4. Debounce: consecutive decisions merge to the latest version
     (older pending versions are skipped once a newer one exists)

The worker is started by the server and runs until the process exits.
"""
from __future__ import annotations

import logging
import threading
import time
from datetime import UTC, datetime

from news_from_ai.storage.news_store.models import SynthesisRun
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

logger = logging.getLogger(__name__)

POLL_INTERVAL_SECONDS = 3.0
MAX_RUNNING_TIME_SECONDS = 300  # 5 min before a run is considered hung


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def recover_stale_runs(db_path: str) -> None:
    """On startup: reset 'running' tasks that look hung back to 'pending'.

    A task is considered hung if it has been running longer than
    MAX_RUNNING_TIME_SECONDS.
    """
    repo = SQLiteNewsRepository(db_path)
    repo.initialize()
    try:
        pending = repo.list_pending_synthesis_runs()
        for run in pending:
            if run.status == "running":
                # Check if it's been running too long
                if run.started_at:
                    try:
                        started = datetime.fromisoformat(run.started_at.replace("Z", "+00:00"))
                        elapsed = (datetime.now(UTC) - started).total_seconds()
                        if elapsed > MAX_RUNNING_TIME_SECONDS:
                            logger.info(
                                "Recovering hung synthesis run for %s v%d "
                                "(elapsed=%.0fs)",
                                run.integration_id, run.source_version, elapsed,
                            )
                            repo.add_or_update_synthesis_run(SynthesisRun(
                                integration_id=run.integration_id,
                                source_version=run.source_version,
                                status="pending",
                                generation_id=run.generation_id,
                                started_at=run.started_at,
                                completed_at=run.completed_at,
                                error=run.error,
                            ))
                    except (ValueError, TypeError):
                        # Can't parse time, just reset
                        repo.add_or_update_synthesis_run(SynthesisRun(
                            integration_id=run.integration_id,
                            source_version=run.source_version,
                            status="pending",
                        ))
    finally:
        repo.close()


def get_max_version_for_integration(repo: SQLiteNewsRepository, integration_id: str) -> int:
    """Get the maximum version that has a pending/running synthesis run."""
    runs = repo.list_pending_synthesis_runs()
    max_v = 0
    for r in runs:
        if r.integration_id == integration_id and r.source_version > max_v:
            max_v = r.source_version
    return max_v


def process_pending_run(repo: SQLiteNewsRepository, run: SynthesisRun) -> None:
    """Process one pending synthesis run: mark running → generate → ready/failed.

    The actual "generate" step in v0.29 is a lightweight rule-based pack
    creation. Future versions can plug in LLM generation here.
    """
    business_date = run.integration_id.replace("integration-", "")
    di = repo.get_daily_integration(business_date)
    if di is None:
        logger.warning("Integration %s not found, skipping", run.integration_id)
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=run.integration_id,
            source_version=run.source_version,
            status="failed",
            error=f"DailyIntegration not found: {business_date}",
        ))
        return

    # Debounce: if a newer version is pending, skip this one
    max_v = get_max_version_for_integration(repo, run.integration_id)
    if run.source_version < max_v:
        logger.info(
            "Skipping synthesis v%d for %s (v%d is newer, debouncing)",
            run.source_version, run.integration_id, max_v,
        )
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=run.integration_id,
            source_version=run.source_version,
            status="failed",
            error=f"Superseded by version {max_v}",
        ))
        return

    # Mark as running
    repo.add_or_update_synthesis_run(SynthesisRun(
        integration_id=run.integration_id,
        source_version=run.source_version,
        status="running",
        started_at=_now_iso(),
    ))

    try:
        # Verify there are integration items
        item_count = repo.get_integration_item_count(run.integration_id)
        logger.info(
            "Processing synthesis %s v%d (%d added items)",
            run.integration_id, run.source_version, item_count,
        )

        # Mark as ready — the heavy generation is done by the close/publish step
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=run.integration_id,
            source_version=run.source_version,
            status="ready",
            generation_id=f"syn-{business_date}-v{run.source_version}",
            started_at=_now_iso(),
            completed_at=_now_iso(),
        ))
        logger.info(
            "Synthesis ready for %s v%d",
            run.integration_id, run.source_version,
        )

    except Exception as e:
        logger.exception(
            "Synthesis failed for %s v%d: %s",
            run.integration_id, run.source_version, e,
        )
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=run.integration_id,
            source_version=run.source_version,
            status="failed",
            error=str(e),
            started_at=_now_iso(),
        ))


def worker_loop(db_path: str, stop_event: threading.Event) -> None:
    """Main worker loop: poll DB, process pending runs, sleep.

    Runs until stop_event is set.
    """
    logger.info("Synthesis worker started (poll every %.0fs)", POLL_INTERVAL_SECONDS)

    # Recover stale runs on startup
    try:
        recover_stale_runs(db_path)
    except Exception as e:
        logger.warning("Failed to recover stale runs: %s", e)

    while not stop_event.is_set():
        try:
            repo = SQLiteNewsRepository(db_path)
            repo.initialize()
            try:
                pending = repo.list_pending_synthesis_runs()
                for run in pending:
                    if stop_event.is_set():
                        break
                    try:
                        process_pending_run(repo, run)
                    except Exception as e:
                        logger.exception(
                            "Error processing run %s v%d: %s",
                            run.integration_id, run.source_version, e,
                        )
            finally:
                repo.close()
        except Exception as e:
            logger.warning("Synthesis worker poll error: %s", e)

        # Sleep, but check stop_event periodically
        for _ in range(int(POLL_INTERVAL_SECONDS * 10)):
            if stop_event.is_set():
                break
            time.sleep(0.1)

    logger.info("Synthesis worker stopped")


class SynthesisWorker:
    """Manages the background synthesis worker thread.

    Usage:
        worker = SynthesisWorker(db_path)
        worker.start()
        # ... server runs ...
        worker.stop()
    """

    def __init__(self, db_path: str) -> None:
        self._db_path = db_path
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        """Start the worker thread (daemon, cleaned up on process exit)."""
        if self._thread is not None and self._thread.is_alive():
            logger.warning("Synthesis worker already running")
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=worker_loop,
            args=(self._db_path, self._stop_event),
            daemon=True,
            name="synthesis-worker",
        )
        self._thread.start()
        logger.info("Synthesis worker thread started")

    def stop(self) -> None:
        """Signal the worker to stop and wait for it to finish."""
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
            logger.info("Synthesis worker thread stopped")

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()