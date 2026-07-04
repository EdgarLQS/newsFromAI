"""v0.13 Production Composer：制作编排页测试"""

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
    # v0.13 paths
    paths.production_state_json = paths.output_dir / "production_state.json"
    paths.event_translations_json = paths.output_dir / "event_translations.json"
    paths.event_scripts_json = paths.output_dir / "event_scripts.json"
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


# Sample candidate data with English and Chinese items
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
# Production State Unit Tests
# ═══════════════════════════════════════════════════════════════════

class TestProductionState:
    """production_state 核心逻辑"""

    def test_initialize_from_selected_creates_state(self, mock_paths):
        """保存选择后自动创建 production_state.json"""
        from news_from_ai.production.state import initialize_from_selected

        selected_data = {
            "date": "2026-06-27",
            "selected_at": "2026-06-27T10:00:00Z",
            "items": [
                {
                    "id": "en-001", "title": "GPT-5", "summary": "test",
                    "source_name": "TC", "source_id": "s1", "source_type": "rss",
                    "source_tier": "core", "url": "https://ex.com", "category": "llm",
                    "cluster_id": "c1", "published_at": "2026-06-27T08:00:00Z",
                    "first_seen": "2026-06-27", "repeat_count": 1,
                    "multi_sources": [], "event_status": "new_event",
                    "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                    "priority_label": "high", "lang": "en",
                },
                {
                    "id": "zh-001", "title": "文心", "summary": "升级",
                    "source_name": "36氪", "source_id": "s2", "source_type": "rss",
                    "source_tier": "core", "url": "https://ex.com/ernie", "category": "llm",
                    "cluster_id": "c2", "published_at": "2026-06-27T07:00:00Z",
                    "first_seen": "2026-06-27", "repeat_count": 1,
                    "multi_sources": [], "event_status": "new_event",
                    "freshness_status": "fresh", "score": 8, "score_breakdown": {},
                    "priority_label": "high", "lang": "zh",
                },
            ],
        }

        state = initialize_from_selected(mock_paths, selected_data)
        assert state.date == "2026-06-27"
        assert len(state.items) == 2
        assert mock_paths.production_state_json.exists()

    def test_initialize_sets_translation_status_by_lang(self, mock_paths):
        """根据 lang 自动设置 translation_status"""
        from news_from_ai.production.state import initialize_from_selected

        selected_data = {
            "date": "2026-06-27",
            "selected_at": "2026-06-27T10:00:00Z",
            "items": [
                {
                    "id": "en-001", "title": "GPT-5", "summary": "test",
                    "source_name": "TC", "source_id": "s1", "source_type": "rss",
                    "source_tier": "core", "url": "https://ex.com", "category": "llm",
                    "cluster_id": "c1", "published_at": "2026-06-27T08:00:00Z",
                    "first_seen": "2026-06-27", "repeat_count": 1,
                    "multi_sources": [], "event_status": "new_event",
                    "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                    "priority_label": "high", "lang": "en",
                },
                {
                    "id": "zh-001", "title": "文心", "summary": "升级",
                    "source_name": "36氪", "source_id": "s2", "source_type": "rss",
                    "source_tier": "core", "url": "https://ex.com/ernie", "category": "llm",
                    "cluster_id": "c2", "published_at": "2026-06-27T07:00:00Z",
                    "first_seen": "2026-06-27", "repeat_count": 1,
                    "multi_sources": [], "event_status": "new_event",
                    "freshness_status": "fresh", "score": 8, "score_breakdown": {},
                    "priority_label": "high", "lang": "zh",
                },
            ],
        }

        state = initialize_from_selected(mock_paths, selected_data)
        en_item = next(it for it in state.items if it.item_id == "en-001")
        zh_item = next(it for it in state.items if it.item_id == "zh-001")

        assert en_item.translation_status == "not_requested"
        assert zh_item.translation_status == "not_needed"

    def test_disable_item_keeps_selected_item(self, mock_paths):
        """禁用不删除 selected.json 中的条目"""
        from news_from_ai.production.state import (
            disable_item,
            initialize_from_selected,
            load_production_state,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "GPT-5", "summary": "test",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
        ]}
        initialize_from_selected(mock_paths, selected_data)

        success = disable_item(mock_paths, "en-001")
        assert success is True

        state = load_production_state(mock_paths)
        item = next(it for it in state.items if it.item_id == "en-001")
        assert item.enabled is False

    def test_restore_item_sets_pending(self, mock_paths):
        """恢复后 review_status 变为 pending"""
        from news_from_ai.production.state import (
            disable_item,
            initialize_from_selected,
            load_production_state,
            restore_item,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "GPT-5", "summary": "test",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
        ]}
        initialize_from_selected(mock_paths, selected_data)
        disable_item(mock_paths, "en-001")

        success = restore_item(mock_paths, "en-001")
        assert success is True

        state = load_production_state(mock_paths)
        item = next(it for it in state.items if it.item_id == "en-001")
        assert item.enabled is True
        assert item.review_status == "pending"

    def test_reorder_items_updates_order(self, mock_paths):
        """调整顺序后 order 正确更新"""
        from news_from_ai.production.state import (
            initialize_from_selected,
            load_production_state,
            reorder_items,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "A", "summary": "a",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
            {"id": "zh-001", "title": "B", "summary": "b",
             "source_name": "36氪", "source_id": "s2", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com/ernie", "category": "llm",
             "cluster_id": "c2", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 8, "score_breakdown": {},
             "priority_label": "high", "lang": "zh"},
        ]}
        initialize_from_selected(mock_paths, selected_data)

        success = reorder_items(mock_paths, ["zh-001", "en-001"])
        assert success is True

        state = load_production_state(mock_paths)
        zh = next(it for it in state.items if it.item_id == "zh-001")
        en = next(it for it in state.items if it.item_id == "en-001")
        assert zh.order == 1
        assert en.order == 2

    def test_reorder_requires_all_item_ids(self, mock_paths):
        """reorder 必须包含全部 item_id"""
        from news_from_ai.production.state import (
            initialize_from_selected,
            reorder_items,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "A", "summary": "a",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
            {"id": "zh-001", "title": "B", "summary": "b",
             "source_name": "36氪", "source_id": "s2", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com/ernie", "category": "llm",
             "cluster_id": "c2", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 8, "score_breakdown": {},
             "priority_label": "high", "lang": "zh"},
        ]}
        initialize_from_selected(mock_paths, selected_data)

        success = reorder_items(mock_paths, ["en-001"])
        assert success is False

    def test_confirm_item_requires_script(self, mock_paths):
        """没有脚本时确认失败"""
        from news_from_ai.production.state import (
            confirm_item,
            initialize_from_selected,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "A", "summary": "a",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
        ]}
        initialize_from_selected(mock_paths, selected_data)

        success, msg = confirm_item(mock_paths, "en-001", None)
        assert success is False
        assert "播报稿文件不存在" in msg or "先生成" in msg

    def test_confirm_item_rejects_not_started(self, mock_paths):
        """script_status=not_started 时拒绝确认"""
        from news_from_ai.production.models import EventScript, EventScriptFile
        from news_from_ai.production.state import (
            confirm_item,
            initialize_from_selected,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "A", "summary": "a",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
        ]}
        initialize_from_selected(mock_paths, selected_data)
        scripts = EventScriptFile(date="2026-06-27", items=[
            EventScript(item_id="en-001", script="Some script content here.", word_count=25),
        ])
        mock_paths.event_scripts_json.write_text(json.dumps(scripts.to_dict()))

        success, msg = confirm_item(mock_paths, "en-001", scripts)
        assert success is False

    def test_confirm_item_sets_review_and_script_confirmed(self, mock_paths):
        """确认后 review_status 和 script_status 都变为 confirmed"""
        from news_from_ai.production.models import EventScript, EventScriptFile
        from news_from_ai.production.state import (
            confirm_item,
            initialize_from_selected,
            load_production_state,
            update_script_status,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "A", "summary": "a",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
        ]}
        initialize_from_selected(mock_paths, selected_data)
        # Set script_status to draft first
        update_script_status(mock_paths, "en-001", "draft")

        scripts = EventScriptFile(date="2026-06-27", items=[
            EventScript(item_id="en-001", script="Script content for test.", word_count=25),
        ])
        mock_paths.event_scripts_json.write_text(json.dumps(scripts.to_dict()))

        success, msg = confirm_item(mock_paths, "en-001", scripts)
        assert success is True

        state = load_production_state(mock_paths)
        item = next(it for it in state.items if it.item_id == "en-001")
        assert item.review_status == "confirmed"
        assert state.items[0].script_status == "confirmed"

    def test_add_duplicate_returns_error(self, mock_paths):
        """重复添加已启用的新闻返回错误"""
        from news_from_ai.production.state import (
            add_items,
            initialize_from_selected,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "A", "summary": "a",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
        ]}
        initialize_from_selected(mock_paths, selected_data)

        added, errors = add_items(mock_paths, ["en-001"], {"categories": {}})
        assert len(errors) > 0
        assert errors[0]["code"] == "already_exists"

    def test_build_progress(self, mock_paths):
        """build_progress 正确计算统计"""
        from news_from_ai.production.state import (
            build_progress,
            initialize_from_selected,
        )

        selected_data = {"date": "2026-06-27", "selected_at": "", "items": [
            {"id": "en-001", "title": "A", "summary": "a",
             "source_name": "TC", "source_id": "s1", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com", "category": "llm",
             "cluster_id": "c1", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 9, "score_breakdown": {},
             "priority_label": "high", "lang": "en"},
            {"id": "zh-001", "title": "B", "summary": "b",
             "source_name": "36氪", "source_id": "s2", "source_type": "rss",
             "source_tier": "core", "url": "https://ex.com/ernie", "category": "llm",
             "cluster_id": "c2", "published_at": "2026-06-27", "first_seen": "2026-06-27",
             "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
             "freshness_status": "fresh", "score": 8, "score_breakdown": {},
             "priority_label": "high", "lang": "zh"},
        ]}
        state = initialize_from_selected(mock_paths, selected_data)

        progress = build_progress(state)
        assert progress["total"] == 2
        assert progress["enabled"] == 2
        assert progress["confirmed"] == 0
        assert progress["all_enabled_confirmed"] is False

    def test_disable_nonexistent_item(self, mock_paths):
        """禁用不存在的 item 返回 False"""
        from news_from_ai.production.state import disable_item
        success = disable_item(mock_paths, "nonexistent")
        assert success is False


