from __future__ import annotations

from news_from_ai.acquisition.cleaner import clean_entry

SOURCE = {
    "id": "techcrunch-ai",
    "name": "TechCrunch AI",
    "type": "rss",
    "tier": "core",
    "lang": "en",
}


def test_clean_entry_handles_html_and_missing_published() -> None:
    item = clean_entry(
        {
            "title": "  <b>GPT-5</b> launches  ",
            "summary": "<p>Hello <strong>world</strong></p>",
            "link": "https://example.com",
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.title == "GPT-5 launches"
    assert item.summary == "Hello world"
    assert item.published_at == "2026-06-23T10:00:00Z"


def test_clean_entry_marks_missing_title() -> None:
    item = clean_entry({"summary": "No title"}, SOURCE, crawled_at="2026-06-23T10:00:00Z")
    assert item.error == "missing_title"

