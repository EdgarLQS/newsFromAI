"""Tests for localization module."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from news_from_ai.cli import _merge_candidate_items
from news_from_ai.localization.cache import TranslationCache, compute_cache_key
from news_from_ai.localization.localize import (
    TranslationResult,
    build_translation_prompt,
    call_llm_translation,
    detect_partial_translation,
    localize_candidate_file,
)
from news_from_ai.models.candidate import CandidateCategory, CandidateFile, CandidateItem


@pytest.fixture
def sample_candidate_item_en():
    """Sample English candidate item."""
    return CandidateItem(
        id="llm-001",
        cluster_id="cluster-test",
        category="llm",
        title="OpenAI launches GPT-5",
        summary=(
            "OpenAI today announced the release of GPT-5, "
            "featuring native multimodal capabilities."
        ),
        source_id="techcrunch-ai",
        source_name="TechCrunch",
        source_type="rss",
        source_tier="core",
        url="https://techcrunch.com/...",
        published_at="2026-06-22T09:00:00Z",
        first_seen="2026-06-22",
        repeat_count=0,
        multi_sources=["techcrunch-ai"],
        event_status="new_event",
        freshness_status="fresh",
        score=7,
        score_breakdown={"tier": 2, "event": 3, "multi_source": 1, "freshness": 1},
        priority_label="high",
        lang="en",
    )


@pytest.fixture
def sample_candidate_item_zh():
    """Sample Chinese candidate item."""
    return CandidateItem(
        id="llm-002",
        cluster_id="cluster-test2",
        category="llm",
        title="OpenAI 发布 GPT-5",
        summary="OpenAI 今日宣布发布 GPT-5，具备原生多模态能力。",
        source_id="jiqizhixin",
        source_name="机器之心",
        source_type="web",
        source_tier="temporary",
        url="https://jiqizhixin.com/...",
        published_at="2026-06-22T09:00:00Z",
        first_seen="2026-06-22",
        repeat_count=0,
        multi_sources=[],
        event_status="new_event",
        freshness_status="fresh",
        score=5,
        score_breakdown={"tier": -2, "event": 3, "multi_source": 0, "freshness": 1},
        priority_label="medium",
        lang="zh",
    )


@pytest.fixture
def sample_candidate_file(sample_candidate_item_en, sample_candidate_item_zh):
    """Sample candidate file with mixed language items."""
    return CandidateFile(
        date="2026-06-22",
        generated_at="2026-06-22T10:00:00Z",
        stats={
            "total_crawled": 50,
            "new_items": 10,
            "repeated_items": 5,
            "expired_items": 2,
            "selected_pool": 2,
        },
        categories={
            "llm": CandidateCategory(
                name="大模型新发布",
                description="LLM 发布、升级、开源",
                order=1,
                items=[sample_candidate_item_en, sample_candidate_item_zh],
            )
        },
    )


def test_compute_cache_key():
    """Test cache key computation."""
    key1 = compute_cache_key("model1", "title1", "summary1")
    key2 = compute_cache_key("model1", "title1", "summary1")
    key3 = compute_cache_key("model2", "title1", "summary1")

    assert key1 == key2  # Same input produces same key
    assert key1 != key3  # Different model produces different key
    assert len(key1) == 16  # Key is 16 chars


def test_translation_cache(tmp_path):
    """Test TranslationCache operations."""
    from news_from_ai.storage.sqlite import connect

    db_path = tmp_path / "cache.db"
    cache = TranslationCache(db_path)

    # Test set and get
    cache_key = "test_key"
    cache.set(cache_key, "model1", "title1", "显示标题", "显示摘要")

    result = cache.get(cache_key)
    assert result is not None
    assert result["display_title"] == "显示标题"
    assert result["display_summary"] == "显示摘要"

    # Test get non-existent key
    assert cache.get("nonexistent") is None

    # Test cleanup - manually set created_at to the past
    with connect(db_path) as conn:
        conn.execute(
            "UPDATE translation_cache SET created_at = datetime('now', '-1 day')"
        )

    deleted = cache.cleanup_expired(ttl_days=0)  # Expire immediately
    assert deleted == 1
    assert cache.get(cache_key) is None


def test_detect_partial_translation():
    """Test partial translation detection."""
    # Good translation
    assert not detect_partial_translation(
        "OpenAI launches GPT-5",
        "OpenAI 发布 GPT-5，具备多模态能力"
    )

    # Too much English
    assert detect_partial_translation(
        "OpenAI launches GPT-5",
        "OpenAI 发布 GPT-5 with multimodal capabilities"
    )

    # Too similar to original
    assert detect_partial_translation(
        "OpenAI launches GPT-5",
        "OpenAI launches GPT-5"
    )

    # Empty translation
    assert detect_partial_translation("Original", "")


def test_build_translation_prompt():
    """Test prompt building."""
    prompt = build_translation_prompt("Test Title", "Test Summary")
    assert "Test Title" in prompt
    assert "Test Summary" in prompt
    assert "JSON" in prompt
    assert "display_title" in prompt
    assert "display_summary" in prompt


def test_call_llm_translation_success(tmp_path, sample_candidate_item_en):
    """Test successful LLM translation call."""
    db_path = tmp_path / "cache.db"
    cache = TranslationCache(db_path)

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY",
            "timeout": 30,
            "max_retries": 2,
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "choices": [{"message": {"content": json.dumps({
                    "display_title": "OpenAI 发布 GPT-5",
                    "display_summary": "OpenAI 今日宣布发布 GPT-5。"
                })}}]
            }
            mock_post.return_value = mock_response

            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            assert result.status == "success"
            assert result.display_title == "OpenAI 发布 GPT-5"
            assert result.display_summary == "OpenAI 今日宣布发布 GPT-5。"
            assert result.cache_hit is False  # Not a cache hit


def test_call_llm_translation_cache_hit(tmp_path, sample_candidate_item_en):
    """Test cache hit during translation."""
    db_path = tmp_path / "cache.db"
    cache = TranslationCache(db_path)

    # Pre-populate cache
    from news_from_ai.localization.cache import compute_cache_key
    cache_key = compute_cache_key(
        "test-model",
        sample_candidate_item_en.title,
        sample_candidate_item_en.summary,
    )
    cache.set(cache_key, "test-model", sample_candidate_item_en.title, "缓存标题", "缓存摘要")

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY",
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            # Should not call API
            mock_post.assert_not_called()
            assert result.status == "success"
            assert result.display_title == "缓存标题"
            assert result.cache_hit is True  # This is a cache hit


def test_call_llm_translation_api_error(tmp_path, sample_candidate_item_en):
    """Test API error handling - should remain pending for retry."""
    import requests.exceptions

    db_path = tmp_path / "cache.db"
    cache = TranslationCache(db_path)

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY",
            "max_retries": 1,
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            mock_post.side_effect = requests.exceptions.RequestException("API error")

            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            # Network errors keep as pending for incremental retry
            assert result.status == "pending"
            assert result.error is not None


def test_call_llm_translation_invalid_json(tmp_path, sample_candidate_item_en):
    """Test invalid JSON response handling."""
    db_path = tmp_path / "cache.db"
    cache = TranslationCache(db_path)

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY",
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "choices": [{"message": {"content": "invalid json"}}]
            }
            mock_post.return_value = mock_response

            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            assert result.status == "failed"


def test_localize_candidate_file(tmp_path, sample_candidate_file):
    """Test full candidate file localization."""
    db_path = tmp_path / "cache.db"

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY",
            "cache_ttl_days": 7,
            "daily_limit": 100,
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY": "test_key"}):
        with patch("news_from_ai.localization.localize.call_llm_translation") as mock_translate:
            mock_translate.return_value = TranslationResult(
                display_title="OpenAI 发布 GPT-5",
                display_summary="OpenAI 今日宣布发布 GPT-5。",
                status="success",
                api_calls=1,  # Mock indicates one API call
            )

            localized, stats = localize_candidate_file(config, sample_candidate_file, db_path)

            # Check stats
            assert stats["total_en"] == 1
            assert stats["success"] == 1
            assert stats["api_calls"] == 1

            # Check English item was translated
            en_item = localized.categories["llm"].items[0]
            assert en_item.lang == "en"
            assert en_item.display_title == "OpenAI 发布 GPT-5"
            assert en_item.translation_status == "success"

            # Check Chinese item was skipped
            zh_item = localized.categories["llm"].items[1]
            assert zh_item.lang == "zh"
            assert zh_item.display_title == zh_item.title
            assert zh_item.translation_status == "skipped"


def test_localize_candidate_file_daily_limit(tmp_path, sample_candidate_file):
    """Test daily limit enforcement."""
    db_path = tmp_path / "cache.db"

    # Add more English items
    for i in range(5):
        item = CandidateItem(
            id=f"llm-{i+10}",
            cluster_id=f"cluster-{i}",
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
            score=5 - i,  # Different scores for priority
            score_breakdown={},
            priority_label="medium",
            lang="en",
        )
        sample_candidate_file.categories["llm"].items.append(item)

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY",
            "cache_ttl_days": 7,
            "daily_limit": 3,  # Limit to 3 translations
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY": "test_key"}):
        with patch("news_from_ai.localization.localize.call_llm_translation") as mock_translate:
            # Mock: uses try_reserve to atomically decrement quota (matching real behavior)
            def _mock_translate(config, title, summary, cache,
                                remaining_calls=100, try_reserve=None):
                if try_reserve is not None:
                    if not try_reserve(1):
                        return TranslationResult(
                            display_title=None,
                            display_summary=None,
                            status="pending",
                            error="Daily limit reached",
                            api_calls=0,
                        )
                elif remaining_calls <= 0:
                    return TranslationResult(
                        display_title=None,
                        display_summary=None,
                        status="pending",
                        error="Daily limit reached",
                        api_calls=0,
                    )
                return TranslationResult(
                    display_title="翻译标题",
                    display_summary="翻译摘要",
                    status="success",
                    api_calls=1,
                )
            mock_translate.side_effect = _mock_translate

            localized, stats = localize_candidate_file(config, sample_candidate_file, db_path)

            # Should only translate 3 items due to daily limit
            assert stats["api_calls"] == 3
            assert stats["total_en"] == 6  # 1 original + 5 added
            # The 3 items beyond the limit should be "pending" for retry
            assert stats["translated"] == 3
            assert stats["pending"] == 3


def test_backward_compatibility():
    """Test backward compatibility with old candidate data."""
    old_data = {
        "id": "test-001",
        "cluster_id": "cluster-test",
        "category": "llm",
        "title": "Test Title",
        "summary": "Test Summary",
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "url": "https://test.com",
        "published_at": "2026-06-22T09:00:00Z",
        "first_seen": "2026-06-22",
        "repeat_count": 0,
        "multi_sources": [],
        "event_status": "new_event",
        "freshness_status": "fresh",
        "score": 5,
        "score_breakdown": {},
        "priority_label": "medium",
        # Missing: lang, display_title, display_summary, translation_status
    }

    item = CandidateItem.from_dict(old_data)
    assert item.lang == "en"  # Default value
    assert item.display_title is None  # Default value
    assert item.display_summary is None  # Default value
    assert item.translation_status == "pending"  # Default value


def test_merge_candidate_items_uses_stable_identity_and_keeps_translation_state():
    """Incremental localization should follow the story, not the regenerated item id."""
    existing = CandidateFile(
        date="2026-06-22",
        generated_at="2026-06-22T10:00:00Z",
        stats={"selected_pool": 1},
        categories={
            "llm": CandidateCategory(
                name="大模型新发布",
                description="LLM 发布、升级、开源",
                order=1,
                items=[
                    CandidateItem(
                        id="llm-001",
                        cluster_id="cluster-stable",
                        category="llm",
                        title="OpenAI launches GPT-5",
                        summary="OpenAI today announced GPT-5.",
                        source_id="techcrunch-ai",
                        source_name="TechCrunch",
                        source_type="rss",
                        source_tier="core",
                        url="https://example.com/old",
                        published_at="2026-06-22T09:00:00Z",
                        first_seen="2026-06-22",
                        repeat_count=0,
                        multi_sources=["techcrunch-ai"],
                        event_status="new_event",
                        freshness_status="fresh",
                        score=7,
                        score_breakdown={},
                        priority_label="high",
                        lang="en",
                        display_title="OpenAI 发布 GPT-5",
                        display_summary="OpenAI 今日宣布 GPT-5。",
                        translation_status="success",
                    )
                ],
            )
        },
        localization_stats={"total_en": 1, "success": 1},
    )

    new = CandidateFile(
        date="2026-06-23",
        generated_at="2026-06-23T10:00:00Z",
        stats={"selected_pool": 1},
        categories={
            "llm": CandidateCategory(
                name="大模型新发布",
                description="LLM 发布、升级、开源",
                order=1,
                items=[
                    CandidateItem(
                        id="llm-999",
                        cluster_id="cluster-stable",
                        category="llm",
                        title="OpenAI launches GPT-5.1",
                        summary="OpenAI today announced GPT-5.1.",
                        source_id="techcrunch-ai",
                        source_name="TechCrunch",
                        source_type="rss",
                        source_tier="core",
                        url="https://example.com/new",
                        published_at="2026-06-23T09:00:00Z",
                        first_seen="2026-06-23",
                        repeat_count=0,
                        multi_sources=["techcrunch-ai"],
                        event_status="ongoing_update",
                        freshness_status="fresh",
                        score=9,
                        score_breakdown={},
                        priority_label="high",
                        lang="en",
                    )
                ],
            )
        },
    )

    merged = _merge_candidate_items(existing, new)
    item = merged.categories["llm"].items[0]

    assert item.id == "llm-999"
    assert item.title == "OpenAI launches GPT-5.1"
    assert item.url == "https://example.com/new"
    assert item.score == 9
    assert item.event_status == "ongoing_update"
    assert item.translation_status == "success"
    assert item.display_title == "OpenAI 发布 GPT-5"
    assert item.display_summary == "OpenAI 今日宣布 GPT-5。"


# ============================================================
#  Fix 6: call_llm_translation 应跟踪实际 API 调用次数
# ============================================================


def test_call_llm_translation_tracks_actual_api_calls(tmp_path, sample_candidate_item_en):
    """验证 call_llm_translation 返回实际 API 调用次数（含重试）"""
    from news_from_ai.localization.cache import TranslationCache
    from news_from_ai.localization.localize import call_llm_translation

    config = {
        "llm": {
            "base_url": "http://localhost:19899",  # Non-existent — all calls timeout
            "model": "test-model",
            "api_key_env": "TEST_API_KEY_FOR_CALLS",
            "timeout": 0.1,
            "max_retries": 2,
        }
    }
    cache = TranslationCache(str(tmp_path / "test_cache_for_calls.db"))
    with patch.dict("os.environ", {"TEST_API_KEY_FOR_CALLS": "test_key"}):
        result = call_llm_translation(
            config,
            sample_candidate_item_en.title,
            sample_candidate_item_en.summary,
            cache,
        )
    # With max_retries=2, we should have 3 calls (initial + 2 retries)
    assert result.api_calls > 0, "Should have attempted API calls"
    # The number of calls should be the number of actual requests made
    assert 1 <= result.api_calls <= 3, (
        f"api_calls should be 1-3 (max_retries=2), got {result.api_calls}"
    )
    assert result.status == "pending"
    assert result.display_title is None


def test_call_llm_translation_handles_null_display_fields(tmp_path, sample_candidate_item_en):
    """LLM 返回 null display_title/display_summary 时不应炸 AttributeError"""
    from news_from_ai.localization.cache import TranslationCache
    from news_from_ai.localization.localize import call_llm_translation

    db_path = tmp_path / "cache_null_fields.db"
    cache = TranslationCache(db_path)

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY_FOR_NULL",
            "timeout": 30,
            "max_retries": 0,
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY_FOR_NULL": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            mock_response = MagicMock()
            # LLM returns null for display fields
            mock_response.json.return_value = {
                "choices": [{"message": {"content": json.dumps({
                    "display_title": None,
                    "display_summary": None,
                })}}]
            }
            mock_post.return_value = mock_response

            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            # Should not crash — returns failed with describing error
            assert result.status == "failed"
            assert "empty" in (result.error or "").lower()
            assert result.api_calls == 1


def test_call_llm_translation_malformed_response_no_choices(
    tmp_path, sample_candidate_item_en,
):
    """LLM 返回体中缺少 choices 时不应崩溃"""
    from news_from_ai.localization.cache import TranslationCache
    from news_from_ai.localization.localize import call_llm_translation

    db_path = tmp_path / "cache_no_choices.db"
    cache = TranslationCache(db_path)

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY_MALFORMED",
            "timeout": 30,
            "max_retries": 0,
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY_MALFORMED": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            mock_response = MagicMock()
            # LLM returns 200 but empty body (no choices)
            mock_response.json.return_value = {"id": "123", "object": "chat.completion"}
            mock_post.return_value = mock_response

            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            assert result.status == "failed"
            assert "Unexpected LLM response structure" in (result.error or "")
            assert result.api_calls == 1


def test_call_llm_translation_content_not_string(
    tmp_path, sample_candidate_item_en,
):
    """LLM 返回的 content 不是字符串时不应崩溃"""
    from news_from_ai.localization.cache import TranslationCache
    from news_from_ai.localization.localize import call_llm_translation

    db_path = tmp_path / "cache_bad_content.db"
    cache = TranslationCache(db_path)

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY_BAD_CONTENT",
            "timeout": 30,
            "max_retries": 0,
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY_BAD_CONTENT": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            mock_response = MagicMock()
            # LLM content is a number, not a string
            mock_response.json.return_value = {
                "choices": [{"message": {"content": 12345}}],
            }
            mock_post.return_value = mock_response

            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            assert result.status == "failed"
            assert "content is not a string" in (result.error or "")
            assert result.api_calls == 1


def test_call_llm_translation_non_dict_json(tmp_path, sample_candidate_item_en):
    """Test valid JSON but non-dict response like [] or 42."""
    db_path = tmp_path / "cache.db"
    cache = TranslationCache(db_path)

    config = {
        "llm": {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "TEST_API_KEY",
        }
    }

    with patch.dict("os.environ", {"TEST_API_KEY": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            # LLM 返回 [] — 合法 JSON 但不是 dict
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "choices": [{"message": {"content": "[]"}}]
            }
            mock_post.return_value = mock_response

            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            assert result.status == "failed"
            assert result.api_calls == 1

    with patch.dict("os.environ", {"TEST_API_KEY": "test_key"}):
        with patch("news_from_ai.localization.localize.requests.post") as mock_post:
            # LLM 返回 42 — 合法 JSON 但不是 dict
            mock_response = MagicMock()
            mock_response.json.return_value = {
                "choices": [{"message": {"content": "42"}}]
            }
            mock_post.return_value = mock_response

            result = call_llm_translation(
                config,
                sample_candidate_item_en.title,
                sample_candidate_item_en.summary,
                cache,
            )

            assert result.status == "failed"
            assert result.api_calls == 1