# ═══════════════════════════════════════════════════════════════════
# API Endpoint Tests
# ═══════════════════════════════════════════════════════════════════

class TestProductionApi:
    """Production Composer API 端点测试"""

    def _setup_selected_only(self, handler, mock_paths):
        """Helper: create a minimal selected.json without production_state"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

    def test_save_selected_returns_redirect_url(self, handler, mock_paths):
        """保存选择后返回 redirect_url"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        status, resp = handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})
        assert status == HTTPStatus.OK
        assert resp.get("redirect_url") == "/production"

    def test_save_selected_initializes_production_state(self, handler, mock_paths):
        """保存选择后自动创建 production_state.json"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001", "zh-001"]})

        assert mock_paths.production_state_json.exists()
        data = json.loads(mock_paths.production_state_json.read_text())
        assert len(data["items"]) == 2
        # Check translation statuses
        en = next(it for it in data["items"] if it["item_id"] == "en-001")
        zh = next(it for it in data["items"] if it["item_id"] == "zh-001")
        assert en["translation_status"] == "not_requested"
        assert zh["translation_status"] == "not_needed"

    def test_production_detail_returns_progress(self, handler, mock_paths):
        """production-detail 返回 progress 字段"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001", "zh-001"]})
        status, resp = handler.handle_request("GET", "/api/production-detail")

        assert status == HTTPStatus.OK
        assert "production_state" in resp
        assert "progress" in resp
        assert resp["progress"]["total"] == 2
        assert resp["progress"]["enabled"] == 2

    def test_production_detail_returns_translations_and_scripts(self, handler, mock_paths):
        """production-detail 返回 translations_by_item_id 和 scripts_by_item_id"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})

        status, resp = handler.handle_request("GET", "/api/production-detail")
        assert status == HTTPStatus.OK
        assert "translations_by_item_id" in resp
        assert "scripts_by_item_id" in resp

    def test_add_item_adds_to_selected_and_state(self, handler, mock_paths):
        """从候选池加入新闻到制作项目"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        self._setup_selected_only(handler, mock_paths)

        # Add third item
        status, resp = handler.handle_request(
            "POST", "/api/production/items/add", {"item_ids": ["zh-001"]}
        )
        assert status == HTTPStatus.OK

        # Verify production_state has 2 items (en-001 already existed + zh-001 added)
        # Actually en-001 was already in selected from setup, zh-001 was added from candidate
        data = json.loads(mock_paths.production_state_json.read_text())
        assert len(data["items"]) == 2  # both en-001 and zh-001

    def test_add_duplicate_item_returns_ok_with_warning(self, handler, mock_paths):
        """重复添加已启用的新闻返回 200 with warning（P1-1 fix: 非致命错误不阻止其他条目）"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        self._setup_selected_only(handler, mock_paths)

        # Try to add same item again
        status, resp = handler.handle_request(
            "POST", "/api/production/items/add", {"item_ids": ["en-001"]}
        )
        assert status == HTTPStatus.OK
        assert "已在项目中" in resp.get("message", "")

    def test_disable_item_sets_enabled_false(self, handler, mock_paths):
        """禁用新闻设置 enabled=false"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        self._setup_selected_only(handler, mock_paths)

        status, resp = handler.handle_request(
            "POST", "/api/production/items/disable", {"item_id": "en-001"}
        )
        assert status == HTTPStatus.OK

        data = json.loads(mock_paths.production_state_json.read_text())
        en = next(it for it in data["items"] if it["item_id"] == "en-001")
        assert en["enabled"] is False

    def test_restore_item_sets_enabled_true_and_pending(self, handler, mock_paths):
        """恢复新闻设置 enabled=true, review_status=pending"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        self._setup_selected_only(handler, mock_paths)

        handler.handle_request("POST", "/api/production/items/disable", {"item_id": "en-001"})
        status, resp = handler.handle_request(
            "POST", "/api/production/items/restore", {"item_id": "en-001"}
        )
        assert status == HTTPStatus.OK

        data = json.loads(mock_paths.production_state_json.read_text())
        en = next(it for it in data["items"] if it["item_id"] == "en-001")
        assert en["enabled"] is True
        assert en["review_status"] == "pending"

    def test_reorder_items_updates_orders(self, handler, mock_paths):
        """调整顺序后 order 更新"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001", "zh-001"]})

        status, resp = handler.handle_request(
            "POST", "/api/production/items/reorder",
            {"ordered_item_ids": ["zh-001", "en-001"]}
        )
        assert status == HTTPStatus.OK

        data = json.loads(mock_paths.production_state_json.read_text())
        zh = next(it for it in data["items"] if it["item_id"] == "zh-001")
        en = next(it for it in data["items"] if it["item_id"] == "en-001")
        assert zh["order"] == 1
        assert en["order"] == 2

    def test_reorder_missing_item_returns_400(self, handler, mock_paths):
        """缺少 item_id 的 reorder 返回 400"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        handler.handle_request("POST", "/api/selected", {"items": ["en-001", "zh-001"]})

        status, resp = handler.handle_request(
            "POST", "/api/production/items/reorder", {"ordered_item_ids": ["en-001"]}
        )
        assert status == HTTPStatus.BAD_REQUEST

    def test_translate_item_rejects_unknown_item(self, handler, mock_paths):
        """翻译不存在的新闻返回 404"""
        self._setup_selected_only(handler, mock_paths)
        status, resp = handler.handle_request(
            "POST", "/api/production/items/translate", {"item_id": "nonexistent"}
        )
        assert status == HTTPStatus.NOT_FOUND

    def test_generate_script_requires_item_in_state(self, handler, mock_paths):
        """生成不存在的新闻的播报稿返回 404"""
        self._setup_selected_only(handler, mock_paths)
        status, resp = handler.handle_request(
            "POST", "/api/production/items/generate-script", {"item_id": "nonexistent"}
        )
        assert status == HTTPStatus.NOT_FOUND

    def test_generate_script_saves_source_hash_and_draft_state(
        self, handler, mock_paths, monkeypatch
    ):
        """生成单条播报稿后应写入脚本文件并沿用来源哈希"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        self._setup_selected_only(handler, mock_paths)

        handler.config["llm"] = {
            "base_url": "https://example.com/v1",
            "model": "gpt-test",
            "api_key_env": "NEWS_FROM_AI_LLM_API_KEY",
            "timeout": 1,
            "max_retries": 0,
        }
        monkeypatch.setenv("NEWS_FROM_AI_LLM_API_KEY", "test-key")

        class FakeResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "choices": [
                        {"message": {"content": "{\"script\":\"测试播报稿内容。\"}"}}
                    ]
                }

        monkeypatch.setattr(
            "news_from_ai.production.script_builder.requests.post",
            lambda *args, **kwargs: FakeResponse(),
        )

        status, resp = handler.handle_request(
            "POST",
            "/api/production/items/generate-script",
            {
                "item_id": "en-001",
                "target_length": 200,
                "style": "news_anchor",
                "force": False,
            },
        )
        assert status == HTTPStatus.OK

        scripts = json.loads(mock_paths.event_scripts_json.read_text())
        script_item = next(it for it in scripts["items"] if it["item_id"] == "en-001")
        state = json.loads(mock_paths.production_state_json.read_text())
        state_item = next(it for it in state["items"] if it["item_id"] == "en-001")

        assert script_item["script"] == "测试播报稿内容。"
        assert script_item["source_hash"] == state_item["source_hash"]
        assert state_item["script_status"] == "draft"

    def test_save_script_sets_status_draft(self, handler, mock_paths):
        """保存播报稿后 script_status 变为 draft"""
        self._setup_selected_only(handler, mock_paths)

        status, resp = handler.handle_request(
            "POST", "/api/production/items/save-script",
            {"item_id": "en-001", "script": "测试播报稿内容。"}
        )
        assert status == HTTPStatus.OK

        data = json.loads(mock_paths.production_state_json.read_text())
        en = next(it for it in data["items"] if it["item_id"] == "en-001")
        assert en["script_status"] == "draft"

    def test_save_script_uses_source_hash_from_item_state(self, handler, mock_paths):
        """手动保存稿件时应沿用来源内容哈希"""
        self._setup_selected_only(handler, mock_paths)

        status, resp = handler.handle_request(
            "POST", "/api/production/items/save-script",
            {"item_id": "en-001", "script": "手动编辑后的播报稿。"}
        )
        assert status == HTTPStatus.OK

        scripts = json.loads(mock_paths.event_scripts_json.read_text())
        script_item = next(it for it in scripts["items"] if it["item_id"] == "en-001")
        state = json.loads(mock_paths.production_state_json.read_text())
        state_item = next(it for it in state["items"] if it["item_id"] == "en-001")

        assert script_item["source_hash"] == state_item["source_hash"]

    def test_confirm_item_fails_without_script(self, handler, mock_paths):
        """没有脚本时确认失败"""
        self._setup_selected_only(handler, mock_paths)
        status, resp = handler.handle_request(
            "POST", "/api/production/items/confirm", {"item_id": "en-001"}
        )
        assert status == HTTPStatus.BAD_REQUEST

    def test_confirm_item_after_saving_script(self, handler, mock_paths):
        """保存脚本后确认"""
        self._setup_selected_only(handler, mock_paths)

        # Save script first
        handler.handle_request(
            "POST", "/api/production/items/save-script",
            {"item_id": "en-001", "script": "Test script content for confirmation."}
        )

        # Now confirm
        status, resp = handler.handle_request(
            "POST", "/api/production/items/confirm", {"item_id": "en-001"}
        )
        assert status == HTTPStatus.OK

        data = json.loads(mock_paths.production_state_json.read_text())
        en = next(it for it in data["items"] if it["item_id"] == "en-001")
        assert en["review_status"] == "confirmed"
        assert en["script_status"] == "confirmed"

    def test_generate_final_script_fails_if_not_all_confirmed(self, handler, mock_paths):
        """未全部确认时生成总播报稿返回错误"""
        self._setup_selected_only(handler, mock_paths)
        status, resp = handler.handle_request(
            "POST", "/api/production/generate-final-script", {}
        )
        assert status == HTTPStatus.BAD_REQUEST
        assert "请先确认" in resp.get("error", "")

    def test_production_page_renders(self, handler):
        """GET /production 能正常渲染新页面"""
        status, response = handler.handle_request("GET", "/production")
        assert status == HTTPStatus.OK
        assert isinstance(response, str)
        assert "制作台" in response
        assert "static/js/pages/production.js" in response

    def test_disable_nonexistent_item_returns_404(self, handler, mock_paths):
        """禁用不存在的 item 返回 404"""
        status, resp = handler.handle_request(
            "POST", "/api/production/items/disable", {"item_id": "nonexistent"}
        )
        assert status == HTTPStatus.NOT_FOUND

    def test_add_items_rolls_back_state_when_selected_sync_fails(
        self, handler, mock_paths, monkeypatch
    ):
        """selected.json 同步失败时应回滚 production_state"""
        mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
        self._setup_selected_only(handler, mock_paths)
        before = json.loads(mock_paths.production_state_json.read_text())

        monkeypatch.setattr(
            handler,
            "_sync_added_items_to_selected",
            lambda *args, **kwargs: False,
        )

        status, resp = handler.handle_request(
            "POST", "/api/production/items/add", {"item_ids": ["zh-001"]}
        )
        assert status == HTTPStatus.INTERNAL_SERVER_ERROR

        after = json.loads(mock_paths.production_state_json.read_text())
        assert after == before


