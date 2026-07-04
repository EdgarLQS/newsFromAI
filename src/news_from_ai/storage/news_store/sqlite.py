"""SQLite implementation of NewsRepository.

All SQLite-specific code (WAL, busy_timeout, SQL placeholders, etc.)
lives here and only here. Business code depends on the repository protocol.
"""
from __future__ import annotations

import json
import logging
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.storage.news_store.migrations import run_migrations
from news_from_ai.storage.news_store.models import (
    ArtifactSnapshot,
    ClusterMember,
    CollectionRun,
    CollectionSourceResult,
    DailyIntegration,
    IntegrationItem,
    LegacyImport,
    NewsItem,
    NewsObservation,
    Source,
    StoryCluster,
    SynthesisRun,
)
from news_from_ai.storage.news_store.repository import (
    NewsRepository,
    NewsRepositoryError,
    NotFoundError,
    VersionConflictError,
)

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _gen_id() -> str:
    return uuid.uuid4().hex[:16]


def _json_dumps(val: Any) -> str:
    return json.dumps(val, ensure_ascii=False)


def _json_loads(val: str | None, default: Any = None) -> Any:
    if val is None or val == "":
        return default if default is not None else []
    try:
        return json.loads(val)
    except (json.JSONDecodeError, TypeError, ValueError):
        return default if default is not None else []


