"""production_state.json 的读写与操作"""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime
from typing import Any

from news_from_ai.production.models import (
    EventScriptFile,
    ProductionItemState,
    ProductionStateFile,
    TranslationFile,
    TranslationItem,
)
from news_from_ai.storage.json_io import read_json, write_json_atomic

try:
    from datetime import UTC
except ImportError:
    from datetime import timezone
    UTC = timezone.utc  # noqa: UP017

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _compute_source_hash(item: dict[str, Any]) -> str:
    """计算新闻源的哈希值，用于检测内容变化"""
    content = item.get("content_excerpt", "") or item.get("content_text", "")
    raw = f"{item.get('title', '')}|{item.get('summary', '')}|{content}"
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


def load_production_state(paths: Any) -> ProductionStateFile | None:
    """载入 production_state.json，不存在时返回 None"""
    if not paths.production_state_json.exists():
        return None
    try:
        data = read_json(paths.production_state_json)
        if not isinstance(data, dict):
            return None
        return ProductionStateFile.from_dict(data)
    except (FileNotFoundError, ValueError, TypeError, Exception):
        return None


def load_translations(paths: Any) -> TranslationFile | None:
    """载入 event_translations.json，不存在时返回 None"""
    if not paths.event_translations_json.exists():
        return None
    try:
        data = read_json(paths.event_translations_json)
        if not isinstance(data, dict):
            return None
        return TranslationFile.from_dict(data)
    except (FileNotFoundError, ValueError, TypeError, Exception):
        return None


def load_scripts(paths: Any) -> EventScriptFile | None:
    """载入 event_scripts.json，不存在时返回 None"""
    if not paths.event_scripts_json.exists():
        return None
    try:
        data = read_json(paths.event_scripts_json)
        if not isinstance(data, dict):
            return None
        return EventScriptFile.from_dict(data)
    except (FileNotFoundError, ValueError, TypeError, Exception):
        return None


def save_production_state(paths: Any, state: ProductionStateFile) -> None:
    """保存 production_state.json"""
    state.updated_at = _now_iso()
    paths.ensure_output_dir()
    write_json_atomic(paths.production_state_json, state.to_dict())


def initialize_from_selected(paths: Any, selected_data: dict[str, Any]) -> ProductionStateFile:
    """从 selected.json 初始化 production_state.json

    幂等操作：如果 production_state.json 已存在，执行 reconcile 而非覆盖，
    保留用户已进行的制作编辑进度，同时同步新增/移除的条目。

    P1-3 fix: 初始化时计算每个条目的 source_hash，用于 reconcile 检测内容变化。
    """
    existing = load_production_state(paths)
    if existing is not None:
        return reconcile_production_state(paths, selected_data, existing)

    now = _now_iso()
    date = str(selected_data.get("date", paths.date))

    items_raw = selected_data.get("items", [])
    if not isinstance(items_raw, list):
        items_raw = []

    production_items: list[ProductionItemState] = []
    for idx, item in enumerate(items_raw):
        if not isinstance(item, dict):
            continue
        item_id = str(item.get("id", f"item_{idx}"))
        lang = str(item.get("lang", "")).lower()

        if lang in ("zh", "zh-cn", "cn"):
            translation_status = "not_needed"
        elif lang in ("en", "en-us", "en-gb"):
            translation_status = "not_requested"
        else:
            translation_status = "unknown"

        production_items.append(ProductionItemState(
            item_id=item_id,
            enabled=True,
            order=idx + 1,
            translation_status=translation_status,
            source_hash=_compute_source_hash(item),
        ))

    # v0.14.7: 从 selected_data 提取 selection_generation_id
    selection_gen_id = selected_data.get("selection_generation_id")

    state = ProductionStateFile(
        date=date,
        created_at=now,
        updated_at=now,
        items=production_items,
        selection_generation_id=selection_gen_id,
    )
    save_production_state(paths, state)
    return state


