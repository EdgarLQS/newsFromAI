"""Tests for auto-select language balance."""

from __future__ import annotations

import pytest

from news_from_ai.curation.auto_select import _apply_language_balance, auto_select


@pytest.fixture
def sample_candidate_data():
    """Sample candidate data with mixed language items."""
    return {
        "date": "2026-06-22",
        "generated_at": "2026-06-22T10:00:00Z",
        "stats": {
            "total_crawled": 50,
            "new_items": 10,
            "repeated_items": 5,
            "expired_items": 2,
            "selected_pool": 10,
        },
        "categories": {
            "llm": {
                "name": "大模型新发布",
                "description": "LLM 发布、升级、开源",
                "order": 1,
                "items": [
                    {
                        "id": "llm-001",
                        "cluster_id": "cluster-1",
                        "category": "llm",
                        "title": "OpenAI launches GPT-5",
                        "summary": "OpenAI today announced GPT-5.",
                        "source_id": "techcrunch",
                        "source_name": "TechCrunch",
                        "source_type": "rss",
                        "source_tier": "core",
                        "url": "https://techcrunch.com/1",
                        "published_at": "2026-06-22T09:00:00Z",
                        "first_seen": "2026-06-22",
                        "repeat_count": 0,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "fresh",
                        "score": 8,
                        "score_breakdown": {},
                        "priority_label": "high",
                        "lang": "en",
                    },
                    {
                        "id": "llm-002",
                        "cluster_id": "cluster-2",
                        "category": "llm",
                        "title": "OpenAI 发布 GPT-5",
                        "summary": "OpenAI 今日宣布发布 GPT-5。",
                        "source_id": "jiqizhixin",
                        "source_name": "机器之心",
                        "source_type": "web",
                        "source_tier": "temporary",
                        "url": "https://jiqizhixin.com/2",
                        "published_at": "2026-06-22T09:30:00Z",
                        "first_seen": "2026-06-22",
                        "repeat_count": 0,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "fresh",
                        "score": 7,
                        "score_breakdown": {},
                        "priority_label": "high",
                        "lang": "zh",
                    },
                    {
                        "id": "llm-003",
                        "cluster_id": "cluster-3",
                        "category": "llm",
                        "title": "Google releases Gemini 3.0",
                        "summary": "Google announced Gemini 3.0.",
                        "source_id": "verge",
                        "source_name": "The Verge",
                        "source_type": "rss",
                        "source_tier": "core",
                        "url": "https://verge.com/3",
                        "published_at": "2026-06-22T10:00:00Z",
                        "first_seen": "2026-06-22",
                        "repeat_count": 0,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "today",
                        "score": 6,
                        "score_breakdown": {},
                        "priority_label": "medium",
                        "lang": "en",
                    },
                    {
                        "id": "llm-004",
                        "cluster_id": "cluster-4",
                        "category": "llm",
                        "title": "Meta 开源 Llama 4",
                        "summary": "Meta 宣布开源 Llama 4。",
                        "source_id": "jiqizhixin",
                        "source_name": "机器之心",
                        "source_type": "web",
                        "source_tier": "temporary",
                        "url": "https://jiqizhixin.com/4",
                        "published_at": "2026-06-22T10:30:00Z",
                        "first_seen": "2026-06-22",
                        "repeat_count": 0,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "today",
                        "score": 5,
                        "score_breakdown": {},
                        "priority_label": "medium",
                        "lang": "zh",
                    },
                ],
            }
        },
    }


def test_auto_select_language_balance(sample_candidate_data):
    """Test auto-select with language balance enabled."""
    config = {
        "curation": {
            "language_balance": {
                "enabled": True,
                "target_en_ratio": 0.5,
                "tolerance": 0.1,
            }
        }
    }

    result = auto_select(sample_candidate_data, count=4, config=config)

    # Should have 2 English and 2 Chinese (50% ratio)
    en_count = sum(1 for item in result.items if item.lang == "en")
    zh_count = sum(1 for item in result.items if item.lang == "zh")

    assert en_count == 2
    assert zh_count == 2


def test_auto_select_language_balance_disabled(sample_candidate_data):
    """Test auto-select without language balance."""
    config = {
        "curation": {
            "language_balance": {
                "enabled": False,
            }
        }
    }

    result = auto_select(sample_candidate_data, count=4, config=config)

    # Should select by score only
    en_count = sum(1 for item in result.items if item.lang == "en")

    # Without language balance, should select top 4 by score
    # Fixture has: score 8 (en), 7 (zh), 6 (en), 5 (zh)
    assert en_count == 2  # 2 English items have scores 8 and 6


