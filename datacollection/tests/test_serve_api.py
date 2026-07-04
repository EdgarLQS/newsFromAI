"""serve 模块接口级测试"""
import json
import threading
from http import HTTPStatus
from unittest.mock import Mock, patch

import pytest

from news_from_ai.serve.handlers import APIHandler
from news_from_ai.serve.task_state import task_state_manager


@pytest.fixture
def mock_config():
    """模拟配置"""
    return {
        "acquisition": {"rss": {"enabled": True}},
        "curation": {"limits": {"max_items": 30}},
        "display": {"region_order": ["llm", "application", "industry"]},
    }


@pytest.fixture
def mock_paths(tmp_path):
    """模拟路径对象"""
    paths = Mock()
    paths.date = "2026-06-23"
    paths.data_dir = tmp_path / "data" / "2026-06-23"
    paths.output_dir = tmp_path / "output" / "2026-06-23"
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
    # v0.13 production composer paths
    paths.production_state_json = paths.output_dir / "production_state.json"
    paths.event_translations_json = paths.output_dir / "event_translations.json"
    paths.event_scripts_json = paths.output_dir / "event_scripts.json"
    paths.ensure_output_dir = lambda: paths.output_dir.mkdir(parents=True, exist_ok=True)

    # 创建目录
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    paths.output_dir.mkdir(parents=True, exist_ok=True)

    return paths


@pytest.fixture
def handler(mock_config, mock_paths):
    """创建 APIHandler 实例"""
    return APIHandler(mock_config, mock_paths)


@pytest.fixture(autouse=True)
def reset_task_state():
    """每个测试前后重置任务状态"""
    task_state_manager.reset()
    task_state_manager.reset_should_stop()
    # 确保写锁可用
    if task_state_manager.is_write_lock_available():
        task_state_manager.try_acquire_write_lock()
        task_state_manager.release_write_lock()
    yield
    # 清理：确保锁被释放
    try:
        if not task_state_manager.is_write_lock_available():
            task_state_manager.release_write_lock()
    except Exception:
        pass
    task_state_manager.reset()


class TestGetStatus:
    """GET /api/status 测试"""

    def test_status_returns_artifacts_existence(self, handler, mock_paths):
        """返回产物存在状态"""
        # 创建一些产物文件
        mock_paths.raw_json.write_text("[]")
        mock_paths.candidate_json.write_text("{}")

        status_code, response = handler.handle_request("GET", "/api/status")

        assert status_code == HTTPStatus.OK
        assert "artifacts" in response
        assert response["artifacts"]["raw_json"] is True
        assert response["artifacts"]["candidate_json"] is True
        assert response["artifacts"]["localized_candidate_json"] is False
        assert response["artifacts"]["selected_json"] is False
        assert response["artifacts"]["ppt_html"] is False
        assert response["stages"]["collect"] == "ready"
        assert response["stages"]["curate"] == "ready"
        assert response["stages"]["localize"] == "missing"
        assert "has_collect" not in response["artifacts"]
        assert "has_curate" not in response["artifacts"]

    def test_status_returns_task_state(self, handler):
        """返回任务状态"""
        task_state_manager.update(status="running", task_type="pipeline", step="collect")

        status_code, response = handler.handle_request("GET", "/api/status")

        assert status_code == HTTPStatus.OK
        assert response["task"]["status"] == "running"
        assert response["task"]["task_type"] == "pipeline"
        assert response["task"]["step"] == "collect"