class SQLiteNewsRepository(NewsRepository):
    """SQLite-backed news repository.

    Args:
        db_path: Path to SQLite file, or ":memory:" for testing.
    """

    def __init__(self, db_path: str | Path, *, read_only: bool = False) -> None:
        self._db_path = str(db_path)
        self._read_only = read_only
        self._conn: sqlite3.Connection | None = None
        self._in_transaction = False

    def _ensure_conn(self) -> sqlite3.Connection:
        if self._conn is None:
            if self._read_only:
                uri = f"{Path(self._db_path).resolve().as_uri()}?mode=ro"
                self._conn = sqlite3.connect(uri, uri=True)
            else:
                self._conn = sqlite3.connect(self._db_path)
            self._conn.row_factory = sqlite3.Row
            # Always enable foreign keys — connection-scoped PRAGMA
            self._conn.execute("PRAGMA foreign_keys=ON")
        return self._conn

    # ─── Lifecycle ───────────────────────────────────────────

    def initialize(self) -> None:
        conn = self._ensure_conn()
        if self._read_only:
            conn.execute("PRAGMA query_only=ON")
            return
        run_migrations(conn)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    @contextmanager
    def transaction(self) -> Any:
        if self._in_transaction:
            raise NewsRepositoryError("Nested transactions are not supported")
        conn = self._ensure_conn()
        conn.execute("BEGIN IMMEDIATE")
        self._in_transaction = True
        try:
            yield
        except BaseException:
            conn.rollback()
            raise
        else:
            conn.commit()
        finally:
            self._in_transaction = False

    # ─── Internal helpers ────────────────────────────────────

    def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        conn = self._ensure_conn()
        try:
            conn.execute(sql, params)
        except sqlite3.IntegrityError as e:
            raise NewsRepositoryError(str(e)) from e

    def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        conn = self._ensure_conn()
        row = conn.execute(sql, params).fetchone()
        if row is None:
            return None
        return dict(row)

    def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        conn = self._ensure_conn()
        rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def _commit(self) -> None:
        if not self._in_transaction:
            self._ensure_conn().commit()

    # ─── Sources ─────────────────────────────────────────────

    def add_source(self, source: Source) -> Source:
        self._execute(
            """INSERT INTO sources (id, name, type, tier, lang, enabled, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (source.id, source.name, source.type, source.tier,
             source.lang, 1 if source.enabled else 0,
             source.created_at or _now_iso(),
             source.updated_at or _now_iso()),
        )
        self._commit()
        return source

    def get_source(self, source_id: str) -> Source | None:
        row = self._fetchone("SELECT * FROM sources WHERE id = ?", (source_id,))
        if row is None:
            return None
        return Source.from_dict({
            "id": row["id"],
            "name": row["name"],
            "type": row["type"],
            "tier": row["tier"],
            "lang": row["lang"],
            "enabled": bool(row["enabled"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        })

    def list_sources(self) -> list[Source]:
        rows = self._fetchall("SELECT * FROM sources ORDER BY id")
        return [Source.from_dict(r) for r in rows]

    # ─── Collection Runs ─────────────────────────────────────

    def add_collection_run(self, run: CollectionRun) -> CollectionRun:
        run_id = run.id or _gen_id()
        self._execute(
            """INSERT INTO collection_runs (id, date, started_at, completed_at, status)
               VALUES (?, ?, ?, ?, ?)""",
            (run_id, run.date, run.started_at, run.completed_at, run.status),
        )
        self._commit()
        return run.with_id(run_id)

    def update_collection_run(self, run: CollectionRun) -> None:
        self._execute(
            """UPDATE collection_runs SET completed_at=?, status=? WHERE id=?""",
            (run.completed_at, run.status, run.id),
        )
        self._commit()

    def add_collection_source_result(self, result: CollectionSourceResult) -> None:
        self._execute(
            """INSERT INTO collection_source_results
                   (run_id, source_id, item_count, error, started_at, completed_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (result.run_id, result.source_id, result.item_count,
             result.error, result.started_at, result.completed_at),
        )
        self._commit()

    # ─── News Items ──────────────────────────────────────────

    def add_news_item(self, item: NewsItem) -> NewsItem:
        item_id = item.id or _gen_id()
        created = item.created_at or _now_iso()
        try:
            self._execute(
                """INSERT INTO news_items
                       (id, dedup_key, source_id, source_name, source_type, source_tier,
                        lang, title, url, summary, published_at, crawled_at,
                        authors, tags, content_text, external_links, image_candidates,
                        source_rank, source_heat, observed_at, metadata, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    item_id, item.dedup_key,
                    item.source_id, item.source_name, item.source_type, item.source_tier,
                    item.lang, item.title, item.url, item.summary,
                    item.published_at, item.crawled_at,
                    _json_dumps(item.authors), _json_dumps(item.tags),
                    item.content_text, _json_dumps(item.external_links),
                    _json_dumps(item.image_candidates),
                    item.source_rank, item.source_heat, item.observed_at,
                    _json_dumps(item.metadata), created,
                ),
            )
        except sqlite3.IntegrityError as e:
            raise NewsRepositoryError(f"Duplicate dedup_key: {item.dedup_key}") from e
        self._commit()
        return item.with_id(item_id)

    def get_news_item(self, item_id: str) -> NewsItem | None:
        row = self._fetchone("SELECT * FROM news_items WHERE id = ?", (item_id,))
        if row is None:
            return None
        return self._row_to_news_item(row)

    def find_news_item_by_dedup_key(self, dedup_key: str) -> NewsItem | None:
        row = self._fetchone(
            "SELECT * FROM news_items WHERE dedup_key = ?", (dedup_key,)
        )
        if row is None:
            return None
        return self._row_to_news_item(row)

    def update_news_item_metadata(
        self, item_id: str, metadata: dict[str, Any],
    ) -> NewsItem:
        if self.get_news_item(item_id) is None:
            raise NotFoundError(f"News item not found: {item_id}")
        self._execute(
            "UPDATE news_items SET metadata = ? WHERE id = ?",
            (_json_dumps(metadata), item_id),
        )
        self._commit()
        updated = self.get_news_item(item_id)
        if updated is None:
            raise NotFoundError(f"News item not found after update: {item_id}")
        return updated

    def list_news_items_by_source(self, source_id: str) -> list[NewsItem]:
        rows = self._fetchall(
            "SELECT * FROM news_items WHERE source_id = ? ORDER BY crawled_at DESC",
            (source_id,),
        )
        return [self._row_to_news_item(r) for r in rows]

    def list_news_items_by_date(self, date: str) -> list[NewsItem]:
        rows = self._fetchall(
            "SELECT * FROM news_items WHERE published_at LIKE ? ORDER BY crawled_at DESC",
            (f"{date}%",),
        )
        return [self._row_to_news_item(r) for r in rows]

    @staticmethod
    def _row_to_news_item(row: dict[str, Any]) -> NewsItem:
        return NewsItem(
            id=row["id"],
            dedup_key=row["dedup_key"],
            source_id=row["source_id"],
            source_name=row["source_name"],
            source_type=row["source_type"],
            source_tier=row["source_tier"],
            lang=row["lang"],
            title=row["title"],
            url=row["url"],
            summary=row["summary"],
            published_at=row["published_at"],
            crawled_at=row["crawled_at"],
            authors=_json_loads(row.get("authors"), []),
            tags=_json_loads(row.get("tags"), []),
            content_text=row.get("content_text", ""),
            external_links=_json_loads(row.get("external_links"), []),
            image_candidates=_json_loads(row.get("image_candidates"), []),
            source_rank=row.get("source_rank"),
            source_heat=row.get("source_heat"),
            observed_at=row.get("observed_at", ""),
            metadata=_json_loads(row.get("metadata"), {}),
            created_at=row.get("created_at", ""),
        )

    # ─── Observations ────────────────────────────────────────

    def add_news_observation(self, observation: NewsObservation) -> None:
        try:
            self._execute(
                """INSERT INTO news_observations
                       (run_id, news_item_id, observed_at, source_rank, source_heat)
                   VALUES (?, ?, ?, ?, ?)""",
                (observation.run_id, observation.news_item_id,
                 observation.observed_at, observation.source_rank,
                 observation.source_heat),
            )
        except sqlite3.IntegrityError as e:
            raise NewsRepositoryError(
                f"Duplicate observation (run_id={observation.run_id}, "
                f"news_item_id={observation.news_item_id})"
            ) from e
        self._commit()

    def list_observations_by_run(self, run_id: str) -> list[NewsObservation]:
        rows = self._fetchall(
            "SELECT * FROM news_observations WHERE run_id = ? ORDER BY observed_at",
            (run_id,),
        )
        return [
            NewsObservation(
                run_id=r["run_id"],
                news_item_id=r["news_item_id"],
                observed_at=r["observed_at"],
                source_rank=r.get("source_rank"),
                source_heat=r.get("source_heat"),
            )
            for r in rows
        ]

    # ─── Story Clusters ──────────────────────────────────────

    def add_story_cluster(self, cluster: StoryCluster) -> None:
        try:
            self._execute(
                """INSERT INTO story_clusters
                       (cluster_id, subject, first_seen, last_update,
                        trend_state, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (cluster.cluster_id, cluster.subject, cluster.first_seen,
                 cluster.last_update, cluster.trend_state,
                 cluster.created_at or _now_iso(),
                 cluster.updated_at or _now_iso()),
            )
        except sqlite3.IntegrityError as e:
            raise NewsRepositoryError(
                f"Duplicate cluster_id: {cluster.cluster_id}"
            ) from e
        self._commit()

    def get_story_cluster(self, cluster_id: str) -> StoryCluster | None:
        row = self._fetchone(
            "SELECT * FROM story_clusters WHERE cluster_id = ?", (cluster_id,)
        )
        if row is None:
            return None
        return StoryCluster(
            cluster_id=row["cluster_id"],
            subject=row["subject"],
            first_seen=row["first_seen"],
            last_update=row["last_update"],
            trend_state=row["trend_state"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def update_story_cluster(self, cluster: StoryCluster) -> None:
        self._execute(
            """UPDATE story_clusters SET subject=?, first_seen=?, last_update=?,
                   trend_state=?, updated_at=?
               WHERE cluster_id=?""",
            (cluster.subject, cluster.first_seen, cluster.last_update,
             cluster.trend_state, _now_iso(), cluster.cluster_id),
        )
        self._commit()

    def list_story_clusters(self) -> list[StoryCluster]:
        rows = self._fetchall("SELECT * FROM story_clusters ORDER BY first_seen DESC")
        return [
            StoryCluster(
                cluster_id=r["cluster_id"],
                subject=r["subject"],
                first_seen=r["first_seen"],
                last_update=r["last_update"],
                trend_state=r["trend_state"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def add_cluster_member(self, member: ClusterMember) -> None:
        try:
            self._execute(
                """INSERT INTO cluster_members (cluster_id, news_item_id) VALUES (?, ?)""",
                (member.cluster_id, member.news_item_id),
            )
        except sqlite3.IntegrityError as e:
            raise NewsRepositoryError(
                f"Duplicate cluster member: ({member.cluster_id}, {member.news_item_id})"
            ) from e
        self._commit()

    def list_cluster_members(self, cluster_id: str) -> list[ClusterMember]:
        rows = self._fetchall(
            "SELECT * FROM cluster_members WHERE cluster_id = ?",
            (cluster_id,),
        )
        return [
            ClusterMember(cluster_id=r["cluster_id"], news_item_id=r["news_item_id"])
            for r in rows
        ]

    # ─── Daily Integrations ──────────────────────────────────

    def add_or_update_daily_integration(
        self, integration: DailyIntegration,
    ) -> DailyIntegration:
        existing = self.get_daily_integration(integration.business_date)
        if existing is None:
            self._execute(
                """INSERT INTO daily_integrations
                       (business_date, status, version, current_snapshot_no)
                   VALUES (?, ?, ?, ?)""",
                (integration.business_date, integration.status,
                 integration.version, integration.current_snapshot_no),
            )
        else:
            new_version = existing.version + 1
            self._execute(
                """UPDATE daily_integrations
                   SET status=?, version=?, current_snapshot_no=?
                   WHERE business_date=?""",
                (integration.status, new_version,
                 integration.current_snapshot_no, integration.business_date),
            )
        self._commit()
        updated = self.get_daily_integration(integration.business_date)
        assert updated is not None
        return updated

    def get_daily_integration(self, business_date: str) -> DailyIntegration | None:
        row = self._fetchone(
            "SELECT * FROM daily_integrations WHERE business_date = ?",
            (business_date,),
        )
        if row is None:
            return None
        return DailyIntegration(
            business_date=row["business_date"],
            status=row["status"],
            version=row["version"],
            current_snapshot_no=row["current_snapshot_no"],
        )

    def list_daily_integrations(self) -> list[DailyIntegration]:
        rows = self._fetchall(
            "SELECT * FROM daily_integrations ORDER BY business_date DESC"
        )
        return [
            DailyIntegration(
                business_date=r["business_date"],
                status=r["status"],
                version=r["version"],
                current_snapshot_no=r["current_snapshot_no"],
            )
            for r in rows
        ]

    def list_open_integrations(self) -> list[DailyIntegration]:
        rows = self._fetchall(
            "SELECT * FROM daily_integrations WHERE status = 'open' ORDER BY business_date"
        )
        return [
            DailyIntegration(
                business_date=r["business_date"],
                status=r["status"],
                version=r["version"],
                current_snapshot_no=r["current_snapshot_no"],
            )
            for r in rows
        ]

    # ─── Integration Items ───────────────────────────────────

    def add_integration_item(self, item: IntegrationItem) -> None:
        # Get the integration's business_date from the id
        business_date = item.integration_id.replace("integration-", "")
        self._execute(
            """INSERT INTO integration_items
                   (integration_date, news_item_id, decision, reason,
                    tags_feedback, origin, decided_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(integration_date, news_item_id) DO UPDATE SET
                   decision=excluded.decision,
                   reason=excluded.reason,
                   tags_feedback=excluded.tags_feedback,
                   origin=excluded.origin,
                   decided_at=excluded.decided_at""",
            (business_date, item.news_item_id, item.decision, item.reason,
             _json_dumps(item.tags_feedback), item.origin,
             item.decided_at or _now_iso()),
        )
        self._commit()

    def list_integration_items(self, integration_id: str) -> list[IntegrationItem]:
        business_date = integration_id.replace("integration-", "")
        rows = self._fetchall(
            "SELECT * FROM integration_items WHERE integration_date = ?",
            (business_date,),
        )
        return [
            IntegrationItem(
                integration_id=integration_id,
                news_item_id=r["news_item_id"],
                decision=r["decision"],
                reason=r["reason"],
                tags_feedback=_json_loads(r.get("tags_feedback"), []),
                origin=r["origin"],
                decided_at=r["decided_at"],
            )
            for r in rows
        ]

    def list_integration_items_with_details(
        self, integration_id: str,
    ) -> list[dict[str, Any]]:
        """List integration items joined with their news_item data."""
        business_date = integration_id.replace("integration-", "")
        rows = self._fetchall(
            """SELECT i.*, n.id as n_id, n.dedup_key, n.source_id, n.source_name,
                      n.source_type, n.source_tier, n.lang, n.title, n.url,
                      n.summary, n.published_at, n.crawled_at, n.tags, n.authors,
                      n.content_text, n.source_rank, n.source_heat, n.metadata,
                      (SELECT cm.cluster_id FROM cluster_members cm
                       WHERE cm.news_item_id=n.id ORDER BY cm.cluster_id LIMIT 1)
                          AS cluster_id,
                      (SELECT sc.subject FROM cluster_members cm
                       JOIN story_clusters sc ON sc.cluster_id=cm.cluster_id
                       WHERE cm.news_item_id=n.id ORDER BY cm.cluster_id LIMIT 1)
                          AS cluster_subject
               FROM integration_items i
               JOIN news_items n ON n.id = i.news_item_id
               WHERE i.integration_date = ?
               ORDER BY i.decided_at DESC""",
            (business_date,),
        )
        result: list[dict[str, Any]] = []
        for r in rows:
            item = IntegrationItem(
                integration_id=integration_id,
                news_item_id=r["news_item_id"],
                decision=r["decision"],
                reason=r["reason"],
                tags_feedback=_json_loads(r.get("tags_feedback"), []),
                origin=r["origin"],
                decided_at=r["decided_at"],
            )
            news = {
                "id": r["n_id"],
                "title": r["title"],
                "source_name": r["source_name"],
                "source_id": r["source_id"],
                "source_type": r["source_type"],
                "source_tier": r["source_tier"],
                "url": r["url"],
                "summary": r["summary"],
                "published_at": r["published_at"],
                "tags": _json_loads(r.get("tags"), []),
                "authors": _json_loads(r.get("authors"), []),
                "cluster_id": r.get("cluster_id"),
                "cluster_subject": r.get("cluster_subject"),
                "metadata": _json_loads(r.get("metadata"), {}),
            }
            result.append({"item": item, "news": news})
        return result

    def get_integration_item_count(self, integration_id: str) -> int:
        business_date = integration_id.replace("integration-", "")
        row = self._fetchone(
            "SELECT COUNT(*) as cnt FROM integration_items"
            " WHERE integration_date = ? AND decision = 'added'",
            (business_date,),
        )
        return row["cnt"] if row else 0

    def update_daily_integration_status(
        self, business_date: str, status: str,
        current_snapshot_no: int | None = None,
    ) -> None:
        if current_snapshot_no is None:
            self._execute(
                "UPDATE daily_integrations SET status=? WHERE business_date=?",
                (status, business_date),
            )
        else:
            self._execute(
                """UPDATE daily_integrations
                   SET status=?, current_snapshot_no=? WHERE business_date=?""",
                (status, current_snapshot_no, business_date),
            )
        self._commit()

    def save_integration_decision(
        self,
        business_date: str,
        news_item_id: str,
        decision: str,
        reason: str = "",
        tags_feedback: list[str] | None = None,
        origin: str = "selection_workbench",
    ) -> tuple[DailyIntegration, int]:
        conn = self._ensure_conn()
        try:
            existing_row = conn.execute(
                """SELECT decision, reason, tags_feedback, origin
                   FROM integration_items
                   WHERE integration_date=? AND news_item_id=?""",
                (business_date, news_item_id),
            ).fetchone()
            if existing_row is not None and existing_row["decision"] == decision:
                count_row = conn.execute(
                    """SELECT COUNT(*) AS count FROM integration_items
                       WHERE integration_date=? AND decision='added'""",
                    (business_date,),
                ).fetchone()
                integration = self.get_daily_integration(f"integration-{business_date}")
                if integration is None:
                    integration = DailyIntegration(
                        business_date=business_date,
                        status="open",
                        version=1,
                        current_snapshot_no=0,
                    )
                return integration, int(count_row["count"])
            conn.execute("BEGIN IMMEDIATE")
            version, snapshot_no = self._advance_integration_version(
                conn, business_date,
            )
            self._upsert_decision(
                conn, business_date, news_item_id, decision,
                reason, tags_feedback or [], origin,
            )
            self._queue_synthesis(conn, business_date, version)
            count_row = conn.execute(
                """SELECT COUNT(*) AS count FROM integration_items
                   WHERE integration_date=? AND decision='added'""",
                (business_date,),
            ).fetchone()
            conn.commit()
        except VersionConflictError:
            conn.rollback()
            raise
        except sqlite3.Error as exc:
            conn.rollback()
            raise NewsRepositoryError(str(exc)) from exc
        integration = DailyIntegration(
            business_date=business_date,
            status="open",
            version=version,
            current_snapshot_no=snapshot_no,
        )
        return integration, int(count_row["count"])

    @staticmethod
    def _advance_integration_version(
        conn: sqlite3.Connection, business_date: str,
    ) -> tuple[int, int]:
        row = conn.execute(
            "SELECT * FROM daily_integrations WHERE business_date=?",
            (business_date,),
        ).fetchone()
        if row is None:
            conn.execute(
                """INSERT INTO daily_integrations
                   (business_date, status, version, current_snapshot_no)
                   VALUES (?, 'open', 1, 0)""",
                (business_date,),
            )
            return 1, 0
        if row["status"] != "open":
            raise VersionConflictError(f"Integration {business_date} is closed")
        version = int(row["version"]) + 1
        conn.execute(
            "UPDATE daily_integrations SET version=? WHERE business_date=?",
            (version, business_date),
        )
        return version, int(row["current_snapshot_no"])

    @staticmethod
    def _upsert_decision(
        conn: sqlite3.Connection,
        business_date: str,
        news_item_id: str,
        decision: str,
        reason: str,
        tags_feedback: list[str],
        origin: str,
    ) -> None:
        conn.execute(
            """INSERT INTO integration_items
               (integration_date, news_item_id, decision, reason,
                tags_feedback, origin, decided_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(integration_date, news_item_id) DO UPDATE SET
                   decision=excluded.decision, reason=excluded.reason,
                   tags_feedback=excluded.tags_feedback, origin=excluded.origin,
                   decided_at=excluded.decided_at""",
            (
                business_date, news_item_id, decision, reason,
                _json_dumps(tags_feedback), origin, _now_iso(),
            ),
        )

    @staticmethod
    def _queue_synthesis(
        conn: sqlite3.Connection, business_date: str, version: int,
    ) -> None:
        conn.execute(
            """INSERT INTO synthesis_runs
               (integration_date, source_version, status)
               VALUES (?, ?, 'pending')
               ON CONFLICT(integration_date, source_version) DO UPDATE SET
                   status='pending', generation_id='', started_at='',
                   completed_at='', error=''""",
            (business_date, version),
        )

    # ─── Synthesis Runs ──────────────────────────────────────

    def add_or_update_synthesis_run(self, run: SynthesisRun) -> None:
        business_date = run.integration_id.replace("integration-", "")
        self._execute(
            """INSERT INTO synthesis_runs
                   (integration_date, source_version, status, generation_id,
                    started_at, completed_at, error)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(integration_date, source_version) DO UPDATE SET
                   status=excluded.status,
                   generation_id=excluded.generation_id,
                   started_at=excluded.started_at,
                   completed_at=excluded.completed_at,
                   error=excluded.error""",
            (business_date, run.source_version, run.status,
             run.generation_id, run.started_at, run.completed_at, run.error),
        )
        self._commit()

    def get_synthesis_run(self, integration_id: str, source_version: int) -> SynthesisRun | None:
        business_date = integration_id.replace("integration-", "")
        row = self._fetchone(
            """SELECT * FROM synthesis_runs
               WHERE integration_date = ? AND source_version = ?""",
            (business_date, source_version),
        )
        if row is None:
            return None
        return SynthesisRun(
            integration_id=integration_id,
            source_version=row["source_version"],
            status=row["status"],
            generation_id=row["generation_id"],
            started_at=row["started_at"],
            completed_at=row["completed_at"],
            error=row["error"],
        )

    def list_pending_synthesis_runs(self) -> list[SynthesisRun]:
        rows = self._fetchall(
            "SELECT * FROM synthesis_runs"
            " WHERE status IN ('pending', 'running') ORDER BY source_version"
        )
        return [
            SynthesisRun(
                integration_id=f"integration-{r['integration_date']}",
                source_version=r["source_version"],
                status=r["status"],
                generation_id=r["generation_id"],
                started_at=r["started_at"],
                completed_at=r["completed_at"],
                error=r["error"],
            )
            for r in rows
        ]

    # ─── Snapshots ───────────────────────────────────────────

    def add_artifact_snapshot(self, snapshot: ArtifactSnapshot) -> None:
        business_date = snapshot.integration_id.replace("integration-", "")
        try:
            self._execute(
                """INSERT INTO artifact_snapshots
                       (integration_date, snapshot_no, source_version,
                        json_path, sha256, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (business_date, snapshot.snapshot_no, snapshot.source_version,
                 snapshot.json_path, snapshot.sha256,
                 snapshot.created_at or _now_iso()),
            )
        except sqlite3.IntegrityError as e:
            raise NewsRepositoryError(
                f"Duplicate snapshot: ({snapshot.integration_id}, {snapshot.snapshot_no})"
            ) from e
        self._commit()

    def finalize_artifact_snapshot(self, snapshot: ArtifactSnapshot) -> None:
        business_date = snapshot.integration_id.replace("integration-", "")
        conn = self._ensure_conn()
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """INSERT INTO artifact_snapshots
                   (integration_date, snapshot_no, source_version,
                    json_path, sha256, created_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    business_date,
                    snapshot.snapshot_no,
                    snapshot.source_version,
                    snapshot.json_path,
                    snapshot.sha256,
                    snapshot.created_at or _now_iso(),
                ),
            )
            cursor = conn.execute(
                """UPDATE daily_integrations
                   SET status='closed', current_snapshot_no=?
                   WHERE business_date=? AND version=? AND status='open'""",
                (snapshot.snapshot_no, business_date, snapshot.source_version),
            )
            if cursor.rowcount != 1:
                raise VersionConflictError(
                    f"Integration changed before snapshot finalize: {business_date}",
                )
            conn.commit()
        except VersionConflictError:
            conn.rollback()
            raise
        except sqlite3.Error as exc:
            conn.rollback()
            raise NewsRepositoryError(str(exc)) from exc

    def get_artifact_snapshot(
        self, integration_id: str, snapshot_no: int,
    ) -> ArtifactSnapshot | None:
        business_date = integration_id.replace("integration-", "")
        row = self._fetchone(
            """SELECT * FROM artifact_snapshots
               WHERE integration_date = ? AND snapshot_no = ?""",
            (business_date, snapshot_no),
        )
        if row is None:
            return None
        return ArtifactSnapshot(
            integration_id=integration_id,
            snapshot_no=row["snapshot_no"],
            source_version=row["source_version"],
            json_path=row["json_path"],
            sha256=row["sha256"],
            created_at=row["created_at"],
        )

    # ─── Legacy Imports ──────────────────────────────────────

    def add_legacy_import(self, import_rec: LegacyImport) -> None:
        try:
            self._execute(
                """INSERT INTO legacy_imports (source_path, sha256, date, imported_at)
                   VALUES (?, ?, ?, ?)""",
                (import_rec.source_path, import_rec.sha256,
                 import_rec.date, import_rec.imported_at or _now_iso()),
            )
        except sqlite3.IntegrityError as e:
            raise NewsRepositoryError(
                f"Duplicate legacy import: {import_rec.source_path}"
            ) from e
        self._commit()

    def get_legacy_import(self, source_path: str) -> LegacyImport | None:
        row = self._fetchone(
            "SELECT * FROM legacy_imports WHERE source_path = ?",
            (source_path,),
        )
        if row is None:
            return None
        return LegacyImport(
            source_path=row["source_path"],
            sha256=row["sha256"],
            date=row["date"],
            imported_at=row["imported_at"],
        )

    def _add_source_no_commit(self, source: Source) -> None:
        """Add source without committing (for use within transactions)."""
        conn = self._ensure_conn()
        conn.execute(
            """INSERT INTO sources (id, name, type, tier, lang, enabled, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (source.id, source.name, source.type, source.tier,
             source.lang, 1 if source.enabled else 0,
             source.created_at or _now_iso(),
             source.updated_at or _now_iso()),
        )

    def _sources_table_exists(self) -> bool:
        try:
            self._fetchone("SELECT 1 FROM sources LIMIT 1")
            return True
        except Exception:
            return False