def test_auto_select_language_balance_total_insufficient(sample_candidate_data):
    """Test language balance when total candidates are insufficient (not just English)."""
    config = {
        "curation": {
            "language_balance": {
                "enabled": True,
                "target_en_ratio": 0.5,
                "tolerance": 0.1,
            }
        }
    }

    # Request 6 items but only 4 total available (2 EN + 2 ZH)
    result = auto_select(sample_candidate_data, count=6, config=config)

    # Should use all 4 items: 2 English + 2 Chinese
    en_count = sum(1 for item in result.items if item.lang == "en")
    zh_count = sum(1 for item in result.items if item.lang == "zh")

    assert en_count == 2  # All available English
    assert zh_count == 2  # All available Chinese
    assert len(result.items) == 4  # Total is limited by available items


def test_apply_language_balance_no_adjustment_needed():
    """Test language balance when ratio is already within tolerance."""
    from news_from_ai.models.candidate import CandidateItem

    items = []
    for i in range(4):
        items.append(
            CandidateItem(
                id=f"test-{i}",
                cluster_id="cluster-test",
                category="llm",
                title=f"Title {i}",
                summary=f"Summary {i}",
                source_id="test",
                source_name="Test",
                source_type="rss",
                source_tier="core",
                url=f"https://test.com/{i}",
                published_at="2026-06-22T09:00:00Z",
                first_seen="2026-06-22",
                repeat_count=0,
                multi_sources=[],
                event_status="new_event",
                freshness_status="fresh",
                score=8 - i,
                score_breakdown={},
                priority_label="high",
                lang="en" if i < 2 else "zh",
            )
        )

    config = {
        "curation": {
            "language_balance": {
                "enabled": True,
                "target_en_ratio": 0.5,
                "tolerance": 0.1,
            }
        }
    }

    result = _apply_language_balance(items[:4], items, 4, config)

    # Already at 50%, no adjustment needed
    en_count = sum(1 for item in result if item.lang == "en")
    assert en_count == 2


def test_apply_language_balance_needs_more_english():
    """Test language balance when need more English items."""
    from news_from_ai.models.candidate import CandidateItem

    items = []
    for i in range(4):
        items.append(
            CandidateItem(
                id=f"test-{i}",
                cluster_id="cluster-test",
                category="llm",
                title=f"Title {i}",
                summary=f"Summary {i}",
                source_id="test",
                source_name="Test",
                source_type="rss",
                source_tier="core",
                url=f"https://test.com/{i}",
                published_at="2026-06-22T09:00:00Z",
                first_seen="2026-06-22",
                repeat_count=0,
                multi_sources=[],
                event_status="new_event",
                freshness_status="fresh",
                score=8 - i,
                score_breakdown={},
                priority_label="high",
                lang="zh" if i < 3 else "en",  # 3 Chinese, 1 English
            )
        )

    # Add more English candidates
    items.append(
        CandidateItem(
            id="test-en-2",
            cluster_id="cluster-test",
            category="llm",
            title="English Title",
            summary="English Summary",
            source_id="test",
            source_name="Test",
            source_type="rss",
            source_tier="core",
            url="https://test.com/en",
            published_at="2026-06-22T09:00:00Z",
            first_seen="2026-06-22",
            repeat_count=0,
            multi_sources=[],
            event_status="new_event",
            freshness_status="fresh",
            score=7,
            score_breakdown={},
            priority_label="high",
            lang="en",
        )
    )

    config = {
        "curation": {
            "language_balance": {
                "enabled": True,
                "target_en_ratio": 0.5,
                "tolerance": 0.1,
            }
        }
    }

    result = _apply_language_balance(items[:4], items, 4, config)

    # Should adjust to have 2 English and 2 Chinese
    en_count = sum(1 for item in result if item.lang == "en")
    zh_count = sum(1 for item in result if item.lang == "zh")

    assert en_count == 2
    assert zh_count == 2


def test_auto_select_without_config(sample_candidate_data):
    """Test auto-select without config (backward compatibility)."""
    result = auto_select(sample_candidate_data, count=4)

    # Should work without language balance
    assert len(result.items) == 4
