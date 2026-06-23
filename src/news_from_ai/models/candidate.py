from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class CandidateItem:
    id: str
    cluster_id: str
    category: str
    title: str
    summary: str
    source_id: str
    source_name: str
    source_type: str
    source_tier: str
    url: str
    published_at: str
    first_seen: str
    repeat_count: int
    multi_sources: list[str]
    event_status: str
    freshness_status: str
    score: int
    score_breakdown: dict[str, int]
    priority_label: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CandidateItem:
        return cls(**data)


@dataclass
class CandidateCategory:
    name: str
    description: str
    order: int
    items: list[CandidateItem] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "order": self.order,
            "items": [item.to_dict() for item in self.items],
        }


@dataclass
class CandidateFile:
    date: str
    generated_at: str
    stats: dict[str, int]
    categories: dict[str, CandidateCategory]

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "generated_at": self.generated_at,
            "stats": self.stats,
            "categories": {
                category_id: category.to_dict()
                for category_id, category in self.categories.items()
            },
        }

