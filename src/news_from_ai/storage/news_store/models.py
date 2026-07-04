"""Immutable domain models for the news_store database.

All time values in UTC datetime. Adapters handle persistence encoding.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _str_val(v: Any) -> str:
    if v is None:
        return ""
    return str(v)


# ─── Primary domain models ──────────────────────────────────


@dataclass(frozen=True)
class Source:
    """A news source identity and its enabled state."""
    id: str
    name: str
    type: str  # rss, hn, etc.
    tier: str  # primary, secondary
    lang: str = "en"
    enabled: bool = True
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "type": self.type,
            "tier": self.tier,
            "lang": self.lang,
            "enabled": self.enabled,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Source:
        return cls(
            id=str(data["id"]),
            name=str(data["name"]),
            type=str(data.get("type", "")),
            tier=str(data.get("tier", "secondary")),
            lang=str(data.get("lang", "en")),
            enabled=bool(data.get("enabled", True)),
            created_at=_str_val(data.get("created_at", "")),
            updated_at=_str_val(data.get("updated_at", "")),
        )


@dataclass(frozen=True)
class CollectionRun:
    """A complete collection batch across one or more sources."""
    id: str = ""
    date: str = ""
    started_at: str = ""
    completed_at: str = ""
    status: str = "running"  # running / completed / partial / failed

    def with_id(self, new_id: str) -> CollectionRun:
        return CollectionRun(
            id=new_id, date=self.date, started_at=self.started_at,
            completed_at=self.completed_at, status=self.status,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "date": self.date,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "status": self.status,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CollectionRun:
        return cls(
            id=_str_val(data.get("id", "")),
            date=_str_val(data.get("date", "")),
            started_at=_str_val(data.get("started_at", "")),
            completed_at=_str_val(data.get("completed_at", "")),
            status=_str_val(data.get("status", "running")),
        )


@dataclass(frozen=True)
class CollectionSourceResult:
    """Result of collecting from one source within a collection run."""
    run_id: str
    source_id: str
    item_count: int = 0
    error: str = ""
    started_at: str = ""
    completed_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "source_id": self.source_id,
            "item_count": self.item_count,
            "error": self.error,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CollectionSourceResult:
        return cls(
            run_id=_str_val(data["run_id"]),
            source_id=_str_val(data["source_id"]),
            item_count=int(data.get("item_count", 0)),
            error=_str_val(data.get("error", "")),
            started_at=_str_val(data.get("started_at", "")),
            completed_at=_str_val(data.get("completed_at", "")),
        )


@dataclass(frozen=True)
class NewsItem:
    """A deduplicated news fact with full metadata.

    Generated `id` from the database. `dedup_key` is unique.
    List/dict fields are stored as JSON in the DB.
    """
    dedup_key: str
    source_id: str
    source_name: str
    source_type: str
    source_tier: str
    lang: str
    title: str
    url: str
    summary: str
    published_at: str
    crawled_at: str
    authors: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    content_text: str = ""
    external_links: list[str] = field(default_factory=list)
    image_candidates: list[dict[str, str]] = field(default_factory=list)
    source_rank: int | None = None
    source_heat: float | None = None
    observed_at: str = ""
    id: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: str = ""

    def with_id(self, new_id: str) -> NewsItem:
        return NewsItem(
            id=new_id, created_at=self.created_at,
            dedup_key=self.dedup_key, source_id=self.source_id,
            source_name=self.source_name, source_type=self.source_type,
            source_tier=self.source_tier, lang=self.lang,
            title=self.title, url=self.url, summary=self.summary,
            published_at=self.published_at, crawled_at=self.crawled_at,
            authors=self.authors, tags=self.tags,
            content_text=self.content_text, external_links=self.external_links,
            image_candidates=self.image_candidates,
            source_rank=self.source_rank, source_heat=self.source_heat,
            observed_at=self.observed_at, metadata=self.metadata,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "dedup_key": self.dedup_key,
            "source_id": self.source_id,
            "source_name": self.source_name,
            "source_type": self.source_type,
            "source_tier": self.source_tier,
            "lang": self.lang,
            "title": self.title,
            "url": self.url,
            "summary": self.summary,
            "published_at": self.published_at,
            "crawled_at": self.crawled_at,
            "authors": self.authors,
            "tags": self.tags,
            "content_text": self.content_text,
            "external_links": self.external_links,
            "image_candidates": self.image_candidates,
            "source_rank": self.source_rank,
            "source_heat": self.source_heat,
            "observed_at": self.observed_at,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NewsItem:
        sr = data.get("source_rank")
        if sr is not None and not isinstance(sr, int):
            sr = int(sr) if sr else None
        sh = data.get("source_heat")
        if sh is not None and not isinstance(sh, (int, float)):
            sh = float(sh) if sh else None
        meta = data.get("metadata")
        if meta is not None and not isinstance(meta, dict):
            meta = {}
        return cls(
            id=_str_val(data.get("id", "")),
            dedup_key=_str_val(data["dedup_key"]),
            source_id=_str_val(data["source_id"]),
            source_name=_str_val(data["source_name"]),
            source_type=_str_val(data["source_type"]),
            source_tier=_str_val(data["source_tier"]),
            lang=_str_val(data["lang"]),
            title=_str_val(data["title"]),
            url=_str_val(data["url"]),
            summary=_str_val(data.get("summary", "")),
            published_at=_str_val(data.get("published_at", "")),
            crawled_at=_str_val(data.get("crawled_at", "")),
            authors=list(data.get("authors", [])),
            tags=list(data.get("tags", [])),
            content_text=_str_val(data.get("content_text", "")),
            external_links=list(data.get("external_links", [])),
            image_candidates=list(data.get("image_candidates", [])),
            source_rank=sr,
            source_heat=sh,
            observed_at=_str_val(data.get("observed_at", "")),
            metadata=meta or {},
            created_at=_str_val(data.get("created_at", "")),
        )


@dataclass(frozen=True)
class NewsObservation:
    """An observation of a news item during a collection run."""
    run_id: str
    news_item_id: str
    observed_at: str = ""
    source_rank: int | None = None
    source_heat: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "news_item_id": self.news_item_id,
            "observed_at": self.observed_at,
            "source_rank": self.source_rank,
            "source_heat": self.source_heat,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NewsObservation:
        return cls(
            run_id=_str_val(data["run_id"]),
            news_item_id=_str_val(data["news_item_id"]),
            observed_at=_str_val(data.get("observed_at", "")),
            source_rank=data.get("source_rank"),
            source_heat=data.get("source_heat"),
        )


@dataclass(frozen=True)
class StoryCluster:
    """A cross-source event identity."""
    cluster_id: str
    subject: str
    first_seen: str = ""
    last_update: str = ""
    trend_state: str = "steady"
    created_at: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "subject": self.subject,
            "first_seen": self.first_seen,
            "last_update": self.last_update,
            "trend_state": self.trend_state,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StoryCluster:
        return cls(
            cluster_id=_str_val(data["cluster_id"]),
            subject=_str_val(data.get("subject", "")),
            first_seen=_str_val(data.get("first_seen", "")),
            last_update=_str_val(data.get("last_update", "")),
            trend_state=_str_val(data.get("trend_state", "steady")),
            created_at=_str_val(data.get("created_at", "")),
            updated_at=_str_val(data.get("updated_at", "")),
        )


@dataclass(frozen=True)
class ClusterMember:
    """Membership of a news item in a cluster."""
    cluster_id: str
    news_item_id: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "news_item_id": self.news_item_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ClusterMember:
        return cls(
            cluster_id=_str_val(data["cluster_id"]),
            news_item_id=_str_val(data["news_item_id"]),
        )


@dataclass(frozen=True)
class DailyIntegration:
    """Daily integration state for one business date."""
    business_date: str
    status: str = "open"  # open / closed
    version: int = 1
    current_snapshot_no: int = 0

    @property
    def id(self) -> str:
        return f"integration-{self.business_date}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "business_date": self.business_date,
            "status": self.status,
            "version": self.version,
            "current_snapshot_no": self.current_snapshot_no,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DailyIntegration:
        return cls(
            business_date=_str_val(data["business_date"]),
            status=_str_val(data.get("status", "open")),
            version=int(data.get("version", 1)),
            current_snapshot_no=int(data.get("current_snapshot_no", 0)),
        )


@dataclass(frozen=True)
class IntegrationItem:
    """A news item's decision within a daily integration."""
    integration_id: str
    news_item_id: str
    decision: str = "skipped"  # added / not_interested / later / skipped / blocked_similar
    reason: str = ""
    tags_feedback: list[str] = field(default_factory=list)
    origin: str = "selection_workbench"
    decided_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "integration_id": self.integration_id,
            "news_item_id": self.news_item_id,
            "decision": self.decision,
            "reason": self.reason,
            "tags_feedback": self.tags_feedback,
            "origin": self.origin,
            "decided_at": self.decided_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> IntegrationItem:
        return cls(
            integration_id=_str_val(data["integration_id"]),
            news_item_id=_str_val(data["news_item_id"]),
            decision=_str_val(data.get("decision", "skipped")),
            reason=_str_val(data.get("reason", "")),
            tags_feedback=list(data.get("tags_feedback", [])),
            origin=_str_val(data.get("origin", "selection_workbench")),
            decided_at=_str_val(data.get("decided_at", "")),
        )


