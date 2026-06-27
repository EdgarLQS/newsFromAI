"""数据校验 — PPT 大纲和图片提示词校验"""

from __future__ import annotations

from typing import Any

from news_from_ai.ppt_outline.models import (
    SLIDE_TYPES,
    ImagePromptsFile,
    PptOutlineFile,
    SLIDE_ID_PATTERN,
)


def validate_ppt_outline(outline: PptOutlineFile, enabled_item_ids: list[str]) -> list[str]:
    """校验 PPT 大纲，返回错误列表

    校验项：
    - slide_id 唯一
    - order 连续（从 1 递增）
    - slide.type 合法
    - 每条 enabled 新闻至少有一个 news_event slide
    - news_event 必须有 item_id
    - key_signals 的 source_item_ids 不能为空且必须存在于 enabled_item_ids 中
    """
    errors: list[str] = []

    # 必需的结构页
    slide_types_present = {s.type for s in outline.slides}
    required_types = {"cover", "key_signals", "outro"}
    missing_types = sorted(required_types - slide_types_present)
    if missing_types:
        errors.append(f"ppt 大纲缺少必要 slide 类型: {', '.join(missing_types)}")

    # slide_id 唯一
    slide_ids = [s.slide_id for s in outline.slides]
    if len(slide_ids) != len(set(slide_ids)):
        from collections import Counter

        dupes = {sid for sid, cnt in Counter(slide_ids).items() if cnt > 1}
        errors.append(f"slide_id 不唯一: {', '.join(sorted(dupes))}")

    if not outline.slides:
        errors.append("slides 列表不能为空")
        return errors

    # order 连续（从 1 递增）
    orders = [s.order for s in outline.slides]
    expected_orders = list(range(1, len(outline.slides) + 1))
    if orders != expected_orders:
        errors.append(
            f"order 不连续（期望 {expected_orders[0]}-{expected_orders[-1]}，实际 {orders}"
        )

    # slide.type 合法
    for slide in outline.slides:
        if slide.type not in SLIDE_TYPES:
            errors.append(f"slide {slide.slide_id}: 非法 type {slide.type!r}")

    # news_event 必须有 item_id
    for slide in outline.slides:
        if slide.type == "news_event" and not slide.item_id:
            errors.append(f"slide {slide.slide_id}: news_event 必须指定 item_id")

    # 每条 enabled 新闻至少有一个 news_event slide
    covered_item_ids = {s.item_id for s in outline.slides if s.type == "news_event" and s.item_id}
    for eid in enabled_item_ids:
        if eid not in covered_item_ids:
            errors.append(f"enabled 新闻 {eid} 没有对应的 news_event slide")

    # key_signals 的 source_item_ids 不能为空
    for slide in outline.slides:
        if slide.type == "key_signals":
            if not slide.source_item_ids:
                errors.append(f"slide {slide.slide_id}: key_signals 的 source_item_ids 不能为空")
            else:
                missing = [sid for sid in slide.source_item_ids if sid not in enabled_item_ids]
                if missing:
                    errors.append(
                        f"slide {slide.slide_id}: source_item_ids 中的 "
                        f"{', '.join(missing)} 不在 enabled 新闻中"
                    )

    return errors


