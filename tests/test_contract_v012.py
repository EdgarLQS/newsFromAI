"""v0.12 基础契约测试

覆盖 RawItem.validate(), CandidateItem.from_dict(), SelectedFile.from_dict(),
NewsContextItem.from_dict(), TaskState 类型校验，以及 API 返回结构稳定性的验证。

优先测 from_dict -> validate 方向，不做全量 round-trip 大扫除。
"""

from __future__ import annotations

from typing import Any

import pytest

from news_from_ai.models.candidate import CandidateFile, CandidateItem
from news_from_ai.models.raw import RawItem
from news_from_ai.models.selected import SelectedFile
from news_from_ai.ppt.models import NewsContextItem

# ============================================================
#  RawItem.validate()
# ============================================================


class TestRawItemValidate:
    """RawItem.validate() 契约测试"""

    def test_validate_valid_data(self) -> None:
        """合法数据通过验证"""
        data: dict[str, Any] = {
            "source_id": "techcrunch-ai",
            "source_name": "TechCrunch AI",
            "source_type": "rss",
            "source_tier": "core",
            "lang": "en",
            "title": "Test title",
            "url": "https://example.com",
            "summary": "Test summary",
            "published_at": "2026-06-23T08:00:00Z",
            "crawled_at": "2026-06-23T10:00:00Z",
            "error": None,
            "authors": ["Author A"],
            "tags": ["AI", "GPT"],
            "content_text": None,
            "external_links": ["https://example.com/ref"],
            "image_candidates": [{"url": "https://example.com/img.jpg", "type": "image/jpeg"}],
        }
        validated = RawItem.validate(data)
        assert validated["title"] == "Test title"
        assert validated["authors"] == ["Author A"]
        assert validated["content_text"] is None
        # Round-trip via from_dict should work
        item = RawItem.from_dict(validated)
        assert item.title == "Test title"

    def test_validate_missing_required_field(self) -> None:
        """缺少必需字段时抛出 ValueError"""
        data: dict[str, Any] = {
            "source_id": "test",
            "source_name": "Test",
        }
        with pytest.raises(ValueError, match="missing required field 'source_type'"):
            RawItem.validate(data)

    def test_validate_wrong_type_for_str_field(self) -> None:
        """字符串字段传非字符串时抛出 TypeError"""
        data: dict[str, Any] = {
            "source_id": "test",
            "source_name": "Test",
            "source_type": "rss",
            "source_tier": "core",
            "lang": "en",
            "title": 123,  # 期望 str，传了 int
            "url": "https://example.com",
            "summary": "sum",
            "published_at": None,
            "crawled_at": "2026-06-23T10:00:00Z",
        }
        with pytest.raises(TypeError, match="title: expected str"):
            RawItem.validate(data)

    def test_validate_wrong_type_for_list_field(self) -> None:
        """列表字段传非列表时抛出 TypeError"""
        data: dict[str, Any] = {
            "source_id": "test",
            "source_name": "Test",
            "source_type": "rss",
            "source_tier": "core",
            "lang": "en",
            "title": "Title",
            "url": "https://example.com",
            "summary": "sum",
            "published_at": None,
            "crawled_at": "2026-06-23T10:00:00Z",
            "authors": "not a list",
        }
        with pytest.raises(TypeError, match="authors: expected list"):
            RawItem.validate(data)

    def test_validate_wrong_type_in_list(self) -> None:
        """列表元素类型错误时抛出 TypeError"""
        data: dict[str, Any] = {
            "source_id": "test",
            "source_name": "Test",
            "source_type": "rss",
            "source_tier": "core",
            "lang": "en",
            "title": "Title",
            "url": "https://example.com",
            "summary": "sum",
            "published_at": None,
            "crawled_at": "2026-06-23T10:00:00Z",
            "tags": ["valid", 42],
        }
        with pytest.raises(TypeError, match=r"tags\[1\]: expected str"):
            RawItem.validate(data)

    def test_validate_with_all_defaults_applied(self) -> None:
        """最小合法数据完成验证"""
        data: dict[str, Any] = {
            "source_id": "test",
            "source_name": "Test",
            "source_type": "rss",
            "source_tier": "core",
            "lang": "en",
            "title": "Title",
            "url": "https://example.com",
            "summary": "sum",
            "published_at": None,
            "crawled_at": "2026-06-23T10:00:00Z",
        }
        validated = RawItem.validate(data)
        assert validated["published_at"] is None
        assert validated["error"] is None
        assert validated["authors"] == []
        assert validated["tags"] == []

    def test_validate_empty_title_accepted(self) -> None:
        """空 title 能通过验证，但不阻塞流程（collect 阶段标记为 error）"""
        data: dict[str, Any] = {
            "source_id": "test",
            "source_name": "Test",
            "source_type": "rss",
            "source_tier": "core",
            "lang": "en",
            "title": "",
            "url": "https://example.com",
            "summary": "sum",
            "published_at": None,
            "crawled_at": "2026-06-23T10:00:00Z",
            "error": "missing_title",
        }
        validated = RawItem.validate(data)
        assert validated["title"] == ""
        assert validated["error"] == "missing_title"

    def test_validate_rejects_none_for_required_str(self) -> None:
        """必需字符串字段为 None 时抛出 TypeError，不静默转为 ''"""
        data: dict[str, Any] = {
            "source_id": None,  # required field with None
            "source_name": "Test",
            "source_type": "rss",
            "source_tier": "core",
            "lang": "en",
            "title": "Title",
            "url": "https://example.com",
            "summary": "sum",
            "published_at": None,
            "crawled_at": "2026-06-23T10:00:00Z",
        }
        with pytest.raises(TypeError, match="source_id.*is None"):
            RawItem.validate(data)

    def test_validate_rejects_none_any_required(self) -> None:
        """任意必需字符串字段为 None 都会被拒绝"""
        data: dict[str, Any] = {
            "source_id": "test",
            "source_name": "Test",
            "source_type": "rss",
            "source_tier": "core",
            "lang": None,  # another required field with None
            "title": "Title",
            "url": "https://example.com",
            "summary": "sum",
            "published_at": None,
            "crawled_at": "2026-06-23T10:00:00Z",
        }
        with pytest.raises(TypeError, match="lang.*is None"):
            RawItem.validate(data)


# ============================================================
#  CandidateItem.from_dict()
# ============================================================


