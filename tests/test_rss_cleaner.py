from __future__ import annotations

from news_from_ai.acquisition.cleaner import clean_entry, clean_summary_text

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


# --- clean_summary_text ---


def test_clean_summary_removes_hn_metadata() -> None:
    text = (
        "A new AI model was announced. Article URL: https://example.com "
        "Comments URL: https://news.ycombinator.com Points: 123 # Comments: 45"
    )
    result = clean_summary_text(text)
    assert "Article URL:" not in result
    assert "Comments URL:" not in result
    assert "Points:" not in result
    assert "# Comments:" not in result


def test_clean_summary_removes_hn_variants() -> None:
    text = "Some content. Point: 5 Comments: 3"
    result = clean_summary_text(text)
    assert "Point:" not in result
    assert "Comments:" not in result


def test_clean_summary_removes_bare_urls() -> None:
    text = "Check https://example.com/path and www.another.com for details"
    result = clean_summary_text(text)
    assert "https://example.com/path" not in result
    assert "www.another.com" not in result


def test_clean_summary_normalises_whitespace() -> None:
    text = "Hello    world.   Multiple   spaces."
    result = clean_summary_text(text)
    assert result == "Hello world. Multiple spaces."


def test_clean_summary_truncates_at_period() -> None:
    text = "A. " + "B." * 200
    result = clean_summary_text(text, max_len=300)
    assert result.endswith("...")


def test_clean_summary_short_text_untouched() -> None:
    text = "Short summary here."
    result = clean_summary_text(text, max_len=300)
    assert result == text


def test_clean_summary_empty_returns_empty() -> None:
    assert clean_summary_text("") == ""
    assert clean_summary_text(None) == ""  # type: ignore[arg-type]


def test_clean_summary_integration_with_clean_entry() -> None:
    """Verify HN metadata stripped from summary but not title by clean_entry."""
    item = clean_entry(
        {
            "title": "OpenAI launches GPT-5",
            "summary": "OpenAI announced a new model. Points: 120 # Comments: 30 Comments URL: https://news.ycombinator.com",
            "link": "https://example.com",
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.title == "OpenAI launches GPT-5"
    assert "Points:" not in item.summary
    assert "Comments URL:" not in item.summary
