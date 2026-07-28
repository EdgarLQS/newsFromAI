from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from news_from_ai.config.defaults import VALID_SOURCE_ROLES
from news_from_ai.models.raw import (
    _expect_list_of_dict,
    _expect_list_of_str,
    _expect_str,
    _expect_str_or_none,
    _expect_strict_str,
)


def _expect_int(value: Any, field: str) -> int:
    """Ensure value is an int (safe conversion from float/str accepted).

    Note: bool is rejected (bool is a subclass of int in Python but
    semantically different — JSON booleans should not become counts).
    """
    if isinstance(value, bool):
        raise TypeError(f"{field}: expected int, got bool")
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        if value == int(value):
            return int(value)
        raise TypeError(f"{field}: expected int, got float ({value})")
    if isinstance(value, str):
        try:
            return int(value.strip())
        except (ValueError, TypeError):
            raise TypeError(f"{field}: expected int, got str ({value!r})") from None
    raise TypeError(f"{field}: expected int, got {type(value).__name__}")


def _expect_bool(value: Any, field: str) -> bool:
    """Ensure value is a strict bool. Rejects int, str, None, etc.

    This is important for fields like has_materials where
    bool(\"false\") == True would silently corrupt data.
    """
    if isinstance(value, bool):
        return value
    raise TypeError(f"{field}: expected bool, got {type(value).__name__}")


def _expect_dict_str_int(value: Any, field: str) -> dict[str, int]:
    """Ensure value is a dict[str, int]."""
    if isinstance(value, dict):
        result: dict[str, int] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise TypeError(f"{field}[key]: expected str, got {type(k).__name__}")
            result[k] = _expect_int(v, f"{field}[{k}]")
        return result
    raise TypeError(f"{field}: expected dict, got {type(value).__name__}")