def reconcile_production_state(
    paths: Any,
    selected_data: dict[str, Any],
    existing: ProductionStateFile,
) -> ProductionStateFile:
    """协调 production_state 与 selected.json 的差异

    P1-3: 重新保存选择时，保持已有条目状态，初始化新增条目，
    移除不在 selected.json 中的幽灵条目，并在有变化时标记总稿 stale。
    """
    items_raw = selected_data.get("items", [])
    if not isinstance(items_raw, list):
        items_raw = []

    selected_ids: list[str] = []
    selected_item_map: dict[str, dict[str, Any]] = {}
    for _idx, item in enumerate(items_raw):
        if isinstance(item, dict):
            sid = str(item.get("id", ""))
            selected_ids.append(sid)
            if sid:
                selected_item_map[sid] = item

    existing_map = {it.item_id: it for it in existing.items}
    changed = False

    # P1-3 fix: 检查内容变化，重置已变化的条目的 review/translation/script 状态
    for pit in existing.items:
        if pit.item_id not in selected_item_map:
            continue
        sel_item = selected_item_map[pit.item_id]
        new_hash = _compute_source_hash(sel_item)
        # 如果之前没有 source_hash 或 hash 发生变化，需要重置
        if pit.source_hash and pit.source_hash != new_hash:
            logger.info(
                "内容变化: %s (hash %s → %s)，重置制作状态",
                pit.item_id, pit.source_hash, new_hash,
            )
            pit.review_status = "pending"
            pit.translation_status = (
                "not_requested" if pit.translation_status in ("done", "failed", "stale")
                else pit.translation_status
            )
            pit.script_status = "not_started"
            changed = True
        # 更新 source_hash（首次或变化后）
        if pit.source_hash != new_hash:
            pit.source_hash = new_hash
            changed = True

    # 检查是否有需要移除的幽灵条目（在 production_state 但不在 selected）
    items_to_remove = [it.item_id for it in existing.items if it.item_id not in selected_ids]
    if items_to_remove:
        existing.items = [it for it in existing.items if it.item_id in selected_ids]
        changed = True

    # 检查是否有需要新增的条目
    max_order = max((it.order for it in existing.items), default=0)
    for idx, item_id in enumerate(selected_ids):
        if not item_id:
            continue
        if item_id not in existing_map:
            # 新增条目
            item_data = (
                items_raw[idx]
                if idx < len(items_raw) and isinstance(items_raw[idx], dict)
                else {}
            )
            lang = str(item_data.get("lang", "")).lower()

            if lang in ("zh", "zh-cn", "cn"):
                translation_status = "not_needed"
            elif lang in ("en", "en-us", "en-gb"):
                translation_status = "not_requested"
            else:
                translation_status = "unknown"

            max_order += 1
            new_item = ProductionItemState(
                item_id=item_id,
                enabled=True,
                order=max_order,
                translation_status=translation_status,
                source_hash=_compute_source_hash(item_data),
            )
            existing.items.append(new_item)
            existing_map[item_id] = new_item
            changed = True

    # 如果有变化，标记总稿为 stale
    if changed:
        if existing.final_script_status == "ready":
            existing.final_script_status = "stale"
        # v0.14.7: 同步 selection_generation_id
        new_gen_id = selected_data.get("selection_generation_id")
        if new_gen_id:
            existing.selection_generation_id = new_gen_id
        save_production_state(paths, existing)
    else:
        # v0.14.7: 即使无其他变化也同步 selection_generation_id
        new_gen_id = selected_data.get("selection_generation_id")
        if new_gen_id and existing.selection_generation_id != new_gen_id:
            existing.selection_generation_id = new_gen_id
            save_production_state(paths, existing)

    return existing


