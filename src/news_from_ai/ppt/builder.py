"""Deck outline builder.

The core algorithm of v0.7: converts selected news items + enriched context
into a DeckOutline with a fixed skeleton:
  cover → agenda → event pages × N → ending
"""

from __future__ import annotations

from typing import Any

from news_from_ai.ppt.models import DeckOutline, DeckPage, NewsContextItem

# Number of structural pages (cover + agenda + ending) added on top of event pages
STRUCTURAL_PAGES = 3


def _get_date_str(selected_data: dict[str, Any]) -> str:
    return selected_data.get("date", "unknown-date")


def _validate_items(selected_data: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate and return items from selected_data.

    Raises:
        ValueError: If items list is empty or missing.
    """
    items = selected_data.get("items", [])
    if not items:
        raise ValueError("无选中新闻，无法导出 PPT 项目包")
    return items


def _build_cover_page(
    page_no: int,
    selected_data: dict[str, Any],
) -> DeckPage:
    date_str = _get_date_str(selected_data)
    return DeckPage(
        page_no=page_no,
        page_type="cover",
        title=f"AI 资讯日报 · {date_str}",
        summary="AI 每日资讯汇总",
        notes_text=f"封面页 - AI 资讯日报 {date_str}",
    )


def _build_cover_page_with_script(
    page_no: int,
    selected_data: dict[str, Any],
    script_parts: list[dict[str, Any]] | None,
) -> DeckPage:
    """Build cover page, using script_parts slide 1 notes_text if available."""
    date_str = _get_date_str(selected_data)
    notes_text = f"封面页 - AI 资讯日报 {date_str}"
    if script_parts:
        for part in script_parts:
            if part.get("slide") == 1 and part.get("text"):
                notes_text = part["text"]
                break
    return DeckPage(
        page_no=page_no,
        page_type="cover",
        title=f"AI 资讯日报 · {date_str}",
        summary="AI 每日资讯汇总",
        notes_text=notes_text,
    )


def _build_agenda_page(
    page_no: int,
    items: list[dict[str, Any]],
    enriched: dict[str, NewsContextItem],
) -> DeckPage:
    bullets = []
    for i, item in enumerate(items, start=1):
        item_id = item.get("id", "")
        ctx = enriched.get(item_id)
        title = ctx.deck_title if ctx else (item.get("display_title") or item.get("title", ""))
        bullets.append(f"{i}. {title}")

    return DeckPage(
        page_no=page_no,
        page_type="agenda",
        title="今日内容",
        summary="今日 AI 资讯速览目录",
        bullets=bullets,
        notes_text="目录页 - 列出所有新闻标题",
    )


def _synthesize_event_notes(
    script_text: str,
    ctx: NewsContextItem | None,
) -> str:
    """Combine script narration with enriched context into a richer notes_text.

    Order: original script text → why_it_matters → source_facts highlights.
    """
    parts: list[str] = []
    if script_text:
        parts.append(script_text)

    if ctx:
        if ctx.why_it_matters:
            # Only append if it adds something beyond the script text
            why = ctx.why_it_matters.strip()
            if why and why not in script_text:
                parts.append(f"为什么重要：{why}")
        if ctx.source_facts and len(ctx.source_facts) > 0:
            fact = ctx.source_facts[0].strip()
            if fact and fact not in script_text:
                parts.append(f"资料来源：{fact}")

    return " ".join(parts) if parts else ""


def _build_event_pages(
    start_page: int,
    items: list[dict[str, Any]],
    enriched: dict[str, NewsContextItem],
    script_parts: list[dict[str, Any]] | None,
) -> list[DeckPage]:
    """Build one DeckPage per selected news item.

    Maps script_parts page order to event pages (script_parts slide 1=cover,
    2=agenda, 3=event1, etc.)
    """
    pages: list[DeckPage] = []
    # script_parts offset: slide 1=cover, first event starts at slide 2
    script_offset = 2  # script_parts index for first event page

    for idx, item in enumerate(items):
        page_no = start_page + idx
        item_id = item.get("id", "")
        ctx = enriched.get(item_id)

        title = ctx.deck_title if ctx else (item.get("display_title") or item.get("title", ""))
        summary = ctx.deck_summary if ctx else (
            item.get("display_summary") or item.get("summary", "")
        )
        key_points = ctx.key_points if ctx else ([summary] if summary else [])
        visual_hint = ctx.visual_hint if ctx else ""

        # Get notes_text from script_parts (if available)
        raw_notes = ""
        if script_parts:
            ep_idx = script_offset + idx
            for part in script_parts:
                if part.get("slide") == ep_idx:
                    raw_notes = part.get("text", "")
                    break

        # Synthesize richer notes from script + enriched context
        notes_text = _synthesize_event_notes(raw_notes, ctx)

        page = DeckPage(
            page_no=page_no,
            page_type="event",
            title=title,
            summary=summary,
            bullets=key_points,
            notes_text=notes_text,
            source_item_ids=[item_id],
            visual_hint=visual_hint,
        )
        pages.append(page)

    return pages


def _build_ending_page(
    page_no: int,
    date_str: str,
) -> DeckPage:
    return DeckPage(
        page_no=page_no,
        page_type="ending",
        title="感谢收听",
        summary=f"AI 资讯日报 · {date_str} · 播报完毕",
        notes_text="结束语 - 感谢收听，明天见",
    )


def _build_ending_page_with_script(
    page_no: int,
    date_str: str,
    script_parts: list[dict[str, Any]] | None,
) -> DeckPage:
    """Build ending page, using script_parts ending notes_text if available."""
    notes_text = "结束语 - 感谢收听，明天见"
    if script_parts:
        for part in script_parts:
            if part.get("title", "").strip() in ("结束语", "ending") and part.get("text"):
                notes_text = part["text"]
                break
    return DeckPage(
        page_no=page_no,
        page_type="ending",
        title="感谢收听",
        summary=f"AI 资讯日报 · {date_str} · 播报完毕",
        notes_text=notes_text,
    )


def build_deck_outline(
    selected_data: dict[str, Any],
    enriched: dict[str, NewsContextItem] | None = None,
) -> DeckOutline:
    """Build a DeckOutline from selected news items and enriched context.

    The skeleton is always:
      page 1: cover
      page 2: agenda (table of contents)
      pages 3..N+2: event pages (one per selected news item)
      page N+3: ending

    Args:
        selected_data: The selected.json parsed data (dict with "items" key).
        enriched: Item_id -> NewsContextItem mapping. If None, rule-based
                  enrichment is auto-generated inside the function.

    Returns:
        DeckOutline with all pages.

    Raises:
        ValueError: If items list is empty or missing.
    """
    items = _validate_items(selected_data)
    date_str = _get_date_str(selected_data)

    pages: list[DeckPage] = []

    # Page 1: cover
    pages.append(_build_cover_page(1, selected_data))

    # Page 2: agenda (toc)
    enriched_context = enriched or {}
    pages.append(_build_agenda_page(2, items, enriched_context))

    # Pages 3..N+2: event pages
    event_pages = _build_event_pages(
        start_page=3,
        items=items,
        enriched=enriched_context,
        script_parts=None,
    )
    pages.extend(event_pages)

    # Page N+3: ending
    total_events = len(items)
    ending_page_no = total_events + STRUCTURAL_PAGES
    pages.append(_build_ending_page(ending_page_no, date_str))

    return DeckOutline(date=date_str, pages=pages)


def build_deck_outline_with_script_parts(
    selected_data: dict[str, Any],
    script_parts_data: list[dict[str, Any]] | None,
    enriched: dict[str, NewsContextItem] | None = None,
) -> DeckOutline:
    """Build a DeckOutline with notes_text populated from script_parts.

    Same skeleton as build_deck_outline, but reads script_parts.json to fill
    each event page's notes_text with the corresponding narration script.

    Args:
        selected_data: The selected.json parsed data.
        script_parts_data: List of ScriptPart dicts from script_parts.json.
        enriched: Optional enriched context.

    Returns:
        DeckOutline with notes_text populated.

    Raises:
        ValueError: If items list is empty or missing.
    """
    items = _validate_items(selected_data)
    date_str = _get_date_str(selected_data)

    enriched_context = enriched or {}

    pages: list[DeckPage] = []

    # Page 1: cover (with script_parts notes if available)
    pages.append(_build_cover_page_with_script(1, selected_data, script_parts_data))

    # Page 2: agenda
    pages.append(_build_agenda_page(2, items, enriched_context))

    # Pages 3..N+2: event pages (with script_parts + enriched context for notes_text)
    event_pages = _build_event_pages(
        start_page=3,
        items=items,
        enriched=enriched_context,
        script_parts=script_parts_data,
    )
    pages.extend(event_pages)

    # Page N+3: ending (with script_parts notes if available)
    total_events = len(items)
    ending_page_no = total_events + STRUCTURAL_PAGES
    pages.append(_build_ending_page_with_script(ending_page_no, date_str, script_parts_data))

    return DeckOutline(date=date_str, pages=pages)