def _make_candidate_dict(**overrides: Any) -> dict[str, Any]:
    """Build a minimal valid candidate item dict."""
    base = {
        "id": "llm-001",
        "cluster_id": "cluster-1",
        "category": "llm",
        "title": "Test title",
        "summary": "Test summary",
        "source_id": "test",
        "source_name": "Test",
        "source_type": "rss",
        "source_tier": "core",
        "url": "https://example.com",
        "published_at": "2026-06-23T08:00:00Z",
        "first_seen": "2026-06-23",
        "repeat_count": 1,
        "multi_sources": ["test"],
        "event_status": "new_event",
        "freshness_status": "fresh",
        "score": 7,
        "score_breakdown": {
            "tier": 1, "event": 3, "multi_source": 2, "freshness": 1, "content_quality": 0,
        },
        "priority_label": "high",
    }
    base.update(overrides)
    return base


class TestCandidateItemFromDict:
    """CandidateItem.from_dict() 类型加固契约测试"""

    def test_valid_data(self) -> None:
        """合法数据成功解析"""
        item = CandidateItem.from_dict(_make_candidate_dict())
        assert item.id == "llm-001"
        assert item.score == 7
        assert item.repeat_count == 1
        assert item.multi_sources == ["test"]

    def test_missing_optional_fields(self) -> None:
        """缺少 v0.3/v0.10 可选字段时使用默认值"""
        data = _make_candidate_dict()
        # Remove optional fields
        for key in ("lang", "display_title", "display_summary", "translation_status",
                     "tags", "authors", "has_materials", "content_excerpt",
                     "external_links", "image_candidates"):
            data.pop(key, None)
        item = CandidateItem.from_dict(data)
        assert item.lang == "en"
        assert item.translation_status == "pending"
        assert item.tags == []
        assert item.authors == []
        assert item.has_materials is False
        assert item.content_excerpt is None

    def test_repeat_count_as_str_numeric(self) -> None:
        """repeat_count 传数字字符串可安全转换"""
        data = _make_candidate_dict(repeat_count="3")
        item = CandidateItem.from_dict(data)
        assert item.repeat_count == 3

    def test_repeat_count_as_float(self) -> None:
        """repeat_count 传整型浮点数可安全转换"""
        data = _make_candidate_dict(repeat_count=2.0)
        item = CandidateItem.from_dict(data)
        assert item.repeat_count == 2

    def test_repeat_count_as_non_integer_float_raises(self) -> None:
        """repeat_count 传非整型浮点数抛出 TypeError"""
        data = _make_candidate_dict(repeat_count=2.5)
        with pytest.raises(TypeError, match="repeat_count"):
            CandidateItem.from_dict(data)

    def test_repeat_count_as_list_raises(self) -> None:
        """repeat_count 传 list 抛出 TypeError"""
        data = _make_candidate_dict(repeat_count=[1, 2, 3])
        with pytest.raises(TypeError, match="repeat_count"):
            CandidateItem.from_dict(data)

    def test_score_as_str_numeric(self) -> None:
        """score 传数字字符串可安全转换"""
        data = _make_candidate_dict(score="10")
        item = CandidateItem.from_dict(data)
        assert item.score == 10

    def test_multi_sources_as_str_raises(self) -> None:
        """multi_sources 传字符串而非列表时抛出 TypeError"""
        data = _make_candidate_dict(multi_sources="single-source")
        with pytest.raises(TypeError, match="multi_sources: expected list"):
            CandidateItem.from_dict(data)

    def test_score_breakdown_missing_content_quality(self) -> None:
        """score_breakdown 缺少 content_quality 时自动补 0"""
        data = _make_candidate_dict(
            score_breakdown={"tier": 1, "event": 3}
        )
        item = CandidateItem.from_dict(data)
        assert item.score_breakdown["content_quality"] == 0

    def test_score_breakdown_missing_entirely(self) -> None:
        """score_breakdown 字段缺失时使用空字典"""
        data = _make_candidate_dict()
        del data["score_breakdown"]
        item = CandidateItem.from_dict(data)
        assert item.score_breakdown == {} or item.score_breakdown == {"content_quality": 0}

    def test_repeat_count_double_sign_str_raises(self) -> None:
        """repeat_count 传双符号字符串时抛出 TypeError"""
        data = _make_candidate_dict(repeat_count="--3")
        with pytest.raises(TypeError, match="repeat_count"):
            CandidateItem.from_dict(data)

    def test_repeat_count_mixed_sign_str_raises(self) -> None:
        """repeat_count 传混合符号字符串时抛出 TypeError"""
        data = _make_candidate_dict(repeat_count="+-3")
        with pytest.raises(TypeError, match="repeat_count"):
            CandidateItem.from_dict(data)

    def test_event_status_wrong_type(self) -> None:
        """event_status 传非字符串时抛出 TypeError"""
        data = _make_candidate_dict(event_status=123)
        with pytest.raises(TypeError, match="event_status: expected non-empty str"):
            CandidateItem.from_dict(data)

    def test_empty_summary_allowed(self) -> None:
        """summary 允许空字符串（非阻断字段）"""
        data = _make_candidate_dict(summary="")
        item = CandidateItem.from_dict(data)
        assert item.summary == ""

    def test_none_summary_allowed(self) -> None:
        """summary 传 None 时转为空字符串（_expect_str 行为）"""
        data = _make_candidate_dict(summary=None)
        item = CandidateItem.from_dict(data)
        assert item.summary == ""

    def test_backward_compat_old_format(self) -> None:
        """旧格式（无 v0.10 字段）仍可加载"""
        data = _make_candidate_dict()
        # 模拟 v0.5 旧数据
        for key in ("tags", "authors", "has_materials", "content_excerpt",
                     "external_links", "image_candidates", "lang",
                     "display_title", "display_summary", "translation_status"):
            data.pop(key, None)
        data.pop("score_breakdown", {}).pop("content_quality", None)
        item = CandidateItem.from_dict(data)
        assert item.id == "llm-001"
        assert item.tags == []


# ============================================================
#  CandidateFile.from_dict()
# ============================================================


