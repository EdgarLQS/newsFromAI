"""Data models for PPT project export."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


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