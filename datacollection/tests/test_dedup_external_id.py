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
