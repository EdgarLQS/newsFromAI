from __future__ import annotations

from news_from_ai.storage.json_io import write_json_atomic
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths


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


def test_legacy_import_passes_external_id_into_dedup_key(
    monkeypatch, tmp_path,
) -> None:
    from news_from_ai.storage.news_store import legacy_import

    paths = date_paths("2026-07-03", tmp_path)
    paths.ensure_output_dir()
    write_json_atomic(paths.raw_json, [
        {
            "source_id": "rss-a",
            "source_name": "Source A",
            "source_type": "rss",
            "source_tier": "primary",
            "lang": "en",
            "title": "Story",
            "url": "https://example.com/story",
            "summary": "Story summary",
            "published_at": "2026-07-03T08:00:00Z",
            "crawled_at": "2026-07-03T08:05:00Z",
            "external_id": "guid-legacy-1",
        },
    ])

    captured: dict[str, str | None] = {}

    def fake_make_dedup_key(
        source_id: str,
        title: str,
        publish_date: str,
        url: str | None = None,
        external_id: str | None = None,
    ) -> str:
        captured["external_id"] = external_id
        return "legacy-dedup-key"

    monkeypatch.setattr(
        "news_from_ai.storage.news_store.legacy_import.make_dedup_key",
        fake_make_dedup_key,
    )

    repo = SQLiteNewsRepository(paths.news_store_db)
    repo.initialize()
    try:
        legacy_import._import_raw_json(repo, paths, paths.date)
    finally:
        repo.close()

    assert captured["external_id"] == "guid-legacy-1"