def _make_candidate_file_dict(**overrides: Any) -> dict[str, Any]:
    """Build a minimal valid CandidateFile dict."""
    base: dict[str, Any] = {
        "date": "2026-06-23",
        "generated_at": "2026-06-23T10:00:00Z",
        "stats": {"selected_pool": 5},
        "categories": {
            "llm": {
                "name": "大模型新发布",
                "description": "LLM 发布",
                "order": 1,
                "items": [_make_candidate_dict()],
            },
        },
    }
    base.update(overrides)
    return base


class TestCandidateFileFromDict:
    """CandidateFile.from_dict() 契约测试"""

    def test_valid_data(self) -> None:
        """合法数据成功解析"""
        cf = CandidateFile.from_dict(_make_candidate_file_dict())
        assert cf.date == "2026-06-23"
        assert cf.generated_at == "2026-06-23T10:00:00Z"
        assert "llm" in cf.categories
        assert len(cf.categories["llm"].items) == 1

    def test_categories_not_dict_raises(self) -> None:
        """categories 传 None 时抛出 TypeError"""
        data = _make_candidate_file_dict(categories=None)
        with pytest.raises(TypeError, match="categories"):
            CandidateFile.from_dict(data)

    def test_categories_wrong_type_raises(self) -> None:
        """categories 传列表时抛出 TypeError"""
        data = _make_candidate_file_dict(categories=["a", "b"])
        with pytest.raises(TypeError, match="categories"):
            CandidateFile.from_dict(data)

    def test_category_id_not_str_raises(self) -> None:
        """category key 传非字符串时抛出 TypeError"""
        data = _make_candidate_file_dict(categories={123: {"name": "x"}})
        with pytest.raises(TypeError, match="category key"):
            CandidateFile.from_dict(data)

    def test_category_value_not_dict_raises(self) -> None:
        """category 值传非 dict 时抛出 TypeError"""
        data = _make_candidate_file_dict(categories={"llm": "not-a-dict"})
        with pytest.raises(TypeError, match="categories.llm"):
            CandidateFile.from_dict(data)

    def test_category_items_not_list_raises(self) -> None:
        """category items 传非列表时抛出 TypeError"""
        data = _make_candidate_file_dict(
            categories={"llm": {"name": "LLM", "items": "not-a-list"}}
        )
        with pytest.raises(TypeError, match="categories.llm.items"):
            CandidateFile.from_dict(data)

    def test_localization_stats_wrong_type_raises(self) -> None:
        """localization_stats 传列表时抛出 TypeError"""
        data = _make_candidate_file_dict(localization_stats=["a", "b"])
        with pytest.raises(TypeError, match="localization_stats"):
            CandidateFile.from_dict(data)

    def test_localization_stats_none_allowed(self) -> None:
        """localization_stats 传 None 允许"""
        data = _make_candidate_file_dict(localization_stats=None)
        cf = CandidateFile.from_dict(data)
        assert cf.localization_stats is None

    def test_localization_stats_dict_allowed(self) -> None:
        """localization_stats 传 dict 允许"""
        data = _make_candidate_file_dict(
            localization_stats={"total_en": 5, "success": 3}
        )
        cf = CandidateFile.from_dict(data)
        assert cf.localization_stats["total_en"] == 5


# ============================================================
#  SelectedFile.from_dict()
# ============================================================


class TestSelectedFileFromDict:
    """SelectedFile.from_dict() 契约测试"""

    def test_valid_data(self) -> None:
        """合法数据成功解析"""
        data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
            "items": [_make_candidate_dict()],
        }
        sf = SelectedFile.from_dict(data)
        assert sf.date == "2026-06-23"
        assert sf.selected_at == "2026-06-23T10:00:00Z"
        assert len(sf.items) == 1

    def test_missing_date(self) -> None:
        """date 缺失时使用空字符串"""
        data = {
            "selected_at": "2026-06-23T10:00:00Z",
            "items": [_make_candidate_dict()],
        }
        sf = SelectedFile.from_dict(data)
        assert sf.date == ""

    def test_missing_selected_at(self) -> None:
        """selected_at 缺失时使用空字符串"""
        data = {
            "date": "2026-06-23",
            "items": [_make_candidate_dict()],
        }
        sf = SelectedFile.from_dict(data)
        assert sf.selected_at == ""

    def test_missing_items(self) -> None:
        """items 缺失时空列表"""
        data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
        }
        sf = SelectedFile.from_dict(data)
        assert sf.items == []

    def test_empty_dict(self) -> None:
        """空字典不崩溃"""
        sf = SelectedFile.from_dict({})
        assert sf.date == ""
        assert sf.selected_at == ""
        assert sf.items == []

    def test_date_wrong_type_raises(self) -> None:
        """date 传非字符串时抛出 TypeError"""
        data = {
            "date": 123,
            "selected_at": "2026-06-23T10:00:00Z",
            "items": [_make_candidate_dict()],
        }
        with pytest.raises(TypeError, match="date"):
            SelectedFile.from_dict(data)

    def test_selected_at_wrong_type_raises(self) -> None:
        """selected_at 传非字符串时抛出 TypeError"""
        data = {
            "date": "2026-06-23",
            "selected_at": [],
            "items": [_make_candidate_dict()],
        }
        with pytest.raises(TypeError, match="selected_at"):
            SelectedFile.from_dict(data)

    def test_items_wrong_type_raises(self) -> None:
        """items 传非列表时抛出 TypeError"""
        data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
            "items": "not-a-list",
        }
        with pytest.raises(TypeError, match="items"):
            SelectedFile.from_dict(data)


# ============================================================
#  NewsContextItem.from_dict()
# ============================================================


def _make_news_context_dict(**overrides: Any) -> dict[str, Any]:
    """Build a minimal valid NewsContextItem dict."""
    base = {
        "item_id": "llm-001",
        "deck_title": "Deck Title",
        "deck_summary": "Deck summary",
        "key_points": ["Point 1"],
        "why_it_matters": "It matters",
        "entities": ["OpenAI"],
        "visual_hint": "",
        "source_facts": ["Fact 1"],
    }
    base.update(overrides)
    return base


