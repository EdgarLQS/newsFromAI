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


# --- v0.5.1: 扩展关键词测试 ---


def test_new_llm_keywords_match() -> None:
    """v0.5.1 新增的 LLM 关键词应被识别。"""
    config = load_config("config.yaml")
    assert has_keyword_match(config, _item("OpenAI announces new reasoning model"))
    assert has_keyword_match(config, _item("Anthropic Claude gets multimodal update"))
    assert has_keyword_match(config, _item("DeepMind releases new image model"))
    assert has_keyword_match(config, _item("Mistral AI launches fine-tuning platform"))
    assert has_keyword_match(config, _item("Perplexity AI voice model"))
    assert has_keyword_match(config, _item("xAI announces Grok update"))


def test_new_application_keywords_match() -> None:
    """v0.5.1 新增的应用类关键词应被识别。"""
    config = load_config("config.yaml")
    assert has_keyword_match(config, _item("New AI coding assistant released"))
    assert has_keyword_match(config, _item("Google launches AI search feature"))
    assert has_keyword_match(config, _item("Building an AI agent workflow"))
    assert has_keyword_match(config, _item("RAG pipeline for enterprise"))
    assert has_keyword_match(config, _item("fine-tuning best practices"))
    assert has_keyword_match(config, _item("大模型微调指南"))


def test_new_industry_keywords_match() -> None:
    """v0.5.1 新增的行业类关键词应被识别。"""
    config = load_config("config.yaml")
    assert has_keyword_match(config, _item("AI startup IPO plans"))
    assert has_keyword_match(config, _item("OpenAI valuation hits $300B"))
    assert has_keyword_match(config, _item("New AI safety research paper"))
    assert has_keyword_match(config, _item("AI alignment breakthrough"))
    assert has_keyword_match(config, _item("开源模型 Llama 4 发布"))


def test_promotional_still_rejected_with_new_keywords() -> None:
    """推广拦截在扩展关键词后不退化。"""
    config = load_config("config.yaml")
    kept, stats = filter_relevant_items(
        config,
        [
            _item("Save up to 50% on OpenAI API credits"),
            _item("Coupon code for AI conference registration"),
            _item("Only 2 days left to sign up now"),
        ],
    )
    assert len(kept) == 0
    assert stats["rejected_promotional"] == 3
