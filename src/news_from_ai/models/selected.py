from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from news_from_ai.models.candidate import CandidateItem
from news_from_ai.models.raw import _expect_str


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
        # Validate root type: reject list, str, etc. (v0.12 contract fix)
        if not isinstance(data, dict):
            raise TypeError(
                f"SelectedFile.from_dict: expected dict, got {type(data).__name__}"
            )

        # Validate type for root-level fields
        raw_date = _expect_str(data.get("date", ""), "date")
        raw_selected_at = _expect_str(data.get("selected_at", ""), "selected_at")

        raw_items = data.get("items", [])
        if not isinstance(raw_items, list):
            raise TypeError(
                f"items: expected list, got {type(raw_items).__name__}"
            )

        return cls(
            date=raw_date,
            selected_at=raw_selected_at,
            items=[CandidateItem.from_dict(item) for item in raw_items],
        )


@dataclass
class ScriptPart:
    slide: int
    title: str
    text: str
    est_s: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

