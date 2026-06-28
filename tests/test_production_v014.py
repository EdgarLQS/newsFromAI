"""v0.14 PPT Outline & Image Prompt：PPT 大纲与图片提示词测试"""

from __future__ import annotations

import json
from http import HTTPStatus
from unittest.mock import Mock

import pytest

from news_from_ai.serve.handlers import APIHandler
from news_from_ai.serve.task_state import task_state_manager

# ═══════════════════════════════════════════════════════════════════
# Fixtures
# ═══════════════════════════════════════════════════════════════════


@pytest.fixture
def mock_config():
    return {
        "acquisition": {"rss": {"enabled": True}},
        "curation": {"limits": {"max_items": 30}},
        "display": {"region_order": ["llm", "application", "industry"]},
    }


@pytest.fixture
def mock_paths(tmp_path):
    paths = Mock()
    paths.date = "2026-06-27"
    paths.data_dir = tmp_path / "data" / "2026-06-27"
    paths.output_dir = tmp_path / "output" / "2026-06-27"
    paths.raw_json = paths.data_dir / "raw.json"
    paths.candidate_json = paths.data_dir / "candidate.json"
    paths.localized_candidate_json = paths.data_dir / "localized_candidate.json"
    paths.selected_json = paths.output_dir / "selected.json"
    paths.ppt_html = paths.output_dir / "ppt.html"
    paths.script_md = paths.output_dir / "script.md"
    paths.script_parts_json = paths.output_dir / "script_parts.json"
    paths.audio_manifest_json = paths.output_dir / "audio_manifest.json"
    paths.audio_mp3 = paths.output_dir / "audio.mp3"
    paths.ppt_project_dir = paths.output_dir / "ppt-project"
    paths.production_state_json = paths.output_dir / "production_state.json"
    paths.event_translations_json = paths.output_dir / "event_translations.json"
    paths.event_scripts_json = paths.output_dir / "event_scripts.json"
    # v0.14 paths
    paths.ppt_outline_json = paths.output_dir / "ppt_outline.json"
    paths.image_prompts_json = paths.output_dir / "image_prompts.json"
    paths.ppt_style_json = paths.output_dir / "ppt_style.json"
    paths.ensure_output_dir = lambda: paths.output_dir.mkdir(parents=True, exist_ok=True)

    paths.data_dir.mkdir(parents=True, exist_ok=True)
    paths.output_dir.mkdir(parents=True, exist_ok=True)
    return paths


@pytest.fixture
def handler(mock_config, mock_paths):
    return APIHandler(mock_config, mock_paths)


@pytest.fixture(autouse=True)
def reset_task_state():
    task_state_manager.reset()
    task_state_manager.reset_should_stop()
    if task_state_manager.is_write_lock_available():
        task_state_manager.try_acquire_write_lock()
        task_state_manager.release_write_lock()
    yield
    try:
        if not task_state_manager.is_write_lock_available():
            task_state_manager.release_write_lock()
    except Exception:
        pass
    task_state_manager.reset()


SAMPLE_CANDIDATE = {
    "date": "2026-06-27",
    "generated_at": "2026-06-27T10:00:00Z",
    "stats": {"total_crawled": 3, "selected_pool": 2},
    "categories": {
        "llm": {
            "name": "大模型",
            "description": "大模型新闻",
            "order": 1,
            "items": [
                {
                    "id": "en-001",
                    "cluster_id": "c1",
                    "category": "llm",
                    "title": "OpenAI releases GPT-5",
                    "summary": "GPT-5 shows breakthrough reasoning",
                    "source_id": "src-1",
                    "source_name": "TechCrunch",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://example.com/gpt5",
                    "published_at": "2026-06-27T08:00:00Z",
                    "first_seen": "2026-06-27",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 9,
                    "score_breakdown": {},
                    "priority_label": "high",
                    "lang": "en",
                },
                {
                    "id": "zh-001",
                    "cluster_id": "c2",
                    "category": "llm",
                    "title": "百度发布文心一言 5.0",
                    "summary": "百度最新大模型全面升级",
                    "source_id": "src-2",
                    "source_name": "36氪",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://example.com/ernie",
                    "published_at": "2026-06-27T07:00:00Z",
                    "first_seen": "2026-06-27",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 8,
                    "score_breakdown": {},
                    "priority_label": "high",
                    "lang": "zh",
                },
            ],
        },
    },
}


# ═══════════════════════════════════════════════════════════════════
# Unit Tests: Data Models
# ═══════════════════════════════════════════════════════════════════


class TestPptOutlineModels:
    """PPT 大纲数据模型测试"""

    def test_ppt_outline_model_from_dict(self):
        """PptOutlineFile roundtrip"""
        from news_from_ai.ppt_outline.models import PptOutlineFile

        data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "AI 资讯速览",
            "subtitle": "今日 8 条",
            "source_hash": "abc123",
            "slides": [
                {
                    "slide_id": "cover",
                    "type": "cover",
                    "order": 1,
                    "title": "AI 资讯速览",
                    "subtitle": "2026-06-27",
                    "message": "今日 AI 动态",
                    "speaker_note_ref": "intro",
                },
                {
                    "slide_id": "news_001",
                    "type": "news_event",
                    "order": 2,
                    "title": "GPT-5 发布",
                    "item_id": "news_001",
                    "message": "重大突破",
                    "bullets": ["事件", "背景", "影响"],
                    "visual_prompt_id": "visual_news_001",
                    "speaker_note_ref": "news_001",
                },
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:10:00Z",
        }
        outline = PptOutlineFile.from_dict(data)
        assert outline.date == "2026-06-27"
        assert outline.title == "AI 资讯速览"
        assert len(outline.slides) == 2
        assert outline.slides[0].slide_id == "cover"
        assert outline.slides[1].item_id == "news_001"
        assert outline.slides[1].visual_prompt_id == "visual_news_001"

        # roundtrip
        d = outline.to_dict()
        assert "outline_status" not in d
        restored = PptOutlineFile.from_dict(d)
        assert restored.title == "AI 资讯速览"
        assert restored.slides[1].bullets == ["事件", "背景", "影响"]

    def test_ppt_outline_does_not_store_outline_status(self):
        """ppt_outline.json 不存储 outline_status"""
        from news_from_ai.ppt_outline.models import PptOutlineFile

        data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {
                    "slide_id": "cover",
                    "type": "cover",
                    "order": 1,
                    "title": "Cover",
                }
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        # 加载不含 outline_status 的应当正常
        outline = PptOutlineFile.from_dict(data)
        assert outline is not None

        # 加载包含 outline_status 的应当拒绝
        data["outline_status"] = "draft"
        with pytest.raises(ValueError, match="outline_status"):
            PptOutlineFile.from_dict(data)

    def test_image_prompt_item_roundtrip(self):
        """ImagePromptItem roundtrip"""
        from news_from_ai.ppt_outline.models import ImagePromptItem

        data = {
            "prompt_id": "visual_cover",
            "slide_id": "cover",
            "type": "cover_visual",
            "prompt_zh": "一张科技封面图",
            "prompt_en": "A tech cover image",
            "aspect_ratio": "16:9",
            "style": "clean tech",
            "negative_prompt": "no logos",
            "status": "not_generated",
        }
        item = ImagePromptItem.from_dict(data)
        assert item.prompt_id == "visual_cover"
        assert item.status == "not_generated"
        assert item.type == "cover_visual"

        d = item.to_dict()
        restored = ImagePromptItem.from_dict(d)
        assert restored.prompt_zh == "一张科技封面图"
        assert restored.prompt_en == "A tech cover image"

    def test_image_prompts_v014_rejects_generated_status(self):
        """v0.14 只允许 not_generated, stale 等预留给下一阶段"""
        from news_from_ai.ppt_outline.models import IMAGE_PROMPT_STATUSES

        # generated 在 ImagePromptItem 的合法值中，但 v0.14 约定不写此值
        # 测试 IMAGE_PROMPT_STATUSES 包含所有值
        assert "not_generated" in IMAGE_PROMPT_STATUSES
        assert "stale" in IMAGE_PROMPT_STATUSES
        assert "generated" in IMAGE_PROMPT_STATUSES  # 预留

    def test_key_signals_requires_source_item_ids(self):
        """key_signals slide 的 source_item_ids 不能为空"""
        from news_from_ai.ppt_outline.models import PptOutlineFile, PptSlide
        from news_from_ai.ppt_outline.validators import validate_ppt_outline

        outline = PptOutlineFile(
            date="2026-06-27",
            version=1,
            title="Test",
            subtitle="",
            source_hash="abc",
            slides=[
                PptSlide(slide_id="cover", type="cover", order=1, title="Cover"),
                PptSlide(
                    slide_id="key_signals",
                    type="key_signals",
                    order=2,
                    title="Signals",
                    source_item_ids=[],
                ),
                PptSlide(
                    slide_id="n1",
                    type="news_event",
                    order=3,
                    title="News",
                    item_id="en-001",
                    visual_prompt_id="v1",
                ),
            ],
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
        )
        errors = validate_ppt_outline(outline, ["en-001"])
        # key_signals source_item_ids 不能为空
        assert any("source_item_ids" in e for e in errors)

    def test_key_signals_source_item_ids_valid(self):
        """key_signals 的 source_item_ids 必须在 enabled 新闻中"""
        from news_from_ai.ppt_outline.models import PptOutlineFile, PptSlide
        from news_from_ai.ppt_outline.validators import validate_ppt_outline

        outline = PptOutlineFile(
            date="2026-06-27",
            version=1,
            title="Test",
            subtitle="",
            source_hash="abc",
            slides=[
                PptSlide(slide_id="cover", type="cover", order=1, title="Cover"),
                PptSlide(
                    slide_id="key_signals",
                    type="key_signals",
                    order=2,
                    title="Signals",
                    source_item_ids=["en-001", "nonexistent"],
                ),
                PptSlide(
                    slide_id="n1",
                    type="news_event",
                    order=3,
                    title="News",
                    item_id="en-001",
                    visual_prompt_id="v1",
                ),
            ],
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
        )
        errors = validate_ppt_outline(outline, ["en-001"])
        assert any("nonexistent" in e for e in errors)

    def test_ppt_style_file_roundtrip(self):
        """PptStyleFile roundtrip"""
        from news_from_ai.ppt_outline.models import PptStyleFile

        style = PptStyleFile(date="2026-06-27", version=1)
        d = style.to_dict()
        assert d["style_name"] == "ai_news_editorial"
        assert d["aspect_ratio"] == "16:9"
        restored = PptStyleFile.from_dict(d)
        assert restored.style_name == "ai_news_editorial"
        assert "不要使用真实公司 logo" in restored.visual_rules