class TestGetCandidate:
    """GET /api/candidate 测试"""

    def test_candidate_returns_localized_if_exists(self, handler, mock_paths):
        """优先返回 localized_candidate.json"""
        localized_data = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T10:00:00Z",
            "stats": {},
            "categories": {},
            "localized": True,
        }
        candidate_data = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T10:00:00Z",
            "stats": {},
            "categories": {},
            "localized": False,
        }

        mock_paths.localized_candidate_json.write_text(json.dumps(localized_data))
        mock_paths.candidate_json.write_text(json.dumps(candidate_data))

        status_code, response = handler.handle_request("GET", "/api/candidate")

        assert status_code == HTTPStatus.OK
        assert response["localized"] is True

    def test_candidate_falls_back_to_candidate(self, handler, mock_paths):
        """localized 不存在时回退到 candidate.json"""
        candidate_data = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T10:00:00Z",
            "stats": {},
            "categories": {},
        }
        mock_paths.candidate_json.write_text(json.dumps(candidate_data))

        status_code, response = handler.handle_request("GET", "/api/candidate")

        assert status_code == HTTPStatus.OK
        assert response["date"] == "2026-06-23"

    def test_candidate_returns_404_if_none_exists(self, handler):
        """两个文件都不存在时返回 404"""
        status_code, response = handler.handle_request("GET", "/api/candidate")

        assert status_code == HTTPStatus.NOT_FOUND
        assert "候选数据不存在" in response["error"]

    def test_candidate_includes_distribution_stats(self, handler, mock_paths):
        """v0.5.1: /api/candidate 返回新增的分布 stats 字段"""
        candidate_data = {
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
                "source_distribution": {"techcrunch-ai": 3, "hacker-news": 2},
                "source_name_distribution": {"TechCrunch AI": 3, "Hacker News": 2},
                "event_status_distribution": {"new_event": 4, "repeated": 1},
                "category_distribution": {"llm": 3, "application": 2},
            },
            "categories": {},
        }
        mock_paths.candidate_json.write_text(json.dumps(candidate_data))

        status_code, response = handler.handle_request("GET", "/api/candidate")

        assert status_code == HTTPStatus.OK
        stats = response["stats"]
        assert stats["source_distribution"] == {"techcrunch-ai": 3, "hacker-news": 2}
        assert stats["source_name_distribution"] == {"TechCrunch AI": 3, "Hacker News": 2}
        assert stats["event_status_distribution"] == {"new_event": 4, "repeated": 1}
        assert stats["category_distribution"] == {"llm": 3, "application": 2}

    def test_candidate_old_format_without_distribution_stats(self, handler, mock_paths):
        """v0.5.1: 旧 candidate 缺少分布字段时不报错"""
        old_candidate = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T10:00:00Z",
            "stats": {
                "total_crawled": 3,
                "selected_pool": 2,
            },
            "categories": {},
        }
        mock_paths.candidate_json.write_text(json.dumps(old_candidate))

        status_code, response = handler.handle_request("GET", "/api/candidate")

        assert status_code == HTTPStatus.OK
        # 旧字段仍在
        assert response["stats"]["total_crawled"] == 3

    def test_candidate_deep_validation_rejects_corrupted_items(self, handler, mock_paths):
        """嵌套的 items 有坏类型时返回 500"""
        corrupted = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T10:00:00Z",
            "stats": {
                "total_crawled": 3,
                "selected_pool": 2,
            },
            "categories": {
                "llm": {
                    "name": "LLM",
                    "description": "Test",
                    "order": 1,
                    "items": [
                        {
                            "id": "item-1",
                            "cluster_id": "c1",
                            "category": "llm",
                            "title": "Test",
                            "summary": "Test",
                            "source_id": "src-1",
                            "source_name": "Source",
                            "source_type": "rss",
                            "source_tier": "core",
                            "url": "https://example.com",
                            "published_at": "2026-06-23",
                            "first_seen": "2026-06-23",
                            "repeat_count": 1,
                            "multi_sources": [],
                            "event_status": "new_event",
                            "freshness_status": "fresh",
                            "score": True,  # bool → int 会被 _expect_int 拒收
                            "score_breakdown": {},
                            "priority_label": "high",
                        }
                    ],
                }
            },
        }
        mock_paths.localized_candidate_json.write_text(json.dumps(corrupted))

        status_code, response = handler.handle_request("GET", "/api/candidate")

        assert status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert "nested item validation failed" in response["error"]
        assert "bool" in response["error"]


