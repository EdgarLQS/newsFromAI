from __future__ import annotations

from news_from_ai.storage.news_store.dedup import make_dedup_key


def test_external_id_takes_precedence_over_url_and_title() -> None:
    key_a = make_dedup_key(
        source_id="rss-a",
        title="Original title",
        publish_date="2026-07-03",
        url="https://example.com/a?utm_source=x",
        external_id="guid-123",
    )
    key_b = make_dedup_key(
        source_id="rss-a",
        title="Changed title",
        publish_date="2026-07-04",
        url="https://example.com/other",
        external_id="guid-123",
    )
    key_c = make_dedup_key(
        source_id="rss-b",
        title="Original title",
        publish_date="2026-07-03",
        url="https://example.com/a?utm_source=x",
        external_id="guid-123",
    )

    assert key_a == key_b
    assert key_a != key_c


def test_blank_external_id_falls_back_to_title_or_url() -> None:
    key_a = make_dedup_key(
        source_id="rss-a",
        title="Title A",
        publish_date="2026-07-03",
        external_id="   ",
    )
    key_b = make_dedup_key(
        source_id="rss-a",
        title="Title B",
        publish_date="2026-07-03",
        external_id="   ",
    )

    assert key_a != key_b


def test_title_fallback_normalizes_like_group_duplicates() -> None:
    """SQLite dedup key must normalize titles the same way group_duplicates does.

    Previously make_dedup_key used a bare title.lower().strip() while
    group_duplicates used the full normalize_title (unicode hyphen folding,
    GPT-version collapsing, punctuation stripping). Two layers disagreed, so
    "GPT-4.1 ships X" and "GPT 4.1 ships X" got separate news_items rows but
    landed in one curation group.
    """
    from news_from_ai.curation.normalize import normalize_title

    cases = [
        ("GPT-4.1 ships X", "GPT 4.1 ships X"),
        ("Gemini 3.8 Live – Extended Thinking", "Gemini 3.8 Live - Extended Thinking"),
        ("Claude Opus 5: New Model", "Claude Opus 5 New Model"),
    ]
    for title_a, title_b in cases:
        key_a = make_dedup_key(
            source_id="rss-a", title=title_a, publish_date="2026-09-18"
        )
        key_b = make_dedup_key(
            source_id="rss-a", title=title_b, publish_date="2026-09-18"
        )
        assert key_a == key_b, (
            f"dedup key disagree for {title_a!r} vs {title_b!r}: "
            f"{normalize_title(title_a)!r} vs {normalize_title(title_b)!r}"
        )