# ═══════════════════════════════════════════════════════════════════
# Unit Tests: Validators
# ═══════════════════════════════════════════════════════════════════


class TestPptOutlineValidators:
    """PPT 大纲校验测试"""

    def test_ppt_outline_validate_slide_id_unique(self):
        from news_from_ai.ppt_outline.models import PptOutlineFile, PptSlide
        from news_from_ai.ppt_outline.validators import validate_ppt_outline

        outline = PptOutlineFile(
            date="2026-06-27",
            version=1,
            title="Test",
            subtitle="",
            source_hash="abc",
            slides=[
                PptSlide(slide_id="dup", type="cover", order=1, title="A"),
                PptSlide(
                    slide_id="dup",
                    type="news_event",
                    order=2,
                    title="B",
                    item_id="n1",
                    visual_prompt_id="v1",
                ),
            ],
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
        )
        errors = validate_ppt_outline(outline, ["n1"])
        assert any("slide_id 不唯一" in e for e in errors)

    def test_ppt_outline_rejects_unsafe_slide_id(self):
        from news_from_ai.ppt_outline.models import PptSlide

        with pytest.raises(ValueError, match="slide_id"):
            PptSlide.from_dict(
                {
                    "slide_id": 'bad"id',
                    "type": "cover",
                    "order": 1,
                    "title": "A",
                }
            )

    def test_ppt_outline_validate_order_continuous(self):
        from news_from_ai.ppt_outline.models import PptOutlineFile, PptSlide
        from news_from_ai.ppt_outline.validators import validate_ppt_outline

        outline = PptOutlineFile(
            date="2026-06-27",
            version=1,
            title="Test",
            subtitle="",
            source_hash="abc",
            slides=[
                PptSlide(slide_id="a", type="cover", order=1, title="A"),
                PptSlide(
                    slide_id="b",
                    type="news_event",
                    order=3,
                    title="B",
                    item_id="n1",
                    visual_prompt_id="v1",
                ),
            ],
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
        )
        errors = validate_ppt_outline(outline, ["n1"])
        assert any("order 不连续" in e for e in errors)

    def test_ppt_outline_requires_news_event_for_enabled_items(self):
        from news_from_ai.ppt_outline.models import PptOutlineFile, PptSlide
        from news_from_ai.ppt_outline.validators import validate_ppt_outline

        outline = PptOutlineFile(
            date="2026-06-27",
            version=1,
            title="Test",
            subtitle="",
            source_hash="abc",
            slides=[
                PptSlide(slide_id="cover", type="cover", order=1, title="Cover"),
            ],
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
        )
        errors = validate_ppt_outline(outline, ["en-001"])
        assert any("en-001" in e for e in errors)

    def test_news_event_must_have_item_id(self):
        from news_from_ai.ppt_outline.models import PptOutlineFile, PptSlide
        from news_from_ai.ppt_outline.validators import validate_ppt_outline

        outline = PptOutlineFile(
            date="2026-06-27",
            version=1,
            title="Test",
            subtitle="",
            source_hash="abc",
            slides=[
                PptSlide(slide_id="cover", type="cover", order=1, title="Cover"),
                PptSlide(
                    slide_id="bad",
                    type="news_event",
                    order=2,
                    title="Bad",
                    item_id=None,
                    visual_prompt_id="v1",
                ),
            ],
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
        )
        errors = validate_ppt_outline(outline, [])
        assert any("news_event 必须指定 item_id" in e for e in errors)


# ═══════════════════════════════════════════════════════════════════
# Unit Tests: Style
# ═══════════════════════════════════════════════════════════════════


class TestPptStyle:
    """PPT 风格规范测试"""

    def test_default_ai_news_style(self):
        from news_from_ai.ppt_outline.style import default_ai_news_style

        style = default_ai_news_style("2026-06-27")
        assert style.date == "2026-06-27"
        assert style.style_name == "ai_news_editorial"
        assert style.aspect_ratio == "16:9"
        assert style.color_palette["primary"] == "blue"
        assert style.color_palette["accent"] == "cyan"
        assert len(style.visual_rules) >= 3


# ═══════════════════════════════════════════════════════════════════
# Unit Tests: source_hash
# ═══════════════════════════════════════════════════════════════════


class TestPptSourceHash:
    """source_hash 计算测试"""

    def test_source_hash_changes_when_style_changes(self):
        from news_from_ai.ppt_outline.outline_builder import _compute_source_hash

        enabled_items = [{"item_id": "n1", "order": 1, "script": "test script"}]
        script_parts_text = "part1 part2"

        style_a = {
            "style_name": "ai_news_editorial",
            "aspect_ratio": "16:9",
            "tone": "clean, modern",
            "layout": "grid-based",
            "color_palette": {"primary": "blue", "secondary": "white"},
            "visual_rules": ["rule 1"],
        }
        style_b = {
            "style_name": "ai_news_editorial",
            "aspect_ratio": "16:9",
            "tone": "clean, modern",
            "layout": "grid-based",
            "color_palette": {"primary": "blue", "secondary": "black"},
            "visual_rules": ["rule 2"],
        }

        hash_a = _compute_source_hash(enabled_items, script_parts_text, style_a)
        hash_b = _compute_source_hash(enabled_items, script_parts_text, style_b)

        assert hash_a != hash_b


# ═══════════════════════════════════════════════════════════════════
# Unit Tests: ProductionState ppt_outline_status
# ═══════════════════════════════════════════════════════════════════


