from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from news_from_ai.models.candidate import CandidateItem
from news_from_ai.models.selected import SelectedFile

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
EVENT_ORDER = {"new_event": 0, "ongoing_update": 1, "repeated": 2, "stale": 3}
FRESHNESS_ORDER = {"fresh": 0, "today": 1, "yesterday": 2, "older": 3}


def auto_select(candidate_data: dict[str, Any], count: int = 8) -> SelectedFile:
    items = _candidate_items(candidate_data)
    # 先按分数和质量信号排，再按发布时间和分类顺序做稳定兜底。
    category_order = {
        category_id: int(category.get("order", index))
        for index, (category_id, category) in enumerate(
            candidate_data.get("categories", {}).items()
        )
    }
    items.sort(key=lambda item: _auto_select_sort_key(item, category_order))
    selected = items[: max(0, count)]
    return SelectedFile(
        date=candidate_data["date"],
        selected_at=datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        items=selected,
    )


def _candidate_items(candidate_data: dict[str, Any]) -> list[CandidateItem]:
    items: list[CandidateItem] = []
    for category in candidate_data.get("categories", {}).values():
        items.extend(CandidateItem.from_dict(item) for item in category.get("items", []))
    return items


def _auto_select_sort_key(
    item: CandidateItem,
    category_order: dict[str, int],
) -> tuple[int, int, int, int, float, int, str]:
    # 分数越高越靠前；同分时优先高优先级、新事件、更鲜、更新更晚的条目。
    return (
        -item.score,
        PRIORITY_ORDER.get(item.priority_label, 99),
        EVENT_ORDER.get(item.event_status, 99),
        FRESHNESS_ORDER.get(item.freshness_status, 99),
        -_published_timestamp(item.published_at),
        category_order.get(item.category, 999),
        item.id,
    )


def _published_timestamp(value: str) -> float:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()
