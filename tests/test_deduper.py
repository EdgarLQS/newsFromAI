from __future__ import annotations

from news_from_ai.config.loader import load_config
from news_from_ai.curation.deduper import group_duplicates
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


# --- group_duplicates with exclusions ---


def test_exclusions_prevent_simhash_merge() -> None:
    """Two items both mention 'Google' but only one mentions 'ads' — should NOT merge."""
    a1 = _item("Google announces new AI search features")
    a2 = _item("Google rolls out new ad targeting platform")
    groups = group_duplicates(
        [a1, a2],
        exclusions=[{"pair": ["Google", "ads"]}],
    )
    # Two separate groups because exclusion pair blocks the simhash merge
    assert len(groups) == 2


def test_exclusions_do_not_block_exact_match() -> None:
    """Exact normalized title match still merges even with an exclusion pair."""
    a1 = _item("Google new ad platform")
    a2 = _item("Google new ad platform")
    groups = group_duplicates(
        [a1, a2],
        exclusions=[{"pair": ["Google", "ads"]}],
    )
    # Exact match → single group
    assert len(groups) == 1


def test_exclusions_only_block_when_both_contain_a() -> None:
    """Exclusion pair only applies when ALL items contain A and only SOME contain B."""
    a1 = _item("Google announces new AI search features")
    a2 = _item("Anthropic launches Claude model")  # distinct topic, no "Google"
    groups = group_duplicates(
        [a1, a2],
        exclusions=[{"pair": ["Google", "ads"]}],
    )
    # Exclusion doesn't apply (a2 doesn't contain "Google") → attempt simhash merge
    # They have completely different titles so hamming distance >= 3 → 2 groups
    assert len(groups) == 2


def test_exclusions_differentiate_topics_in_similar_titles() -> None:
    """Two similar titles where one contains the excluding keyword should not merge."""
    a1 = _item("Google unveils new AI model")
    a2 = _item("Google unveils new ad model")
    groups = group_duplicates(
        [a1, a2],
        exclusions=[{"pair": ["Google", "ad"]}],
    )
    # Both contain "Google" but only one contains "ad" → exclusion blocks merge
    assert len(groups) == 2