class TestNewsContextItemFromDict:
    """NewsContextItem.from_dict() 契约测试"""

    def test_valid_data(self) -> None:
        """合法数据成功解析"""
        item = NewsContextItem.from_dict(_make_news_context_dict())
        assert item.item_id == "llm-001"
        assert item.deck_title == "Deck Title"
        assert item.deck_summary == "Deck summary"

    def test_missing_item_id_raises(self) -> None:
        """item_id 缺失时抛出 ValueError"""
        data = _make_news_context_dict()
        del data["item_id"]
        with pytest.raises(ValueError, match="item_id"):
            NewsContextItem.from_dict(data)

    def test_empty_item_id_raises(self) -> None:
        """item_id 为空字符串时抛出 ValueError"""
        data = _make_news_context_dict(item_id="")
        with pytest.raises(ValueError, match="item_id"):
            NewsContextItem.from_dict(data)

    def test_fallback_to_id_field(self) -> None:
        """item_id 缺失但 id 存在时使用 id 作为主键"""
        data = _make_news_context_dict()
        del data["item_id"]
        data["id"] = "fallback-001"
        item = NewsContextItem.from_dict(data)
        assert item.item_id == "fallback-001"

    def test_both_item_id_and_id_present(self) -> None:
        """同时存在 item_id 和 id 时，id 不会泄漏导致 TypeError"""
        data = _make_news_context_dict()
        data["id"] = "extra-id"
        item = NewsContextItem.from_dict(data)
        assert item.item_id == "llm-001"

    def test_both_item_id_and_id_but_item_id_is_empty(self) -> None:
        """item_id 为空但 id 非空时，回退到 id"""
        data = _make_news_context_dict(item_id="", id="fallback-id")
        item = NewsContextItem.from_dict(data)
        assert item.item_id == "fallback-id"

    def test_missing_deck_title_raises(self) -> None:
        """deck_title 缺失时抛出 TypeError（非空约束）"""
        data = _make_news_context_dict()
        del data["deck_title"]
        with pytest.raises(TypeError, match="deck_title"):
            NewsContextItem.from_dict(data)

    def test_empty_deck_title_raises(self) -> None:
        """deck_title 为空字符串时抛出 TypeError（非空约束）"""
        data = _make_news_context_dict(deck_title="")
        with pytest.raises(TypeError, match="deck_title"):
            NewsContextItem.from_dict(data)

    def test_empty_deck_summary_raises(self) -> None:
        """deck_summary 为空字符串时抛出 TypeError（非空约束）"""
        data = _make_news_context_dict(deck_summary="")
        with pytest.raises(TypeError, match="deck_summary"):
            NewsContextItem.from_dict(data)

    def test_wrong_type_item_id_raises(self) -> None:
        """item_id 传非字符串时抛出 TypeError"""
        data = _make_news_context_dict(item_id=123)
        with pytest.raises(TypeError, match="item_id: expected non-empty str"):
            NewsContextItem.from_dict(data)

    def test_wrong_type_in_key_points(self) -> None:
        """key_points 中含非字符串元素时抛出 TypeError"""
        data = _make_news_context_dict(key_points=["valid", 42])
        with pytest.raises(TypeError, match=r"key_points\[1\]: expected str"):
            NewsContextItem.from_dict(data)

    def test_v0_10_material_fields(self) -> None:
        """v0.10 素材字段正常加载"""
        data = _make_news_context_dict(
            authors=["Author A"],
            tags=["AI"],
            content_excerpt="Excerpt",
            external_links=["https://example.com"],
            image_candidates=[{"url": "https://example.com/img.jpg", "type": "image/jpeg"}],
        )
        item = NewsContextItem.from_dict(data)
        assert item.authors == ["Author A"]
        assert item.tags == ["AI"]
        assert item.content_excerpt == "Excerpt"
        assert item.external_links == ["https://example.com"]
        assert item.image_candidates == [
            {"url": "https://example.com/img.jpg", "type": "image/jpeg"},
        ]

    def test_wrong_type_image_candidates(self) -> None:
        """image_candidates 含非 dict 元素时抛出 TypeError"""
        data = _make_news_context_dict(image_candidates=["not-a-dict"])
        with pytest.raises(TypeError, match=r"image_candidates\[0\]: expected dict"):
            NewsContextItem.from_dict(data)

    def test_image_candidates_non_str_key_raises(self) -> None:
        """image_candidates 含非字符串键时抛出 TypeError"""
        data = _make_news_context_dict(
            image_candidates=[{123: "https://example.com/img.jpg"}]
        )
        with pytest.raises(TypeError, match=r"image_candidates\[0\].key"):
            NewsContextItem.from_dict(data)


# ============================================================
#  TaskState 类型校验
# ============================================================


class TestTaskStateValidation:
    """TaskState 类型校验契约"""

    def test_from_dict_roundtrip(self) -> None:
        """from_dict 后 to_dict 输出一致"""
        from news_from_ai.serve.task_state import TaskState

        data = {
            "status": "running",
            "task_type": "pipeline",
            "step": "collect",
            "message": "Running",
            "error": None,
            "progress_percent": 50,
            "current_step_index": 2,
            "total_steps": 4,
            "step_label": "采集数据中",
        }
        state = TaskState.from_dict(data)
        d = state.to_dict()
        assert d["status"] == "running"
        assert d["task_type"] == "pipeline"
        assert d["step"] == "collect"
        assert d["progress_percent"] == 50
        assert d["step_label"] == "采集数据中"

    def test_from_dict_progress_percent_clamped(self) -> None:
        """progress_percent 超出 0-100 时自动裁剪"""
        from news_from_ai.serve.task_state import TaskState

        state = TaskState.from_dict({"progress_percent": 150})
        assert state.progress_percent == 100

        state = TaskState.from_dict({"progress_percent": -10})
        assert state.progress_percent == 0

    def test_from_dict_progress_percent_string_raises(self) -> None:
        """from_dict 对 progress_percent 传字符串时抛出 TypeError"""
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="progress_percent"):
            TaskState.from_dict({"progress_percent": "bad"})

    def test_from_dict_current_step_index_list_raises(self) -> None:
        """from_dict 对 current_step_index 传列表时抛出 TypeError"""
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="current_step_index"):
            TaskState.from_dict({"current_step_index": [1, 2, 3]})

    def test_from_dict_total_steps_dict_raises(self) -> None:
        """from_dict 对 total_steps 传字典时抛出 TypeError"""
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="total_steps"):
            TaskState.from_dict({"total_steps": {"a": 1}})

    def test_update_progress_percent_validates_range(self) -> None:
        """update() 中 progress_percent 超出范围时抛出 ValueError"""
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        with pytest.raises(ValueError, match="progress_percent"):
            state.update(progress_percent=101)
        with pytest.raises(ValueError, match="progress_percent"):
            state.update(progress_percent=-1)

    def test_update_progress_percent_wrong_type(self) -> None:
        """update() 中 progress_percent 非 int 时抛出 ValueError"""
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        with pytest.raises(ValueError, match="progress_percent"):
            state.update(progress_percent="50")

    def test_from_dict_with_result(self) -> None:
        """result 字段通过 from_dict 正常传递"""
        from news_from_ai.serve.task_state import TaskState

        result = {"path": "/tmp/test", "count": 5}
        state = TaskState.from_dict({"result": result})
        assert state.result == result