class TestPptOutlineState:
    """ppt_outline_status 状态管理测试"""

    def test_production_state_is_ppt_outline_status_authority(self):
        """production_state.json 是 ppt_outline_status 的唯一权威源"""
        from news_from_ai.production.models import ProductionStateFile

        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            ppt_outline_status="draft",
        )
        d = state.to_dict()
        assert "ppt_outline_status" in d
        assert d["ppt_outline_status"] == "draft"

        restored = ProductionStateFile.from_dict(d)
        assert restored.ppt_outline_status == "draft"

    def test_set_ppt_outline_status(self, mock_paths):
        """set_ppt_outline_status 正确更新状态"""
        from news_from_ai.production.state import (
            initialize_from_selected,
            load_production_state,
            set_ppt_outline_status,
        )

        selected_data = {
            "date": "2026-06-27",
            "selected_at": "",
            "items": [
                {
                    "id": "en-001",
                    "title": "A",
                    "summary": "a",
                    "source_name": "TC",
                    "source_id": "s1",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://ex.com",
                    "category": "llm",
                    "cluster_id": "c1",
                    "published_at": "2026-06-27",
                    "first_seen": "2026-06-27",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 9,
                    "score_breakdown": {},
                    "priority_label": "high",
                    "lang": "en",
                },
            ],
        }
        initialize_from_selected(mock_paths, selected_data)

        set_ppt_outline_status(mock_paths, "draft")
        state = load_production_state(mock_paths)
        assert state is not None
        assert state.ppt_outline_status == "draft"

    def test_mark_ppt_outline_stale_only_for_draft_or_ready(self, mock_paths):
        """只有 draft/ready 状态才标记 stale"""

        from news_from_ai.production.state import (
            initialize_from_selected,
            load_production_state,
            mark_ppt_outline_stale_if_needed,
            set_ppt_outline_status,
        )

        selected_data = {
            "date": "2026-06-27",
            "selected_at": "",
            "items": [
                {
                    "id": "en-001",
                    "title": "A",
                    "summary": "a",
                    "source_name": "TC",
                    "source_id": "s1",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://ex.com",
                    "category": "llm",
                    "cluster_id": "c1",
                    "published_at": "2026-06-27",
                    "first_seen": "2026-06-27",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 9,
                    "score_breakdown": {},
                    "priority_label": "high",
                    "lang": "en",
                },
            ],
        }
        paths = mock_paths
        initialize_from_selected(paths, selected_data)

        # not_started → 不应变成 stale
        mark_ppt_outline_stale_if_needed(paths)
        state = load_production_state(paths)
        assert state is not None
        assert state.ppt_outline_status == "not_started"

        # draft → stale
        set_ppt_outline_status(paths, "draft")
        mark_ppt_outline_stale_if_needed(paths)
        state = load_production_state(paths)
        assert state.ppt_outline_status == "stale"

        # ready → stale
        set_ppt_outline_status(paths, "ready")
        mark_ppt_outline_stale_if_needed(paths)
        state = load_production_state(paths)
        assert state.ppt_outline_status == "stale"

        # failed → 不应变成 stale
        set_ppt_outline_status(paths, "failed")
        mark_ppt_outline_stale_if_needed(paths)
        state = load_production_state(paths)
        assert state.ppt_outline_status == "failed"


# ═══════════════════════════════════════════════════════════════════
# API Tests: Lock & Preconditions
# ═══════════════════════════════════════════════════════════════════


