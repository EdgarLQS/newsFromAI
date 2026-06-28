"""Data models for selection/review decisions."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

VALID_DECISIONS = frozenset({"added", "not_interested", "later", "skipped", "blocked_similar"})
VALID_ORIGINS = frozenset({"selection_workbench", "production", "legacy_selected"})
DEFAULT_DECISION = "skipped"
DEFAULT_ORIGIN = "selection_workbench"


def _expect_str(val: Any, field_name: str) -> str:
    if not isinstance(val, str):
        raise TypeError(f"{field_name}: expected str, got {type(val).__name__}")
    return val


def _expect_strict_str(val: Any, field_name: str) -> str:
    s = _expect_str(val, field_name)
    if not s:
        raise ValueError(f"{field_name}: must be non-empty string")
    return s


@dataclass
class ReviewDecision:
    """A single review decision for one candidate item."""

    item_id: str
    cluster_id: str
    source_hash: str
    decision: str = DEFAULT_DECISION
    origin: str = DEFAULT_ORIGIN
    reason: str = ""
    tags_feedback: list[str] = field(default_factory=list)
    decided_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "cluster_id": self.cluster_id,
            "source_hash": self.source_hash,
            "decision": self.decision,
            "origin": self.origin,
            "reason": self.reason,
            "tags_feedback": self.tags_feedback,
            "decided_at": self.decided_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReviewDecision:
        decision = _expect_str(data.get("decision", DEFAULT_DECISION), "decision")
        if decision not in VALID_DECISIONS:
            raise ValueError(f"Invalid decision: {decision}")
        origin = _expect_str(data.get("origin", DEFAULT_ORIGIN), "origin")
        if origin not in VALID_ORIGINS:
            raise ValueError(f"Invalid origin: {origin}")
        tags = data.get("tags_feedback", [])
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise TypeError("tags_feedback must be list of strings")
        return cls(
            item_id=_expect_strict_str(data.get("item_id", ""), "item_id"),
            cluster_id=_expect_strict_str(data.get("cluster_id", ""), "cluster_id"),
            source_hash=_expect_strict_str(data.get("source_hash", ""), "source_hash"),
            decision=decision,
            origin=origin,
            reason=_expect_str(data.get("reason", ""), "reason"),
            tags_feedback=tags,
            decided_at=_expect_str(data.get("decided_at", ""), "decided_at"),
        )


@dataclass
class ReviewDecisionsFile:
    """The review_decisions.json file structure."""

    schema_version: int = 1
    date: str = ""
    candidate_revision: str = ""
    selection_generation_id: str = ""
    items: list[ReviewDecision] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "date": self.date,
            "candidate_revision": self.candidate_revision,
            "selection_generation_id": self.selection_generation_id,
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReviewDecisionsFile:
        items_raw = data.get("items", [])
        if not isinstance(items_raw, list):
            raise TypeError("items must be a list")
        return cls(
            schema_version=data.get("schema_version", 1),
            date=data.get("date", ""),
            candidate_revision=data.get("candidate_revision", ""),
            selection_generation_id=data.get("selection_generation_id", ""),
            items=[ReviewDecision.from_dict(item) for item in items_raw],
        )