def _expect_dict_any(value: Any, field: str) -> dict[str, Any]:
    """Ensure value is a dict (permissive: any key/value types accepted)."""
    if isinstance(value, dict):
        return value
    raise TypeError(f"{field}: expected dict, got {type(value).__name__}")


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
    # v0.32 source provenance role (backward-compatible)
    source_role: str = "primary"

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
            "source_role": "primary",
        }
        for key, default_value in defaults.items():
            if key not in data:
                data[key] = default_value

        # --- Type validation with safe conversion ---
        # Required string fields — all non-empty, reject None
        data["id"] = _expect_strict_str(data["id"], "id")
        data["cluster_id"] = _expect_strict_str(data["cluster_id"], "cluster_id")
        data["category"] = _expect_strict_str(data["category"], "category")
        data["title"] = _expect_strict_str(data["title"], "title")
        data["summary"] = _expect_str(data["summary"], "summary")
        data["source_id"] = _expect_strict_str(data["source_id"], "source_id")
        data["source_name"] = _expect_strict_str(data["source_name"], "source_name")
        data["source_type"] = _expect_strict_str(data["source_type"], "source_type")
        data["source_tier"] = _expect_strict_str(data["source_tier"], "source_tier")
        data["url"] = _expect_strict_str(data["url"], "url")
        data["published_at"] = _expect_strict_str(data["published_at"], "published_at")
        data["first_seen"] = _expect_strict_str(data["first_seen"], "first_seen")
        data["event_status"] = _expect_strict_str(data["event_status"], "event_status")
        data["freshness_status"] = _expect_strict_str(
            data["freshness_status"], "freshness_status"
        )
        data["priority_label"] = _expect_strict_str(
            data["priority_label"], "priority_label"
        )
        data["source_role"] = _expect_strict_str(data["source_role"], "source_role")
        if data["source_role"] not in VALID_SOURCE_ROLES:
            raise ValueError(f"source_role: invalid value {data['source_role']!r}")

        # v0.3 localization field — lang must be str, reject None
        data["lang"] = _expect_str(data["lang"], "lang")
        if data["lang"] == "":
            # None/null was silently converted to "" by _expect_str — reject it
            # so corrupt data doesn't silently fall through to localization logic
            raise TypeError("lang: expected str, got None")

        # Optional display/translation fields (None = not yet localized)
        data["display_title"] = _expect_str_or_none(
            data.get("display_title"), "display_title"
        )
        data["display_summary"] = _expect_str_or_none(
            data.get("display_summary"), "display_summary"
        )
        # Reject None for translation_status — it's a required enum field
        raw_ts = data.get("translation_status", "pending")
        if raw_ts is None:
            raise TypeError("translation_status: expected str, got None")
        data["translation_status"] = _expect_str(raw_ts, "translation_status")

        # Numeric fields
        data["repeat_count"] = _expect_int(data["repeat_count"], "repeat_count")
        data["score"] = _expect_int(data["score"], "score")

        # Collection fields
        data["multi_sources"] = _expect_list_of_str(data["multi_sources"], "multi_sources")
        sb = data.get("score_breakdown")
        if sb is None:
            sb = {}
        data["score_breakdown"] = _expect_dict_str_int(sb, "score_breakdown")

        # Ensure score_breakdown has content_quality
        if "content_quality" not in data["score_breakdown"]:
            data["score_breakdown"]["content_quality"] = 0

        # v0.25 backward compatibility: ensure trend/interest exist (default 0)
        data["score_breakdown"].setdefault("trend", 0)
        data["score_breakdown"].setdefault("interest", 0)

        # v0.10 material fields
        data["tags"] = _expect_list_of_str(
            data["tags"] if data.get("tags") is not None else [], "tags"
        )
        data["authors"] = _expect_list_of_str(
            data["authors"] if data.get("authors") is not None else [], "authors"
        )
        data["has_materials"] = _expect_bool(data["has_materials"], "has_materials")
        data["content_excerpt"] = _expect_str_or_none(
            data["content_excerpt"], "content_excerpt"
        )
        data["external_links"] = _expect_list_of_str(
            data["external_links"] if data.get("external_links") is not None else [],
            "external_links",
        )
        data["image_candidates"] = _expect_list_of_dict(
            data["image_candidates"] if data.get("image_candidates") is not None else [],
            "image_candidates",
        )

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
        # Type validation for top-level fields
        if not isinstance(data, dict):
            raise TypeError(
                f"CandidateFile.from_dict: expected dict, got {type(data).__name__}"
            )
        if "categories" not in data:
            raise ValueError("CandidateFile.from_dict: missing required field 'categories'")

        # Validate top-level scalar fields
        raw_date = _expect_str(data.get("date", ""), "date")
        raw_generated_at = _expect_str(data.get("generated_at", ""), "generated_at")

        cats_data = data["categories"]
        if not isinstance(cats_data, dict):
            raise TypeError(
                f"CandidateFile.from_dict: 'categories' expected dict, "
                f"got {type(cats_data).__name__}"
            )

        # Validate localization_stats: must be None or dict[str, int]
        raw_localization_stats = data.get("localization_stats")
        if raw_localization_stats is not None:
            if not isinstance(raw_localization_stats, dict):
                raise TypeError(
                    "CandidateFile.from_dict: 'localization_stats' expected dict/None, "
                    f"got {type(raw_localization_stats).__name__}"
                )
            # Validate all values are int (v0.12 contract fix)
            for k, v in raw_localization_stats.items():
                if not isinstance(k, str):
                    raise TypeError(
                        f"localization_stats key expected str, got {type(k).__name__} ({k!r})"
                    )
                if isinstance(v, bool):
                    raise TypeError(
                        f"localization_stats[{k}] expected int, got bool ({v!r})"
                    )
                if not isinstance(v, int):
                    raise TypeError(
                        f"localization_stats[{k}] expected int, got {type(v).__name__} ({v!r})"
                    )

        categories: dict[str, CandidateCategory] = {}
        for cat_id, cat_data in cats_data.items():
            # Validate category id
            if not isinstance(cat_id, str):
                raise TypeError(
                    f"CandidateFile.from_dict: category key expected str, "
                    f"got {type(cat_id).__name__} ({cat_id!r})"
                )

            # Validate category value is a dict
            if not isinstance(cat_data, dict):
                raise TypeError(
                    f"CandidateFile.from_dict: categories.{cat_id} expected dict, "
                    f"got {type(cat_data).__name__}"
                )

            # Validate items list before iterating
            raw_items = cat_data.get("items", [])
            if not isinstance(raw_items, list):
                raise TypeError(
                    f"CandidateFile.from_dict: categories.{cat_id}.items expected list, "
                    f"got {type(raw_items).__name__}"
                )

            categories[cat_id] = CandidateCategory(
                name=_expect_strict_str(cat_data["name"], f"categories.{cat_id}.name"),
                description=_expect_str(
                    cat_data.get("description", ""), f"categories.{cat_id}.description"
                ),
                order=_expect_int(cat_data.get("order", 0), f"categories.{cat_id}.order"),
                items=[CandidateItem.from_dict(item) for item in raw_items],
            )

        return cls(
            date=raw_date,
            generated_at=raw_generated_at,
            stats=_expect_dict_any(data.get("stats", {}), "stats"),
            categories=categories,
            localization_stats=raw_localization_stats,
        )
