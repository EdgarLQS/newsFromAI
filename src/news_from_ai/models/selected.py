from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from news_from_ai.models.candidate import CandidateItem


@dataclass
class SelectedFile:
    date: str
    selected_at: str
    items: list[CandidateItem]

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "selected_at": self.selected_at,
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SelectedFile:
        return cls(
            date=data["date"],
            selected_at=data.get("selected_at", ""),
            items=[CandidateItem.from_dict(item) for item in data.get("items", [])],
        )


@dataclass
class ScriptPart:
    slide: int
    title: str
    text: str
    est_s: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