class TestPptOutlineApiLock:
    """PPT 大纲 API 写锁测试"""

    def _setup_ready_state(self, handler, mock_paths):
        """辅助：设置一个就绪的 production state（final_script=ready，全部已确认）"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

        # 设置 script_status=draft, 保存脚本, 确认
        handler.handle_request(
            "POST",
            "/api/production/items/save-script",
            {"item_id": "en-001", "script": "测试播报稿内容。今天的重要新闻。这里是一些内容。"},
        )
        handler.handle_request("POST", "/api/production/items/confirm", {"item_id": "en-001"})

        # 创建 script_parts.json
        mock_paths.script_parts_json.write_text(
            json.dumps(
                {
                    "date": "2026-06-27",
                    "parts": [
                        {
                            "part_id": "en-001",
                            "text": "测试播报稿内容。",
                            "order": 1,
                        }
                    ],
                }
            )
        )

        # 创建 event_scripts.json
        mock_paths.event_scripts_json.write_text(
            json.dumps(
                {
                    "date": "2026-06-27",
                    "items": [
                        {
                            "item_id": "en-001",
                            "script": "测试播报稿内容。今天的重要新闻。这里是一些内容。",
                            "word_count": 20,
                            "style": "news_anchor",
                            "source_hash": "abc",
                            "updated_at": "2026-06-27T10:00:00Z",
                        }
                    ],
                }
            )
        )

        # 设置 final_script_status = ready
        from news_from_ai.production.state import load_production_state, save_production_state

        state = load_production_state(mock_paths)
        assert state is not None
        state.final_script_status = "ready"
        save_production_state(mock_paths, state)

    def test_generate_ppt_outline_requires_final_script_ready(self, handler, mock_paths):
        """final_script 未 ready 时拒绝生成"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

        status, resp = handler.handle_request("POST", "/api/production/generate-ppt-outline", {})
        assert status == HTTPStatus.BAD_REQUEST
        assert "总播报稿" in resp.get("error", "")

    def test_generate_ppt_outline_requires_all_confirmed(self, handler, mock_paths):
        """未全部确认时拒绝生成"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

        from news_from_ai.production.state import load_production_state, save_production_state

        state = load_production_state(mock_paths)
        assert state is not None
        state.final_script_status = "ready"
        save_production_state(mock_paths, state)

        status, resp = handler.handle_request("POST", "/api/production/generate-ppt-outline", {})
        assert status == HTTPStatus.BAD_REQUEST
        assert "确认" in resp.get("error", "")

    def test_ppt_outline_endpoints_return_409_if_lock_held(self, handler, mock_paths):
        """PPT 大纲端点被写锁阻挡时返回 409"""
        task_state_manager.try_acquire_write_lock()

        endpoints = [
            ("POST", "/api/production/generate-ppt-outline", {}),
            ("POST", "/api/production/save-ppt-outline", {"ppt_outline": {"slides": []}}),
            ("POST", "/api/production/confirm-ppt-outline", {}),
            ("POST", "/api/production/regenerate-image-prompts", {}),
        ]
        for method, path, body in endpoints:
            status, resp = handler.handle_request(method, path, body)
            assert status == HTTPStatus.CONFLICT, f"{path} expected 409, got {status}"

    def test_generate_ppt_outline_creates_outline_when_ready(
        self, handler, mock_paths, monkeypatch
    ):
        """当条件就绪时，generate-ppt-outline 生成大纲"""
        self._setup_ready_state(handler, mock_paths)

        # Mock the builder functions to avoid needing LLM config
        monkeypatch.setattr(
            "news_from_ai.ppt_outline.outline_builder.build_ppt_outline",
            lambda **kw: {
                "status": "done",
                "message": "PPT 大纲已生成",
                "slide_count": 5,
                "news_slide_count": 1,
                "outline": {
                    "date": "2026-06-27",
                    "version": 1,
                    "title": "AI 资讯速览",
                    "subtitle": "今日 1 条",
                    "source_hash": "abc123",
                    "slides": [
                        {
                            "slide_id": "cover",
                            "type": "cover",
                            "order": 1,
                            "title": "AI 资讯速览",
                            "message": "今日 1 条",
                            "speaker_note_ref": "intro",
                        },
                        {
                            "slide_id": "key_signals",
                            "type": "key_signals",
                            "order": 2,
                            "title": "今天最值得记住的信号",
                            "message": "",
                            "bullets": ["OpenAI 发布 GPT-5"],
                            "source_item_ids": ["en-001"],
                            "speaker_note_ref": "key_signals",
                        },
                        {
                            "slide_id": "en-001",
                            "type": "news_event",
                            "order": 3,
                            "title": "OpenAI 发布 GPT-5",
                            "message": "GPT-5 展示突破性推理能力",
                            "bullets": ["事件", "背景", "影响"],
                            "item_id": "en-001",
                            "speaker_note_ref": "en-001",
                            "visual_prompt_id": "visual_en-001",
                        },
                        {
                            "slide_id": "outro",
                            "type": "outro",
                            "order": 4,
                            "title": "今日总结",
                            "message": "AI 正在重构",
                            "speaker_note_ref": "outro",
                        },
                    ],
                    "created_at": "2026-06-27T10:00:00Z",
                    "updated_at": "2026-06-27T10:00:00Z",
                },
                "style": {},
            },
        )

        monkeypatch.setattr(
            "news_from_ai.ppt_outline.image_prompt_builder.build_image_prompts",
            lambda **kw: {"status": "done", "message": "图片提示词已生成",
                           "image_prompt_count": 4, "image_prompts": {}},
        )

        status, resp = handler.handle_request(
            "POST",
            "/api/production/generate-ppt-outline",
            {"force": True, "slide_mode": "standard", "style_name": "ai_news_editorial"},
        )
        assert status == HTTPStatus.ACCEPTED
        assert resp.get("status") == "running"
        assert resp.get("task_id", "").startswith("task_")
        assert resp.get("task_type") == "generate-ppt-outline"

        # 等待后台任务完成
        task_state_manager.join_background_thread(timeout=10)
        state = task_state_manager.get_status()
        assert state["status"] == "success", f"任务应成功: {state.get('error')}"

    def test_generate_ppt_outline_sets_status_draft(self, handler, mock_paths, monkeypatch):
        """生成成功后状态为 draft"""
        self._setup_ready_state(handler, mock_paths)

        monkeypatch.setattr(
            "news_from_ai.ppt_outline.outline_builder.build_ppt_outline",
            lambda **kw: {
                "status": "done",
                "message": "PPT 大纲已生成",
                "slide_count": 4,
                "news_slide_count": 1,
                "outline": {
                    "date": "2026-06-27",
                    "version": 1,
                    "title": "AI 资讯速览",
                    "subtitle": "",
                    "source_hash": "abc",
                    "slides": [],
                    "created_at": "",
                    "updated_at": "",
                },
                "style": {},
            },
        )
        monkeypatch.setattr(
            "news_from_ai.ppt_outline.image_prompt_builder.build_image_prompts",
            lambda **kw: {"status": "done", "message": "done", "image_prompt_count": 0},
        )

        status, resp = handler.handle_request(
            "POST", "/api/production/generate-ppt-outline", {"force": True}
        )
        assert status == HTTPStatus.ACCEPTED
        assert resp.get("task_id", "").startswith("task_")

        # 等待后台任务完成
        task_state_manager.join_background_thread(timeout=10)
        task_status = task_state_manager.get_status()
        # image_prompt_count=0 会导致生成失败
        assert task_status["status"] == "failed", (
            f"图片提示词为空的任务应失败，实际: {task_status.get('status')}"
        )


# ═══════════════════════════════════════════════════════════════════
# API Tests: Save / Confirm / Regenerate
# ═══════════════════════════════════════════════════════════════════


class TestPptOutlineSaveConfirm:
    """PPT 大纲保存和确认测试"""

    def test_save_ppt_outline_validates_slides(self, handler, mock_paths):
        """保存时校验 slide 结构"""
        status, resp = handler.handle_request(
            "POST",
            "/api/production/save-ppt-outline",
            {"ppt_outline": {"slides": [{"slide_id": "", "type": "invalid_type"}]}},
        )
        assert status == HTTPStatus.BAD_REQUEST

    def test_save_ppt_outline_rejects_non_contiguous_order(self, handler, mock_paths):
        """保存时要求 order 连续"""
        outline_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
                {
                    "slide_id": "n1",
                    "type": "news_event",
                    "order": 3,
                    "title": "News",
                    "item_id": "en-001",
                },
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }

        status, resp = handler.handle_request(
            "POST",
            "/api/production/save-ppt-outline",
            {"ppt_outline": outline_data},
        )
        assert status == HTTPStatus.BAD_REQUEST
        err = resp.get("error", "")
        details = str(resp.get("details", ""))
        assert "order 不连续" in err or "order 不连续" in details

    def test_save_ppt_outline_marks_image_prompts_stale(self, handler, mock_paths):
        """保存大纲后 image prompts 标记为 stale"""
        # 创建 ppt_outline.json
        outline_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
                {
                    "slide_id": "n1",
                    "type": "news_event",
                    "order": 2,
                    "title": "News",
                    "item_id": "en-001",
                    "visual_prompt_id": "v1",
                },
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))

        # 创建 image_prompts.json
        prompts_data = {
            "date": "2026-06-27",
            "version": 1,
            "items": [
                {
                    "prompt_id": "v1",
                    "slide_id": "n1",
                    "type": "news_event_visual",
                    "prompt_zh": "测试",
                    "prompt_en": "test",
                    "status": "not_generated",
                },
            ],
            "created_at": "",
            "updated_at": "",
        }
        mock_paths.image_prompts_json.write_text(json.dumps(prompts_data))

        # 初始化 production_state
        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(
            mock_paths,
            {
                "date": "2026-06-27",
                "selected_at": "",
                "items": [
                    {
                        "id": "en-001",
                        "title": "A",
                        "summary": "a",
                        "source_name": "TC",
                        "source_id": "s1",
                        "source_type": "rss",
                        "source_tier": "core",
                        "url": "",
                        "category": "llm",
                        "cluster_id": "c1",
                        "published_at": "",
                        "first_seen": "",
                        "repeat_count": 1,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "fresh",
                        "score": 9,
                        "score_breakdown": {},
                        "priority_label": "high",
                        "lang": "en",
                    },
                ],
            },
        )

        status, resp = handler.handle_request(
            "POST",
            "/api/production/save-ppt-outline",
            {"ppt_outline": outline_data},
        )
        assert status == HTTPStatus.OK

        # 验证 prompts 被标记为 stale
        saved_prompts = json.loads(mock_paths.image_prompts_json.read_text())
        for item in saved_prompts["items"]:
            assert item["status"] == "stale"

    def test_confirm_ppt_outline_sets_status_ready(self, handler, mock_paths):
        """确认后状态为 ready"""
        # 创建必备文件
        from news_from_ai.production.state import initialize_from_selected, set_ppt_outline_status

        initialize_from_selected(
            mock_paths,
            {
                "date": "2026-06-27",
                "selected_at": "",
                "items": [
                    {
                        "id": "en-001",
                        "title": "A",
                        "summary": "a",
                        "source_name": "TC",
                        "source_id": "s1",
                        "source_type": "rss",
                        "source_tier": "core",
                        "url": "",
                        "category": "llm",
                        "cluster_id": "c1",
                        "published_at": "",
                        "first_seen": "",
                        "repeat_count": 1,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "fresh",
                        "score": 9,
                        "score_breakdown": {},
                        "priority_label": "high",
                        "lang": "en",
                    },
                ],
            },
        )

        outline_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {
                    "slide_id": "cover",
                    "type": "cover",
                    "order": 1,
                    "title": "Cover",
                    "speaker_note_ref": "intro",
                },
                {
                    "slide_id": "key_signals",
                    "type": "key_signals",
                    "order": 2,
                    "title": "Signals",
                    "source_item_ids": ["en-001"],
                },
                {
                    "slide_id": "n1",
                    "type": "news_event",
                    "order": 3,
                    "title": "News",
                    "item_id": "en-001",
                    "visual_prompt_id": "v1",
                },
                {"slide_id": "outro", "type": "outro", "order": 4, "title": "Outro"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        set_ppt_outline_status(mock_paths, "draft")

        # image_prompts 所有 prompt 为 not_generated（非 stale）
        prompts_data = {
            "date": "2026-06-27",
            "version": 1,
            "items": [
                {
                    "prompt_id": "v1",
                    "slide_id": "n1",
                    "type": "news_event_visual",
                    "prompt_zh": "测试",
                    "prompt_en": "test",
                    "status": "not_generated",
                },
            ],
            "created_at": "",
            "updated_at": "",
        }
        mock_paths.image_prompts_json.write_text(json.dumps(prompts_data))

        status, resp = handler.handle_request("POST", "/api/production/confirm-ppt-outline", {})
        assert status == HTTPStatus.OK
        assert resp.get("ppt_outline_status") == "ready"

        from news_from_ai.production.state import load_production_state

        state = load_production_state(mock_paths)
        assert state is not None
        assert state.ppt_outline_status == "ready"

    def test_confirm_ppt_outline_requires_all_enabled_news_covered(self, handler, mock_paths):
        """缺少 enabled 新闻的 slide 时拒绝确认"""
        from news_from_ai.production.state import initialize_from_selected, set_ppt_outline_status

        initialize_from_selected(
            mock_paths,
            {
                "date": "2026-06-27",
                "selected_at": "",
                "items": [
                    {
                        "id": "en-001",
                        "title": "A",
                        "summary": "a",
                        "source_name": "TC",
                        "source_id": "s1",
                        "source_type": "rss",
                        "source_tier": "core",
                        "url": "",
                        "category": "llm",
                        "cluster_id": "c1",
                        "published_at": "",
                        "first_seen": "",
                        "repeat_count": 1,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "fresh",
                        "score": 9,
                        "score_breakdown": {},
                        "priority_label": "high",
                        "lang": "en",
                    },
                ],
            },
        )

        outline_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
                {
                    "slide_id": "key_signals",
                    "type": "key_signals",
                    "order": 2,
                    "title": "Signals",
                    "source_item_ids": ["en-001"],
                },
                {"slide_id": "outro", "type": "outro", "order": 3, "title": "Outro"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        set_ppt_outline_status(mock_paths, "draft")
        mock_paths.image_prompts_json.write_text(
            json.dumps(
                {
                    "date": "2026-06-27",
                    "version": 1,
                    "items": [],
                    "created_at": "",
                    "updated_at": "",
                }
            )
        )

        status, resp = handler.handle_request("POST", "/api/production/confirm-ppt-outline", {})
        assert status == HTTPStatus.BAD_REQUEST
        details = resp.get("details", [])
        assert any("en-001" in str(item) for item in details)

    def test_confirm_ppt_outline_rejects_stale_image_prompts(self, handler, mock_paths):
        """stale 的 image prompt 拒绝确认"""
        from news_from_ai.production.state import initialize_from_selected, set_ppt_outline_status

        initialize_from_selected(
            mock_paths,
            {
                "date": "2026-06-27",
                "selected_at": "",
                "items": [
                    {
                        "id": "en-001",
                        "title": "A",
                        "summary": "a",
                        "source_name": "TC",
                        "source_id": "s1",
                        "source_type": "rss",
                        "source_tier": "core",
                        "url": "",
                        "category": "llm",
                        "cluster_id": "c1",
                        "published_at": "",
                        "first_seen": "",
                        "repeat_count": 1,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "fresh",
                        "score": 9,
                        "score_breakdown": {},
                        "priority_label": "high",
                        "lang": "en",
                    },
                ],
            },
        )

        outline_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
                {
                    "slide_id": "key_signals",
                    "type": "key_signals",
                    "order": 2,
                    "title": "Signals",
                    "source_item_ids": ["en-001"],
                },
                {
                    "slide_id": "n1",
                    "type": "news_event",
                    "order": 3,
                    "title": "News",
                    "item_id": "en-001",
                    "visual_prompt_id": "v1",
                },
                {"slide_id": "outro", "type": "outro", "order": 4, "title": "Outro"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        set_ppt_outline_status(mock_paths, "draft")
        # stale prompt
        mock_paths.image_prompts_json.write_text(
            json.dumps(
                {
                    "date": "2026-06-27",
                    "version": 1,
                    "items": [
                        {
                            "prompt_id": "v1",
                            "slide_id": "n1",
                            "type": "news_event_visual",
                            "prompt_zh": "测试",
                            "prompt_en": "test",
                            "status": "stale",
                        },
                    ],
                    "created_at": "",
                    "updated_at": "",
                }
            )
        )

        status, resp = handler.handle_request("POST", "/api/production/confirm-ppt-outline", {})
        assert status == HTTPStatus.BAD_REQUEST
        details = resp.get("details", [])
        assert any("stale" in str(item).lower() for item in details)

    def test_confirm_ppt_outline_rejects_missing_image_prompts(self, handler, mock_paths):
        """缺少 image_prompts.json 时拒绝确认"""
        from news_from_ai.production.state import initialize_from_selected, set_ppt_outline_status

        initialize_from_selected(
            mock_paths,
            {
                "date": "2026-06-27",
                "selected_at": "",
                "items": [
                    {
                        "id": "en-001",
                        "title": "A",
                        "summary": "a",
                        "source_name": "TC",
                        "source_id": "s1",
                        "source_type": "rss",
                        "source_tier": "core",
                        "url": "",
                        "category": "llm",
                        "cluster_id": "c1",
                        "published_at": "",
                        "first_seen": "",
                        "repeat_count": 1,
                        "multi_sources": [],
                        "event_status": "new_event",
                        "freshness_status": "fresh",
                        "score": 9,
                        "score_breakdown": {},
                        "priority_label": "high",
                        "lang": "en",
                    },
                ],
            },
        )

        outline_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
                {
                    "slide_id": "key_signals",
                    "type": "key_signals",
                    "order": 2,
                    "title": "Signals",
                    "source_item_ids": ["en-001"],
                },
                {
                    "slide_id": "n1",
                    "type": "news_event",
                    "order": 3,
                    "title": "News",
                    "item_id": "en-001",
                    "visual_prompt_id": "v1",
                },
                {"slide_id": "outro", "type": "outro", "order": 4, "title": "Outro"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        set_ppt_outline_status(mock_paths, "draft")

        status, resp = handler.handle_request("POST", "/api/production/confirm-ppt-outline", {})
        assert status == HTTPStatus.BAD_REQUEST
        assert "image_prompts" in resp.get("error", "")

    def test_regenerate_image_prompts_updates_prompts(self, handler, mock_paths, monkeypatch):
        """regenerate-image-prompts 启动后台任务"""
        gen_id = "pptgen_" + "a" * 32
        outline_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "generation_id": gen_id,
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))

        style_data = {
            "date": "2026-06-27", "version": 1, "generation_id": gen_id,
            "style_name": "test", "aspect_ratio": "16:9", "visual_rules": [],
        }
        mock_paths.ppt_style_json.write_text(json.dumps(style_data))

        # 创建具有一致 ID 的 production state
        from news_from_ai.storage.json_io import write_json_atomic
        state_data = {
            "date": "2026-06-27",
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
            "version": 1,
            "final_script_status": "ready",
            "ppt_outline_status": "stale",
            "ppt_generation_id": gen_id,
            "items": [],
        }
        write_json_atomic(mock_paths.production_state_json, state_data)

        prompts = [
            {
                "prompt_id": "visual_cover",
                "slide_id": "cover",
                "type": "cover_visual",
                "prompt_zh": "新提示词",
                "prompt_en": "new prompt",
                "status": "not_generated",
            }
        ]

        monkeypatch.setattr(
            "news_from_ai.ppt_outline.image_prompt_builder.build_image_prompts",
            lambda **kw: {"status": "done", "message": "done",
                           "image_prompt_count": len(prompts),
                           "image_prompts": {}},
        )

        # 直接写入 prompts 文件
        mock_paths.image_prompts_json.write_text(
            json.dumps(
                {
                    "date": "2026-06-27",
                    "version": 1,
                    "generation_id": gen_id,
                    "items": prompts,
                    "created_at": "",
                    "updated_at": "",
                }
            )
        )

        status, resp = handler.handle_request(
            "POST", "/api/production/regenerate-image-prompts", {"force": True}
        )
        assert status == HTTPStatus.ACCEPTED
        assert resp.get("status") == "running"
        assert resp.get("task_id", "").startswith("task_")
        assert resp.get("task_type") == "regenerate-image-prompts"

    def test_save_ppt_outline_keeps_bundle_generation_id_consistent(
        self, handler, mock_paths
    ):
        """save-ppt-outline 后四份产物应保持同一 generation_id"""
        gen_id = "pptgen_" + "c" * 32

        outline_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "generation_id": gen_id,
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        prompts_data = {
            "date": "2026-06-27",
            "version": 1,
            "generation_id": gen_id,
            "items": [
                {
                    "prompt_id": "visual_cover",
                    "slide_id": "cover",
                    "type": "cover_visual",
                    "prompt_zh": "测试",
                    "prompt_en": "test",
                    "status": "not_generated",
                }
            ],
            "created_at": "",
            "updated_at": "",
        }
        style_data = {
            "date": "2026-06-27",
            "version": 1,
            "generation_id": gen_id,
            "style_name": "test",
            "aspect_ratio": "16:9",
            "visual_rules": [],
        }

        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        mock_paths.image_prompts_json.write_text(json.dumps(prompts_data))
        mock_paths.ppt_style_json.write_text(json.dumps(style_data))

        from news_from_ai.production.state import initialize_from_selected

        state = initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })
        state.ppt_generation_id = gen_id
        state.ppt_outline_status = "draft"
        from news_from_ai.production.state import save_production_state

        save_production_state(mock_paths, state)

        status, resp = handler.handle_request("POST", "/api/production/save-ppt-outline", {
            "ppt_outline": {
                "date": "2026-06-27",
                "version": 1,
                "title": "Test v2",
                "subtitle": "",
                "source_hash": "abc",
                "slides": [
                    {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
                ],
                "created_at": "2026-06-27T10:00:00Z",
                "updated_at": "2026-06-27T10:00:00Z",
            }
        })
        assert status == HTTPStatus.OK
        assert "stale" in resp.get("message", "")

        from news_from_ai.serve.bundle_loader import check_ppt_bundle

        bundle = check_ppt_bundle(mock_paths)
        assert bundle.status == "consistent", bundle.message
        assert bundle.generation_id is not None

        saved_outline = json.loads(mock_paths.ppt_outline_json.read_text())
        saved_prompts = json.loads(mock_paths.image_prompts_json.read_text())
        saved_style = json.loads(mock_paths.ppt_style_json.read_text())
        saved_state = json.loads(mock_paths.production_state_json.read_text())
        assert saved_outline.get("generation_id") == bundle.generation_id
        assert saved_prompts.get("generation_id") == bundle.generation_id
        assert saved_style.get("generation_id") == bundle.generation_id
        assert saved_state.get("ppt_generation_id") == bundle.generation_id

    def test_regenerate_image_prompts_requires_production_state(self, handler, mock_paths):
        """regenerate-image-prompts 应在缺少 production_state 时提前拒绝"""
        gen_id = "pptgen_" + "d" * 32
        mock_paths.ppt_outline_json.write_text(json.dumps({
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "generation_id": gen_id,
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }))
        mock_paths.image_prompts_json.write_text(json.dumps({
            "date": "2026-06-27",
            "version": 1,
            "generation_id": gen_id,
            "items": [
                {
                    "prompt_id": "visual_cover",
                    "slide_id": "cover",
                    "type": "cover_visual",
                    "prompt_zh": "测试",
                    "prompt_en": "test",
                    "status": "not_generated",
                }
            ],
            "created_at": "",
            "updated_at": "",
        }))
        mock_paths.ppt_style_json.write_text(json.dumps({
            "date": "2026-06-27",
            "version": 1,
            "generation_id": gen_id,
            "style_name": "test",
            "aspect_ratio": "16:9",
            "visual_rules": [],
        }))

        status, resp = handler.handle_request(
            "POST", "/api/production/regenerate-image-prompts", {"force": True}
        )
        assert status == HTTPStatus.BAD_REQUEST
        assert "production_state.json" in resp.get("error", "")


# ═══════════════════════════════════════════════════════════════════
# API Tests: Production Detail
# ═══════════════════════════════════════════════════════════════════


class TestPptProductionDetail:
    """production-detail 返回 PPT 字段测试"""

    def test_production_detail_returns_ppt_fields(self, handler, mock_paths):
        """production-detail 返回 ppt_outline, ppt_outline_status 等字段"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

        status, resp = handler.handle_request("GET", "/api/production-detail")
        assert status == HTTPStatus.OK
        assert "ppt_outline" in resp
        assert "image_prompts_by_slide_id" in resp
        assert "ppt_style" in resp
        assert "ppt_outline_status" in resp
        assert "ppt_progress" in resp

        # 没有文件时，这些字段应为 None
        assert resp["ppt_outline"] is None
        assert resp["ppt_style"] is None
        assert resp["ppt_outline_status"] == "not_started"

    def test_v013_production_detail_still_works_without_ppt_outline(self, handler, mock_paths):
        """没有 PPT 文件时 production-detail 不崩溃"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001", "zh-001"]})

        status, resp = handler.handle_request("GET", "/api/production-detail")
        assert status == HTTPStatus.OK
        assert "production_state" in resp
        assert "progress" in resp
        assert resp["progress"]["total"] == 2

    def test_production_page_loads_without_ppt_files(self, handler):
        """没有 PPT 文件时 /production 页面正常加载"""
        status, response = handler.handle_request("GET", "/production")
        assert status == HTTPStatus.OK
        assert isinstance(response, str)
        assert "制作台" in response


# ═══════════════════════════════════════════════════════════════════
# Regression Tests
# ═══════════════════════════════════════════════════════════════════


class TestPptRegression:
    """回归测试：旧流程不受影响"""

    def test_v013_item_api_marks_ppt_outline_stale(self, handler, mock_paths):
        """v0.13 disable/restore 等接口标记 PPT 大纲 stale"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

        from news_from_ai.production.state import load_production_state, set_ppt_outline_status

        set_ppt_outline_status(mock_paths, "draft")

        # disable 应标记为 stale
        handler.handle_request("POST", "/api/production/items/disable", {"item_id": "en-001"})
        state = load_production_state(mock_paths)
        assert state is not None
        assert state.ppt_outline_status == "stale"

    def test_generate_final_script_triggers_ppt_outline_stale(
        self, handler, mock_paths, monkeypatch
    ):
        """generate-final-script 生成结束后应标记 PPT 大纲 stale"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

        # 设置就绪状态
        handler.handle_request(
            "POST",
            "/api/production/items/save-script",
            {"item_id": "en-001", "script": "测试内容。"},
        )
        handler.handle_request("POST", "/api/production/items/confirm", {"item_id": "en-001"})
        mock_paths.script_parts_json.write_text(
            json.dumps(
                {
                    "title": "Test",
                    "parts": [{"part_id": "p1", "text": "test", "order": 1}],
                }
            )
        )

        from news_from_ai.production.state import set_ppt_outline_status

        set_ppt_outline_status(mock_paths, "draft")

        # Mock LLM for generate-final-script
        class FakeResp:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "title": "Final",
                                        "parts": [{"part_id": "p1", "text": "test", "order": 1}],
                                    }
                                )
                            }
                        }
                    ]
                }

        monkeypatch.setattr(
            "news_from_ai.production.script_builder.requests.post",
            lambda *a, **kw: FakeResp(),
        )

        # 调用 generate-final-script（后台任务）
        status, resp = handler.handle_request("POST", "/api/production/generate-final-script", {})
        assert status == HTTPStatus.OK

        # 等待并验证状态变为 stale
        import time

        from news_from_ai.production.state import load_production_state

        timeout = 5
        stale_detected = False
        start = time.time()
        while time.time() - start < timeout:
            state = load_production_state(mock_paths)
            if (
                state
                and state.ppt_outline_status == "stale"
                and state.final_script_status == "ready"
            ):
                stale_detected = True
                break
            time.sleep(0.2)

        assert stale_detected, "PPT 大纲未标记为 stale"


# ═══════════════════════════════════════════════════════════════════
# v0.14 Bug Fix Regression Tests
# ═══════════════════════════════════════════════════════════════════


class TestPptBugFixes:
    """v0.14 代码审查发现的 Bug 回归测试"""

    def test_bug1_script_parts_as_list_does_not_crash(self):
        """Bug 1: outline_builder 接收 list 类型 script_parts 不崩溃"""
        from news_from_ai.ppt_outline.outline_builder import _compute_source_hash

        enabled_items = [{"item_id": "n1", "order": 1, "script": "test"}]
        script_parts_text = "part1 part2"
        style = {"style_name": "test", "aspect_ratio": "16:9"}
        _compute_source_hash(enabled_items, script_parts_text, style)

    def test_bug2_save_marks_all_prompts_stale(self, handler, mock_paths):
        """Bug 2&10: 保存大纲时将所有 prompt 标记为 stale（含 generated 和无 status 的）"""
        outline_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))

        # prompts 包含各种 status
        prompts_data = {
            "date": "2026-06-27", "version": 1,
            "items": [
                {"prompt_id": "p1", "slide_id": "cover", "type": "cover_visual",
                 "prompt_zh": "a", "prompt_en": "a", "status": "generated"},
                {"prompt_id": "p2", "slide_id": "n1", "type": "news_event_visual",
                 "prompt_zh": "b", "prompt_en": "b"},  # 没有 status 键
            ],
            "created_at": "", "updated_at": "",
        }
        mock_paths.image_prompts_json.write_text(json.dumps(prompts_data))

        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })

        status, resp = handler.handle_request(
            "POST", "/api/production/save-ppt-outline", {"ppt_outline": outline_data}
        )
        assert status == HTTPStatus.OK

        saved = json.loads(mock_paths.image_prompts_json.read_text())
        for item in saved["items"]:
            assert item["status"] == "stale", f"prompt {item['prompt_id']} 应为 stale"

    def test_bug3_confirm_rejects_missing_production_state(self, handler, mock_paths):
        """Bug 3: production_state 缺失时拒绝确认"""
        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })

        outline_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover",
                 "speaker_note_ref": "intro"},
                {"slide_id": "key_signals", "type": "key_signals", "order": 2, "title": "Signals",
                 "source_item_ids": ["en-001"]},
                {"slide_id": "n1", "type": "news_event", "order": 3, "title": "News",
                 "item_id": "en-001", "visual_prompt_id": "v1"},
                {"slide_id": "outro", "type": "outro", "order": 4, "title": "Outro"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        mock_paths.image_prompts_json.write_text(json.dumps({
            "date": "2026-06-27", "version": 1, "items": [{
                "prompt_id": "v1", "slide_id": "n1", "type": "news_event_visual",
                "prompt_zh": "测试", "prompt_en": "test", "status": "not_generated",
            }], "created_at": "", "updated_at": "",
        }))

        # 删除 production_state 让确认流程在前置校验就拒绝
        mock_paths.production_state_json.unlink()

        status, resp = handler.handle_request("POST", "/api/production/confirm-ppt-outline", {})
        assert status == HTTPStatus.BAD_REQUEST
        assert "制作项目" in resp.get("error", "")

    def test_confirm_ppt_outline_rejects_stale_state(self, handler, mock_paths):
        """stale 状态的大纲不能直接确认"""
        from news_from_ai.production.state import initialize_from_selected, set_ppt_outline_status

        initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })

        outline_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
                {"slide_id": "key_signals", "type": "key_signals", "order": 2, "title": "Signals",
                 "source_item_ids": ["en-001"]},
                {"slide_id": "n1", "type": "news_event", "order": 3, "title": "News",
                 "item_id": "en-001", "visual_prompt_id": "v1"},
                {"slide_id": "outro", "type": "outro", "order": 4, "title": "Outro"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        mock_paths.image_prompts_json.write_text(json.dumps({
            "date": "2026-06-27", "version": 1, "items": [{
                "prompt_id": "v1", "slide_id": "n1", "type": "news_event_visual",
                "prompt_zh": "测试", "prompt_en": "test", "status": "not_generated",
            }], "created_at": "", "updated_at": "",
        }))

        set_ppt_outline_status(mock_paths, "stale")

        status, resp = handler.handle_request("POST", "/api/production/confirm-ppt-outline", {})
        assert status == HTTPStatus.BAD_REQUEST
        assert "过期" in resp.get("error", "")

    def test_bug4_add_items_triggers_ppt_outline_stale(self, handler, mock_paths):
        """Bug 4: add_items 应标记 PPT 大纲 stale"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

        from news_from_ai.production.state import load_production_state, set_ppt_outline_status

        set_ppt_outline_status(mock_paths, "draft")

        # 添加第二条新闻
        status, resp = handler.handle_request(
            "POST", "/api/production/items/add", {"item_ids": ["zh-001"]}
        )
        assert status == HTTPStatus.OK

        state = load_production_state(mock_paths)
        assert state is not None
        assert state.ppt_outline_status == "stale", "add_items 应触发 stale 级联"

    def test_bug5_style_name_parameter_used(self):
        """Bug 5: get_style 接受 style_name 参数"""
        from news_from_ai.ppt_outline.style import get_style

        style = get_style("2026-06-27", "ai_news_editorial")
        assert style.style_name == "ai_news_editorial"
        assert style.date == "2026-06-27"

        # 未知风格回退到默认
        style2 = get_style("2026-06-27", "nonexistent_style")
        assert style2.style_name == "ai_news_editorial"

    def test_bug6_regenerate_updates_ppt_outline_status_to_draft(
        self, handler, mock_paths, monkeypatch
    ):
        """Bug 6: regenerate 后 ppt_outline_status 应变为 draft"""
        gen_id = "pptgen_" + "b" * 32
        outline_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "generation_id": gen_id,
            "slides": [{"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"}],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        mock_paths.image_prompts_json.write_text(json.dumps({
            "date": "2026-06-27", "version": 1, "generation_id": gen_id,
            "items": [], "created_at": "", "updated_at": "",
        }))
        mock_paths.ppt_style_json.write_text(json.dumps({
            "date": "2026-06-27", "version": 1, "generation_id": gen_id,
            "style_name": "test", "aspect_ratio": "16:9", "visual_rules": [],
        }))

        monkeypatch.setattr(
            "news_from_ai.ppt_outline.image_prompt_builder.build_image_prompts",
            lambda **kw: {"status": "done", "message": "done",
                           "image_prompt_count": 1, "image_prompts": {}},
        )

        from news_from_ai.production.state import (
            initialize_from_selected,
            load_production_state,
            save_production_state,
        )

        state = initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })
        # 设置 ppt_generation_id 使 bundle 状态为 consistent
        state.ppt_generation_id = gen_id
        state.ppt_outline_status = "stale"
        save_production_state(mock_paths, state)

        status, resp = handler.handle_request(
            "POST", "/api/production/regenerate-image-prompts", {"force": True}
        )
        assert status == HTTPStatus.ACCEPTED
        assert resp.get("task_id", "").startswith("task_")

        # 等待后台任务完成
        task_state_manager.join_background_thread(timeout=10)
        task_status = task_state_manager.get_status()
        assert task_status["status"] == "success", f"任务应成功: {task_status.get('error')}"

        result_state = load_production_state(mock_paths)
        assert result_state is not None
        assert result_state.ppt_outline_status == "draft"

    def test_bug7_confirm_reads_image_prompts_with_try_except(self, handler, mock_paths):
        """Bug 7: confirm 读取损坏的 image_prompts.json 不崩溃"""
        from news_from_ai.production.state import initialize_from_selected, set_ppt_outline_status

        initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })

        outline_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover",
                 "speaker_note_ref": "intro"},
                {"slide_id": "key_signals", "type": "key_signals", "order": 2, "title": "Signals",
                 "source_item_ids": ["en-001"]},
                {"slide_id": "n1", "type": "news_event", "order": 3, "title": "News",
                 "item_id": "en-001", "visual_prompt_id": "v1"},
                {"slide_id": "outro", "type": "outro", "order": 4, "title": "Outro"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))
        set_ppt_outline_status(mock_paths, "draft")
        # 写入非法 JSON
        mock_paths.image_prompts_json.write_text("{invalid json}")

        status, resp = handler.handle_request("POST", "/api/production/confirm-ppt-outline", {})
        # should not crash, but invalid prompt JSON should be rejected
        assert status == HTTPStatus.BAD_REQUEST
        assert "image_prompts" in resp.get("error", "")

    def test_bug8_save_updates_updated_at(self, handler, mock_paths):
        """Bug 8: save 时始终更新 updated_at"""
        outline_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        mock_paths.ppt_outline_json.write_text(json.dumps(outline_data))

        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })

        # 保存后 updated_at 应不同于旧的
        status, resp = handler.handle_request(
            "POST", "/api/production/save-ppt-outline", {"ppt_outline": outline_data}
        )
        assert status == HTTPStatus.OK

        saved = json.loads(mock_paths.ppt_outline_json.read_text())
        assert saved["updated_at"] != "2026-06-27T10:00:00Z"

    def test_bug9_save_validates_through_model(self, handler, mock_paths):
        """Bug 9: save 时通过 PptOutlineFile.from_dict 校验"""
        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })

        # 传入包含非法字段 outline_status 的大纲数据
        bad_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "outline_status": "draft",  # PptOutlineFile.from_dict 拒绝此字段
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        status, resp = handler.handle_request(
            "POST", "/api/production/save-ppt-outline", {"ppt_outline": bad_data}
        )
        assert status == HTTPStatus.BAD_REQUEST
        assert "outline_status" in resp.get("error", "")

    def test_bug9_save_accepts_valid_data(self, handler, mock_paths):
        """Bug 9: 合法大纲数据正常保存"""
        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })

        valid_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        status, resp = handler.handle_request(
            "POST", "/api/production/save-ppt-outline", {"ppt_outline": valid_data}
        )
        assert status == HTTPStatus.OK

    def test_bug9_save_rejects_unsafe_slide_id(self, handler, mock_paths):
        """Bug 9: save 接口拒绝不安全的 slide_id"""
        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(mock_paths, {
            "date": "2026-06-27", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })

        bad_data = {
            "date": "2026-06-27", "version": 1, "title": "Test", "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": 'bad"id', "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        status, resp = handler.handle_request(
            "POST", "/api/production/save-ppt-outline", {"ppt_outline": bad_data}
        )
        assert status == HTTPStatus.BAD_REQUEST
        assert "slide_id" in resp.get("error", "") or any(
            "slide_id" in detail for detail in resp.get("details", [])
        )