# ═══════════════════════════════════════════════════════════════════
# Model Validation Tests
# ═══════════════════════════════════════════════════════════════════

class TestProductionModels:
    """数据模型校验测试"""

    def test_production_item_state_from_dict(self):
        from news_from_ai.production.models import ProductionItemState
        data = {
            "item_id": "news_001",
            "enabled": True,
            "order": 1,
            "review_status": "pending",
            "translation_status": "not_requested",
            "script_status": "not_started",
            "notes": "",
        }
        item = ProductionItemState.from_dict(data)
        assert item.item_id == "news_001"
        assert item.enabled is True

    def test_production_item_state_rejects_bool_enabled(self):
        from news_from_ai.production.models import ProductionItemState
        with pytest.raises(TypeError):
            ProductionItemState.from_dict({"item_id": "x", "enabled": 1})  # int not bool

    def test_production_state_file_roundtrip(self):
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        original = ProductionStateFile(
            date="2026-06-27",
            created_at="2026-06-27T10:00:00Z",
            updated_at="2026-06-27T10:00:00Z",
            items=[
                ProductionItemState(item_id="n1", enabled=True, order=1),
                ProductionItemState(item_id="n2", enabled=False, order=2),
            ],
        )
        d = original.to_dict()
        restored = ProductionStateFile.from_dict(d)
        assert restored.date == "2026-06-27"
        assert len(restored.items) == 2
        assert restored.items[0].item_id == "n1"
        assert restored.items[1].enabled is False

    def test_translation_file_roundtrip(self):
        from news_from_ai.production.models import TranslationFile, TranslationItem
        original = TranslationFile(date="2026-06-27", items=[
            TranslationItem(item_id="n1", source_lang="en",
                            translated_title="中文标题"),
        ])
        d = original.to_dict()
        restored = TranslationFile.from_dict(d)
        assert len(restored.items) == 1
        assert restored.items[0].translated_title == "中文标题"

    def test_translation_item_rejects_non_string_fields(self):
        from news_from_ai.production.models import TranslationItem
        with pytest.raises(TypeError):
            TranslationItem.from_dict({
                "item_id": "n1",
                "source_lang": "en",
                "translated_title": None,
            })

    def test_event_script_file_roundtrip(self):
        from news_from_ai.production.models import EventScript, EventScriptFile
        original = EventScriptFile(date="2026-06-27", items=[
            EventScript(item_id="n1", script="测试播报稿内容", word_count=6),
        ])
        d = original.to_dict()
        restored = EventScriptFile.from_dict(d)
        assert restored.items[0].script == "测试播报稿内容"
        assert restored.items[0].word_count == 6

    def test_event_script_rejects_string_word_count(self):
        from news_from_ai.production.models import EventScript
        with pytest.raises(TypeError):
            EventScript.from_dict({
                "item_id": "n1",
                "script": "测试播报稿内容",
                "word_count": "6",
            })

    def test_production_state_file_rejects_invalid_datetime(self):
        from news_from_ai.production.models import ProductionStateFile
        with pytest.raises(ValueError):
            ProductionStateFile.from_dict({
                "date": "2026-06-27",
                "created_at": "not-a-datetime",
                "updated_at": "2026-06-27T10:00:00Z",
                "items": [],
            })


