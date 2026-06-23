from __future__ import annotations

from news_from_ai.config.loader import load_config
from news_from_ai.curation.pipeline import curate_raw_items
from news_from_ai.models.raw import RawItem
from news_from_ai.storage.json_io import read_json


def test_pipeline_generates_candidate_file(fixture_dir, tmp_path) -> None:
    config = load_config("config.yaml")
    raw_items = [RawItem.from_dict(item) for item in read_json(fixture_dir / "raw_sample.json")]
    candidate = curate_raw_items(
        config,
        raw_items,
        "2026-06-23",
        seen_db=tmp_path / "seen.db",
        clusters_db=tmp_path / "clusters.db",
    )
    data = candidate.to_dict()
    assert data["stats"]["total_crawled"] == 3
    assert data["stats"]["selected_pool"] >= 2
    assert data["categories"]["llm"]["items"][0]["priority_label"] == "high"


def _raw_item(title: str, published_at: str) -> RawItem:
    return RawItem(
        source_id="techcrunch-ai",
        source_name="TechCrunch AI",
        source_type="rss",
        source_tier="core",
        lang="en",
        title=title,
        url=f"https://example.com/{title}",
        summary="A model update",
        published_at=published_at,
        crawled_at="2026-06-23T12:00:00Z",
        error=None,
    )


def test_pipeline_sorts_newer_items_first_when_scores_tie(tmp_path) -> None:
    config = load_config("config.yaml")
    raw_items = [
        _raw_item("OpenAI launches GPT-5", "2026-06-23T08:00:00Z"),
        _raw_item("Anthropic launches Claude model", "2026-06-23T10:00:00Z"),
    ]
    candidate = curate_raw_items(
        config,
        raw_items,
        "2026-06-23",
        seen_db=tmp_path / "seen.db",
        clusters_db=tmp_path / "clusters.db",
    )
    llm_titles = [item.title for item in candidate.categories["llm"].items]
    assert llm_titles[0] == "Anthropic launches Claude model"
