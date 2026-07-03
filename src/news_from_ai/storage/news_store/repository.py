"""Repository protocol for news_store.

Defines the business-facing interface for all CRUD operations.
Business, API, and page code MUST depend only on this protocol,
never on sqlite3 directly.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from typing import Any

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


class NewsRepositoryError(Exception):
    """Base error for repository operations."""
    pass


class NotFoundError(NewsRepositoryError):
    """Requested entity was not found."""
    pass


class VersionConflictError(NewsRepositoryError):
    """Optimistic lock version conflict."""
    pass


class NewsRepository(ABC):
    """Interface for news data storage.

    All methods raise NewsRepositoryError on I/O or constraint errors.
    """

    # ─── Lifecycle ───────────────────────────────────────────

    @abstractmethod
    def initialize(self) -> None:
        """Create tables and apply all pending migrations."""
        ...

    @abstractmethod
    def close(self) -> None:
        """Close the connection."""
        ...

    @abstractmethod
    def transaction(self) -> AbstractContextManager[None]:
        """Run repository operations in one commit/rollback boundary."""
        ...

    # ─── Sources ─────────────────────────────────────────────

    @abstractmethod
    def add_source(self, source: Source) -> Source:
        """Add a source. Raises on duplicate id."""
        ...

    @abstractmethod
    def get_source(self, source_id: str) -> Source | None:
        """Get a source by id, or None."""
        ...

    @abstractmethod
    def list_sources(self) -> list[Source]:
        """List all sources."""
        ...

    # ─── Collection Runs ─────────────────────────────────────

    @abstractmethod
    def add_collection_run(self, run: CollectionRun) -> CollectionRun:
        """Create a new collection run. Returns with generated id."""
        ...

    @abstractmethod
    def update_collection_run(self, run: CollectionRun) -> None:
        """Update collection run status/completion."""
        ...

    @abstractmethod
    def add_collection_source_result(self, result: CollectionSourceResult) -> None:
        """Record result of a single-source collection within a run."""
        ...

    # ─── News Items ──────────────────────────────────────────

    @abstractmethod
    def add_news_item(self, item: NewsItem) -> NewsItem:
        """Insert a news item. Raises on dedup_key conflict."""
        ...

    @abstractmethod
    def get_news_item(self, item_id: str) -> NewsItem | None:
        """Get a news item by id, or None."""
        ...

    @abstractmethod
    def find_news_item_by_dedup_key(self, dedup_key: str) -> NewsItem | None:
        """Find a news item by its dedup key, or None."""
        ...

    @abstractmethod
    def list_news_items_by_source(self, source_id: str) -> list[NewsItem]:
        """List all news items from a given source."""
        ...

    @abstractmethod
    def list_news_items_by_date(self, date: str) -> list[NewsItem]:
        """List news items observed on a specific date."""
        ...

    # ─── Observations ────────────────────────────────────────

    @abstractmethod
    def add_news_observation(self, observation: NewsObservation) -> None:
        """Record an observation. Raises on duplicate (run_id, news_item_id)."""
        ...

    @abstractmethod
    def list_observations_by_run(self, run_id: str) -> list[NewsObservation]:
        """List observations for a collection run."""
        ...

    # ─── Story Clusters ──────────────────────────────────────

    @abstractmethod
    def add_story_cluster(self, cluster: StoryCluster) -> None:
        """Add a story cluster. Raises on duplicate cluster_id."""
        ...

    @abstractmethod
    def get_story_cluster(self, cluster_id: str) -> StoryCluster | None:
        """Get a cluster by id, or None."""
        ...

    @abstractmethod
    def update_story_cluster(self, cluster: StoryCluster) -> None:
        """Update a story cluster's metadata."""
        ...

    @abstractmethod
    def list_story_clusters(self) -> list[StoryCluster]:
        """List all story clusters."""
        ...

    @abstractmethod
    def add_cluster_member(self, member: ClusterMember) -> None:
        """Add a news item to a cluster. Raises on duplicate."""
        ...

    @abstractmethod
    def list_cluster_members(self, cluster_id: str) -> list[ClusterMember]:
        """List members of a cluster."""
        ...

    # ─── Daily Integrations ──────────────────────────────────

    @abstractmethod
    def add_or_update_daily_integration(self, integration: DailyIntegration) -> DailyIntegration:
        """Upsert a daily integration. Returns updated record."""
        ...

    @abstractmethod
    def get_daily_integration(self, business_date: str) -> DailyIntegration | None:
        """Get integration for a date, or None."""
        ...

    @abstractmethod
    def list_daily_integrations(self) -> list[DailyIntegration]:
        """List all daily integrations, newest first."""
        ...

    @abstractmethod
    def list_open_integrations(self) -> list[DailyIntegration]:
        """List integrations with status='open'."""
        ...

    # ─── Integration Items ───────────────────────────────────

    @abstractmethod
    def add_integration_item(self, item: IntegrationItem) -> None:
        """Upsert an integration item decision."""
        ...

    @abstractmethod
    def list_integration_items(self, integration_id: str) -> list[IntegrationItem]:
        """List all items (decisions) for an integration."""
        ...

    @abstractmethod
    def list_integration_items_with_details(
        self, integration_id: str,
    ) -> list[dict[str, Any]]:
        """List integration items joined with their news_item data.

        Returns: list of dicts with 'item' (IntegrationItem) and 'news' (NewsItem).
        """
        ...

    @abstractmethod
    def get_integration_item_count(self, integration_id: str) -> int:
        """Count integration items with decision='added'."""
        ...

    @abstractmethod
    def update_daily_integration_status(
        self, business_date: str, status: str,
        current_snapshot_no: int | None = None,
    ) -> None:
        """Update status and optionally snapshot number without changing version."""
        ...

    @abstractmethod
    def save_integration_decision(
        self,
        business_date: str,
        news_item_id: str,
        decision: str,
        reason: str = "",
        tags_feedback: list[str] | None = None,
        origin: str = "selection_workbench",
    ) -> tuple[DailyIntegration, int]:
        """Atomically save a decision, bump version, and queue synthesis."""
        ...

    # ─── Synthesis Runs ──────────────────────────────────────

    @abstractmethod
    def add_or_update_synthesis_run(self, run: SynthesisRun) -> None:
        """Upsert a synthesis run."""
        ...

    @abstractmethod
    def get_synthesis_run(self, integration_id: str, source_version: int) -> SynthesisRun | None:
        """Get synthesis run for a specific (integration, version)."""
        ...

    @abstractmethod
    def list_pending_synthesis_runs(self) -> list[SynthesisRun]:
        """List synthesis runs with status='pending' or 'running'."""
        ...

    # ─── Snapshots ───────────────────────────────────────────

    @abstractmethod
    def add_artifact_snapshot(self, snapshot: ArtifactSnapshot) -> None:
        """Record an artifact snapshot. Raises on duplicate."""
        ...

    @abstractmethod
    def finalize_artifact_snapshot(self, snapshot: ArtifactSnapshot) -> None:
        """Atomically record a snapshot and close its source integration."""
        ...

    @abstractmethod
    def get_artifact_snapshot(
        self, integration_id: str, snapshot_no: int,
    ) -> ArtifactSnapshot | None:
        """Get a snapshot by integration + number."""
        ...

    # ─── Legacy Imports ──────────────────────────────────────

    @abstractmethod
    def add_legacy_import(self, import_rec: LegacyImport) -> None:
        """Record a legacy import. Raises on duplicate source_path."""
        ...

    @abstractmethod
    def get_legacy_import(self, source_path: str) -> LegacyImport | None:
        """Get a legacy import record by source_path."""
        ...

    # ─── Raw SQL access for internal use only ────────────────

    @abstractmethod
    def _fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        ...

    @abstractmethod
    def _fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        ...

    @abstractmethod
    def _execute(self, sql: str, params: tuple[Any, ...] = ()) -> None:
        ...
