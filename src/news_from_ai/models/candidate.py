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
    # v0.3 localization fields (with defaults for backward compatibility)
    lang: str = "en"
    display_title: str | None = None
    display_summary: str | None = None
    # pending / translating / success / partial / failed / skipped
    translation_status: str = "pending"
    # v0.10 lightweight material hint fields (backward-compatible)
    tags: list[str] = field(default_factory=list)
    authors: list[str] = field(default_factory=list)
    has_materials: bool = False
    content_excerpt: str | None = None
    external_links: list[str] = field(default_factory=list)
    image_candidates: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CandidateItem:
        # Handle backward compatibility: old data may not have v0.3/v0.5/v0.10 fields
        # Copy data to avoid mutating the caller's original dict
        data = dict(data)
        defaults: dict[str, Any] = {
            "lang": "en",
            "display_title": None,
            "display_summary": None,
            "translation_status": "pending",
            # v0.10
            "tags": [],
            "authors": [],
            "has_materials": False,
            "content_excerpt": None,
            "external_links": [],
            "image_candidates": [],
        }
        for key, default_value in defaults.items():
            if key not in data:
                data[key] = default_value
        # Ensure score_breakdown has content_quality
        if "score_breakdown" in data and "content_quality" not in data["score_breakdown"]:
            data["score_breakdown"]["content_quality"] = 0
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
    stats: dict[str, Any]
    categories: dict[str, CandidateCategory]
    # v0.3: localization statistics (only present in localized_candidate.json)
    localization_stats: dict[str, int] | None = None

    def to_dict(self) -> dict[str, Any]:
        result = {
            "date": self.date,
            "generated_at": self.generated_at,
            "stats": self.stats,
            "categories": {
                category_id: category.to_dict()
                for category_id, category in self.categories.items()
            },
        }
        if self.localization_stats is not None:
            result["localization_stats"] = self.localization_stats
        return result

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CandidateFile:
        categories = {
            cat_id: CandidateCategory(
                name=cat_data["name"],
                description=cat_data["description"],
                order=cat_data["order"],
                items=[CandidateItem.from_dict(item) for item in cat_data["items"]],
            )
            for cat_id, cat_data in data["categories"].items()
        }
        return cls(
            date=data["date"],
            generated_at=data["generated_at"],
            stats=data["stats"],
            categories=categories,
            localization_stats=data.get("localization_stats"),
        )