class TestPostSelected:
    """POST /api/selected 测试"""

    def test_selected_validates_item_ids(self, handler, mock_paths):
        """校验 item id 有效性"""
        # 创建候选数据
        candidate_data = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T00:00:00Z",
            "stats": {},
            "categories": {
                "llm": {
                    "name": "大模型",
                    "description": "大模型新闻",
                    "order": 1,
                    "items": [
                        {
                            "id": "llm-001",
                            "cluster_id": "cluster-1",
                            "category": "llm",
                            "title": "测试新闻",
                            "summary": "测试摘要",
                            "source_id": "source-1",
                            "source_name": "测试来源",
                            "source_type": "rss",
                            "source_tier": "core",
                            "url": "https://example.com",
                            "published_at": "2026-06-23T00:00:00Z",
                            "first_seen": "2026-06-23T00:00:00Z",
                            "repeat_count": 1,
                            "multi_sources": [],
                            "event_status": "new_event",
                            "freshness_status": "fresh",
                            "score": 5,
                            "score_breakdown": {},
                            "priority_label": "high",
                            "lang": "zh",
                        }
                    ],
                }
            },
        }
        mock_paths.candidate_json.write_text(json.dumps(candidate_data))

        # 使用无效的 item id
        body = {"items": ["invalid-id"]}
        status_code, response = handler.handle_request("POST", "/api/selected", body)

        assert status_code == HTTPStatus.BAD_REQUEST
        assert "无效的 item id" in response["error"]

    def test_selected_rejects_empty_selection(self, handler):
        """拒绝空选择"""
        body = {"items": []}
        status_code, response = handler.handle_request("POST", "/api/selected", body)

        assert status_code == HTTPStatus.BAD_REQUEST
        assert "选择不能为空" in response["error"]

    def test_selected_returns_409_if_lock_held(self, handler):
        """写锁被持有时返回 409"""
        # 持有写锁
        task_state_manager.try_acquire_write_lock()

        body = {"items": ["llm-001"]}
        status_code, response = handler.handle_request("POST", "/api/selected", body)

        assert status_code == HTTPStatus.CONFLICT
        assert "已有任务正在运行" in response["error"]

    def test_selected_saves_to_file(self, handler, mock_paths):
        """保存选择到 selected.json"""
        # 创建候选数据
        candidate_data = {
            "date": "2026-06-23",
            "generated_at": "2026-06-23T00:00:00Z",
            "stats": {},
            "categories": {
                "llm": {
                    "name": "大模型",
                    "description": "大模型新闻",
                    "order": 1,
                    "items": [
                        {
                            "id": "llm-001",
                            "cluster_id": "cluster-1",
                            "category": "llm",
                            "title": "测试新闻",
                            "summary": "测试摘要",
                            "source_id": "source-1",
                            "source_name": "测试来源",
                            "source_type": "rss",
                            "source_tier": "core",
                            "url": "https://example.com",
                            "published_at": "2026-06-23T00:00:00Z",
                            "first_seen": "2026-06-23T00:00:00Z",
                            "repeat_count": 1,
                            "multi_sources": [],
                            "event_status": "new_event",
                            "freshness_status": "fresh",
                            "score": 5,
                            "score_breakdown": {},
                            "priority_label": "high",
                            "lang": "zh",
                        }
                    ],
                }
            },
        }
        mock_paths.candidate_json.write_text(json.dumps(candidate_data))

        body = {"items": ["llm-001"]}
        status_code, response = handler.handle_request("POST", "/api/selected", body)

        assert status_code == HTTPStatus.OK
        assert response["count"] == 1
        assert "选择已保存" in response["message"]

        # 验证文件已创建
        assert mock_paths.selected_json.exists()
        saved_data = json.loads(mock_paths.selected_json.read_text())
        assert saved_data["date"] == "2026-06-23"
        assert len(saved_data["items"]) == 1
        assert saved_data["items"][0]["id"] == "llm-001"