def validate_image_prompts(
    prompts: ImagePromptsFile,
    outline: PptOutlineFile,
) -> list[str]:
    """校验图片提示词，返回错误列表

    校验项：
    - prompt_id 唯一
    - 每个 news_event slide 必须有对应的 prompt
    - 所有 prompt.slide_id 必须在 outline 中存在
    - news_event slide 的 visual_prompt_id 必须与 prompt.prompt_id 一致
    - 不允许 stale prompt 参与确认
    """
    errors: list[str] = []

    # prompt_id 唯一
    prompt_ids = [p.prompt_id for p in prompts.items]
    if len(prompt_ids) != len(set(prompt_ids)):
        from collections import Counter

        dupes = {pid for pid, cnt in Counter(prompt_ids).items() if cnt > 1}
        errors.append(f"prompt_id 不唯一: {', '.join(sorted(dupes))}")

    slide_ids = [p.slide_id for p in prompts.items]
    if len(slide_ids) != len(set(slide_ids)):
        from collections import Counter

        dupes = {sid for sid, cnt in Counter(slide_ids).items() if cnt > 1}
        errors.append(f"prompt.slide_id 不唯一: {', '.join(sorted(dupes))}")

    if not prompts.items:
        errors.append("image prompts 列表不能为空")
        return errors

    # outline slide_id map
    outline_slides = {s.slide_id: s for s in outline.slides}
    prompts_by_slide_id = {p.slide_id: p for p in prompts.items}

    # 每个 news_event slide 必须有对应的 prompt
    for slide in outline.slides:
        if slide.type != "news_event":
            continue
        prompt = prompts_by_slide_id.get(slide.slide_id)
        if prompt is None:
            errors.append(f"slide {slide.slide_id}: 缺少对应的 image_prompt")
            continue
        if not slide.visual_prompt_id:
            errors.append(f"slide {slide.slide_id}: 缺少 visual_prompt_id")
        elif prompt.prompt_id != slide.visual_prompt_id:
            errors.append(
                f"slide {slide.slide_id}: visual_prompt_id {slide.visual_prompt_id!r} "
                f"与 prompt_id {prompt.prompt_id!r} 不一致"
            )
        if prompt.status == "stale":
            errors.append(f"slide {slide.slide_id}: 对应的 image_prompt 已过期 (stale)")

    # 所有 prompt.slide_id 必须在 outline 中存在
    for prompt in prompts.items:
        if prompt.slide_id not in outline_slides:
            errors.append(
                f"prompt {prompt.prompt_id}: slide_id {prompt.slide_id!r} 不在 ppt_outline 中"
            )

    return errors


def validate_save_ppt_outline_request(data: dict[str, Any]) -> list[str]:
    """校验保存 PPT 大纲的请求体"""
    errors: list[str] = []
    ppt_outline = data.get("ppt_outline")
    if not isinstance(ppt_outline, dict):
        errors.append("ppt_outline 必须是对象")
        return errors

    slides = ppt_outline.get("slides", [])
    if not isinstance(slides, list):
        errors.append("ppt_outline.slides 必须是列表")
        return errors

    if not slides:
        errors.append("slides 不能为空")
        return errors

    # 校验每页
    slide_ids_seen: set[str] = set()
    orders: list[int] = []
    for i, slide in enumerate(slides):
        if not isinstance(slide, dict):
            errors.append(f"slides[{i}] 必须是对象")
            continue

        sid = slide.get("slide_id", "")
        if not sid:
            errors.append(f"slides[{i}] 缺少 slide_id")
        elif not SLIDE_ID_PATTERN.fullmatch(sid):
            errors.append(
                f"slides[{i}].slide_id 非法: 必须匹配 {SLIDE_ID_PATTERN.pattern!r}"
            )
        elif sid in slide_ids_seen:
            errors.append(f"slide_id {sid!r} 重复")
        else:
            slide_ids_seen.add(sid)

        order = slide.get("order")
        if not isinstance(order, int) or isinstance(order, bool):
            errors.append(f"slide {sid}: order 必须是整数")
        else:
            orders.append(order)

        stype = slide.get("type", "")
        if stype not in SLIDE_TYPES:
            errors.append(f"slide {sid}: 非法 type {stype!r}")

        if stype == "news_event" and not slide.get("item_id"):
            errors.append(f"slide {sid}: news_event 必须指定 item_id")

    if orders:
        expected = list(range(1, len(orders) + 1))
        if orders != expected:
            errors.append(f"order 不连续（期望 {expected[0]}-{expected[-1]}，实际 {orders}）")

    return errors