def add_items(
    paths: Any, item_ids: list[str], candidate_data: dict[str, Any]
) -> tuple[list[ProductionItemState], list[dict[str, str]]]:
    """从候选池加入新闻到制作项目

    P1-1 fix: 先全量校验所有 item_ids，确认无致命错误后再一次性修改状态并保存。
    避免部分失败造成 production_state 与 selected.json 不一致。

    返回 (新增的 items, 错误列表)
    错误项格式: {"item_id": "...", "code": "already_exists"|"not_found", "message": "..."}
    """
    state = load_production_state(paths)
    if state is None:
        return [], [{"item_id": "", "code": "no_state", "message": "制作项目未初始化"}]

    # Build candidate items map
    candidate_items: dict[str, dict[str, Any]] = {}
    categories = candidate_data.get("categories", {})
    if isinstance(categories, dict):
        for cat_data in categories.values():
            if not isinstance(cat_data, dict):
                continue
            cat_items = cat_data.get("items", [])
            if isinstance(cat_items, list):
                for citem in cat_items:
                    if isinstance(citem, dict):
                        cid = citem.get("id", "")
                        if cid:
                            candidate_items[cid] = citem

    # Build current state item map
    current_items = {it.item_id: it for it in state.items}

    # P1-1 fix: Phase 1 — 全量校验所有 item_ids，致命错误（not_found）立即返回，不修改状态
    not_found_ids: list[str] = []
    already_exists_ids: list[str] = []
    valid_new_ids: list[str] = []

    for item_id in item_ids:
        if item_id in current_items:
            existing = current_items[item_id]
            if existing.enabled:
                already_exists_ids.append(item_id)
            else:
                valid_new_ids.append(item_id)  # 恢复已禁用的条目
        elif item_id in candidate_items:
            valid_new_ids.append(item_id)
        else:
            not_found_ids.append(item_id)

    # 存在 not_found 时，不修改任何状态，直接返回全部错误
    if not_found_ids:
        errors: list[dict[str, str]] = []
        for nid in not_found_ids:
            errors.append({
                "item_id": nid,
                "code": "not_found",
                "message": f"新闻 {nid} 不在候选池中",
            })
        for aid in already_exists_ids:
            errors.append({
                "item_id": aid,
                "code": "already_exists",
                "message": f"新闻 {aid} 已在制作项目中",
            })
        return [], errors

    # P1-1 fix: Phase 2 — 全量校验通过（无 not_found），一次性应用所有变更
    added: list[ProductionItemState] = []
    skipped_errors: list[dict[str, str]] = []

    for item_id in item_ids:
        if item_id in current_items:
            existing = current_items[item_id]
            if existing.enabled:
                skipped_errors.append({
                    "item_id": item_id,
                    "code": "already_exists",
                    "message": f"新闻 {item_id} 已在制作项目中",
                })
            else:
                # Restore disabled item
                existing.enabled = True
                existing.review_status = "pending"
                existing.order = max((it.order for it in state.items), default=0) + len(added) + 1
                added.append(existing)
        elif item_id in candidate_items:
            citem = candidate_items[item_id]
            lang = str(citem.get("lang", "")).lower()
            if lang in ("zh", "zh-cn", "cn"):
                translation_status = "not_needed"
            elif lang in ("en", "en-us", "en-gb"):
                translation_status = "not_requested"
            else:
                translation_status = "unknown"

            new_order = max((it.order for it in state.items), default=0) + len(added) + 1
            new_item = ProductionItemState(
                item_id=item_id,
                enabled=True,
                order=new_order,
                translation_status=translation_status,
                source_hash=_compute_source_hash(citem),
            )
            state.items.append(new_item)
            added.append(new_item)

    # Phase 3 — 原子化保存
    if added:
        save_production_state(paths, state)

    return added, skipped_errors


def disable_item(paths: Any, item_id: str) -> bool:
    """禁用新闻（enabled=false，不删除）"""
    state = load_production_state(paths)
    if state is None:
        return False
    for it in state.items:
        if it.item_id == item_id:
            it.enabled = False
            save_production_state(paths, state)
            return True
    return False


def restore_item(paths: Any, item_id: str) -> bool:
    """恢复已禁用的新闻（enabled=true, review_status=pending）"""
    state = load_production_state(paths)
    if state is None:
        return False
    for it in state.items:
        if it.item_id == item_id:
            it.enabled = True
            it.review_status = "pending"
            save_production_state(paths, state)
            return True
    return False


def reorder_items(paths: Any, ordered_ids: list[str]) -> bool:
    """调整新闻顺序

    ordered_ids 必须包含当前 production_state 中的全部 item_id（含 disabled）
    """
    state = load_production_state(paths)
    if state is None:
        return False

    current_ids = {it.item_id for it in state.items}
    if set(ordered_ids) != current_ids:
        return False

    order_map = {item_id: idx + 1 for idx, item_id in enumerate(ordered_ids)}
    for it in state.items:
        if it.item_id in order_map:
            it.order = order_map[it.item_id]

    save_production_state(paths, state)
    return True


