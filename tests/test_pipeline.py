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


# --- v0.5.1: 候选池诊断分布测试 ---


def test_pipeline_stats_includes_distribution_fields(tmp_path) -> None:
    """v0.5.1: stats 应包含 4 个新增分布字段。"""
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
    data = candidate.to_dict()
    stats = data["stats"]

    # 旧字段保持不变
    assert "total_crawled" in stats
    assert "selected_pool" in stats
    assert "rejected_no_keyword" in stats
    assert "rejected_promotional" in stats

    # 新增分布字段
    assert "source_distribution" in stats
    assert "source_name_distribution" in stats
    assert "event_status_distribution" in stats
    assert "category_distribution" in stats

    # 分布字段是 dict
    assert isinstance(stats["source_distribution"], dict)
    assert isinstance(stats["source_name_distribution"], dict)
    assert isinstance(stats["event_status_distribution"], dict)
    assert isinstance(stats["category_distribution"], dict)


def test_pipeline_stats_distributions_have_correct_values(tmp_path) -> None:
    """v0.5.1: 分布字段应反映实际候选数据。"""
    config = load_config("config.yaml")
    raw_items = [
        _raw_item("OpenAI launches GPT-5", "2026-06-23T08:00:00Z"),
    ]
    candidate = curate_raw_items(
        config,
        raw_items,
        "2026-06-23",
        seen_db=tmp_path / "seen.db",
        clusters_db=tmp_path / "clusters.db",
    )
    stats = candidate.to_dict()["stats"]

    # 来源分布
    assert "techcrunch-ai" in stats["source_distribution"]
    assert stats["source_distribution"]["techcrunch-ai"] == 1
    assert "TechCrunch AI" in stats["source_name_distribution"]

    # 分类分布
    assert "llm" in stats["category_distribution"]
    assert stats["category_distribution"]["llm"] == 1

    # 事件状态分布
    assert "new_event" in stats["event_status_distribution"]


def test_pipeline_fixture_preserves_old_stats_fields(fixture_dir, tmp_path) -> None:
    """v0.5.1: fixture 走完整 curate 后旧 stats 字段不变，新增字段存在。"""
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
    stats = data["stats"]

    # 旧字段值不变
    assert stats["total_crawled"] == 3
    assert stats["selected_pool"] >= 2

    # 新增字段存在
    assert "source_distribution" in stats
    assert "source_name_distribution" in stats
    assert "event_status_distribution" in stats
    assert "category_distribution" in stats
