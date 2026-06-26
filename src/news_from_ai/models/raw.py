from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class RawItem:
    source_id: str
    source_name: str
    source_type: str
    source_tier: str
    lang: str
    title: str
    url: str
    summary: str
    published_at: str | None
    crawled_at: str
    error: str | None = None
    # v0.10 material enhancement fields (optional, backward-compatible)
    authors: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    content_text: str | None = None
    external_links: list[str] = field(default_factory=list)
    image_candidates: list[dict[str, str]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RawItem:
        # v0.10 backward compatibility: missing material fields get defaults
        defaults: dict[str, Any] = {
            "authors": [],
            "tags": [],
            "content_text": None,
            "external_links": [],
            "image_candidates": [],
        }
        for key, default_value in defaults.items():
            if key not in data:
                data[key] = default_value
        return cls(**data)

