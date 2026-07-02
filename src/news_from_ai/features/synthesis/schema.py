"""Data schemas for synthesis feature (v0.15).

Defines Pydantic-style data contracts for:
- synthesis_pack.json - main integration deliverable
- topic_index.json - topic aggregation
- evidence_index.json - fact traceability
- synthesis_state.json - build state tracking
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# ─── Synthesis State ────────────────────────────────────────

SYNTHESIS_STATUS_NOT_STARTED = "not_started"
SYNTHESIS_STATUS_BUILDING = "building"
SYNTHESIS_STATUS_READY = "ready"
SYNTHESIS_STATUS_STALE = "stale"
SYNTHESIS_STATUS_PARTIAL = "partial"
SYNTHESIS_STATUS_FAILED = "failed"

SYNTHESIS_GENERATION_ID_PREFIX = "syn"


@dataclass
class SynthesisState:
    """Build state for the synthesis pipeline."""

    status: str = SYNTHESIS_STATUS_NOT_STARTED
    generation_id: str | None = None
    selection_generation_id: str | None = None
    message: str | None = None
    error: str | None = None
    started_at: str | None = None
    completed_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SynthesisState:
        return cls(
            status=data.get("status", SYNTHESIS_STATUS_NOT_STARTED),
            generation_id=data.get("generation_id"),
            selection_generation_id=data.get("selection_generation_id"),
            message=data.get("message"),
            error=data.get("error"),
            started_at=data.get("started_at"),
            completed_at=data.get("completed_at"),
        )


# ─── Topic Index ────────────────────────────────────────────


@dataclass
class TopicEntry:
    """A single topic in the topic index."""

    topic_id: str
    title: str
    item_ids: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    source_count: int = 0
    priority: str = "medium"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TopicEntry:
        return cls(
            topic_id=data["topic_id"],
            title=data.get("title", ""),
            item_ids=data.get("item_ids", []),
            tags=data.get("tags", []),
            source_count=data.get("source_count", 0),
            priority=data.get("priority", "medium"),
        )


@dataclass
class TopicIndex:
    """Topic index mapping topics to items."""

    date: str
    generation_id: str
    selection_generation_id: str
    topics: list[TopicEntry] = field(default_factory=list)
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "generation_id": self.generation_id,
            "selection_generation_id": self.selection_generation_id,
            "schema_version": self.schema_version,
            "topics": [t.to_dict() for t in self.topics],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TopicIndex:
        return cls(
            date=data["date"],
            generation_id=data["generation_id"],
            selection_generation_id=data["selection_generation_id"],
            schema_version=data.get("schema_version", "1.0"),
            topics=[TopicEntry.from_dict(t) for t in data.get("topics", [])],
        )


# ─── Evidence Index ─────────────────────────────────────────


@dataclass
class FactEntry:
    """A single fact with source traceability."""

    fact_id: str
    fact: str
    item_id: str
    source_name: str
    source_url: str
    excerpt: str = ""
    published_at: str = ""
    confidence: str = "medium"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FactEntry:
        return cls(
            fact_id=data["fact_id"],
            fact=data["fact"],
            item_id=data["item_id"],
            source_name=data["source_name"],
            source_url=data["source_url"],
            excerpt=data.get("excerpt", ""),
            published_at=data.get("published_at", ""),
            confidence=data.get("confidence", "medium"),
        )


@dataclass
class EvidenceIndex:
    """Evidence index mapping facts to source items."""

    date: str
    generation_id: str
    selection_generation_id: str
    facts: list[FactEntry] = field(default_factory=list)
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "generation_id": self.generation_id,
            "selection_generation_id": self.selection_generation_id,
            "schema_version": self.schema_version,
            "facts": [f.to_dict() for f in self.facts],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EvidenceIndex:
        return cls(
            date=data["date"],
            generation_id=data["generation_id"],
            selection_generation_id=data["selection_generation_id"],
            schema_version=data.get("schema_version", "1.0"),
            facts=[FactEntry.from_dict(f) for f in data.get("facts", [])],
        )


# ─── Synthesis Pack ─────────────────────────────────────────


@dataclass
class KeyFact:
    """A key fact within a topic."""

    fact_id: str
    fact: str
    source_item_id: str
    source_url: str = ""
    confidence: str = "medium"
    # v0.27 research quality fields (backward-compatible)
    verification_status: str = "unverified"  # verified / unverified / contradicted
    source_names: list[str] = field(default_factory=list)
    evidence_excerpts: list[str] = field(default_factory=list)
    evidence_urls: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> KeyFact:
        return cls(
            fact_id=data["fact_id"],
            fact=data["fact"],
            source_item_id=data["source_item_id"],
            source_url=data.get("source_url", ""),
            confidence=data.get("confidence", "medium"),
            verification_status=data.get("verification_status", "unverified"),
            source_names=data.get("source_names", []),
            evidence_excerpts=data.get("evidence_excerpts", []),
            evidence_urls=data.get("evidence_urls", []),
        )


@dataclass
class SynthesisTopic:
    """A topic in the synthesis pack."""

    topic_id: str
    title: str
    summary: str = ""
    items: list[str] = field(default_factory=list)
    key_facts: list[KeyFact] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    recommended_use: list[str] = field(default_factory=list)
    importance: str = "medium"
    primary_entities: list[str] = field(default_factory=list)
    event_type: str = ""
    why_it_matters: list[str] = field(default_factory=list)
    affected_parties: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    opportunities: list[str] = field(default_factory=list)
    watch_items: list[str] = field(default_factory=list)
    # v0.27 research quality fields (backward-compatible)
    evidence_coverage: float = 0.0  # 0.0-1.0, fraction of facts with >=2 sources
    independent_source_count: int = 0
    conflicting_claims: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic_id": self.topic_id,
            "title": self.title,
            "summary": self.summary,
            "items": self.items,
            "key_facts": [f.to_dict() for f in self.key_facts],
            "open_questions": self.open_questions,
            "recommended_use": self.recommended_use,
            "importance": self.importance,
            "primary_entities": self.primary_entities,
            "event_type": self.event_type,
            "why_it_matters": self.why_it_matters,
            "affected_parties": self.affected_parties,
            "risks": self.risks,
            "opportunities": self.opportunities,
            "watch_items": self.watch_items,
            "evidence_coverage": self.evidence_coverage,
            "independent_source_count": self.independent_source_count,
            "conflicting_claims": self.conflicting_claims,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SynthesisTopic:
        return cls(
            topic_id=data["topic_id"],
            title=data["title"],
            summary=data.get("summary", ""),
            items=data.get("items", []),
            key_facts=[KeyFact.from_dict(f) for f in data.get("key_facts", [])],
            open_questions=data.get("open_questions", []),
            recommended_use=data.get("recommended_use", []),
            importance=data.get("importance", "medium"),
            primary_entities=data.get("primary_entities", []),
            event_type=data.get("event_type", ""),
            why_it_matters=data.get("why_it_matters", []),
            affected_parties=data.get("affected_parties", []),
            risks=data.get("risks", []),
            opportunities=data.get("opportunities", []),
            watch_items=data.get("watch_items", []),
            evidence_coverage=float(data.get("evidence_coverage", 0.0)),
            independent_source_count=int(
                data.get("independent_source_count", 0)
            ),
            conflicting_claims=data.get("conflicting_claims", []),
        )


@dataclass
class SourceSnapshot:
    """Snapshot of source configuration at build time."""

    enabled_sources: list[str] = field(default_factory=list)
    collected_at: str = ""
    source_health: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SourceSnapshot:
        return cls(
            enabled_sources=data.get("enabled_sources", []),
            collected_at=data.get("collected_at", ""),
            source_health=data.get("source_health", {}),
        )


@dataclass
class SynthesisPack:
    """Main information integration deliverable.

    This is the core output of the SynthesisService.
    It contains aggregated topics, key facts, evidence chains, open questions,
    and recommended uses - all traceable back to source items.
    """

    date: str
    generation_id: str
    selection_generation_id: str
    created_at: str
    source_snapshot: SourceSnapshot = field(default_factory=SourceSnapshot)
    summary: dict[str, Any] = field(default_factory=lambda: {
        "topic_count": 0,
        "item_count": 0,
        "fact_count": 0,
        "open_question_count": 0,
    })
    topics: list[SynthesisTopic] = field(default_factory=list)
    cross_topic_insights: list[str] = field(default_factory=list)
    recommended_actions: list[str] = field(default_factory=list)
    quality: dict[str, Any] = field(default_factory=dict)
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "generation_id": self.generation_id,
            "selection_generation_id": self.selection_generation_id,
            "created_at": self.created_at,
            "schema_version": self.schema_version,
            "source_snapshot": self.source_snapshot.to_dict(),
            "summary": self.summary,
            "topics": [t.to_dict() for t in self.topics],
            "cross_topic_insights": self.cross_topic_insights,
            "recommended_actions": self.recommended_actions,
            "quality": self.quality,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SynthesisPack:
        return cls(
            date=data["date"],
            generation_id=data["generation_id"],
            selection_generation_id=data["selection_generation_id"],
            created_at=data["created_at"],
            schema_version=data.get("schema_version", "1.0"),
            source_snapshot=SourceSnapshot.from_dict(
                data.get("source_snapshot", {})
            ),
            summary=data.get("summary", {}),
            topics=[SynthesisTopic.from_dict(t) for t in data.get("topics", [])],
            cross_topic_insights=data.get("cross_topic_insights", []),
            recommended_actions=data.get("recommended_actions", []),
            quality=data.get("quality", {}),
        )