# ============================================================
#  API 返回结构验证
# ============================================================


class TestApiResponseStructure:
    """API 返回结构稳定性契约测试"""

    @staticmethod
    def _status_artifacts(**overrides: bool) -> dict[str, bool]:
        artifacts = {
            "raw_json": False,
            "candidate_json": False,
            "localized_candidate_json": False,
            "review_decisions_json": False,
            "selected_json": False,
            "synthesis_pack_json": False,
            "topic_index_json": False,
            "evidence_index_json": False,
            "synthesis_state_json": False,
            "presentation_pack_json": False,
            "presentation_pack_state_json": False,
            "presentation_deck_md": False,
            "presentation_assets_json": False,
            "presentation_asset_manifest_json": False,
            "presentation_handoff_json": False,
            "presentation_handoff_md": False,
            "materials_manifest_json": False,
            "materials_manifest_md": False,
            "materials_bundle_json": False,
            "materials_bundle_md": False,
            "ppt_html": False,
            "ppt_outline_json": False,
            "image_prompts_json": False,
            "ppt_style_json": False,
            "script_md": False,
            "script_parts_json": False,
            "audio_manifest_json": False,
            "audio_mp3": False,
            "ppt_project_dir": False,
            "production_state_json": False,
            "event_translations_json": False,
            "event_scripts_json": False,
        }
        artifacts.update(overrides)
        return artifacts

    @staticmethod
    def _status_stages(**overrides: str) -> dict[str, str]:
        stages = {
            "collect": "missing",
            "curate": "missing",
            "localize": "missing",
            "review": "missing",
            "selection": "missing",
            "synthesis": "missing",
            "presentation": "missing",
            "presentation_assets": "missing",
            "handoff": "missing",
            "materials_manifest": "missing",
            "materials_bundle": "missing",
            "legacy_production": "missing",
            "legacy_script": "missing",
            "legacy_audio": "missing",
            "legacy_ppt": "missing",
        }
        stages.update(overrides)
        return stages

    def test_status_response_artifacts(self) -> None:
        """/api/status 的 artifacts 包含所有布尔字段"""
        from news_from_ai.serve.api_validation import check_status_response

        response: dict[str, Any] = {
            "date": "2026-06-30",
            "artifacts": self._status_artifacts(raw_json=True),
            "stages": self._status_stages(collect="ready"),
            "task": {"status": "idle"},
        }
        violations = check_status_response(response)
        assert violations == [], f"Unexpected violations: {violations}"

    def test_status_response_task_state_fields(self) -> None:
        """/api/status 的 task state 字段类型正确"""
        from news_from_ai.serve.api_validation import check_status_response

        response: dict[str, Any] = {
            "date": "2026-06-30",
            "artifacts": self._status_artifacts(),
            "stages": self._status_stages(),
            "task": {
                "status": "running",
                "task_type": "pipeline",
                "step": "collect",
                "message": "Running",
                "error": None,
                "progress_percent": 30,
                "step_label": "采集数据中",
            },
        }
        violations = check_status_response(response)
        assert violations == [], f"Unexpected violations: {violations}"

    def test_candidate_response_minimal(self) -> None:
        """/api/candidate 最小结构"""
        from news_from_ai.serve.api_validation import check_candidate_response

        response = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T10:00:00Z",
            "stats": {
                "total_crawled": 10,
                "selected_pool": 5,
            },
            "categories": {},
        }
        violations = check_candidate_response(response)
        assert violations == [], f"Unexpected violations: {violations}"

    def test_candidate_response_full(self) -> None:
        """/api/candidate 完整结构"""
        from news_from_ai.serve.api_validation import check_candidate_response

        response = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T10:00:00Z",
            "stats": {
                "total_crawled": 10,
                "rejected_no_keyword": 3,
                "rejected_promotional": 1,
                "new_items": 4,
                "repeated_items": 1,
                "expired_items": 0,
                "selected_pool": 5,
                "source_distribution": {"techcrunch-ai": 3},
                "source_name_distribution": {"TechCrunch AI": 3},
                "event_status_distribution": {"new_event": 4},
                "category_distribution": {"llm": 3},
            },
            "categories": {"llm": {"name": "大模型"}},
        }
        violations = check_candidate_response(response)
        assert violations == [], f"Unexpected violations: {violations}"

    def test_candidate_response_wrong_type(self) -> None:
        """/api/candidate 数据类型错误时可检测"""
        from news_from_ai.serve.api_validation import check_candidate_response

        response: dict[str, Any] = {
            "date": 123,  # 应该是 str
            "generated_at": "2026-06-23T10:00:00Z",
            "stats": "not-a-dict",  # 应该- dict
            "categories": {},
        }
        violations = check_candidate_response(response)
        violation_fields = {v[0] for v in violations}
        assert "date" in violation_fields
        assert "stats" in violation_fields

    def test_production_detail_minimal(self) -> None:
        """/api/production-detail 最小结构"""
        from news_from_ai.serve.api_validation import check_production_detail_response

        response: dict[str, Any] = {
            "selected_exists": False,
            "selected": None,
            "items": [],
            "materials_by_item_id": {},
            "artifacts": {
                "selected_json": False, "ppt_html": False,
                "script_parts_json": False, "audio_manifest_json": False,
                "audio_mp3": False, "ppt_project_dir": False,
            },
            "timestamps": {},
            "ppt_master_status": {},
        }
        violations = check_production_detail_response(response)
        assert violations == [], f"Unexpected violations: {violations}"

    def test_production_detail_full(self) -> None:
        """/api/production-detail 完整结构"""
        from news_from_ai.serve.api_validation import check_production_detail_response

        response: dict[str, Any] = {
            "selected_exists": True,
            "selected": {"date": "2026-06-23", "items": []},
            "items": [
                {
                    "id": "llm-001",
                    "title": "Test",
                    "summary": "Test",
                    "source_name": "Src",
                    "published_at": "2026-06-23T08:00:00Z",
                    "url": "https://example.com",
                }
            ],
            "materials_by_item_id": {
                "llm-001": {
                    "id": "llm-001",
                    "title": "Test",
                    "tags": ["AI"],
                }
            },
            "artifacts": {
                "selected_json": True, "ppt_html": False,
                "script_parts_json": False, "audio_manifest_json": False,
                "audio_mp3": False, "ppt_project_dir": True,
            },
            "timestamps": {"selected_json": "2026-06-23T10:00:00Z"},
            "ppt_master_status": {
                "status": "missing_ppt_master",
                "label": "Not configured",
            },
        }
        violations = check_production_detail_response(response)
        assert violations == [], f"Unexpected violations: {violations}"

    def test_production_detail_missing_fields_detected(self) -> None:
        """/api/production-detail 缺字段时可检测"""
        from news_from_ai.serve.api_validation import check_production_detail_response

        response: dict[str, Any] = {}
        violations = check_production_detail_response(response)
        assert len(violations) > 0
        violation_fields = {v[0] for v in violations}
        assert "selected_exists" in violation_fields