def confirm_item(paths: Any, item_id: str, scripts: EventScriptFile | None) -> tuple[bool, str]:
    """确认单条新闻

    确认条件：
    1. enabled=true
    2. event_scripts.json 中存在脚本
    3. 脚本非空
    4. script_status = draft

    Returns:
        (success, message)
    """
    state = load_production_state(paths)
    if state is None:
        return False, "制作项目未初始化"

    target = None
    for it in state.items:
        if it.item_id == item_id:
            target = it
            break

    if target is None:
        return False, f"新闻 {item_id} 不在制作项目中"

    if not target.enabled:
        return False, "此新闻已禁用，无法确认"

    if target.script_status == "not_started":
        return False, "请先生成播报稿"
    if target.script_status == "failed":
        return False, "播报稿生成失败，请先重新生成"
    if target.script_status == "stale":
        return False, "播报稿已过期，请先重新生成或保存"

    # Check that script content exists
    if scripts:
        script_found = any(s.item_id == item_id and s.script.strip() for s in scripts.items)
        if not script_found:
            return False, "播报稿内容为空，请先生成或保存稿件"
    else:
        return False, "播报稿文件尚未创建，请先通过'生成播报稿'或'保存修改'创建稿件"

    target.review_status = "confirmed"
    target.script_status = "confirmed"
    save_production_state(paths, state)
    return True, "已确认"


def save_translation(
    paths: Any,
    item_id: str,
    source_lang: str,
    translated_title: str,
    translated_summary: str,
    translated_excerpt: str,
    fields_to_update: list[str] | None = None,
) -> TranslationFile:
    """保存翻译结果到 event_translations.json

    P2-8 fix: 当 fields_to_update 指定时，只更新指定字段，保留其他字段的现有值。
    这避免局部翻译用空字符串覆盖已保存的内容。
    """
    translations = load_translations(paths)
    if translations is None:
        translations = TranslationFile(date=paths.date, items=[])

    # Update or append
    existing = None
    for t in translations.items:
        if t.item_id == item_id:
            existing = t
            break

    now = _now_iso()
    if existing:
        # P2-8: 如果指定了字段列表，只更新指定字段，保留其他字段
        if fields_to_update:
            if "title" in fields_to_update:
                existing.translated_title = translated_title
            if "summary" in fields_to_update:
                existing.translated_summary = translated_summary
            if "content_excerpt" in fields_to_update:
                existing.translated_excerpt = translated_excerpt
        else:
            # 全量更新
            existing.translated_title = translated_title
            existing.translated_summary = translated_summary
            existing.translated_excerpt = translated_excerpt
        existing.updated_at = now
    else:
        translations.items.append(TranslationItem(
            item_id=item_id,
            source_lang=source_lang,
            target_lang="zh-CN",
            translated_title=translated_title,
            translated_summary=translated_summary,
            translated_excerpt=translated_excerpt,
            updated_at=now,
        ))

    paths.ensure_output_dir()
    write_json_atomic(paths.event_translations_json, translations.to_dict())

    # Update production_state
    state = load_production_state(paths)
    if state:
        for it in state.items:
            if it.item_id == item_id:
                it.translation_status = "done"
                save_production_state(paths, state)
                break

    return translations


def save_script(
    paths: Any,
    item_id: str,
    script: str,
    source_hash: str = "",
    target_length: int = 200,
    output_purpose: str = "daily_briefing",
) -> EventScriptFile:
    """保存单条播报稿到 event_scripts.json"""
    from news_from_ai.production.models import EventScript as EScript

    scripts = load_scripts(paths)
    if scripts is None:
        scripts = EventScriptFile(date=paths.date, items=[])

    now = _now_iso()
    word_count = len(script)

    existing = None
    for s in scripts.items:
        if s.item_id == item_id:
            existing = s
            break

    if existing:
        existing.script = script
        existing.word_count = word_count
        existing.source_hash = source_hash
        existing.updated_at = now
        existing.target_length = target_length
        existing.output_purpose = output_purpose
    else:
        scripts.items.append(EScript(
            item_id=item_id,
            script=script,
            word_count=word_count,
            source_hash=source_hash,
            updated_at=now,
            target_length=target_length,
            output_purpose=output_purpose,
        ))

    paths.ensure_output_dir()
    write_json_atomic(paths.event_scripts_json, scripts.to_dict())

    # Update production_state
    state = load_production_state(paths)
    if state:
        for it in state.items:
            if it.item_id == item_id:
                it.script_status = "draft"
                save_production_state(paths, state)
                break

    return scripts