class TestPostRunPipeline:
    """POST /api/run-pipeline 测试"""

    def test_pipeline_returns_409_if_lock_held(self, handler):
        """写锁被持有时返回 409"""
        # 持有写锁
        task_state_manager.try_acquire_write_lock()

        body = {}
        status_code, response = handler.handle_request("POST", "/api/run-pipeline", body)

        assert status_code == HTTPStatus.CONFLICT
        assert "已有任务正在运行" in response["error"]


class TestPostRenderOutput:
    """POST /api/render-output 测试"""

    def test_render_output_returns_400_if_selected_missing(self, handler, mock_paths):
        """缺少 selected.json 时返回 400"""
        status_code, response = handler.handle_request("POST", "/api/render-output")

        assert status_code == HTTPStatus.BAD_REQUEST
        assert "缺少 selected.json" in response["error"]

    def test_render_output_returns_409_if_lock_held(self, handler, mock_paths):
        """写锁被持有时返回 409"""
        # 创建 selected.json
        mock_paths.selected_json.write_text("{}")

        # 持有写锁
        task_state_manager.try_acquire_write_lock()

        status_code, response = handler.handle_request("POST", "/api/render-output")

        assert status_code == HTTPStatus.CONFLICT
        assert "已有任务正在运行" in response["error"]


class TestInterruptHandling:
    """中断处理测试"""

    def test_step_task_reports_failed_when_interrupted_during_execution(
        self, mock_config, mock_paths
    ):
        """单步任务在执行中被中断应报告 failed"""
        import threading

        from news_from_ai.serve.server import run_step_task

        # 创建 raw.json
        mock_paths.raw_json.write_text("[]")

        # 使用 Event 让 _run_collect 稳定地卡住
        collect_started = threading.Event()
        collect_can_finish = threading.Event()

        def mock_run_collect(config, paths):
            collect_started.set()
            collect_can_finish.wait(timeout=5)  # 等待信号或超时

        with patch('news_from_ai.serve.server._run_collect', side_effect=mock_run_collect):
            # 启动任务
            def run_task():
                task_state_manager.try_acquire_write_lock()
                run_step_task(mock_config, mock_paths, "collect", force=True)

            thread = threading.Thread(target=run_task)
            thread.start()

            # 等待 _run_collect 开始执行
            assert collect_started.wait(timeout=2), "collect 未开始"

            # 此时任务正在执行中，设置中断标志
            task_state_manager.set_should_stop()

            # 让 _run_collect 完成
            collect_can_finish.set()

            # 等待任务完成
            thread.join(timeout=2)

            # 验证状态为 failed + 用户中断
            status = task_state_manager.get_status()
            assert status["status"] == "failed", f"期望 failed，实际 {status['status']}"
            assert status["error"] == "用户中断", f"期望 '用户中断'，实际 {status.get('error')}"

    def test_render_output_reports_failed_when_interrupted(self, mock_config, mock_paths):
        """render-output 在初始化阶段被中断应报告 failed"""
        from news_from_ai.serve.server import render_output_task

        # 创建 selected.json
        mock_paths.selected_json.write_text("{}")

        # 设置中断标志（在任务开始前）
        task_state_manager.set_should_stop()

        # 启动任务
        def run_task():
            task_state_manager.try_acquire_write_lock()
            render_output_task(mock_config, mock_paths)

        thread = threading.Thread(target=run_task)
        thread.start()
        thread.join(timeout=2)

        # 验证状态为 failed + 用户中断
        status = task_state_manager.get_status()
        assert status["status"] == "failed", f"期望 failed，实际 {status['status']}"
        assert status["error"] == "用户中断", f"期望 '用户中断'，实际 {status.get('error')}"


