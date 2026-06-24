"""Unit tests for ppt/builder.py — build_deck_outline()."""

from __future__ import annotations

import pytest

from news_from_ai.ppt.builder import (
    build_deck_outline,
    build_deck_outline_with_script_parts,
)
from news_from_ai.ppt.enrich import (
    _enhancement_cache_key,
    build_enriched_context,
)
from news_from_ai.ppt.models import DeckOutline
from news_from_ai.storage.json_io import read_json


def test_single_item_generates_correct_page_count(fixture_dir) -> None:
    """1 news item → 4 pages (cover + agenda + 1 event + ending)."""
    selected = read_json(fixture_dir / "selected_sample.json")
    outline = build_deck_outline(selected)
    assert len(outline.pages) == 4


def test_multi_items_generates_correct_page_count(fixture_dir) -> None:
    """5 news items → 8 pages (cover + agenda + 5 events + ending)."""
    selected = read_json(fixture_dir / "selected_multi.json")
    outline = build_deck_outline(selected)
    assert len(outline.pages) == 8


def test_three_item_count(fixture_dir) -> None:
    """3 items → 6 pages."""
    selected = read_json(fixture_dir / "selected_sample.json")
    # Clone to 3 items
    selected["items"] = selected["items"] * 3
    outline = build_deck_outline(selected)
    assert len(outline.pages) == 6


def test_eight_item_count(fixture_dir) -> None:
    """8 items → 11 pages."""
    selected = read_json(fixture_dir / "selected_sample.json")
    selected["items"] = selected["items"] * 8
    outline = build_deck_outline(selected)
    assert len(outline.pages) == 11


def test_empty_items_raises_value_error() -> None:
    """Empty items list must raise ValueError."""
    with pytest.raises(ValueError, match="无选中新闻"):
        build_deck_outline({"date": "2026-06-24", "items": []})


def test_missing_items_raises_value_error() -> None:
    """Missing items key must raise ValueError."""
    with pytest.raises(ValueError, match="无选中新闻"):
        build_deck_outline({"date": "2026-06-24"})


def test_first_page_is_cover(fixture_dir) -> None:
    """Page 1 must be cover type."""
    selected = read_json(fixture_dir / "selected_multi.json")
    outline = build_deck_outline(selected)
    assert outline.pages[0].page_type == "cover"


def test_second_page_is_agenda(fixture_dir) -> None:
    """Page 2 must be agenda type."""
    selected = read_json(fixture_dir / "selected_multi.json")
    outline = build_deck_outline(selected)
    assert outline.pages[1].page_type == "agenda"


def test_last_page_is_ending(fixture_dir) -> None:
    """Last page must be ending type."""
    selected = read_json(fixture_dir / "selected_multi.json")
    outline = build_deck_outline(selected)
    assert outline.pages[-1].page_type == "ending"


def test_event_pages_are_event_type(fixture_dir) -> None:
    """Pages 3..N+2 must be event type."""
    selected = read_json(fixture_dir / "selected_multi.json")
    outline = build_deck_outline(selected)
    for page in outline.pages[2:-1]:
        msg = f"Page {page.page_no} is {page.page_type}, expected event"
        assert page.page_type == "event", msg


def test_event_count_matches_items(fixture_dir) -> None:
    """Number of event pages === number of selected items."""
    selected = read_json(fixture_dir / "selected_multi.json")
    items = selected["items"]
    outline = build_deck_outline(selected)
    event_pages = [p for p in outline.pages if p.page_type == "event"]
    assert len(event_pages) == len(items)


def test_each_event_binds_one_source_item(fixture_dir) -> None:
    """Each event page must have exactly one source_item_id."""
    selected = read_json(fixture_dir / "selected_multi.json")
    outline = build_deck_outline(selected)
    for page in outline.pages[2:-1]:
        assert len(page.source_item_ids) == 1, (
            f"Page {page.page_no} has {len(page.source_item_ids)} source items"
        )