def update_script_status(
    paths: Any,
    item_id: str,
    new_status: str,
) -> bool:
    """更新单条新闻的 script_status"""
    state = load_production_state(paths)
    if state is None:
        return False
    for it in state.items:
        if it.item_id == item_id:
            it.script_status = new_status
            save_production_state(paths, state)
            return True
    return False


def update_translation_status(
    paths: Any,
    item_id: str,
    new_status: str,
) -> bool:
    """更新单条新闻的 translation_status"""
    state = load_production_state(paths)
    if state is None:
        return False
    for it in state.items:
        if it.item_id == item_id:
            it.translation_status = new_status
            save_production_state(paths, state)
            return True
    return False


def set_final_script_status(paths: Any, status: str) -> bool:
    """设置总播报稿的状态"""
    state = load_production_state(paths)
    if state is None:
        return False
    state.final_script_status = status
    save_production_state(paths, state)
    return True


def get_item_state(paths: Any, item_id: str) -> ProductionItemState | None:
    """获取单条新闻的状态"""
    state = load_production_state(paths)
    if state is None:
        return None
    for it in state.items:
        if it.item_id == item_id:
            return it
    return None


def build_progress(state: ProductionStateFile) -> dict[str, Any]:
    """从 production_state 构建进度统计"""
    total = len(state.items)
    enabled = sum(1 for it in state.items if it.enabled)
    confirmed = sum(
        1 for it in state.items
        if it.enabled and it.review_status == "confirmed" and it.script_status == "confirmed"
    )
    translated = sum(
        1 for it in state.items
        if it.enabled and it.translation_status in ("done", "not_needed")
    )
    script_done = sum(
        1 for it in state.items
        if it.enabled and it.script_status in ("draft", "confirmed")
    )
    all_enabled_confirmed = (
        enabled > 0
        and all(
            it.review_status == "confirmed" and it.script_status == "confirmed"
            for it in state.items
            if it.enabled
        )
    )

    return {
        "total": total,
        "enabled": enabled,
        "confirmed": confirmed,
        "translated": translated,
        "script_done": script_done,
        "all_enabled_confirmed": all_enabled_confirmed,
    }


def load_ppt_outline(paths: Any) -> dict[str, Any] | None:
    """载入 ppt_outline.json，不存在时返回 None"""
    if not paths.ppt_outline_json.exists():
        return None
    try:
        return read_json(paths.ppt_outline_json)
    except (FileNotFoundError, ValueError, Exception):
        return None


def load_image_prompts(paths: Any) -> dict[str, Any] | None:
    """载入 image_prompts.json，不存在时返回 None"""
    if not paths.image_prompts_json.exists():
        return None
    try:
        return read_json(paths.image_prompts_json)
    except (FileNotFoundError, ValueError, Exception):
        return None


def load_ppt_style(paths: Any) -> dict[str, Any] | None:
    """载入 ppt_style.json，不存在时返回 None"""
    if not paths.ppt_style_json.exists():
        return None
    try:
        return read_json(paths.ppt_style_json)
    except (FileNotFoundError, ValueError, Exception):
        return None


def set_ppt_outline_status(paths: Any, status: str) -> bool:
    """设置 PPT 大纲状态"""
    state = load_production_state(paths)
    if state is None:
        return False
    state.ppt_outline_status = status
    save_production_state(paths, state)
    return True


def mark_ppt_outline_stale_if_needed(paths: Any) -> None:
    """v0.13 写接口成功后调用：如果 ppt_outline_status 为 draft 或 ready，标记 stale

    规则：
    - not_started 保持 not_started（还没生成过，无所谓过期）
    - failed 保持 failed（除非重新生成成功，否则不变）
    """
    state = load_production_state(paths)
    if not state:
        return
    if state.ppt_outline_status in ("draft", "ready"):
        state.ppt_outline_status = "stale"
        save_production_state(paths, state)
