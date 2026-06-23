from __future__ import annotations

from news_from_ai.config.loader import load_config
from news_from_ai.curation.normalize import normalize_title
from news_from_ai.curation.pipeline import curate_raw_items
from news_from_ai.models.raw import RawItem


def _item(title: str, date: str = "2026-06-23") -> RawItem:
    return RawItem(
        source_id="techcrunch-ai",
        source_name="TechCrunch AI",
        source_type="rss",
        source_tier="core",
        lang="en",
        title=title,
        url=f"https://example.com/{title}",
        summary="Summary",
        published_at=f"{date}T08:00:00Z",
        crawled_at=f"{date}T10:00:00Z",
        error=None,
    )


def test_gpt_title_normalization_equivalent() -> None:
    assert normalize_title("GPT-5") == normalize_title("GPT5") == normalize_title("GPT 5")


def test_same_day_second_run_marks_repeated(tmp_path) -> None:
    config = load_config("config.yaml")
    seen_db = tmp_path / "seen.db"
    clusters_db = tmp_path / "clusters.db"
    curate_raw_items(config, [_item("OpenAI launches GPT-5")], "2026-06-23", seen_db, clusters_db)
    second = curate_raw_items(
        config,
        [_item("OpenAI launches GPT5")],
        "2026-06-23",
        seen_db,
        clusters_db,
    )
    item = second.categories["llm"].items[0]
    assert item.event_status == "repeated"


def test_cross_day_second_run_marks_ongoing_update(tmp_path) -> None:
    config = load_config("config.yaml")
    seen_db = tmp_path / "seen.db"
    clusters_db = tmp_path / "clusters.db"
    curate_raw_items(config, [_item("OpenAI launches GPT-5")], "2026-06-23", seen_db, clusters_db)
    second = curate_raw_items(
        config,
        [_item("OpenAI launches GPT5", "2026-06-24")],
        "2026-06-24",
        seen_db,
        clusters_db,
    )
    item = second.categories["llm"].items[0]
    assert item.event_status == "ongoing_update"
