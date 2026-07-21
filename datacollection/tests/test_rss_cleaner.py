from __future__ import annotations

import warnings

from bs4 import MarkupResemblesLocatorWarning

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


def test_clean_entry_suppresses_locator_warning_for_plain_text() -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        item = clean_entry(
            {"title": "/news/releases/model.html", "link": "https://example.com"},
            SOURCE,
            crawled_at="2026-06-23T10:00:00Z",
        )

    assert item.title == "/news/releases/model.html"
    assert not any(isinstance(entry.message, MarkupResemblesLocatorWarning) for entry in caught)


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


# --- v0.10 material extraction ---


def test_clean_entry_extracts_tags() -> None:
    """Tags from feedparser 'tags' field are extracted."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "tags": [
                {"term": "artificial-intelligence", "label": "AI"},
                {"term": "machine-learning", "label": "ML"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.tags == ["artificial-intelligence", "machine-learning"]


def test_clean_entry_handles_empty_tags() -> None:
    """Missing or empty tags field results in empty list."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.tags == []


def test_clean_entry_extracts_single_author() -> None:
    """Single author string (RSS) is extracted."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "author": "John Doe",
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.authors == ["John Doe"]


def test_clean_entry_extracts_multi_authors() -> None:
    """Multiple authors (Atom) are extracted from authors list."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "authors": [
                {"name": "Alice"},
                {"name": "Bob"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.authors == ["Alice", "Bob"]


def test_clean_entry_extracts_content_text_when_longer_than_summary() -> None:
    """Content text is preserved when meaningfully longer than summary."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Short summary.",
            "link": "https://example.com",
            "content": [{"value": "<p>" + "A" * 300 + "</p>"}],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    # content (300 chars stripped HTML) is > short summary (13 chars) * 1.5
    assert item.content_text is not None
    assert len(item.content_text) > len(item.summary)


def test_clean_entry_skips_content_text_when_not_much_longer() -> None:
    """Content text is dropped when roughly same length as summary."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary":
                "This is a summary that is roughly the same length"
                " as the content so it should not be kept as separate material.",
            "link": "https://example.com",
            "content": [{"value":
                "This is a summary that is roughly the same length as the content."}],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.content_text is None


def test_clean_entry_extracts_image_candidates_from_media_content() -> None:
    """Image candidates from media:content are extracted."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "media_content": [
                {"url": "https://example.com/img1.jpg", "type": "image/jpeg"},
                {"url": "https://example.com/img2.png", "type": "image/png"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert len(item.image_candidates) == 2
    assert item.image_candidates[0]["url"] == "https://example.com/img1.jpg"


def test_clean_entry_extracts_image_candidates_from_enclosures() -> None:
    """Image candidates from enclosures with image MIME types are extracted."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "enclosures": [
                {"href": "https://example.com/photo.jpg", "type": "image/jpeg"},
                {"href": "https://example.com/doc.pdf", "type": "application/pdf"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    # Only the image/jpeg enclosure should be captured
    assert len(item.image_candidates) == 1
    assert item.image_candidates[0]["url"] == "https://example.com/photo.jpg"


def test_clean_entry_extracts_image_candidates_from_media_thumbnail() -> None:
    """Image candidates from media:thumbnail are extracted."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "media_thumbnail": [
                {"url": "https://example.com/cover.jpg", "width": "1200", "height": "630"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert len(item.image_candidates) == 1
    assert item.image_candidates[0]["url"] == "https://example.com/cover.jpg"


def test_clean_entry_extracts_image_candidates_from_links() -> None:
    """Image candidates from links with image MIME types or image-like rel are extracted."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "links": [
                {"href": "https://example.com/hero.png", "type": "image/png", "rel": "image"},
                {"href": "https://example.com/thumb.jpg", "type": "image/jpeg", "rel": "thumbnail"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert len(item.image_candidates) == 2
    assert item.image_candidates[0]["url"] == "https://example.com/hero.png"
    assert item.image_candidates[1]["url"] == "https://example.com/thumb.jpg"


def test_clean_entry_extracts_image_candidates_from_all_sources() -> None:
    """Images from media_content, media_thumbnail, enclosures, and links are
    all collected, deduplicated by URL, capped at 3."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "media_content": [
                {"url": "https://example.com/img1.jpg", "type": "image/jpeg"},
            ],
            "media_thumbnail": [
                {"url": "https://example.com/thumb.jpg"},
            ],
            "enclosures": [
                {"href": "https://example.com/photo.png", "type": "image/png"},
            ],
            "links": [
                {"href": "https://example.com/hero.jpg", "type": "image/jpeg", "rel": "image"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    # All 4 sources produce unique URLs; capped to 3
    assert len(item.image_candidates) == 3


def test_clean_entry_handles_missing_material_fields() -> None:
    """Entry without any material fields produces defaults (empty lists, None)."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.tags == []
    assert item.authors == []
    assert item.content_text is None
    assert item.external_links == []
    assert item.image_candidates == []
    assert item.error is None


def test_clean_entry_handles_content_value_none() -> None:
    """Content dict with value=None does not crash (regression guard for None.strip())."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "content": [{"value": None, "type": "text/html"}],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.content_text is None
    assert item.title == "AI news"


def test_clean_entry_handles_empty_content_list() -> None:
    """Empty content list results in no content_text."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "content": [],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    assert item.content_text is None


def test_clean_entry_extracts_external_links() -> None:
    """External links are extracted, skipping feed-internal rel=self/hub/alternate."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com/article",
            "links": [
                {"href": "https://example.com/article", "rel": "alternate"},
                {"href": "https://example.com/feed", "rel": "self"},
                {"href": "https://pubsubhubbub.appspot.com/", "rel": "hub"},
                {"href": "https://related.com/ref", "rel": "related"},
                {"href": "https://source.org/original", "rel": "via"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    # self, hub, alternate filtered out → only related and via remain
    assert len(item.external_links) == 2
    assert item.external_links == [
        "https://related.com/ref",
        "https://source.org/original",
    ]


def test_clean_entry_rejects_non_http_links() -> None:
    """Non-http(s) URLs (mailto, relative, protocol-relative) are rejected."""
    item = clean_entry(
        {
            "title": "AI news",
            "summary": "Some content",
            "link": "https://example.com",
            "links": [
                {"href": "mailto:user@example.com", "rel": "related"},
                {"href": "/relative/path", "rel": "related"},
                {"href": "//cdn.example.com/img.jpg", "rel": "enclosure"},
            ],
        },
        SOURCE,
        crawled_at="2026-06-23T10:00:00Z",
    )
    # All non-http(s) URLs should be rejected
    assert item.external_links == []


# --- v0.10: RawItem.from_dict backward compatibility with old fixtures ---


def test_raw_item_from_dict_old_fixture_backward_compat() -> None:
    """RawItem.from_dict loads old-style data (without v0.10 fields) without error."""
    from news_from_ai.models.raw import RawItem
    old_data = {
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "lang": "en",
        "title": "Test title",
        "url": "https://example.com",
        "summary": "Test summary",
        "published_at": "2026-06-23T08:00:00Z",
        "crawled_at": "2026-06-23T10:00:00Z",
        "error": None,
    }
    item = RawItem.from_dict(old_data)
    assert item.title == "Test title"
    # v0.10 fields should have default values
    assert item.tags == []
    assert item.authors == []
    assert item.content_text is None
    assert item.external_links == []
    assert item.image_candidates == []


def test_candidate_item_from_dict_old_fixture_backward_compat() -> None:
    """CandidateItem.from_dict loads old-style data (without v0.10 fields) without error."""
    from news_from_ai.models.candidate import CandidateItem
    old_data = {
        "id": "llm-001",
        "cluster_id": "cluster-1",
        "category": "llm",
        "title": "Test title",
        "summary": "Test summary",
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "url": "https://example.com",
        "published_at": "2026-06-23T08:00:00Z",
        "first_seen": "2026-06-23",
        "repeat_count": 1,
        "multi_sources": ["test"],
        "event_status": "new_event",
        "freshness_status": "fresh",
        "score": 7,
        "score_breakdown": {
            "tier": 1, "event": 3, "multi_source": 2, "freshness": 1, "content_quality": 0
        },
        "priority_label": "high",
    }
    item = CandidateItem.from_dict(old_data)
    assert item.id == "llm-001"
    # v0.10 fields should have default values
    assert item.tags == []
    assert item.authors == []
    assert item.has_materials is False
    assert item.content_excerpt is None
    assert item.external_links == []
    assert item.image_candidates == []
