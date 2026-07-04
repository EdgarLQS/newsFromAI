"""Data models for PPT project export."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from news_from_ai.models.raw import (
    _expect_list_of_dict,
    _expect_list_of_str,
    _expect_str,
    _expect_str_or_none,
    _expect_strict_str,
)


@dataclass
class NewsContextItem:
    """Enriched content for a single news item, used as source for one event page."""

    item_id: str
    deck_title: str
    deck_summary: str
    key_points: list[str] = field(default_factory=list)
    why_it_matters: str = ""
    entities: list[str] = field(default_factory=list)
    visual_hint: str = ""
    source_facts: list[str] = field(default_factory=list)
    # v0.10 material enhancement fields (backward-compatible)
    authors: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    content_excerpt: str | None = None
    external_links: list[str] = field(default_factory=list)
    image_candidates: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NewsContextItem:
        data = dict(data)
        # item_id is the primary key — must exist and be non-empty
        item_id = data.pop("item_id", "") or data.pop("id", "")
        # If item_id was found as the primary key, ensure legacy id key is
        # removed from data so cls(**data) doesn't receive an unexpected kwarg
        data.pop("id", None)
        if not item_id:
            raise ValueError(
                "NewsContextItem.from_dict: missing required field 'item_id'"
            )
        data["item_id"] = _expect_strict_str(item_id, "item_id")
        data["deck_title"] = _expect_strict_str(
            data.pop("deck_title", ""), "deck_title"
        )
        data["deck_summary"] = _expect_strict_str(
            data.pop("deck_summary", ""), "deck_summary"
        )
        # Optional string fields
        data["why_it_matters"] = _expect_str(
            data.get("why_it_matters", ""), "why_it_matters"
        )
        data["visual_hint"] = _expect_str(
            data.get("visual_hint", ""), "visual_hint"
        )
        data["content_excerpt"] = _expect_str_or_none(
            data.get("content_excerpt"), "content_excerpt"
        )
        # List fields — guard against None values from JSON null
        data["key_points"] = _expect_list_of_str(
            data.get("key_points") if data.get("key_points") is not None else [],
            "key_points",
        )
        data["entities"] = _expect_list_of_str(
            data.get("entities") if data.get("entities") is not None else [],
            "entities",
        )
        data["source_facts"] = _expect_list_of_str(
            data.get("source_facts") if data.get("source_facts") is not None else [],
            "source_facts",
        )
        data["tags"] = _expect_list_of_str(
            data.get("tags") if data.get("tags") is not None else [], "tags"
        )
        data["authors"] = _expect_list_of_str(
            data.get("authors") if data.get("authors") is not None else [], "authors"
        )
        data["external_links"] = _expect_list_of_str(
            data.get("external_links") if data.get("external_links") is not None else [],
            "external_links",
        )
        data["image_candidates"] = _expect_list_of_dict(
            data.get("image_candidates") if data.get("image_candidates") is not None else [],
            "image_candidates",
        )
        return cls(**data)


@dataclass
class DeckPage:
    """A single page/slide in the deck outline."""

    page_no: int
    page_type: str  # cover / agenda / event / ending
    title: str
    summary: str = ""
    bullets: list[str] = field(default_factory=list)
    notes_text: str = ""
    source_item_ids: list[str] = field(default_factory=list)
    visual_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DeckOutline:
    """The complete deck outline structure."""

    date: str
    pages: list[DeckPage] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "pages": [p.to_dict() for p in self.pages],
        }


@dataclass
class PptProjectExportResult:
    """Result of a PPT project export operation."""

    project_path: str
    fallback_used: bool
    page_count: int
    event_count: int
    enrichment_mode: str  # "llm" / "rule"
    handoff_path: str = ""
    prompt_path: str = ""
    manifest_path: str = ""
    ppt_master_status: str = ""
    trailing_space_warning: str = ""
    project_hash: str = ""
    backup_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "project_path": self.project_path,
            "fallback_used": self.fallback_used,
            "page_count": self.page_count,
            "event_count": self.event_count,
            "enrichment_mode": self.enrichment_mode,
            "handoff_path": self.handoff_path,
            "prompt_path": self.prompt_path,
            "manifest_path": self.manifest_path,
            "ppt_master_status": self.ppt_master_status,
            "trailing_space_warning": self.trailing_space_warning,
            "project_hash": self.project_hash,
            "backup_path": self.backup_path,
        }