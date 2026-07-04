from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from news_from_ai.models.candidate import CandidateItem
from news_from_ai.models.selected import SelectedFile

PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}
EVENT_ORDER = {"new_event": 0, "ongoing_update": 1, "repeated": 2, "stale": 3}
FRESHNESS_ORDER = {"fresh": 0, "today": 1, "yesterday": 2, "older": 3}


def auto_select(
    candidate_data: dict[str, Any],
    count: int = 8,
    config: dict[str, Any] | None = None,
) -> SelectedFile:
    """Auto-select items from candidate data with optional language balance.

    Args:
        candidate_data: Candidate file data
        count: Number of items to select
        config: Optional config for language balance settings
    """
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

    # Apply language balance if enabled
    if config and config.get("curation", {}).get("language_balance", {}).get("enabled", False):
        selected = _apply_language_balance(selected, items, count, config)

    return SelectedFile(
        date=candidate_data["date"],
        selected_at=datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        items=selected,
    )


def _apply_language_balance(
    selected: list[CandidateItem],
    all_items: list[CandidateItem],
    count: int,
    config: dict[str, Any],
) -> list[CandidateItem]:
    """Apply language balance to selected items.

    Uses soft constraint: tries to achieve target_en_ratio ± tolerance,
    but prioritizes quality. If one side has insufficient candidates,
    uses high-quality items from the other side to fill.

    Returns a NEW list (does not modify input).
    """
    lang_config = config["curation"]["language_balance"]
    target_ratio = lang_config.get("target_en_ratio", 0.5)
    tolerance = lang_config.get("tolerance", 0.1)

    if not selected or count == 0:
        return list(selected)  # Return copy

    # Work on a copy to avoid modifying input
    result = list(selected)

    # Count current language distribution
    en_selected = [item for item in result if item.lang == "en"]
    zh_selected = [item for item in result if item.lang == "zh"]
    actual_ratio = len(en_selected) / len(result) if result else 0

    # If within tolerance, no adjustment needed
    if abs(actual_ratio - target_ratio) <= tolerance:
        return result

    # Need adjustment: try to get closer to target ratio
    target_en = int(count * target_ratio)

    # Get candidates not yet selected, sorted by score
    selected_ids = {item.id for item in result}
    en_candidates = [
        item for item in all_items if item.lang == "en" and item.id not in selected_ids
    ]
    zh_candidates = [
        item for item in all_items if item.lang == "zh" and item.id not in selected_ids
    ]
    en_candidates.sort(key=lambda x: x.score, reverse=True)
    zh_candidates.sort(key=lambda x: x.score, reverse=True)

    # Adjust English count
    if len(en_selected) < target_en:
        # Need more English: add from en_candidates, remove from zh_selected (lowest score first)
        shortfall = target_en - len(en_selected)
        to_add = en_candidates[:shortfall]
        to_remove = sorted(zh_selected, key=lambda x: x.score)[: len(to_add)]
        for item in to_remove:
            result.remove(item)
        result.extend(to_add)
    elif len(en_selected) > target_en:
        # Need less English: remove from en_selected (lowest score first), add from zh_candidates
        excess = len(en_selected) - target_en
        to_remove = sorted(en_selected, key=lambda x: x.score)[:excess]  # Remove LOWEST scoring
        to_add = zh_candidates[: len(to_remove)]
        for item in to_remove:
            result.remove(item)
        result.extend(to_add)

    # If still not enough items (due to insufficient candidates), fill from remaining
    if len(result) < count:
        result_ids = {item.id for item in result}
        remaining = [item for item in all_items if item.id not in result_ids]
        remaining.sort(key=lambda x: x.score, reverse=True)
        result.extend(remaining[: count - len(result)])

    return result[:count]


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