# ═══════════════════════════════════════════════════════════════════
# Stale Detection Tests
# ═══════════════════════════════════════════════════════════════════

class TestStaleDetection:
    """下游产物过期检测"""

    def test_script_stale_when_source_changes(self):
        """源内容变化时播报稿标记为 stale"""
        from news_from_ai.production.models import EventScript
        from news_from_ai.production.stale import check_script_stale

        # Hash matches
        item = {"title": "GPT-5", "summary": "Big news", "content_excerpt": "Details"}
        script = EventScript(item_id="n1", script="Script", source_hash="mismatch")
        assert check_script_stale(item, script) is True

    def test_script_stale_when_no_source_hash(self):
        """没有 source_hash 时视为 stale"""
        from news_from_ai.production.models import EventScript
        from news_from_ai.production.stale import check_script_stale

        item = {"title": "Test", "summary": "Test"}
        script = EventScript(item_id="n1", script="Script", source_hash="")
        assert check_script_stale(item, script) is True

    def test_final_script_stale_when_individual_changes(self):
        """单条脚本变化时总稿标记为 stale"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.stale import check_final_script_stale

        state = ProductionStateFile(
            date="2026-06-27", created_at="", updated_at="",
            final_script_status="ready",
            items=[ProductionItemState(item_id="n1", enabled=True, script_status="stale")],
        )
        assert check_final_script_stale(None, state) is True

    def test_final_script_not_stale_when_all_ready(self):
        """全部确认时总稿不是 stale"""
        from news_from_ai.production.models import ProductionItemState, ProductionStateFile
        from news_from_ai.production.stale import check_final_script_stale

        state = ProductionStateFile(
            date="2026-06-27", created_at="", updated_at="",
            final_script_status="ready",
            items=[ProductionItemState(
                item_id="n1", enabled=True, review_status="confirmed", script_status="confirmed",
            )],
        )
        assert check_final_script_stale(None, state) is False

    def test_mark_stale_on_script_changes_final_script(self, mock_paths):
        """mark_stale_on_script_change marks final_script as stale when ready."""
        from news_from_ai.production.stale import mark_stale_on_script_change
        from news_from_ai.production.state import (
            initialize_from_selected,
            load_production_state,
            set_final_script_status,
        )

        selected_data = {
            "date": "2026-06-27",
            "selected_at": "",
            "items": [{"id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                       "source_id": "s1", "source_type": "rss", "source_tier": "core",
                       "url": "https://ex.com", "category": "llm", "cluster_id": "c1",
                       "published_at": "2026-06-27", "first_seen": "2026-06-27",
                       "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
                       "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                       "priority_label": "high", "lang": "en"}],
        }
        initialize_from_selected(mock_paths, selected_data)

        # Initially not_started -> no change
        mark_stale_on_script_change(mock_paths)
        state = load_production_state(mock_paths)
        assert state.final_script_status == "not_started"

        # Set to ready -> mark stale
        set_final_script_status(mock_paths, "ready")
        mark_stale_on_script_change(mock_paths)
        state = load_production_state(mock_paths)
        assert state.final_script_status == "stale"

        # Already stale -> stays stale
        mark_stale_on_script_change(mock_paths)
        state = load_production_state(mock_paths)
        assert state.final_script_status == "stale"

        # Stale -> set failed -> should stay failed
        set_final_script_status(mock_paths, "failed")
        mark_stale_on_script_change(mock_paths)
        state = load_production_state(mock_paths)
        assert state.final_script_status == "failed"

    def test_mark_stale_on_translation_updates_script(self, mock_paths):
        """mark_stale_on_translation_update marks item script stale and cascades to final."""
        from news_from_ai.production.stale import mark_stale_on_translation_update
        from news_from_ai.production.state import (
            initialize_from_selected,
            load_production_state,
            save_production_state,
        )

        selected_data = {
            "date": "2026-06-27",
            "selected_at": "",
            "items": [{"id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                       "source_id": "s1", "source_type": "rss", "source_tier": "core",
                       "url": "https://ex.com", "category": "llm", "cluster_id": "c1",
                       "published_at": "2026-06-27", "first_seen": "2026-06-27",
                       "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
                       "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                       "priority_label": "high", "lang": "en"}],
        }
        initialize_from_selected(mock_paths, selected_data)
        state = load_production_state(mock_paths)
        assert state is not None
        # not_started -> should NOT become stale (no script yet)
        state.items[0].script_status = "not_started"
        save_production_state(mock_paths, state)
        mark_stale_on_translation_update(mock_paths, "en-001")
        state = load_production_state(mock_paths)
        assert state.items[0].script_status == "not_started"

        # draft -> stale
        state.items[0].script_status = "draft"
        save_production_state(mock_paths, state)
        mark_stale_on_translation_update(mock_paths, "en-001")
        state = load_production_state(mock_paths)
        assert state.items[0].script_status == "stale"

        # confirmed -> stale
        state.items[0].script_status = "confirmed"
        save_production_state(mock_paths, state)
        mark_stale_on_translation_update(mock_paths, "en-001")
        state = load_production_state(mock_paths)
        assert state.items[0].script_status == "stale"

        # failed -> should stay failed
        state.items[0].script_status = "failed"
        save_production_state(mock_paths, state)
        mark_stale_on_translation_update(mock_paths, "en-001")
        state = load_production_state(mock_paths)
        assert state.items[0].script_status == "failed"

    def test_mark_stale_on_translation_cascades_to_final(self, mock_paths):
        """mark_stale_on_translation_update also marks final_script stale if ready."""
        from news_from_ai.production.stale import mark_stale_on_translation_update
        from news_from_ai.production.state import (
            initialize_from_selected,
            load_production_state,
            set_final_script_status,
        )

        selected_data = {
            "date": "2026-06-27",
            "selected_at": "",
            "items": [{"id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                       "source_id": "s1", "source_type": "rss", "source_tier": "core",
                       "url": "https://ex.com", "category": "llm", "cluster_id": "c1",
                       "published_at": "2026-06-27", "first_seen": "2026-06-27",
                       "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
                       "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                       "priority_label": "high", "lang": "en"}],
        }
        initialize_from_selected(mock_paths, selected_data)

        # Set final_script to ready
        set_final_script_status(mock_paths, "ready")
        state = load_production_state(mock_paths)
        state.items[0].script_status = "draft"

        mark_stale_on_translation_update(mock_paths, "en-001")
        state = load_production_state(mock_paths)
        assert state.final_script_status == "stale"

    def test_mark_stale_on_reorder_toggles_final_script(self, mock_paths):
        """mark_stale_on_reorder_or_toggle marks final_script stale when ready."""
        from news_from_ai.production.stale import mark_stale_on_reorder_or_toggle
        from news_from_ai.production.state import (
            initialize_from_selected,
            load_production_state,
            set_final_script_status,
        )

        selected_data = {
            "date": "2026-06-27",
            "selected_at": "",
            "items": [{"id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                       "source_id": "s1", "source_type": "rss", "source_tier": "core",
                       "url": "https://ex.com", "category": "llm", "cluster_id": "c1",
                       "published_at": "2026-06-27", "first_seen": "2026-06-27",
                       "repeat_count": 1, "multi_sources": [], "event_status": "new_event",
                       "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                       "priority_label": "high", "lang": "en"}],
        }
        initialize_from_selected(mock_paths, selected_data)

        # not_started -> no change
        mark_stale_on_reorder_or_toggle(mock_paths)
        state = load_production_state(mock_paths)
        assert state.final_script_status == "not_started"

        # ready -> stale
        set_final_script_status(mock_paths, "ready")
        mark_stale_on_reorder_or_toggle(mock_paths)
        state = load_production_state(mock_paths)
        assert state.final_script_status == "stale"

    def test_check_script_stale_content_text_fallback(self):
        """check_script_stale uses content_text when content_excerpt is missing."""
        import hashlib

        from news_from_ai.production.models import EventScript
        from news_from_ai.production.stale import check_script_stale

        item = {"title": "GPT-5", "summary": "Big news", "content_text": "Full text here"}
        expected_hash = hashlib.md5(
            b"GPT-5|Big news|Full text here"
        ).hexdigest()[:12]
        script = EventScript(item_id="n1", script="Script", source_hash=expected_hash)
        assert check_script_stale(item, script) is False

        # Wrong hash = stale
        script2 = EventScript(item_id="n1", script="Script", source_hash="wrong")
        assert check_script_stale(item, script2) is True


# ═══════════════════════════════════════════════════════════════════
# Concurrency Lock Tests
# ═══════════════════════════════════════════════════════════════════

class TestProductionLock:
    """写入并发锁测试"""

    def test_production_endpoints_return_409_if_lock_held(self, handler, mock_paths):
        """生产端点被写锁阻挡时返回 409"""
        task_state_manager.try_acquire_write_lock()

        endpoints = [
            ("POST", "/api/production/items/add", {"item_ids": ["x"]}),
            ("POST", "/api/production/items/disable", {"item_id": "x"}),
            ("POST", "/api/production/items/restore", {"item_id": "x"}),
            ("POST", "/api/production/items/reorder", {"ordered_item_ids": ["x"]}),
            ("POST", "/api/production/items/save-script", {"item_id": "x", "script": "x"}),
            ("POST", "/api/production/items/confirm", {"item_id": "x"}),
            ("POST", "/api/production/generate-final-script", {}),
        ]
        for method, path, body in endpoints:
            status, resp = handler.handle_request(method, path, body)
            assert status == HTTPStatus.CONFLICT, f"{path} expected 409, got {status}"
