from __future__ import annotations

from news_from_ai.config.loader import load_config
from news_from_ai.curation.relevance_filter import (
    filter_relevant_items,
    has_keyword_match,
    is_promotional,
)
from news_from_ai.models.raw import RawItem


def _item(title: str, summary: str = "Summary") -> RawItem:
    return RawItem(
        source_id="hn-frontpage",
        source_name="Hacker News",
        source_type="rss",
        source_tier="supplementary",
        lang="en",
        title=title,
        url=f"https://example.com/{title}",
        summary=summary,
        published_at="2026-06-24T08:00:00Z",
        crawled_at="2026-06-24T10:00:00Z",
        error=None,
    )


def test_has_keyword_match_uses_category_keywords() -> None:
    config = load_config("config.yaml")

    assert has_keyword_match(config, _item("OpenAI releases new benchmark"))
    assert not has_keyword_match(config, _item("A clever terminal trick"))


def test_is_promotional_detects_common_ad_patterns() -> None:
    assert is_promotional(_item("Save up to 50% on AI conference tickets"))
    assert is_promotional(_item("Only 2 days left to register now"))
    assert not is_promotional(_item("Anthropic launches Claude workflow tool"))


def test_filter_relevant_items_counts_rejections() -> None:
    config = load_config("config.yaml")
    kept, stats = filter_relevant_items(
        config,
        [
            _item("Google announces new inference model"),
            _item("A non technical discussion"),
            _item("Save up to 50% on developer conference tickets"),
        ],
    )

    assert [item.title for item in kept] == ["Google announces new inference model"]
    assert stats == {"rejected_no_keyword": 1, "rejected_promotional": 1}
