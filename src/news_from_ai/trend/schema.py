from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# ─── Trend States ─────────────────────────────────────────

TREND_EMERGING = "emerging"
TREND_RISING = "rising"
TREND_STEADY = "steady"
TREND_COOLING = "cooling"

TREND_STATES = {TREND_EMERGING, TREND_RISING, TREND_STEADY, TREND_COOLING}

# ─── Data Models ──────────────────────────────────────────


@dataclass
class TrendEntry:
    """A single cluster with its computed trend state."""

    cluster_id: str
    subject: str
    first_seen: str
    last_update: str
    total_mentions: int
    source_count: int
    trend_state: str
    trend_score: int  # -5 to 5, positive = rising, negative = cooling
    interest_score: int  # 0-5, higher = more worth tracking
    daily_counts: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cluster_id": self.cluster_id,
            "subject": self.subject,
            "first_seen": self.first_seen,
            "last_update": self.last_update,
            "total_mentions": self.total_mentions,
            "source_count": self.source_count,
            "trend_state": self.trend_state,
            "trend_score": self.trend_score,
            "interest_score": self.interest_score,
            "daily_counts": self.daily_counts,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TrendEntry:
        return cls(
            cluster_id=data["cluster_id"],
            subject=data.get("subject", ""),
            first_seen=data.get("first_seen", ""),
            last_update=data.get("last_update", ""),
            total_mentions=int(data.get("total_mentions", 0)),
            source_count=int(data.get("source_count", 0)),
            trend_state=data.get("trend_state", TREND_STEADY),
            trend_score=int(data.get("trend_score", 0)),
            interest_score=int(data.get("interest_score", 0)),
            daily_counts=data.get("daily_counts", []),
        )


@dataclass
class TrendIndex:
    """Cross-day trend index (output/YYYY-MM-DD/trend_index.json)."""

    date: str
    generated_at: str
    clusters: list[TrendEntry] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=lambda: {
        "total": 0,
        "emerging": 0,
        "rising": 0,
        "steady": 0,
        "cooling": 0,
    })
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "generated_at": self.generated_at,
            "schema_version": self.schema_version,
            "summary": self.summary,
            "clusters": [c.to_dict() for c in self.clusters],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TrendIndex:
        return cls(
            date=data["date"],
            generated_at=data["generated_at"],
            schema_version=data.get("schema_version", "1.0"),
            summary=data.get("summary", {}),
            clusters=[TrendEntry.from_dict(c) for c in data.get("clusters", [])],
        )