# ============================================================
#  Regression tests for Bug Fixes
# ============================================================


class TestFix1RawItemFromDictNoMutation:
    """Fix 1: RawItem.from_dict() 不应修改调用者的字典"""

    def test_does_not_mutate_caller_dict(self) -> None:
        """调用者字典在 from_dict 后不应被添加额外字段"""
        from news_from_ai.models.raw import RawItem

        caller_data: dict[str, Any] = {
            "source_id": "test",
            "source_name": "Test Source",
            "source_type": "rss",
            "source_tier": "core",
            "lang": "en",
            "title": "Test",
            "url": "https://example.com",
            "summary": "Test summary",
            "published_at": "2026-06-23T08:00:00Z",
            "crawled_at": "2026-06-23T10:00:00Z",
        }
        original_keys = set(caller_data.keys())
        _item = RawItem.from_dict(caller_data)
        # Caller dict should not have extra keys added
        assert set(caller_data.keys()) == original_keys


class TestFix2ApiValidationFieldPaths:
    """Fix 2: API 验证的字段路径应反映实际结构"""

    def test_status_response_field_paths(self) -> None:
        """检查 violation paths 使用空前缀，不包含 'status.'"""
        from news_from_ai.serve.api_validation import check_status_response

        # Minimal valid response has artifacts + task state fields at top level
        response: dict[str, Any] = {
            "artifacts": {
                "raw_json": True, "candidate_json": False,
                "localized_candidate_json": False, "selected_json": False,
                "ppt_html": False, "script_parts_json": False,
                "audio_manifest_json": False, "audio_mp3": False,
                "ppt_project_dir": False,
            },
            "status": "idle",
            "progress_percent": 0,
        }
        violations = check_status_response(response)
        # None of the violation paths should contain "status."
        for path, _expected, _actual in violations:
            assert not path.startswith("status."), (
                f"Violation path '{path}' should not be nested under 'status.'"
            )