@dataclass(frozen=True)
class SynthesisRun:
    """An async synthesis task and its result."""
    integration_id: str
    source_version: int
    status: str = "pending"  # pending / running / ready / failed
    generation_id: str = ""
    started_at: str = ""
    completed_at: str = ""
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "integration_id": self.integration_id,
            "source_version": self.source_version,
            "status": self.status,
            "generation_id": self.generation_id,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SynthesisRun:
        return cls(
            integration_id=_str_val(data["integration_id"]),
            source_version=int(data["source_version"]),
            status=_str_val(data.get("status", "pending")),
            generation_id=_str_val(data.get("generation_id", "")),
            started_at=_str_val(data.get("started_at", "")),
            completed_at=_str_val(data.get("completed_at", "")),
            error=_str_val(data.get("error", "")),
        )


@dataclass(frozen=True)
class ArtifactSnapshot:
    """An immutable snapshot of daily artifacts."""
    integration_id: str
    snapshot_no: int
    source_version: int
    json_path: str
    sha256: str
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "integration_id": self.integration_id,
            "snapshot_no": self.snapshot_no,
            "source_version": self.source_version,
            "json_path": self.json_path,
            "sha256": self.sha256,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ArtifactSnapshot:
        return cls(
            integration_id=_str_val(data["integration_id"]),
            snapshot_no=int(data["snapshot_no"]),
            source_version=int(data["source_version"]),
            json_path=_str_val(data["json_path"]),
            sha256=_str_val(data["sha256"]),
            created_at=_str_val(data.get("created_at", "")),
        )


@dataclass(frozen=True)
class SchemaMigration:
    """A database schema version record."""
    version: int
    applied_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "applied_at": self.applied_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SchemaMigration:
        return cls(
            version=int(data["version"]),
            applied_at=_str_val(data.get("applied_at", "")),
        )


@dataclass(frozen=True)
class LegacyImport:
    """Record of a JSON-to-DB import operation."""
    source_path: str
    sha256: str
    date: str = ""
    imported_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_path": self.source_path,
            "sha256": self.sha256,
            "date": self.date,
            "imported_at": self.imported_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LegacyImport:
        return cls(
            source_path=_str_val(data["source_path"]),
            sha256=_str_val(data["sha256"]),
            date=_str_val(data.get("date", "")),
            imported_at=_str_val(data.get("imported_at", "")),
        )