class TestProductionDetail:
    """GET /api/production-detail 测试"""

    def test_detail_returns_empty_state_without_selected(self, handler, mock_paths):
        """无 selected.json 时返回可解释的空状态"""
        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK
        assert response["selected_exists"] is False
        assert len(response["items"]) == 0
        assert response["artifacts"]["selected_json"] is False

    def test_detail_returns_items_from_selected_json(self, handler, mock_paths):
        """有 selected.json 但无 news_context.json 时仍能返回已选新闻详情"""
        selected_data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
            "items": [
                {
                    "id": "llm-001",
                    "cluster_id": "cluster-1",
                    "category": "llm",
                    "title": "Test News",
                    "summary": "Test summary",
                    "source_id": "techcrunch-ai",
                    "source_name": "TechCrunch AI",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://example.com",
                    "published_at": "2026-06-23T08:00:00Z",
                    "first_seen": "2026-06-23",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 5,
                    "score_breakdown": {},
                    "priority_label": "high",
                }
            ],
        }
        mock_paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.selected_json.write_text(json.dumps(selected_data))

        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK
        assert response["selected_exists"] is True
        assert len(response["items"]) == 1
        assert response["items"][0]["id"] == "llm-001"
        assert "artifacts" in response
        assert "timestamps" in response
        assert "ppt_master_status" in response

    def test_detail_materials_from_selected_items_fallback(self, handler, mock_paths):
        """无 news_context.json 时素材从 items 自带字段回退"""
        selected_data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
            "items": [
                {
                    "id": "llm-001",
                    "cluster_id": "cluster-1",
                    "category": "llm",
                    "title": "Test News",
                    "summary": "Test summary",
                    "source_id": "techcrunch-ai",
                    "source_name": "TechCrunch AI",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://example.com",
                    "published_at": "2026-06-23T08:00:00Z",
                    "first_seen": "2026-06-23",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 5,
                    "score_breakdown": {},
                    "priority_label": "high",
                    "tags": ["AI", "GPT"],
                    "authors": ["Author A"],
                    "has_materials": True,
                    "content_excerpt": "Some excerpt",
                    "external_links": [],
                    "image_candidates": [],
                }
            ],
        }
        mock_paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.selected_json.write_text(json.dumps(selected_data))

        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK
        mat = response["materials_by_item_id"]["llm-001"]
        assert mat["tags"] == ["AI", "GPT"]
        assert mat["authors"] == ["Author A"]
        assert mat["content_excerpt"] == "Some excerpt"
        assert mat["source"] == "selected_items"

    def test_production_page_renders(self, handler):
        """GET /production 能正常渲染"""
        status_code, response = handler.handle_request("GET", "/production")

        assert status_code == HTTPStatus.OK
        assert isinstance(response, str)
        assert "制作台" in response
        assert "static/js/pages/production.js" in response

    def test_detail_materials_from_news_context_json(self, handler, mock_paths):
        """news_context.json 存在时素材能按 item_id 正确合并"""
        selected_data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
            "items": [
                {
                    "id": "llm-001",
                    "cluster_id": "cluster-1",
                    "category": "llm",
                    "title": "Test News Title",
                    "summary": "Test summary",
                    "source_id": "techcrunch-ai",
                    "source_name": "TechCrunch AI",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://example.com",
                    "published_at": "2026-06-23T08:00:00Z",
                    "first_seen": "2026-06-23",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 5,
                    "score_breakdown": {},
                    "priority_label": "high",
                }
            ],
        }
        mock_paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.selected_json.write_text(json.dumps(selected_data))

        # 创建 news_context.json（PPT 项目包中）
        ppt_project_dir = mock_paths.ppt_project_dir
        ppt_project_dir.mkdir(parents=True, exist_ok=True)
        analysis_dir = ppt_project_dir / "analysis"
        analysis_dir.mkdir(parents=True, exist_ok=True)

        # NewsContextItem 使用 item_id 作主键，导出为 "item_id"
        news_context = [
            {
                "item_id": "llm-001",
                "deck_title": "Deck Title",
                "deck_summary": "Deck Summary",
                "tags": ["AI", "GPT-5"],
                "authors": ["Author A", "Author B"],
                "content_excerpt": "Enhanced excerpt from news_context",
                "external_links": ["https://example.com/ref"],
                "image_candidates": [{"url": "https://example.com/img.jpg", "alt": "Image"}],
            }
        ]
        (analysis_dir / "news_context.json").write_text(json.dumps(news_context))

        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK
        assert response["selected_exists"] is True

        mat = response["materials_by_item_id"].get("llm-001")
        assert mat is not None, "应能通过 llm-001 找到素材"

        # 展示字段应来自 selected.items
        assert mat["title"] == "Test News Title"
        assert mat["source_name"] == "TechCrunch AI"
        assert mat["url"] == "https://example.com"

        # 增强字段应来自 news_context.json
        assert mat["tags"] == ["AI", "GPT-5"]
        assert mat["authors"] == ["Author A", "Author B"]
        assert mat["content_excerpt"] == "Enhanced excerpt from news_context"
        assert mat["external_links"] == ["https://example.com/ref"]
        assert mat["has_materials"] is True
        assert mat["source"] == "news_context"

    def test_detail_materials_partial_context_coverage(self, handler, mock_paths):
        """Fix 3+7: news_context 只覆盖部分条目时，未覆盖条目应获得 selected items 回退"""
        from news_from_ai.serve.api_validation import check_production_detail_response

        selected_data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
            "items": [
                {
                    "id": "item-a",
                    "cluster_id": "cluster-a",
                    "category": "llm",
                    "title": "Item A",
                    "summary": "Summary A",
                    "source_id": "src-a",
                    "source_name": "Source A",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://example.com/a",
                    "published_at": "2026-06-23T08:00:00Z",
                    "first_seen": "2026-06-23",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 5,
                    "score_breakdown": {},
                    "priority_label": "high",
                    "tags": ["tag-a"],
                    "authors": ["author-a"],
                    "has_materials": True,
                    "content_excerpt": "Excerpt A",
                    "external_links": [],
                    "image_candidates": [],
                },
                {
                    "id": "item-b",
                    "cluster_id": "cluster-b",
                    "category": "ai-application",
                    "title": "Item B",
                    "summary": "Summary B",
                    "source_id": "src-b",
                    "source_name": "Source B",
                    "source_type": "rss",
                    "source_tier": "supplementary",
                    "url": "https://example.com/b",
                    "published_at": "2026-06-23T08:00:00Z",
                    "first_seen": "2026-06-23",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 4,
                    "score_breakdown": {},
                    "priority_label": "medium",
                    "tags": ["tag-b"],
                    "authors": [],
                    "has_materials": True,
                    "content_excerpt": None,
                    "external_links": ["https://example.com/b/ref"],
                    "image_candidates": [],
                },
                {
                    "id": "item-c",
                    "cluster_id": "cluster-c",
                    "category": "open-source",
                    "title": "Item C",
                    "summary": "Summary C",
                    "source_id": "src-c",
                    "source_name": "Source C",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://example.com/c",
                    "published_at": "2026-06-23T08:00:00Z",
                    "first_seen": "2026-06-23",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 3,
                    "score_breakdown": {},
                    "priority_label": "medium",
                    "tags": None,  # Test None → [] coercion
                    "authors": None,
                    "has_materials": False,
                    "content_excerpt": None,
                    "external_links": None,
                    "image_candidates": None,
                },
            ],
        }
        mock_paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.selected_json.write_text(json.dumps(selected_data))

        # Create ppt_project_dir with news_context.json covering ONLY item-a
        analysis_dir = mock_paths.ppt_project_dir / "analysis"
        analysis_dir.mkdir(parents=True, exist_ok=True)
        news_context = [
            {
                "item_id": "item-a",
                "deck_title": "Item A Enhanced",
                "deck_summary": "Enhanced Summary A",
                "tags": ["enhanced-tag"],
                "authors": ["enhanced-author"],
                "content_excerpt": "Enhanced content from context",
                "external_links": ["https://enhanced.com"],
                "image_candidates": [{"url": "https://enhanced.com/img.jpg"}],
            }
        ]
        (analysis_dir / "news_context.json").write_text(json.dumps(news_context))

        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK

        # item-a should come from news_context
        mat_a = response["materials_by_item_id"].get("item-a")
        assert mat_a is not None
        assert mat_a["source"] == "news_context"
        assert mat_a["tags"] == ["enhanced-tag"]

        # item-b should have fallback from selected items
        mat_b = response["materials_by_item_id"].get("item-b")
        assert mat_b is not None, "item-b 应有回退素材"
        assert mat_b["source"] == "selected_items"
        assert mat_b["tags"] == ["tag-b"]
        assert mat_b["external_links"] == ["https://example.com/b/ref"]

        # item-c should have fallback with None→[] coercion
        mat_c = response["materials_by_item_id"].get("item-c")
        assert mat_c is not None, "item-c 应有回退素材"
        assert mat_c["source"] == "selected_items"
        assert mat_c["tags"] == [], f"tags should be [], got {mat_c['tags']}"
        assert mat_c["authors"] == []
        assert mat_c["external_links"] == []
        assert mat_c["image_candidates"] == []
        assert mat_c["content_excerpt"] is None

        # Validate API response structure
        violations = check_production_detail_response(response)
        assert violations == [], f"Unexpected violations: {violations}"

    def test_detail_handles_non_dict_selected_data(self, handler, mock_paths):
        """selected.json 根节点为列表等非 dict 时优雅降级"""
        mock_paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.selected_json.write_text(json.dumps(["not", "a", "dict"]))

        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK
        assert response["selected_exists"] is False
        assert len(response["items"]) == 0
        assert response["materials_by_item_id"] == {}

    def test_detail_handles_non_list_items(self, handler, mock_paths):
        """selected.json 的 items 字段为非 list 时优雅降级（v0.12 视为数据损坏）"""
        selected_data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
            "items": "not a list",
        }
        mock_paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.selected_json.write_text(json.dumps(selected_data))

        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK
        assert response["selected_exists"] is False
        assert len(response["items"]) == 0

    def test_detail_handles_non_dict_items_in_list(self, handler, mock_paths):
        """selected.json items 中有非 dict 条目时视为数据损坏（v0.12 严格校验）"""
        selected_data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
            "items": [
                "not a dict",
                42,
                {
                    "id": "item-1",
                    "cluster_id": "cluster-1",
                    "category": "llm",
                    "title": "Test",
                    "summary": "Test",
                    "source_id": "src-1",
                    "source_name": "Source",
                    "source_type": "rss",
                    "source_tier": "core",
                    "url": "https://example.com",
                    "published_at": "2026-06-23T08:00:00Z",
                    "first_seen": "2026-06-23",
                    "repeat_count": 1,
                    "multi_sources": [],
                    "event_status": "new_event",
                    "freshness_status": "fresh",
                    "score": 5,
                    "score_breakdown": {},
                    "priority_label": "high",
                },
            ],
        }
        mock_paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.selected_json.write_text(json.dumps(selected_data))

        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK
        # strict validation: non-dict items cause file to be treated as corrupted
        assert response["selected_exists"] is False
        assert len(response["items"]) == 0
        assert len(response["materials_by_item_id"]) == 0

    def test_detail_handles_selected_json_missing_items_key(self, handler, mock_paths):
        """selected.json 完全缺少 items 键时优雅降级"""
        selected_data = {
            "date": "2026-06-23",
            "selected_at": "2026-06-23T10:00:00Z",
        }
        mock_paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
        mock_paths.selected_json.write_text(json.dumps(selected_data))

        status_code, response = handler.handle_request("GET", "/api/production-detail")

        assert status_code == HTTPStatus.OK
        assert response["selected_exists"] is True
        assert len(response["items"]) == 0