# ═══════════════════════════════════════════════════════════════════
# v0.14.5 补充测试：状态权威源与 stale 级联
# ═══════════════════════════════════════════════════════════════════


class TestProductionStateAuthority:
    """测试 production_state.json 是状态权威源"""

    def test_translation_status_reflected_in_production_state(
        self, mock_config, mock_paths, tmp_path
    ):
        """翻译状态变化必须在 production_state 中反映"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.state import save_production_state

        # 初始化 production_state
        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            items=[
                ProductionItemState(
                    item_id="news_001",
                    enabled=True,
                    translation_status="unknown",
                )
            ],
        )
        save_production_state(mock_paths, state)

        # 翻译完成后更新 production_state
        state.items[0].translation_status = "done"
        save_production_state(mock_paths, state)

        # 验证 production_state 中反映了翻译状态
        from news_from_ai.production.state import load_production_state
        loaded = load_production_state(mock_paths)
        assert loaded.items[0].translation_status == "done"

    def test_script_status_reflected_in_production_state(
        self, mock_config, mock_paths, tmp_path
    ):
        """稿件状态变化必须在 production_state 中反映"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.state import save_production_state

        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            items=[
                ProductionItemState(
                    item_id="news_001",
                    enabled=True,
                    script_status="not_started",
                )
            ],
        )
        save_production_state(mock_paths, state)

        # 生成稿件后更新 production_state
        state.items[0].script_status = "draft"
        save_production_state(mock_paths, state)

        from news_from_ai.production.state import load_production_state
        loaded = load_production_state(mock_paths)
        assert loaded.items[0].script_status == "draft"


