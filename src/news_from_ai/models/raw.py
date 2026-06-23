from __future__ import annotations

from dataclasses import asdict, dataclass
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

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RawItem:
        return cls(**data)

