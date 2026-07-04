"""下游产物过期检测"""

from __future__ import annotations

from typing import Any

from news_from_ai.production.models import EventScript, EventScriptFile, ProductionStateFile
from news_from_ai.production.state import (
    load_production_state,
    save_production_state,
)


def check_script_stale(item: dict[str, Any], script: EventScript) -> bool:
    """检查单条播报稿是否过期（源内容有变化）

    通过比较当前源内容的哈希与脚本中存档的哈希来判断。
    """
    if not script.source_hash:
        return True

    title = str(item.get("title", ""))
    summary = str(item.get("summary", ""))
    content_excerpt = str(item.get("content_excerpt", "") or item.get("content_text", ""))

    import hashlib
    current_hash = hashlib.md5(
        f"{title}|{summary}|{content_excerpt}".encode()
    ).hexdigest()[:12]

    return current_hash != script.source_hash


def check_final_script_stale(
    event_scripts: EventScriptFile | None,
    production_state: ProductionStateFile | None,
) -> bool:
    """检查总播报稿是否过期

    当任何 enabled=true 的新闻的脚本状态发生变化时返回 True。
    """
    if production_state is None:
        return False
    if production_state.final_script_status == "not_started":
        return False

    # 检查是否有任何 enabled 的新闻脚本状态被修改
    for pit in production_state.items:
        if pit.enabled and pit.script_status == "stale":
            return True
        if pit.enabled and pit.review_status != "confirmed":
            return True

    return False


def mark_stale_on_translation_update(paths: Any, item_id: str) -> None:
    """翻译更新时，将对应新闻的播报稿标记为 stale

    P2-4 fix: 原子性地修改同一个 state 对象，避免多次读写导致状态覆盖。
    仅当 script_status 为 draft 或 confirmed 时才标记为 stale，
    避免将 not_started 的条目错误地推进到 stale 状态。
    """
    state = load_production_state(paths)
    if not state:
        return

    changed = False

    for it in state.items:
        if it.item_id == item_id:
            # 仅对 draft/confirmed 标记 stale
            if it.script_status in ("draft", "confirmed"):
                it.script_status = "stale"
                changed = True
            break

    # 如果总稿为 ready，也标记为 stale
    if state.final_script_status == "ready":
        state.final_script_status = "stale"
        changed = True

    if changed:
        save_production_state(paths, state)


def mark_stale_on_script_change(paths: Any) -> None:
    """单条 script 变化时，将总播报稿标记为 stale"""
    state = load_production_state(paths)
    if state and state.final_script_status == "ready":
        state.final_script_status = "stale"
        save_production_state(paths, state)


def mark_stale_on_reorder_or_toggle(paths: Any) -> None:
    """新增/移除/排序新闻或启用/禁用时，标记总播报稿为 stale"""
    state = load_production_state(paths)
    if state and state.final_script_status == "ready":
        state.final_script_status = "stale"
        save_production_state(paths, state)