def test_event_source_item_ids_match_item_order(fixture_dir) -> None:
    """Event pages source_item_ids should match item order in selected.json."""
    selected = read_json(fixture_dir / "selected_multi.json")
    items = selected["items"]
    outline = build_deck_outline(selected)
    for idx, page in enumerate(outline.pages[2:-1]):
        assert page.source_item_ids[0] == items[idx]["id"]


def test_agenda_bullets_list_all_titles(fixture_dir) -> None:
    """Agenda bullets must list all event deck_titles."""
    selected = read_json(fixture_dir / "selected_multi.json")
    # Build enriched context for display titles
    config = {"llm": {"daily_limit": 100}}
    enriched, _ = build_enriched_context(config, selected["items"])
    outline = build_deck_outline(selected, enriched)
    agenda = outline.pages[1]
    for idx, item in enumerate(selected["items"]):
        ctx = enriched[item["id"]]
        assert agenda.bullets[idx] == f"{idx+1}. {ctx.deck_title}"


def test_outline_is_deck_outline_type(fixture_dir) -> None:
    """build_deck_outline must return a DeckOutline."""
    selected = read_json(fixture_dir / "selected_multi.json")
    outline = build_deck_outline(selected)
    assert isinstance(outline, DeckOutline)


def test_notes_text_from_script_parts(fixture_dir) -> None:
    """Event pages should have notes_text from script_parts when provided."""
    selected = read_json(fixture_dir / "selected_multi.json")
    script_parts = read_json(fixture_dir / "script_parts_multi.json")
    outline = build_deck_outline_with_script_parts(selected, script_parts)
    # Event page 1 (page 3) should have script_parts slide 2 text
    event_page_1 = outline.pages[2]
    expected_text = script_parts[1]["text"]  # slide 2
    assert event_page_1.notes_text == expected_text


def test_ending_page_no_correct(fixture_dir) -> None:
    """Ending page should have page_no = items + 3."""
    selected = read_json(fixture_dir / "selected_multi.json")
    items = selected["items"]
    outline = build_deck_outline(selected)
    ending = outline.pages[-1]
    assert ending.page_no == len(items) + 3


def test_cover_has_date(fixture_dir) -> None:
    """Cover title should include date."""
    selected = read_json(fixture_dir / "selected_sample.json")
    outline = build_deck_outline(selected)
    cover = outline.pages[0]
    assert "2026-06-23" in cover.title


def test_cache_key_differs_with_different_summary() -> None:
    """Cache key must change when summary differs, even if title is the same."""
    model = "gpt-4"
    title = "OpenAI launches GPT-5"

    key_with_summary_a = _enhancement_cache_key(
        model, title, summary="GPT-5 details", source="techcrunch"
    )
    key_with_summary_b = _enhancement_cache_key(
        model, title, summary="GPT-5 pricing", source="techcrunch"
    )

    assert key_with_summary_a != key_with_summary_b


def test_cache_key_differs_with_different_source() -> None:
    """Cache key must change when source differs, even if title and summary are same."""
    model = "gpt-4"
    title = "OpenAI launches GPT-5"
    summary = "Details about GPT-5 launch"

    key_source_a = _enhancement_cache_key(
        model, title, summary, source="techcrunch"
    )
    key_source_b = _enhancement_cache_key(
        model, title, summary, source="theverge"
    )

    assert key_source_a != key_source_b


def test_cache_key_same_with_identical_inputs() -> None:
    """Cache key must be identical when all inputs are the same."""
    model = "gpt-4"
    title = "OpenAI launches GPT-5"
    summary = "Details about GPT-5 launch"
    source = "techcrunch"

    key1 = _enhancement_cache_key(model, title, summary, source)
    key2 = _enhancement_cache_key(model, title, summary, source)

    assert key1 == key2


def test_cache_key_differs_with_different_model() -> None:
    """Cache key must change when model differs, even if all content is the same."""
    title = "OpenAI launches GPT-5"
    summary = "Details about GPT-5 launch"
    source = "techcrunch"

    key_model_a = _enhancement_cache_key("gpt-4", title, summary, source)
    key_model_b = _enhancement_cache_key("claude-3", title, summary, source)

    assert key_model_a != key_model_b