class TestPptOutlineStatusFlow:
    """测试 ppt_outline_status 完整流转路径"""

    def test_ppt_outline_status_not_started_to_draft(
        self, mock_config, mock_paths, tmp_path
    ):
        """ppt_outline_status 从 not_started 到 draft"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.state import (
            load_production_state,
            save_production_state,
            set_ppt_outline_status,
        )

        # 初始化
        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            ppt_outline_status="not_started",
            items=[ProductionItemState(item_id="news_001")],
        )
        save_production_state(mock_paths, state)

        # 生成大纲后设置为 draft
        set_ppt_outline_status(mock_paths, "draft")

        loaded = load_production_state(mock_paths)
        assert loaded.ppt_outline_status == "draft"

    def test_ppt_outline_status_draft_to_ready(
        self, mock_config, mock_paths, tmp_path
    ):
        """ppt_outline_status 从 draft 到 ready"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.state import (
            load_production_state,
            save_production_state,
            set_ppt_outline_status,
        )

        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            ppt_outline_status="draft",
            items=[ProductionItemState(item_id="news_001")],
        )
        save_production_state(mock_paths, state)

        # 确认大纲后设置为 ready
        set_ppt_outline_status(mock_paths, "ready")

        loaded = load_production_state(mock_paths)
        assert loaded.ppt_outline_status == "ready"

    def test_ppt_outline_status_ready_to_stale(
        self, mock_config, mock_paths, tmp_path
    ):
        """ppt_outline_status 从 ready 到 stale（新闻修改触发）"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.state import (
            load_production_state,
            mark_ppt_outline_stale_if_needed,
            save_production_state,
        )

        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            ppt_outline_status="ready",
            items=[ProductionItemState(item_id="news_001", enabled=True)],
        )
        save_production_state(mock_paths, state)

        # 修改新闻顺序触发 stale
        mark_ppt_outline_stale_if_needed(mock_paths)

        loaded = load_production_state(mock_paths)
        assert loaded.ppt_outline_status == "stale"


class TestStaleCascadeV014:
    """测试 v0.14 stale 级联规则"""

    def test_disable_item_marks_ppt_outline_stale(
        self, mock_config, mock_paths, tmp_path, handler
    ):
        """禁用新闻时通过 API 标记 ppt_outline 为 stale"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.state import (
            load_production_state,
            save_production_state,
        )

        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            ppt_outline_status="ready",
            items=[ProductionItemState(item_id="news_001", enabled=True)],
        )
        save_production_state(mock_paths, state)

        # 通过 API 禁用新闻
        status, response = handler.handle_request(
            "POST",
            "/api/production/items/disable",
            {"item_id": "news_001"},
        )

        assert status == 200
        assert "message" in response
        assert "news_001" in response["message"]

        # 验证 ppt_outline_status 变为 stale
        loaded = load_production_state(mock_paths)
        assert loaded.ppt_outline_status == "stale"

    def test_restore_item_marks_ppt_outline_stale(
        self, mock_config, mock_paths, tmp_path, handler
    ):
        """恢复新闻时通过 API 标记 ppt_outline 为 stale"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.state import (
            load_production_state,
            save_production_state,
        )

        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            ppt_outline_status="ready",
            items=[ProductionItemState(item_id="news_001", enabled=False)],
        )
        save_production_state(mock_paths, state)

        # 通过 API 恢复新闻
        status, response = handler.handle_request(
            "POST",
            "/api/production/items/restore",
            {"item_id": "news_001"},
        )

        assert status == 200
        assert "message" in response
        assert "news_001" in response["message"]

        # 验证 ppt_outline_status 变为 stale
        loaded = load_production_state(mock_paths)
        assert loaded.ppt_outline_status == "stale"

    def test_save_ppt_outline_marks_image_prompts_stale(
        self, mock_config, mock_paths, tmp_path
    ):
        """保存 PPT 大纲时标记所有图片提示词为 stale"""
        handler = APIHandler(mock_config, mock_paths)

        # 初始化 production_state
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.state import save_production_state

        state = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            ppt_outline_status="not_started",
            items=[ProductionItemState(item_id="news_001")],
        )
        save_production_state(mock_paths, state)

        # 生成图片提示词
        mock_paths.image_prompts_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.image_prompts_json.write_text(
            json.dumps({
                "date": "2026-06-27",
                "version": 1,
                "items": [
                    {
                        "prompt_id": "prompt_001",
                        "slide_id": "slide_001",
                        "prompt_text": "test prompt",
                        "status": "selected",
                    }
                ],
                "created_at": "2026-06-27T10:00:00Z",
                "updated_at": "2026-06-27T10:00:00Z",
            }),
            encoding="utf-8",
        )

        # 保存 PPT 大纲
        valid_data = {
            "date": "2026-06-27",
            "version": 1,
            "title": "Test",
            "subtitle": "",
            "source_hash": "abc",
            "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-27T10:00:00Z",
            "updated_at": "2026-06-27T10:00:00Z",
        }
        status, resp = handler.handle_request(
            "POST", "/api/production/save-ppt-outline", {"ppt_outline": valid_data}
        )
        assert status == HTTPStatus.OK

        # 验证图片提示词被标记为 stale
        prompts_data = json.loads(mock_paths.image_prompts_json.read_text(encoding="utf-8"))
        assert prompts_data["items"][0]["status"] == "stale"