class TestFix5TaskStateFloatProgress:
    """Fix 5: TaskState.update() 应接受 float progress_percent"""

    def test_update_accepts_float(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        state.update(progress_percent=50.0)
        assert isinstance(state.progress_percent, int)
        assert state.progress_percent == 50

    def test_update_accepts_int(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        state.update(progress_percent=30)
        assert state.progress_percent == 30

    def test_update_rejects_out_of_range_float(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        with pytest.raises(ValueError, match="progress_percent"):
            state.update(progress_percent=150.0)


class TestFix8FromDictListFieldsNone:
    """Fix 8: from_dict 的 list 字段应处理 None→[]"""

    def test_candidate_item_none_list_fields(self) -> None:
        """CandidateItem.from_dict 中 tags/authors/external_links 为 None 时使用 []"""
        from news_from_ai.models.candidate import CandidateItem

        data = _make_candidate_dict(
            tags=None,
            authors=None,
            external_links=None,
            image_candidates=None,
        )
        item = CandidateItem.from_dict(data)
        assert item.tags == []
        assert item.authors == []
        assert item.external_links == []
        assert item.image_candidates == []

    def test_news_context_item_none_list_fields(self) -> None:
        """NewsContextItem.from_dict 中 list 字段为 None 时使用 []"""
        from news_from_ai.ppt.models import NewsContextItem

        data = {
            "item_id": "test-001",
            "deck_title": "Title",
            "deck_summary": "Summary",
            "key_points": None,
            "entities": None,
            "source_facts": None,
            "tags": None,
            "authors": None,
            "external_links": None,
            "image_candidates": None,
        }
        item = NewsContextItem.from_dict(data)
        assert item.key_points == []
        assert item.entities == []
        assert item.source_facts == []
        assert item.tags == []
        assert item.authors == []
        assert item.external_links == []
        assert item.image_candidates == []


class TestFix9ExpectIntRejectsBool:
    """Fix 9: _expect_int 应拒绝 bool 值"""

    def test_expect_int_rejects_true(self) -> None:
        from news_from_ai.models.candidate import _expect_int

        with pytest.raises(TypeError, match="expected int, got bool"):
            _expect_int(True, "test_field")

    def test_expect_int_rejects_false(self) -> None:
        from news_from_ai.models.candidate import _expect_int

        with pytest.raises(TypeError, match="expected int, got bool"):
            _expect_int(False, "test_field")

    def test_expect_int_accepts_int(self) -> None:
        from news_from_ai.models.candidate import _expect_int

        assert _expect_int(42, "test_field") == 42

    def test_candidate_item_rejects_bool_score(self) -> None:
        """bool 作为 score 应被拒绝"""
        from news_from_ai.models.candidate import CandidateItem

        data = _make_candidate_dict(score=True)
        with pytest.raises(TypeError, match="score: expected int, got bool"):
            CandidateItem.from_dict(data)

    def test_candidate_item_rejects_bool_repeat_count(self) -> None:
        """bool 作为 repeat_count 应被拒绝"""
        from news_from_ai.models.candidate import CandidateItem

        data = _make_candidate_dict(repeat_count=False)
        with pytest.raises(TypeError, match="repeat_count: expected int, got bool"):
            CandidateItem.from_dict(data)


# ============================================================
#  New: _expect_bool strict validation
# ============================================================


class TestExpectBool:
    """_expect_bool 拒绝非严格 bool 值"""

    def test_accepts_true(self) -> None:
        from news_from_ai.models.candidate import _expect_bool

        assert _expect_bool(True, "f") is True

    def test_accepts_false(self) -> None:
        from news_from_ai.models.candidate import _expect_bool

        assert _expect_bool(False, "f") is False

    def test_rejects_int(self) -> None:
        from news_from_ai.models.candidate import _expect_bool

        with pytest.raises(TypeError, match="expected bool"):
            _expect_bool(1, "f")

    def test_rejects_none(self) -> None:
        from news_from_ai.models.candidate import _expect_bool

        with pytest.raises(TypeError, match="expected bool"):
            _expect_bool(None, "f")

    def test_rejects_str_false(self) -> None:
        """bool(\"false\") == True, 所以必须拒绝字符串"""
        from news_from_ai.models.candidate import _expect_bool

        with pytest.raises(TypeError, match="expected bool"):
            _expect_bool("false", "f")

    def test_rejects_str_true(self) -> None:
        from news_from_ai.models.candidate import _expect_bool

        with pytest.raises(TypeError, match="expected bool"):
            _expect_bool("true", "f")


class TestCandidateItemHasMaterialsStrict:
    """CandidateItem.from_dict has_materials 严格 bool"""

    def test_accepts_true(self) -> None:
        data = _make_candidate_dict(has_materials=True)
        item = CandidateItem.from_dict(data)
        assert item.has_materials is True

    def test_accepts_false(self) -> None:
        data = _make_candidate_dict(has_materials=False)
        item = CandidateItem.from_dict(data)
        assert item.has_materials is False

    def test_rejects_str_false(self) -> None:
        """bool(\"false\") == True 的陷阱被阻断"""
        data = _make_candidate_dict(has_materials="false")
        with pytest.raises(TypeError, match="has_materials: expected bool, got str"):
            CandidateItem.from_dict(data)

    def test_rejects_str_true(self) -> None:
        data = _make_candidate_dict(has_materials="true")
        with pytest.raises(TypeError, match="has_materials: expected bool, got str"):
            CandidateItem.from_dict(data)

    def test_rejects_int(self) -> None:
        data = _make_candidate_dict(has_materials=1)
        with pytest.raises(TypeError, match="has_materials: expected bool, got int"):
            CandidateItem.from_dict(data)

    def test_rejects_none(self) -> None:
        data = _make_candidate_dict(has_materials=None)
        with pytest.raises(TypeError, match="has_materials: expected bool, got NoneType"):
            CandidateItem.from_dict(data)


# ============================================================
#  New: TaskState progress_percent rejects bool
# ============================================================


class TestTaskStateProgressRejectsBool:
    """TaskState 的 progress_percent 拒绝 bool 值"""

    def test_from_dict_rejects_bool_true(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="progress_percent"):
            TaskState.from_dict({"progress_percent": True})

    def test_from_dict_rejects_bool_false(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="progress_percent"):
            TaskState.from_dict({"progress_percent": False})

    def test_update_rejects_bool_true(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        with pytest.raises(ValueError, match="progress_percent"):
            state.update(progress_percent=True)

    def test_update_rejects_bool_false(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        with pytest.raises(ValueError, match="progress_percent"):
            state.update(progress_percent=False)


# ============================================================
#  New: _validate_raw_entry — feed 入口校验
# ============================================================


class TestValidateRawEntry:
    """_validate_raw_entry 在 clean_entry 之前拒掉脏 feed"""

    def test_valid_entry_passes(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        entry = {"title": "Some News", "link": "https://example.com/news"}
        result = _validate_raw_entry(entry, "test-source")
        assert result is entry  # 原样返回

    def test_empty_title_raises(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        with pytest.raises(ValueError, match="缺少有效 title"):
            _validate_raw_entry({"title": "", "link": "https://example.com"}, "src")

    def test_missing_title_raises(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        with pytest.raises(ValueError, match="缺少有效 title"):
            _validate_raw_entry({"link": "https://example.com"}, "src")

    def test_whitespace_title_raises(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        with pytest.raises(ValueError, match="缺少有效 title"):
            _validate_raw_entry({"title": "   ", "link": "https://example.com"}, "src")

    def test_missing_link_and_id_raises(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        with pytest.raises(ValueError, match="缺少有效 link/id"):
            _validate_raw_entry({"title": "Some News"}, "src")

    def test_empty_link_raises(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        with pytest.raises(ValueError, match="缺少有效 link/id"):
            _validate_raw_entry({"title": "Some News", "link": ""}, "src")

    def test_id_as_link_fallback(self) -> None:
        """entry 缺少 link 但有 id 时通过"""
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        entry = {"title": "Some News", "id": "https://example.com/id"}
        result = _validate_raw_entry(entry, "test-source")
        assert result is entry


# ============================================================
#  New: TaskState current_step_index / total_steps 拒绝 bool
# ============================================================


class TestTaskStateStepsRejectsBool:
    """TaskState 的 current_step_index 和 total_steps 拒绝 bool"""

    def test_from_dict_rejects_bool_current_step_index(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="current_step_index"):
            TaskState.from_dict({"current_step_index": True})

    def test_from_dict_rejects_bool_total_steps(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="total_steps"):
            TaskState.from_dict({"total_steps": False})

    def test_from_dict_accepts_int_current_step_index(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState.from_dict({"current_step_index": 2})
        assert state.current_step_index == 2

    def test_from_dict_accepts_int_total_steps(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState.from_dict({"total_steps": 5})
        assert state.total_steps == 5

    def test_update_rejects_bool_current_step_index(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        with pytest.raises(ValueError, match="current_step_index"):
            state.update(current_step_index=True)

    def test_update_rejects_bool_total_steps(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        with pytest.raises(ValueError, match="total_steps"):
            state.update(total_steps=False)

    def test_update_accepts_int_current_step_index(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        state.update(current_step_index=3)
        assert state.current_step_index == 3

    def test_update_accepts_int_total_steps(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        state = TaskState()
        state.update(total_steps=7)
        assert state.total_steps == 7


# ============================================================
#  New: CandidateItem lang 字段类型校验
# ============================================================


class TestCandidateItemLangValidation:
    """CandidateItem.from_dict 对 lang 字段做类型验证"""

    def test_lang_missing_defaults_to_en(self) -> None:
        """lang 缺失时默认 'en'"""
        data = _make_candidate_dict()
        data.pop("lang", None)
        item = CandidateItem.from_dict(data)
        assert item.lang == "en"

    def test_lang_en_valid(self) -> None:
        data = _make_candidate_dict(lang="en")
        item = CandidateItem.from_dict(data)
        assert item.lang == "en"

    def test_lang_zh_valid(self) -> None:
        data = _make_candidate_dict(lang="zh")
        item = CandidateItem.from_dict(data)
        assert item.lang == "zh"

    def test_lang_none_raises(self) -> None:
        """lang 为 None 时抛出 TypeError（不静默转为 'en'）"""
        data = _make_candidate_dict(lang=None)
        with pytest.raises(TypeError, match="lang: expected str"):
            CandidateItem.from_dict(data)

    def test_lang_int_raises(self) -> None:
        """lang 为数字时抛出 TypeError"""
        data = _make_candidate_dict(lang=123)
        with pytest.raises(TypeError, match="lang: expected str"):
            CandidateItem.from_dict(data)


# ============================================================
#  v0.12 contract reinforcement: strict str, non-empty,
#  type guards, API validator fixes, daily limit cap
# ============================================================


class TestCandidateIdTitleUrlStrict:
    """CandidateItem key fields (id, title, url) reject None and empty"""

    def test_id_none_raises(self) -> None:
        data = _make_candidate_dict(id=None)
        with pytest.raises(TypeError, match="id: expected non-empty str"):
            CandidateItem.from_dict(data)

    def test_id_empty_raises(self) -> None:
        data = _make_candidate_dict(id="")
        with pytest.raises(TypeError, match="id: expected non-empty str"):
            CandidateItem.from_dict(data)

    def test_title_none_raises(self) -> None:
        data = _make_candidate_dict(title=None)
        with pytest.raises(TypeError, match="title: expected non-empty str"):
            CandidateItem.from_dict(data)

    def test_url_none_raises(self) -> None:
        data = _make_candidate_dict(url=None)
        with pytest.raises(TypeError, match="url: expected non-empty str"):
            CandidateItem.from_dict(data)


class TestTaskStateFromDictStrict:
    """TaskState.from_dict() 严格类型校验"""

    def test_status_int_raises(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="status: expected str"):
            TaskState.from_dict({"status": 123})

    def test_status_list_raises(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="status: expected str"):
            TaskState.from_dict({"status": ["running"]})

    def test_result_list_raises(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="result: expected dict/None"):
            TaskState.from_dict({"result": ["not", "a", "dict"]})

    def test_should_stop_string_raises(self) -> None:
        """bool(\"false\") == True 的陷阱应被阻断"""
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="should_stop: expected bool"):
            TaskState.from_dict({"should_stop": "false"})

    def test_step_label_list_raises(self) -> None:
        from news_from_ai.serve.task_state import TaskState

        with pytest.raises(TypeError, match="step_label: expected str/None"):
            TaskState.from_dict({"step_label": []})


class TestApiValidatorFalseNegatives:
    """API validator 漏报修复"""

    def test_missing_status_detected(self) -> None:
        from news_from_ai.serve.api_validation import check_status_response

        response = {
            "date": "2026-06-30",
            "artifacts": TestApiResponseStructure._status_artifacts(),
            "stages": TestApiResponseStructure._status_stages(),
            "task": {
                # task.status is missing — should be flagged
            },
        }
        violations = check_status_response(response)
        violation_fields = {v[0] for v in violations}
        assert "task.status" in violation_fields, (
            f"Missing 'task.status' should be detected. Violations: {violations}"
        )

    def test_progress_percent_bool_detected(self) -> None:
        from news_from_ai.serve.api_validation import check_status_response

        response = {
            "date": "2026-06-30",
            "artifacts": TestApiResponseStructure._status_artifacts(),
            "stages": TestApiResponseStructure._status_stages(),
            "task": {
                "status": "idle",
                "progress_percent": True,  # bool passes isinstance(x, int) in CPython!
            },
        }
        violations = check_status_response(response)
        violation_fields = {v[0] for v in violations}
        assert any("progress_percent" in vf for vf in violation_fields), (
            f"bool progress_percent should be detected. Violations: {violations}"
        )

    def test_production_detail_missing_status_via_nullable(self) -> None:
        """production-detail 的 status 缺省也应有检测"""
        from news_from_ai.serve.api_validation import check_production_detail_response

        # status 不是 production-detail 的顶层字段; 但它通过 _check_task_state_fields
        # 检查的。不过 production-detail 没有 task state 字段。
        # 所以这个测试验证 selected_exists 缺失有检测。
        response: dict = {
            # selected_exists missing
            "items": [],
            "materials_by_item_id": {},
            "artifacts": {
                "selected_json": False, "ppt_html": False,
                "script_parts_json": False, "audio_manifest_json": False,
                "audio_mp3": False, "ppt_project_dir": False,
            },
            "timestamps": {},
            "ppt_master_status": {},
        }
        violations = check_production_detail_response(response)
        violation_fields = {v[0] for v in violations}
        assert "selected_exists" in violation_fields


class TestRssValidatorTypeGuard:
    """RSS 入口校验的类型守卫"""

    def test_title_as_list_rejected(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        with pytest.raises(ValueError, match="缺少有效 title"):
            _validate_raw_entry(
                {"title": ["not", "a", "string"], "link": "https://example.com"},
                "test-source",
            )

    def test_title_as_dict_rejected(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        with pytest.raises(ValueError, match="缺少有效 title"):
            _validate_raw_entry(
                {"title": {"nested": "object"}, "link": "https://example.com"},
                "test-source",
            )

    def test_link_as_list_rejected(self) -> None:
        from news_from_ai.acquisition.rss_fetcher import _validate_raw_entry

        with pytest.raises(ValueError, match="缺少有效 link/id"):
            _validate_raw_entry(
                {"title": "Valid Title", "link": ["not", "url"]},
                "test-source",
            )
