"""API 请求处理器"""

from __future__ import annotations

import hashlib
import logging
import threading
from datetime import datetime

try:
    from datetime import UTC
except ImportError:
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017
from http import HTTPStatus
from pathlib import Path
from typing import Any

from news_from_ai.models.candidate import CandidateFile
from news_from_ai.ppt.models import NewsContextItem
from news_from_ai.serve.api_validation import (
    check_candidate_response,
    check_production_detail_response,
    check_status_response,
)
from news_from_ai.serve.task_state import task_state_manager

logger = logging.getLogger(__name__)


class APIHandler:
    """API 请求处理器"""

    def __init__(self, config: dict[str, Any], paths: Any, serve_context: Any = None) -> None:
        self.config = config
        self.paths = paths
        self.serve_context = serve_context

    def handle_request(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> tuple[int, dict[str, Any] | str]:
        """处理 HTTP 请求

        Args:
            method: HTTP 方法 GET/POST
            path: 请求路径
            body: 请求体（POST 请求）

        Returns:
            (status_code, response_body)
        """
        try:
            if method == "GET":
                return self._handle_get(path)
            elif method == "POST":
                return self._handle_post(path, body or {})
            elif method == "PUT":
                return self._handle_put(path, body or {})
            else:
                return HTTPStatus.METHOD_NOT_ALLOWED, {"error": "不支持的 HTTP 方法"}
        except Exception as e:
            logger.exception(f"处理请求时发生错误: {e}")
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"服务器内部错误: {str(e)}"}

    def _handle_get(self, path: str) -> tuple[int, dict[str, Any] | str]:
        """处理 GET 请求

        Routes are dispatched via route table first, then fall back to
        legacy if/elif chains for backward compatibility.
        """
        from news_from_ai.serve.router import get_route_handler

        path_base = path.split("?")[0]

        # Check route table first
        from news_from_ai.serve.router import needs_full_path

        handler_name = get_route_handler("GET", path)
        if handler_name:
            handler_method = getattr(self, handler_name, None)
            if handler_method:
                if needs_full_path("GET", path):
                    return handler_method(path)
                return handler_method()

        # v0.14.8: Legacy dispatch for routes not yet migrated
        if path_base == "/api/status":
            return self._get_status()
        elif path_base == "/api/capabilities":
            return self._get_capabilities()
        elif path_base == "/api/candidate":
            return self._get_candidate()
        elif path_base == "/api/ppt-master-status":
            return self._get_ppt_master_status()
        elif path_base == "/api/ppt-agent-progress":
            return self._get_ppt_agent_progress()
        elif path_base == "/api/ppt-agent-log":
            return self._get_ppt_agent_log(path)
        elif path_base == "/api/ppt-master-log":
            return self._get_ppt_master_log(path)
        elif path_base == "/api/ppt-master-progress":
            return self._get_ppt_master_progress()
        elif path_base == "/api/production-detail":
            return self._get_production_detail()
        elif path_base == "/api/production/state":
            return self._get_production_state()
        elif path_base == "/api/production/progress":
            return self._get_production_progress()
        # v0.14.7: Selection API
        elif path_base == "/api/selection/candidates":
            return self._selection_candidates()
        elif path_base == "/api/selection/decisions":
            return self._selection_decisions()
        # v0.14.7: Settings API
        elif path_base == "/api/settings/preferences":
            return self._get_preferences()
        # v0.14.8: Settings config snapshot (read-only, safe)
        elif path_base == "/api/settings/config":
            return self._get_config_snapshot()
        elif path_base == "/":
            return self._get_workbench()
        elif path_base == "/production":
            return self._get_production_page()
        elif path_base == "/presentation":
            return self._get_presentation_page()
        elif path_base == "/settings":
            return self._get_settings_page()
        elif path_base == "/ppt.html":
            return self._get_ppt()
        else:
            return HTTPStatus.NOT_FOUND, {"error": "资源不存在"}

    def _handle_post(self, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any] | str]:
        """处理 POST 请求

        Routes are dispatched via route table first, then fall back to
        legacy if/elif chains for backward compatibility.
        """
        # Check route table first
        from news_from_ai.serve.router import get_route_handler, needs_full_path

        handler_name = get_route_handler("POST", path)
        if handler_name:
            handler_method = getattr(self, handler_name, None)
            if handler_method:
                if needs_full_path("POST", path):
                    return handler_method(path, body)
                return handler_method(body)

        # v0.14.8: Legacy dispatch for routes not yet migrated
        # v0.14.7: Selection API
        if path == "/api/selection/decision":
            return self._save_selection_decision(body)
        elif path == "/api/selection/publish":
            return self._publish_selection(body)
        elif path == "/api/selection/migrate":
            return self._migrate_selection(body)
        # v0.14.7: Settings API
        elif path == "/api/settings/preferences":
            return self._save_preferences(body)
        elif path == "/api/settings/capabilities/test":
            return self._test_capability(body)
        elif path == "/api/settings/config":
            return self._save_config(body)
        elif path == "/api/run-pipeline":
            return self._run_pipeline(body)
        elif path == "/api/run-step":
            return self._run_step(body)
        elif path == "/api/selected":
            return self._save_selected(body)
        elif path == "/api/render-output":
            return self._render_output()
        elif path == "/api/render-audio":
            return self._render_audio(body)
        elif path == "/api/export-ppt-project":
            return self._export_ppt_project(body)
        elif path == "/api/ppt-agent-run":
            return self._ppt_agent_run()
        elif path == "/api/ppt-agent-cancel":
            return self._ppt_agent_cancel()
        elif path == "/api/ppt-master-command":
            return self._ppt_master_command(body)
        elif path == "/api/ppt-master-cancel":
            return self._ppt_master_cancel()
        elif path == "/api/production/items/add":
            return self._production_add_items(body)
        elif path == "/api/production/items/disable":
            return self._production_disable_item(body)
        elif path == "/api/production/items/restore":
            return self._production_restore_item(body)
        elif path == "/api/production/items/reorder":
            return self._production_reorder(body)
        elif path == "/api/production/items/translate":
            return self._production_translate_item(body)
        elif path == "/api/production/items/save-script":
            return self._production_save_script(body)
        elif path == "/api/production/items/generate-script":
            return self._production_generate_script(body)
        elif path == "/api/production/items/confirm":
            return self._production_confirm_item(body)
        elif path == "/api/production/generate-final-script":
            return self._production_generate_final_script(body)
        elif path == "/api/production/generate-ppt-outline":
            return self._production_generate_ppt_outline(body)
        elif path == "/api/production/save-ppt-outline":
            return self._production_save_ppt_outline(body)
        elif path == "/api/production/confirm-ppt-outline":
            return self._production_confirm_ppt_outline(body)
        elif path == "/api/production/regenerate-image-prompts":
            return self._production_regenerate_image_prompts(body)
        else:
            return HTTPStatus.NOT_FOUND, {"error": "资源不存在"}

    def _handle_put(self, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any] | str]:
        """处理 PUT 请求 — 通过路由表分发。"""
        from news_from_ai.serve.router import get_route_handler

        handler_name = get_route_handler("PUT", path)
        if handler_name:
            handler_method = getattr(self, handler_name, None)
            if handler_method:
                from news_from_ai.serve.router import needs_full_path
                if needs_full_path("PUT", path):
                    return handler_method(path, body)
                return handler_method(body)

        return HTTPStatus.METHOD_NOT_ALLOWED, {"error": "PUT 方法仅支持已注册的路由"}

    def _get_status(self) -> tuple[int, dict[str, Any]]:
        """GET /api/status - 获取当前状态"""
        # 检查产物存在状态
        artifacts = {
            "raw_json": self.paths.raw_json.exists(),
            "candidate_json": self.paths.candidate_json.exists(),
            "localized_candidate_json": self.paths.localized_candidate_json.exists(),
            "selected_json": self.paths.selected_json.exists(),
            "ppt_html": self.paths.ppt_html.exists(),
            "script_parts_json": self.paths.script_parts_json.exists(),
            "audio_manifest_json": self.paths.audio_manifest_json.exists(),
            "audio_mp3": self.paths.audio_mp3.exists(),
            "ppt_project_dir": self.paths.ppt_project_dir.exists(),
            # v0.14.7
            "review_decisions_json": self.paths.review_decisions_json.exists(),
        }

        # 获取任务状态
        task_status = task_state_manager.get_status()

        response = {
            "artifacts": artifacts,
            **task_status,
        }

        violations = check_status_response(response)
        if violations:
            logger.error("/api/status response structure violation: %s", violations)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {
                "error": f"response structure violation: {violations}",
            }

        return HTTPStatus.OK, response

    def _get_ppt_master_status(self) -> tuple[int, dict[str, Any]]:
        from news_from_ai.ppt.ppt_master import (
            check_ppt_master_status,
            get_project_path,
            resolve_ppt_master_root,
            status_display_name,
        )

        try:
            ppt_master_root, root_exists, trailing_space_warning = resolve_ppt_master_root(
                self.config
            )
        except FileNotFoundError:
            ppt_master_root = None
            root_exists = False
            trailing_space_warning = None

        # Use date from selected.json if available, so status check looks in the
        # same projects dir that export_ppt_project uses (P1 consistency fix).
        from news_from_ai.storage.json_io import read_json

        try:
            sel = read_json(self.paths.selected_json)
            if not isinstance(sel, dict):
                sel = {}
            check_date = sel.get("date", self.paths.date)
        except (FileNotFoundError, ValueError):
            check_date = self.paths.date

        if ppt_master_root:
            project_path = str(get_project_path(ppt_master_root, check_date))
        else:
            project_path = None

        if ppt_master_root and root_exists:
            status_code, latest_pptx = check_ppt_master_status(
                ppt_master_root, get_project_path(ppt_master_root, check_date)
            )
            label = status_display_name(status_code)
        else:
            status_code = "missing_ppt_master"
            label = (
                "未配置 ppt-master 根目录" if ppt_master_root is None else "ppt-master 根目录不存在"
            )
            latest_pptx = None

        return HTTPStatus.OK, {
            "status": status_code,
            "label": label,
            "ppt_master_root": str(ppt_master_root) if ppt_master_root else None,
            "root_exists": root_exists,
            "project_path": project_path,
            "latest_pptx": latest_pptx,
            "trailing_space_warning": trailing_space_warning,
        }

    def _get_capabilities(self) -> tuple[int, dict[str, Any]]:
        """GET /api/capabilities - 获取环境能力状态"""
        import os

        capabilities = {}
        readiness = {}

        # LLM capability
        llm_config = self.config.get("llm", {})
        api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
        llm_key = os.environ.get(api_key_env)

        if llm_key:
            capabilities["llm"] = {
                "status": "configured",
                "credential_present": True,
                "label": "LLM 已配置",
                "description": "可以进行翻译、稿件生成、PPT 大纲生成",
            }
        else:
            capabilities["llm"] = {
                "status": "unconfigured",
                "credential_present": False,
                "label": "LLM 未配置",
                "description": "缺少 API Key，本地化、稿件生成、PPT 大纲生成不可用",
            }

        # TTS capability (can reuse LLM key)
        tts_config = self.config.get("tts", {})
        tts_enabled = tts_config.get("enabled", True)  # Default to True for backward compatibility
        tts_key_env = tts_config.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY")
        tts_key = os.environ.get(tts_key_env)

        if not tts_key:
            # Try LLM key as fallback
            tts_key = os.environ.get(api_key_env)

        if not tts_enabled:
            capabilities["tts"] = {
                "status": "unconfigured",
                "credential_present": False,
                "label": "TTS 已禁用",
                "description": "TTS 在配置中已禁用 (tts.enabled: false)",
            }
        elif tts_key:
            capabilities["tts"] = {
                "status": "configured",
                "credential_present": True,
                "label": "TTS 已配置",
                "description": "可以生成音频播报",
            }
        else:
            capabilities["tts"] = {
                "status": "unconfigured",
                "credential_present": False,
                "label": "TTS 未配置",
                "description": "缺少 API Key，音频生成不可用",
            }

        # ppt-master capability
        ppt_master_config = self.config.get("ppt_master", {})
        # Default to True for backward compatibility
        ppt_master_enabled = ppt_master_config.get("enabled", True)
        ppt_master_root = ppt_master_config.get("root")
        if not ppt_master_enabled:
            capabilities["ppt_master"] = {
                "status": "unconfigured",
                "path_exists": False,
                "label": "ppt-master 已禁用",
                "description": "ppt-master 在配置中已禁用 (ppt_master.enabled: false)",
            }
        elif ppt_master_root:
            from pathlib import Path

            root_path = Path(ppt_master_root)
            if root_path.exists():
                capabilities["ppt_master"] = {
                    "status": "configured",
                    "path_exists": True,
                    "label": "ppt-master 已配置",
                    "description": "可以导出 PPT 项目和使用 Agent",
                }
            else:
                capabilities["ppt_master"] = {
                    "status": "misconfigured",
                    "path_exists": False,
                    "label": "ppt-master 路径不存在",
                    "description": "配置的路径不存在，请检查 ppt_master.root 设置",
                }
        else:
            capabilities["ppt_master"] = {
                "status": "unconfigured",
                "path_exists": False,
                "label": "ppt-master 未配置",
                "description": "未配置 ppt-master 根目录，PPT 项目导出和 Agent 不可用",
            }

        # Claude CLI capability
        import shutil

        agent_config = self.config.get("agent_runner", {})
        # Default to False - must be explicitly enabled
        agent_enabled = agent_config.get("enabled", False)
        claude_cmd = agent_config.get("command", "claude")

        if not agent_enabled:
            capabilities["claude_cli"] = {
                "status": "unavailable",
                "command_available": False,
                "label": "Agent Runner 已禁用",
                "description": "Agent Runner 在配置中已禁用 (agent_runner.enabled: false)",
            }
        elif shutil.which(claude_cmd):
            capabilities["claude_cli"] = {
                "status": "configured",
                "command_available": True,
                "label": "Claude CLI 可用",
                "description": "可以运行 Agent 生成 PPT",
            }
        else:
            capabilities["claude_cli"] = {
                "status": "unavailable",
                "command_available": False,
                "label": "Claude CLI 不可用",
                "description": "未找到命令，请检查 agent_runner.command 设置",
            }

        # Readiness: flow-level checks (not environment-level)
        # These depend on the current date's data state
        if self.paths.selected_json.exists():
            readiness["has_selection"] = {
                "status": "ready",
                "label": "已选择新闻",
            }
        else:
            readiness["has_selection"] = {
                "status": "not_ready",
                "label": "未选择新闻",
            }

        if self.paths.script_parts_json.exists():
            readiness["has_script"] = {
                "status": "ready",
                "label": "已生成播报稿",
            }
        else:
            readiness["has_script"] = {
                "status": "not_ready",
                "label": "未生成播报稿",
            }

        return HTTPStatus.OK, {
            "capabilities": capabilities,
            "readiness": readiness,
        }

    def _get_candidate(self) -> tuple[int, dict[str, Any]]:
        """GET /api/candidate - 获取候选数据"""
        # 优先读取 localized_candidate.json
        if self.paths.localized_candidate_json.exists():
            from news_from_ai.storage.json_io import read_json

            data = read_json(self.paths.localized_candidate_json)
        elif self.paths.candidate_json.exists():
            from news_from_ai.storage.json_io import read_json

            data = read_json(self.paths.candidate_json)
        else:
            return HTTPStatus.NOT_FOUND, {"error": "候选数据不存在，请先运行采集和整理流程"}

        violations = check_candidate_response(data)
        if violations:
            logger.error("/api/candidate response structure violation: %s", violations)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {
                "error": f"response structure violation: {violations}",
            }

        # Deep validation：用 CandidateFile.from_dict() 校验嵌套的 items 结构
        # 确保 categories 下每个 CandidateItem 都通过类型检查
        try:
            CandidateFile.from_dict(data)
        except (TypeError, ValueError) as e:
            logger.error("/api/candidate nested item validation failed: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {
                "error": f"nested item validation failed: {e}",
            }

        return HTTPStatus.OK, data

    def _run_pipeline(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/run-pipeline - 触发完整流程"""
        # 非阻塞获取写任务锁，失败则返回 409
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        # 重置 should_stop 标志（在启动新任务前，而非任务内部）
        task_state_manager.reset_should_stop()

        try:
            force_collect = body.get("force_collect", False)
            force_curate = body.get("force_curate", False)
            force_localize = body.get("force_localize", False)

            import threading

            from news_from_ai.serve.server import run_pipeline_task

            task_state_manager.update(
                status="running",
                task_type="pipeline",
                message="开始执行完整流程",
            )

            thread = threading.Thread(
                target=run_pipeline_task,
                args=(self.config, self.paths, force_collect, force_curate, force_localize),
                daemon=True,
            )
            task_state_manager.set_background_thread(thread)
            thread.start()
        except Exception:
            task_state_manager.release_write_lock()
            raise

        return HTTPStatus.OK, task_state_manager.get_status()

    def _run_step(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/run-step - 执行单步"""
        # 非阻塞获取写任务锁，失败则返回 409
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        # 重置 should_stop 标志（在启动新任务前，而非任务内部）
        task_state_manager.reset_should_stop()

        step = body.get("step")
        force = body.get("force", False)

        if step not in ["collect", "curate", "localize"]:
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "无效的步骤，必须是 collect/curate/localize"}

        # 依赖检查
        if step == "curate" and not self.paths.raw_json.exists():
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "缺少 raw.json，请先运行采集"}
        if step == "localize" and not self.paths.candidate_json.exists():
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "缺少 candidate.json，请先运行整理"}

        try:
            # 启动后台任务（锁已由本方法获取，线程负责释放）
            import threading

            from news_from_ai.serve.server import run_step_task

            task_state_manager.update(
                status="running",
                task_type="run-step",
                step=step,
                message=f"开始执行 {step}",
            )

            thread = threading.Thread(
                target=run_step_task,
                args=(self.config, self.paths, step, force),
                daemon=True,
            )
            task_state_manager.set_background_thread(thread)
            thread.start()
        except Exception:
            task_state_manager.release_write_lock()
            raise

        return HTTPStatus.OK, task_state_manager.get_status()

    def _save_selected(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/selected - 保存选择（短写任务，同步执行）"""
        # 非阻塞获取写任务锁，失败则返回 409
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        try:
            item_ids = body.get("items", [])

            if not item_ids:
                return HTTPStatus.BAD_REQUEST, {"error": "选择不能为空"}

            # 获取当前候选数据
            if self.paths.localized_candidate_json.exists():
                from news_from_ai.storage.json_io import read_json

                candidate_data = read_json(self.paths.localized_candidate_json)
            elif self.paths.candidate_json.exists():
                from news_from_ai.storage.json_io import read_json

                candidate_data = read_json(self.paths.candidate_json)
            else:
                return HTTPStatus.BAD_REQUEST, {"error": "候选数据不存在"}

            # 构建 item id 到 item 的映射
            from news_from_ai.models.candidate import CandidateFile

            candidate = CandidateFile.from_dict(candidate_data)

            id_to_item = {}
            for category in candidate.categories.values():
                for item in category.items:
                    id_to_item[item.id] = item

            # 校验 item ids
            selected_items = []
            seen_ids = set()
            for item_id in item_ids:
                if item_id not in id_to_item:
                    return HTTPStatus.BAD_REQUEST, {"error": f"无效的 item id: {item_id}"}
                if item_id not in seen_ids:
                    selected_items.append(id_to_item[item_id])
                    seen_ids.add(item_id)

            # 写入 selected.json
            from news_from_ai.models.selected import SelectedFile
            from news_from_ai.storage.json_io import write_json_atomic

            self.paths.ensure_output_dir()
            selected_at = (
                datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            )
            selected_file = SelectedFile(
                date=self.paths.date,
                selected_at=selected_at,
                items=selected_items,
            )
            write_json_atomic(self.paths.selected_json, selected_file.to_dict())

            logger.info(f"已保存选择: {self.paths.selected_json} ({len(selected_items)} 条)")

            # 自动从 selected.json 初始化 production_state.json
            from news_from_ai.production.state import initialize_from_selected

            initialize_from_selected(self.paths, selected_file.to_dict())

            return HTTPStatus.OK, {
                "message": "选择已保存，可以点击生成播报",
                "count": len(selected_items),
                "redirect_url": "/production",
            }
        finally:
            task_state_manager.release_write_lock()

    # ── v0.14.7 Selection API ─────────────────────────────────────────────────

    def _selection_candidates(self) -> tuple[int, dict[str, Any]]:
        """GET /api/selection/candidates - 获取候选新闻（含兴趣匹配）"""
        try:
            svc = self._get_selection_service()
            result = svc.list_candidates()
            if result.get("status") == "not_found":
                return HTTPStatus.NOT_FOUND, {"error": "候选数据不存在"}
            return HTTPStatus.OK, result
        except Exception as e:
            logger.exception("获取候选新闻失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}

    def _selection_decisions(self) -> tuple[int, dict[str, Any]]:
        """GET /api/selection/decisions - 获取已有决定"""
        try:
            svc = self._get_selection_service()
            decisions = svc.list_decisions()
            if decisions is None:
                return HTTPStatus.OK, {"items": [], "date": self.paths.date}
            return HTTPStatus.OK, decisions.to_dict()
        except Exception as e:
            logger.exception("获取决定失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}

    def _save_selection_decision(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/selection/decision - 保存决定"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            item_id = body.get("item_id", "")
            decision = body.get("decision", "")
            reason = body.get("reason", "")
            tags_feedback = body.get("tags_feedback")

            if not item_id:
                return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}
            if not decision:
                return HTTPStatus.BAD_REQUEST, {"error": "decision 不能为空"}

            valid_decisions = {"added", "not_interested", "later", "skipped"}
            if decision not in valid_decisions:
                return HTTPStatus.BAD_REQUEST, {"error": f"无效的决定: {decision}"}

            if tags_feedback is not None and not isinstance(tags_feedback, list):
                return HTTPStatus.BAD_REQUEST, {"error": "tags_feedback 必须是列表"}

            svc = self._get_selection_service()
            result = svc.save_decision(
                item_id=item_id,
                decision=decision,
                reason=reason,
                tags_feedback=tags_feedback,
            )

            if result.get("status") == "error":
                return HTTPStatus.BAD_REQUEST, {"error": result["error"]}
            if result.get("status") == "conflict":
                return HTTPStatus.CONFLICT, {"error": result["error"]}

            return HTTPStatus.OK, result
        except Exception as e:
            logger.exception("保存决定失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
        finally:
            task_state_manager.release_write_lock()

    def _publish_selection(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/selection/publish - 发布选择到 selected.json"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            svc = self._get_selection_service()
            result = svc.publish_selection()
            if result.get("status") == "error":
                return HTTPStatus.BAD_REQUEST, {"error": result["error"]}

            # Initialize production state from new selection
            if result.get("count", 0) > 0:
                from news_from_ai.storage.json_io import read_json

                try:
                    selected = read_json(self.paths.selected_json)
                    from news_from_ai.production.state import initialize_from_selected

                    initialize_from_selected(self.paths, selected)
                except Exception:
                    logger.warning("初始化 production_state 失败", exc_info=True)

            return HTTPStatus.OK, result
        except Exception as e:
            logger.exception("发布选择失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
        finally:
            task_state_manager.release_write_lock()

    def _migrate_selection(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/selection/migrate - 迁移旧版本选择"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            svc = self._get_selection_service()
            result = svc.migrate_legacy_selection()
            if result.get("status") == "error":
                return HTTPStatus.BAD_REQUEST, {"error": result["error"]}
            return HTTPStatus.OK, result
        except Exception as e:
            logger.exception("迁移选择失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
        finally:
            task_state_manager.release_write_lock()

    def _get_selection_service(self) -> Any:
        """Get SelectionService instance."""
        from news_from_ai.features.selection.service import SelectionService

        return SelectionService(paths=self.paths, config=self.config)

    # ── v0.14.7 Settings API ──────────────────────────────────────────────────

    def _get_preferences(self) -> tuple[int, dict[str, Any]]:
        """GET /api/settings/preferences - 获取用户偏好"""
        try:
            from news_from_ai.features.settings.service import (
                load_script_preferences,
                load_user_preferences,
            )

            prefs = load_user_preferences(self.paths.root)
            script_gen = load_script_preferences(self.paths.root)

            # Build response (no API keys or paths returned)
            return HTTPStatus.OK, {
                "preferences": {
                    "interest_weights": prefs.get("interest_weights", {}),
                    "blocked_tags": prefs.get("blocked_tags", []),
                    "script_generation": script_gen,
                },
            }
        except Exception as e:
            logger.exception("获取偏好失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}

    def _get_config_snapshot(self) -> tuple[int, dict[str, Any]]:
        """GET /api/settings/config - 获取非敏感的配置快照

        安全返回当前配置状态（不含 API Key、绝对路径、完整命令路径）。
        """
        import os

        try:
            config = self.config

            # LLM - safe fields only
            llm = config.get("llm", {})
            llm_safe = {
                "base_url": llm.get("base_url", ""),
                "model": llm.get("model", ""),
                "configured": bool(
                    os.environ.get(llm.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY"), "")
                ),
            }

            # TTS - safe fields only
            tts = config.get("tts", {})
            tts_safe = {
                "enabled": bool(tts.get("enabled", True)),
                "provider": tts.get("provider", "siliconflow"),
                "model": tts.get("model", "FunAudioLLM/CosyVoice2-0.5B"),
                "voice": tts.get("voice", "alex"),
                "configured": bool(
                    os.environ.get(tts.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY"), "")
                    or os.environ.get(llm.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY"), "")
                ),
            }

            # Agent - safe fields only
            agent = config.get("agent_runner", {})
            agent_safe = {
                "enabled": bool(agent.get("enabled", False)),
                "configured": bool(agent.get("command", "")) and bool(agent.get("enabled", False)),
            }

            # ppt_master - safe fields only
            ppt = config.get("ppt_master", {})
            ppt_safe = {
                "enabled": bool(ppt.get("enabled", True)),
                "configured": bool(ppt.get("root", "")),
            }

            # News sources - read-only list from config
            sources: list[dict[str, Any]] = []
            acquisition = config.get("acquisition", {})
            if isinstance(acquisition, dict):
                rss = acquisition.get("rss", {})
                if isinstance(rss, dict):
                    raw_sources = rss.get("feeds", [])
                    if isinstance(raw_sources, list):
                        for src in raw_sources:
                            if isinstance(src, dict):
                                sources.append(
                                    {
                                        "name": src.get("name", ""),
                                        "type": src.get("type", "rss"),
                                        "enabled": bool(src.get("enabled", True)),
                                    }
                                )
            if not sources:
                raw_sources = config.get("rss", {}).get("sources", [])
                if isinstance(raw_sources, list):
                    for src in raw_sources:
                        if isinstance(src, dict):
                            sources.append(
                                {
                                    "name": src.get("name", ""),
                                    "type": src.get("type", "rss"),
                                    "enabled": bool(src.get("enabled", True)),
                                }
                            )

            return HTTPStatus.OK, {
                "llm": llm_safe,
                "tts": tts_safe,
                "agent": agent_safe,
                "ppt_master": ppt_safe,
                "sources": sources,
            }
        except Exception as e:
            logger.exception("获取配置快照失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}

    def _save_preferences(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/settings/preferences - 保存用户偏好"""
        try:
            from news_from_ai.features.settings.service import save_user_preferences

            preferences = body.get("preferences", body)
            if not isinstance(preferences, dict):
                return HTTPStatus.BAD_REQUEST, {"error": "preferences 必须是对象"}

            save_user_preferences(self.paths.root, preferences)
            return HTTPStatus.OK, {"message": "偏好已保存"}
        except ValueError as e:
            return HTTPStatus.BAD_REQUEST, {"error": str(e)}
        except Exception as e:
            logger.exception("保存偏好失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}

    def _save_config(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/settings/config - 保存配置到 config.local.yaml

        Only saves whitelisted top-level keys. API keys are NOT saved.
        """
        try:
            from news_from_ai.features.settings.service import save_config_local

            if not isinstance(body, dict):
                return HTTPStatus.BAD_REQUEST, {"error": "请求体必须是对象"}

            ok = save_config_local(self.paths.root, body)
            if ok:
                return HTTPStatus.OK, {"message": "配置已保存"}
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "保存配置失败"}
        except Exception as e:
            logger.exception("保存配置失败: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}

    # ── v0.14.7 Capability Test API ──────────────────────────────────────────

    def _test_capability(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/settings/capabilities/test - 测试能力连接"""
        cap_type = body.get("type", "")
        if not cap_type:
            return HTTPStatus.BAD_REQUEST, {"error": "type 不能为空"}

        if cap_type == "llm":
            return self._test_llm(body)
        elif cap_type == "tts":
            return self._test_tts(body)
        else:
            return HTTPStatus.BAD_REQUEST, {"error": f"不支持的能力类型: {cap_type}"}

    def _test_llm(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """测试 LLM 连接（临时使用提交的密钥）"""
        import os

        api_key = body.get("api_key")
        if not api_key:
            llm_config = self.config.get("llm", {})
            api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
            api_key = os.environ.get(api_key_env)

        base_url = body.get("base_url", self.config.get("llm", {}).get("base_url", ""))
        model = body.get("model", self.config.get("llm", {}).get("model", ""))

        if not api_key:
            return HTTPStatus.OK, {
                "status": "unconfigured",
                "message": "未提供 API Key",
                "detail": None,
            }

        # Simple connectivity test - try to list models
        import urllib.error
        import urllib.request

        try:
            req = urllib.request.Request(
                f"{base_url.rstrip('/')}/models",
                headers={"Authorization": f"Bearer {api_key}"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    return HTTPStatus.OK, {
                        "status": "ok",
                        "message": f"连接成功（{base_url}）",
                        "detail": {"provider": base_url, "model": model},
                    }
                return HTTPStatus.OK, {
                    "status": "error",
                    "message": f"连接失败: HTTP {resp.status}",
                    "detail": None,
                }
        except urllib.error.URLError as e:
            return HTTPStatus.OK, {
                "status": "error",
                "message": f"连接失败: {e.reason}",
                "detail": None,
            }
        except Exception as e:
            return HTTPStatus.OK, {
                "status": "error",
                "message": f"连接失败: {e}",
                "detail": None,
            }

    def _test_tts(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """测试 TTS 连接（临时使用提交的密钥，真实调用 TTS 服务 API）"""
        import os

        api_key = body.get("api_key")
        if not api_key:
            tts_config = self.config.get("tts", {})
            tts_key_env = tts_config.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY")
            api_key = os.environ.get(tts_key_env)
        if not api_key:
            # Try LLM key as fallback
            llm_config = self.config.get("llm", {})
            api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
            api_key = os.environ.get(api_key_env)

        if not api_key:
            return HTTPStatus.OK, {
                "status": "unconfigured",
                "message": "未提供 API Key",
                "detail": None,
            }

        base_url = body.get("base_url", self.config.get("tts", {}).get("base_url", ""))
        if not base_url:
            # Fallback to LLM base URL for providers that share the same endpoint
            base_url = body.get("base_url", self.config.get("llm", {}).get("base_url", ""))

        # Real connectivity test — try listing models (most TTS providers support this)
        import urllib.error
        import urllib.request

        try:
            test_url = f"{base_url.rstrip('/')}/models"
            req = urllib.request.Request(
                test_url,
                headers={"Authorization": f"Bearer {api_key}"},
                method="GET",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    return HTTPStatus.OK, {
                        "status": "ok",
                        "message": f"TTS 连接成功（{base_url}）",
                        "detail": {"provider": base_url},
                    }
                return HTTPStatus.OK, {
                    "status": "error",
                    "message": f"TTS 连接失败: HTTP {resp.status}",
                    "detail": None,
                }
        except urllib.error.URLError as e:
            return HTTPStatus.OK, {
                "status": "error",
                "message": f"TTS 连接失败: {e.reason}",
                "detail": None,
            }
        except Exception as e:
            return HTTPStatus.OK, {
                "status": "error",
                "message": f"TTS 连接失败: {e}",
                "detail": None,
            }

    def _render_output(self) -> tuple[int, dict[str, Any]]:
        """POST /api/render-output - 生成 PPT 和文稿"""
        # 非阻塞获取写任务锁，失败则返回 409
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        # 重置 should_stop 标志（在启动新任务前，而非任务内部）
        task_state_manager.reset_should_stop()

        # 检查 selected.json 是否存在
        if not self.paths.selected_json.exists():
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "缺少 selected.json，请先保存选择"}

        try:
            # 启动后台任务（锁已由本方法获取，线程负责释放）
            import threading

            from news_from_ai.serve.server import render_output_task

            task_state_manager.update(
                status="running",
                task_type="render-output",
                step="render-output",
                message="开始生成播报",
            )

            thread = threading.Thread(
                target=render_output_task,
                args=(self.config, self.paths),
                daemon=True,
            )
            task_state_manager.set_background_thread(thread)
            thread.start()
        except Exception:
            task_state_manager.release_write_lock()
            raise

        return HTTPStatus.OK, task_state_manager.get_status()

    def _render_audio(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/render-audio - 生成音频播报"""
        # 非阻塞获取写任务锁，失败则返回 409
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        # 检查 script_parts.json 是否存在
        if not self.paths.script_parts_json.exists():
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "缺少 script_parts.json，请先生成播报文稿"}

        try:
            # 启动后台任务（锁已由本方法获取，线程负责释放）
            import threading

            from news_from_ai.serve.server import render_audio_task

            force = body.get("force", False)

            task_state_manager.update(
                status="running",
                task_type="render-audio",
                step="render-audio",
                message="开始生成音频",
            )

            thread = threading.Thread(
                target=render_audio_task,
                args=(self.config, self.paths, force),
                daemon=True,
            )
            task_state_manager.set_background_thread(thread)
            thread.start()
        except Exception:
            task_state_manager.release_write_lock()
            raise

        return HTTPStatus.OK, task_state_manager.get_status()

    def _export_ppt_project(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/export-ppt-project - 导出 PPT 项目包"""
        # 非阻塞获取写任务锁，失败则返回 409
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        # 检查 selected.json 是否存在
        if not self.paths.selected_json.exists():
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "缺少 selected.json，请先保存选择"}

        # 重置 should_stop 标志（在启动新任务前，而非任务内部）
        task_state_manager.reset_should_stop()

        try:
            # 启动后台任务（锁已由本方法获取，线程负责释放）
            import threading

            from news_from_ai.serve.server import export_ppt_project_task

            project_root = body.get("project_root")

            task_state_manager.update(
                status="running",
                task_type="export-ppt-project",
                step="export-ppt-project",
                message="正在导出 PPT 项目包",
            )

            thread = threading.Thread(
                target=export_ppt_project_task,
                args=(self.config, self.paths, project_root),
                daemon=True,
            )
            task_state_manager.set_background_thread(thread)
            thread.start()
        except Exception:
            task_state_manager.release_write_lock()
            raise

        return HTTPStatus.OK, task_state_manager.get_status()

    def _ppt_agent_run(self) -> tuple[int, dict[str, Any]]:
        """POST /api/ppt-agent-run - 启动 Claude Agent 生成 PPT"""
        from news_from_ai.agent_runner.models import AgentState
        from news_from_ai.serve.agent_state import agent_runner_manager

        # 检查是否有其他任务正在运行
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        # 检查 Agent 是否已在运行
        if agent_runner_manager.is_agent_running:
            task_state_manager.release_write_lock()
            return HTTPStatus.CONFLICT, {"error": "Agent 已在运行中"}

        # 检查 Agent Runner 是否启用
        runner_cfg = self.config.get("agent_runner", {}) or {}
        if not runner_cfg.get("enabled", True):
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {
                "error": "Agent Runner 未启用，请在 config.yaml 中设置 agent_runner.enabled: true",
            }

        # 解析 ppt-master root
        from news_from_ai.ppt.ppt_master import get_project_path, resolve_ppt_master_root

        try:
            ppt_master_root, root_exists, _warning = resolve_ppt_master_root(self.config)
        except FileNotFoundError as e:
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": str(e)}

        if not root_exists:
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "ppt-master 根目录不存在"}

        # 获取项目路径
        from news_from_ai.storage.json_io import read_json

        try:
            sel = read_json(self.paths.selected_json)
            date_str = sel.get("date", self.paths.date)
        except (FileNotFoundError, ValueError):
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "缺少 selected.json，请先保存选择"}

        project_path = get_project_path(ppt_master_root, date_str)

        if not project_path.exists():
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {
                "error": f"PPT 项目包不存在: {project_path}\n请先导出 PPT 项目包。"
            }

        # 检查 prompt 文件
        prompt_path = project_path / "ppt_master_prompt.md"
        if not prompt_path.exists():
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {
                "error": f"缺少 Agent 提示词文件: {prompt_path}\n请先导出 PPT 项目包。"
            }

        # 启动 Agent，传入释放锁的回调
        log_dir = Path.cwd() / "logs"
        try:
            result = agent_runner_manager.start_agent(
                config=self.config,
                project_path=project_path,
                ppt_master_root=ppt_master_root,
                log_dir=log_dir,
                on_complete=task_state_manager.release_write_lock,
            )
        except Exception:
            task_state_manager.release_write_lock()
            raise

        if result.state != AgentState.RUNNING:
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, result.to_dict()

        return HTTPStatus.OK, result.to_dict()

    def _ppt_agent_cancel(self) -> tuple[int, dict[str, Any]]:
        """POST /api/ppt-agent-cancel - 取消 Agent 运行"""
        from news_from_ai.serve.agent_state import agent_runner_manager

        cancelled = agent_runner_manager.cancel_agent()
        if cancelled:
            return HTTPStatus.OK, {"message": "已发送取消请求"}
        return HTTPStatus.BAD_REQUEST, {"error": "Agent 未在运行中"}

    def _get_ppt_agent_progress(self) -> tuple[int, dict[str, Any]]:
        """GET /api/ppt-agent-progress - 获取 Agent 运行进度"""
        from news_from_ai.serve.agent_state import agent_runner_manager

        progress = agent_runner_manager.get_agent_progress()
        return HTTPStatus.OK, progress

    def _get_ppt_agent_log(self, path: str) -> tuple[int, dict[str, Any]]:
        """GET /api/ppt-agent-log?lines=200 - 获取 Agent 日志尾部"""
        from urllib.parse import parse_qs, urlparse

        from news_from_ai.serve.agent_state import agent_runner_manager

        # 解析查询参数
        parsed = urlparse(path)
        params = parse_qs(parsed.query)
        try:
            lines = max(1, min(5000, int(params.get("lines", ["200"])[0])))
        except (ValueError, IndexError):
            lines = 200

        log_text = agent_runner_manager.get_agent_log_tail(lines)
        return HTTPStatus.OK, {"log": log_text, "lines": lines}

    def _ppt_master_command(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/ppt-master-command - 执行后处理命令

        使用异步执行避免阻塞 HTTP 响应。命令完成后通过轮询获取结果。
        """
        from news_from_ai.agent_runner.command_executor import is_allowed_command
        from news_from_ai.agent_runner.models import CommandState
        from news_from_ai.serve.agent_state import agent_runner_manager

        command = body.get("command", "")

        if not is_allowed_command(command):
            return HTTPStatus.BAD_REQUEST, {
                "error": (
                    f"不允许的命令: {command}。白名单: validate, notes, finalize, export, pipeline"
                ),
            }

        # 检查是否有其他任务正在运行
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        # 检查 Agent 是否正在运行
        if agent_runner_manager.is_agent_running:
            task_state_manager.release_write_lock()
            return HTTPStatus.CONFLICT, {"error": "Agent 正在运行中，请等待完成"}

        # 解析路径
        from news_from_ai.ppt.ppt_master import get_project_path, resolve_ppt_master_root

        try:
            ppt_master_root, root_exists, _warning = resolve_ppt_master_root(self.config)
        except FileNotFoundError as e:
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": str(e)}

        if not root_exists:
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "ppt-master 根目录不存在"}

        from news_from_ai.storage.json_io import read_json

        try:
            sel = read_json(self.paths.selected_json)
            date_str = sel.get("date", self.paths.date)
        except (FileNotFoundError, ValueError):
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "缺少 selected.json"}

        project_path = get_project_path(ppt_master_root, date_str)

        if not project_path.exists():
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": f"项目包不存在: {project_path}"}

        # 异步运行命令（不阻塞 HTTP 响应），传入释放锁的回调
        log_dir = Path.cwd() / "logs"
        timeout = body.get("timeout")

        try:
            result = agent_runner_manager.run_command_async(
                command=command,
                ppt_master_root=ppt_master_root,
                project_path=project_path,
                log_dir=log_dir,
                timeout=timeout,
                on_complete=task_state_manager.release_write_lock,
            )
        except Exception:
            task_state_manager.release_write_lock()
            raise

        if result.state != CommandState.RUNNING:
            if result.state == CommandState.NOT_STARTED:
                task_state_manager.release_write_lock()
                return HTTPStatus.BAD_REQUEST, result.to_dict()
            # FAILED, CANCELLED, TIMEOUT
            task_state_manager.release_write_lock()
            return HTTPStatus.INTERNAL_SERVER_ERROR, result.to_dict()

        return HTTPStatus.OK, result.to_dict()

    def _ppt_master_cancel(self) -> tuple[int, dict[str, Any]]:
        """POST /api/ppt-master-cancel - 取消正在运行的后处理命令"""
        from news_from_ai.serve.agent_state import agent_runner_manager

        cancelled = agent_runner_manager.cancel_command()
        if cancelled:
            return HTTPStatus.OK, {"message": "已发送取消请求"}
        return HTTPStatus.BAD_REQUEST, {"error": "命令未在运行中"}

    def _get_ppt_master_log(self, path: str) -> tuple[int, dict[str, Any]]:
        """GET /api/ppt-master-log?lines=100 - 获取后处理命令日志尾部"""
        from urllib.parse import parse_qs, urlparse

        from news_from_ai.serve.agent_state import agent_runner_manager

        parsed = urlparse(path)
        params = parse_qs(parsed.query)
        try:
            lines = max(1, min(5000, int(params.get("lines", ["100"])[0])))
        except (ValueError, IndexError):
            lines = 100

        log_text = agent_runner_manager.get_command_log_tail(lines)
        return HTTPStatus.OK, {"log": log_text, "lines": lines}

    def _get_ppt_master_progress(self) -> tuple[int, dict[str, Any]]:
        """GET /api/ppt-master-progress - 获取后处理命令进度"""
        from news_from_ai.serve.agent_state import agent_runner_manager

        progress = agent_runner_manager.get_command_progress()
        return HTTPStatus.OK, progress

    # ── Production API Handlers ──────────────────────────────────────────────

    def _get_production_state(self) -> tuple[int, dict[str, Any]]:
        """GET /api/production/state - 获取制作项目完整状态"""
        from news_from_ai.production.state import (
            load_production_state,
            load_scripts,
            load_translations,
        )

        state = load_production_state(self.paths)
        if state is None:
            return HTTPStatus.NOT_FOUND, {"error": "制作项目未初始化，请先保存选择"}
        scripts = load_scripts(self.paths)
        translations = load_translations(self.paths)
        return HTTPStatus.OK, {
            "production_state": state.to_dict(),
            "scripts": scripts.to_dict() if scripts else None,
            "translations": translations.to_dict() if translations else None,
        }

    def _get_production_progress(self) -> tuple[int, dict[str, Any]]:
        """GET /api/production/progress - 获取制作进度"""
        from news_from_ai.production.state import build_progress, load_production_state

        state = load_production_state(self.paths)
        if state is None:
            return HTTPStatus.NOT_FOUND, {"error": "制作项目未初始化"}
        return HTTPStatus.OK, {
            "progress": build_progress(state),
            "final_script_status": state.final_script_status,
        }

    def _production_add_items(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/items/add - 从候选池加入新闻"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            item_ids = body.get("item_ids", [])
            if not isinstance(item_ids, list):
                return HTTPStatus.BAD_REQUEST, {"error": "item_ids 必须是列表"}
            if not item_ids:
                return HTTPStatus.BAD_REQUEST, {"error": "item_ids 不能为空"}
            if not all(isinstance(x, str) for x in item_ids):
                return HTTPStatus.BAD_REQUEST, {"error": "item_ids 元素必须是字符串"}

            # 获取候选数据
            if self.paths.localized_candidate_json.exists():
                from news_from_ai.storage.json_io import read_json

                candidate_data = read_json(self.paths.localized_candidate_json)
            elif self.paths.candidate_json.exists():
                from news_from_ai.storage.json_io import read_json

                candidate_data = read_json(self.paths.candidate_json)
            else:
                return HTTPStatus.BAD_REQUEST, {"error": "候选数据不存在"}

            from news_from_ai.production.state import load_production_state

            original_state = load_production_state(self.paths)
            original_state_data = original_state.to_dict() if original_state else None

            from news_from_ai.production.state import add_items

            added, errors = add_items(self.paths, item_ids, candidate_data)

            # 分类错误
            no_state_errors = [e for e in errors if e.get("code") == "no_state"]
            if no_state_errors:
                return HTTPStatus.BAD_REQUEST, {
                    "error": no_state_errors[0].get("message", "制作项目未初始化，请先保存选择"),
                }

            not_found_errors = [e for e in errors if e.get("code") == "not_found"]
            if not_found_errors:
                ids = ", ".join(e["item_id"] for e in not_found_errors)
                return HTTPStatus.BAD_REQUEST, {
                    "error": f"{ids} 不在候选池中",
                    "errors": errors,
                }

            # P1-1 fix: 先同步 selected.json（有新增时），再根据已有错误返回
            if added:
                sync_ok = self._sync_added_items_to_selected(added, candidate_data)
                if not sync_ok:
                    if original_state_data is not None:
                        from news_from_ai.storage.json_io import write_json_atomic

                        write_json_atomic(self.paths.production_state_json, original_state_data)
                    return HTTPStatus.INTERNAL_SERVER_ERROR, {
                        "error": "同步 selected.json 失败",
                    }

            # 标记总稿为 stale
            from news_from_ai.production.stale import mark_stale_on_reorder_or_toggle

            mark_stale_on_reorder_or_toggle(self.paths)

            # v0.14: PPT 大纲 stale 级联
            from news_from_ai.production.state import mark_ppt_outline_stale_if_needed

            mark_ppt_outline_stale_if_needed(self.paths)

            conflict_errors = [e for e in errors if e.get("code") == "already_exists"]
            if conflict_errors:
                ids = ", ".join(e["item_id"] for e in conflict_errors)
                return HTTPStatus.OK, {
                    "message": f"已加入 {len(added)} 条新闻（{ids} 已在项目中）",
                    "added_count": len(added),
                    "errors": errors,
                }

            return HTTPStatus.OK, {
                "message": f"已加入 {len(added)} 条新闻",
                "added_count": len(added),
            }
        finally:
            task_state_manager.release_write_lock()

    def _sync_added_items_to_selected(self, added: list, candidate_data: dict[str, Any]) -> bool:
        """将新加入的条目同步写入 selected.json

        P1-1 fix: 返回 bool 表示成功/失败，调用方据此判断是否继续。
        """
        from news_from_ai.storage.json_io import read_json, write_json_atomic

        if not self.paths.selected_json.exists():
            return True

        try:
            selected_data = read_json(self.paths.selected_json)
            if not isinstance(selected_data, dict):
                return False

            existing_ids = {
                it.get("id") for it in selected_data.get("items", []) if isinstance(it, dict)
            }

            candidate_items_map: dict[str, dict[str, Any]] = {}
            categories = candidate_data.get("categories", {})
            if isinstance(categories, dict):
                for cat_data in categories.values():
                    if not isinstance(cat_data, dict):
                        continue
                    for citem in cat_data.get("items", []):
                        if isinstance(citem, dict) and citem.get("id"):
                            candidate_items_map[citem["id"]] = citem

            new_items: list[dict[str, Any]] = []
            for item in added:
                item_id = item.item_id if hasattr(item, "item_id") else str(item)
                if item_id in existing_ids:
                    continue
                if item_id in candidate_items_map:
                    new_items.append(candidate_items_map[item_id])
                    existing_ids.add(item_id)

            if new_items:
                if "items" not in selected_data or not isinstance(selected_data["items"], list):
                    selected_data["items"] = []
                selected_data["items"].extend(new_items)
                write_json_atomic(self.paths.selected_json, selected_data)
                logger.info(f"已同步 {len(new_items)} 条新增新闻到 selected.json")
            return True
        except Exception:
            logger.warning("同步 selected.json 失败", exc_info=True)
            return False

    def _production_disable_item(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/items/disable - 禁用新闻"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            item_id = body.get("item_id", "")
            if not item_id:
                return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}

            from news_from_ai.production.state import disable_item

            success = disable_item(self.paths, item_id)
            if not success:
                return HTTPStatus.NOT_FOUND, {"error": f"新闻 {item_id} 不在制作项目中"}

            from news_from_ai.production.stale import mark_stale_on_reorder_or_toggle

            mark_stale_on_reorder_or_toggle(self.paths)

            # v0.14: PPT 大纲 stale 级联
            from news_from_ai.production.state import mark_ppt_outline_stale_if_needed

            mark_ppt_outline_stale_if_needed(self.paths)

            return HTTPStatus.OK, {"message": f"已禁用 {item_id}"}
        finally:
            task_state_manager.release_write_lock()

    def _production_restore_item(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/items/restore - 恢复已禁用的新闻"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            item_id = body.get("item_id", "")
            if not item_id:
                return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}

            from news_from_ai.production.state import restore_item

            success = restore_item(self.paths, item_id)
            if not success:
                return HTTPStatus.NOT_FOUND, {"error": f"新闻 {item_id} 不在制作项目中"}

            from news_from_ai.production.stale import mark_stale_on_reorder_or_toggle

            mark_stale_on_reorder_or_toggle(self.paths)

            # v0.14: PPT 大纲 stale 级联
            from news_from_ai.production.state import mark_ppt_outline_stale_if_needed

            mark_ppt_outline_stale_if_needed(self.paths)

            return HTTPStatus.OK, {"message": f"已恢复 {item_id}"}
        finally:
            task_state_manager.release_write_lock()

    def _production_reorder(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/items/reorder - 调整新闻顺序"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            ordered_ids = body.get("ordered_item_ids", [])
            if not isinstance(ordered_ids, list):
                return HTTPStatus.BAD_REQUEST, {"error": "ordered_item_ids 必须是列表"}
            if not ordered_ids:
                return HTTPStatus.BAD_REQUEST, {"error": "ordered_item_ids 不能为空"}
            if not all(isinstance(x, str) for x in ordered_ids):
                return HTTPStatus.BAD_REQUEST, {"error": "ordered_item_ids 元素必须是字符串"}
            if len(set(ordered_ids)) != len(ordered_ids):
                return HTTPStatus.BAD_REQUEST, {"error": "ordered_item_ids 不能包含重复项"}

            from news_from_ai.production.state import load_production_state, reorder_items

            state = load_production_state(self.paths)
            if state is None:
                return HTTPStatus.BAD_REQUEST, {"error": "制作项目未初始化"}

            current_ids = {it.item_id for it in state.items}
            if set(ordered_ids) != current_ids:
                return HTTPStatus.BAD_REQUEST, {
                    "error": "ordered_item_ids 必须包含全部 item_id（含已禁用的）",
                    "current_ids": sorted(current_ids),
                    "provided_ids": sorted(ordered_ids),
                }

            success = reorder_items(self.paths, ordered_ids)
            if not success:
                return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "排序失败"}

            from news_from_ai.production.stale import mark_stale_on_reorder_or_toggle

            mark_stale_on_reorder_or_toggle(self.paths)

            # v0.14: PPT 大纲 stale 级联
            from news_from_ai.production.state import mark_ppt_outline_stale_if_needed

            mark_ppt_outline_stale_if_needed(self.paths)

            return HTTPStatus.OK, {"message": "顺序已更新"}
        finally:
            task_state_manager.release_write_lock()

    def _production_translate_item(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/items/translate - 单条新闻按需翻译"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            item_id = body.get("item_id", "")
            if not item_id:
                return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}

            if not self.paths.selected_json.exists():
                return HTTPStatus.BAD_REQUEST, {"error": "selected.json 不存在"}

            from news_from_ai.storage.json_io import read_json

            try:
                selected_data = read_json(self.paths.selected_json)
            except (FileNotFoundError, ValueError):
                return HTTPStatus.BAD_REQUEST, {"error": "读取 selected.json 失败"}

            if not isinstance(selected_data, dict):
                return HTTPStatus.BAD_REQUEST, {"error": "selected.json 结构异常"}

            items_raw = selected_data.get("items", [])
            target_item = None
            for it in items_raw:
                if isinstance(it, dict) and it.get("id") == item_id:
                    target_item = it
                    break

            if target_item is None:
                return HTTPStatus.NOT_FOUND, {"error": f"新闻 {item_id} 不在选择集中"}

            from news_from_ai.production.translation import translate_item

            fields = body.get("fields", ["title", "summary", "content_excerpt"])
            if not isinstance(fields, list):
                return HTTPStatus.BAD_REQUEST, {"error": "fields 必须是列表"}
            valid_fields = {"title", "summary", "content_excerpt"}
            for f in fields:
                if not isinstance(f, str) or f not in valid_fields:
                    return HTTPStatus.BAD_REQUEST, {
                        "error": f"fields 元素必须是 {valid_fields} 之一",
                    }
            result = translate_item(target_item, fields, self.config, self.paths)

            if result["status"] == "done":
                from news_from_ai.production.stale import mark_stale_on_translation_update

                mark_stale_on_translation_update(self.paths, item_id)
                return HTTPStatus.OK, {"message": result["message"]}
            else:
                return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": result["message"]}
        finally:
            task_state_manager.release_write_lock()

    def _production_save_script(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/items/save-script - 保存人工编辑的播报稿"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            item_id = body.get("item_id", "")
            script = body.get("script", "")
            if not item_id:
                return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}
            if not isinstance(script, str):
                return HTTPStatus.BAD_REQUEST, {"error": "script 必须是字符串"}

            from news_from_ai.production.state import get_item_state, load_scripts, save_script

            item_state = get_item_state(self.paths, item_id)
            if item_state is None:
                return HTTPStatus.NOT_FOUND, {"error": f"新闻 {item_id} 不在制作项目中"}

            source_hash = item_state.source_hash
            if not source_hash:
                source_hash = self._compute_item_source_hash(item_id)

            # v0.14.8: resolve target_length and output_purpose
            # Manual save preserves existing values if body doesn't override
            existing_scripts = load_scripts(self.paths)
            prev_target_length = 200
            prev_output_purpose = "daily_briefing"
            if existing_scripts:
                existing = next(
                    (s for s in existing_scripts.items if s.item_id == item_id),
                    None,
                )
                if existing is not None:
                    prev_target_length = existing.target_length
                    prev_output_purpose = existing.output_purpose

            target_length = body.get("target_length", prev_target_length)
            output_purpose = body.get("output_purpose", prev_output_purpose)
            if isinstance(target_length, bool) or not isinstance(target_length, (int, float)):
                return HTTPStatus.BAD_REQUEST, {"error": "target_length 必须是数字"}
            target_length = max(50, min(2000, int(target_length)))
            if not isinstance(output_purpose, str):
                return HTTPStatus.BAD_REQUEST, {"error": "output_purpose 必须是字符串"}

            save_script(
                self.paths,
                item_id,
                script,
                source_hash,
                target_length=target_length,
                output_purpose=output_purpose,
            )

            from news_from_ai.production.stale import mark_stale_on_script_change

            mark_stale_on_script_change(self.paths)

            # v0.14: PPT 大纲 stale 级联
            from news_from_ai.production.state import mark_ppt_outline_stale_if_needed

            mark_ppt_outline_stale_if_needed(self.paths)

            return HTTPStatus.OK, {"message": "稿件已保存"}
        finally:
            task_state_manager.release_write_lock()

    def _production_generate_script(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/items/generate-script - 生成单条播报稿"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            item_id = body.get("item_id", "")
            if not item_id:
                return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}

            force = body.get("force", False)
            if not isinstance(force, bool):
                return HTTPStatus.BAD_REQUEST, {"error": "force 必须是布尔值"}

            # v0.14.8: resolve target_length and output_purpose via priority chain
            request_target_length = body.get("target_length")
            if request_target_length is not None:
                if isinstance(request_target_length, bool) or not isinstance(
                    request_target_length, (int, float)
                ):
                    return HTTPStatus.BAD_REQUEST, {"error": "target_length 必须是数字"}
                if isinstance(request_target_length, float) and request_target_length != int(
                    request_target_length
                ):
                    return HTTPStatus.BAD_REQUEST, {"error": "target_length 必须是整数"}
                request_target_length = int(request_target_length)

            request_output_purpose = body.get("output_purpose")
            if request_output_purpose is not None and not isinstance(request_output_purpose, str):
                return HTTPStatus.BAD_REQUEST, {"error": "output_purpose 必须是字符串"}

            style = body.get("style", "news_anchor")
            if not isinstance(style, str):
                return HTTPStatus.BAD_REQUEST, {"error": "style 必须是字符串"}

            if not self.paths.selected_json.exists():
                return HTTPStatus.NOT_FOUND, {"error": "selected.json 不存在"}

            from news_from_ai.storage.json_io import read_json

            try:
                selected_data = read_json(self.paths.selected_json)
            except (FileNotFoundError, ValueError):
                return HTTPStatus.BAD_REQUEST, {"error": "读取 selected.json 失败"}

            if not isinstance(selected_data, dict):
                return HTTPStatus.BAD_REQUEST, {"error": "selected.json 结构异常"}

            from news_from_ai.models.selected import SelectedFile

            try:
                validated_selected = SelectedFile.from_dict(selected_data)
            except (TypeError, ValueError) as e:
                return HTTPStatus.BAD_REQUEST, {"error": f"selected.json 结构异常: {e}"}

            selected_items = validated_selected.to_dict().get("items", [])
            selected_item = None
            for item in selected_items:
                if isinstance(item, dict) and item.get("id") == item_id:
                    selected_item = item
                    break
            if selected_item is None:
                return HTTPStatus.NOT_FOUND, {"error": f"新闻 {item_id} 不在选择集中"}

            from news_from_ai.production.state import (
                get_item_state,
                load_scripts,
                load_translations,
            )

            item_state = get_item_state(self.paths, item_id)
            if item_state is None:
                return HTTPStatus.NOT_FOUND, {"error": f"新闻 {item_id} 不在制作项目中"}

            scripts = load_scripts(self.paths)
            if scripts and not force:
                existing = next(
                    (s for s in scripts.items if s.item_id == item_id and s.script.strip()),
                    None,
                )
                if existing is not None:
                    return HTTPStatus.CONFLICT, {
                        "error": "已有稿件，使用重新生成覆盖",
                        "script": existing.to_dict(),
                    }

            # v0.14.8: resolve script options via priority chain
            from news_from_ai.features.production.script_options import (
                load_user_preferences_for_script,
                resolve_script_options,
            )

            user_prefs = load_user_preferences_for_script(self.paths.root)
            project_sg = self.config.get("script_generation", {})

            # Check if this item already has a script (regen detection)
            is_regen = scripts is not None and any(s.item_id == item_id for s in scripts.items)

            # Get previous values if this is a regen
            prev_target = None
            prev_purpose = None
            if is_regen and scripts:
                existing_s = next(
                    (s for s in scripts.items if s.item_id == item_id),
                    None,
                )
                if existing_s is not None:
                    prev_target = existing_s.target_length
                    prev_purpose = existing_s.output_purpose

            resolved = resolve_script_options(
                request_target_length=request_target_length,
                request_output_purpose=request_output_purpose,
                previous_target_length=prev_target,
                previous_output_purpose=prev_purpose,
                user_preferences=user_prefs,
                project_config=project_sg,
                is_regen=is_regen,
            )
            target_length = resolved["target_length"]
            output_purpose = resolved["output_purpose"]

            translation = None
            translations = load_translations(self.paths)
            if translations:
                translation_item = next(
                    (t for t in translations.items if t.item_id == item_id),
                    None,
                )
                if translation_item is not None:
                    translation = translation_item.to_dict()

            materials = self._build_single_item_materials(item_id, selected_items)

            from news_from_ai.production.script_builder import build_event_script

            result = build_event_script(
                selected_item,
                translation,
                materials,
                self.config,
                self.paths,
                target_length=target_length,
                style=style,
                output_purpose=output_purpose,
            )
            if result.get("status") != "done":
                return HTTPStatus.INTERNAL_SERVER_ERROR, {
                    "error": result.get("message", "播报稿生成失败"),
                }

            # v0.14: PPT 大纲 stale 级联
            from news_from_ai.production.state import mark_ppt_outline_stale_if_needed

            mark_ppt_outline_stale_if_needed(self.paths)

            return HTTPStatus.OK, {
                "message": result.get("message", "播报稿已生成"),
                "script": result.get("script", ""),
            }
        finally:
            task_state_manager.release_write_lock()

    def _production_confirm_item(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/items/confirm - 确认单条新闻"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            item_id = body.get("item_id", "")
            if not item_id:
                return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}

            from news_from_ai.production.state import confirm_item, load_scripts

            scripts = load_scripts(self.paths)
            success, message = confirm_item(self.paths, item_id, scripts)

            if not success:
                return HTTPStatus.BAD_REQUEST, {"error": message}

            return HTTPStatus.OK, {"message": message}
        finally:
            task_state_manager.release_write_lock()

    def _compute_item_source_hash(self, item_id: str) -> str:
        """从 selected.json 中找到条目并计算其源内容哈希。"""
        from news_from_ai.storage.json_io import read_json

        if not self.paths.selected_json.exists():
            return ""

        try:
            selected_data = read_json(self.paths.selected_json)
        except (FileNotFoundError, ValueError):
            return ""

        if not isinstance(selected_data, dict):
            return ""

        items = selected_data.get("items", [])
        if not isinstance(items, list):
            return ""

        for item in items:
            if isinstance(item, dict) and item.get("id") == item_id:
                raw = (
                    f"{item.get('title', '')}|{item.get('summary', '')}|"
                    f"{item.get('content_excerpt', '') or item.get('content_text', '')}"
                )
                return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]
        return ""

    def _build_single_item_materials(
        self,
        item_id: str,
        selected_items: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """为单条新闻构建播报稿素材。"""
        materials: dict[str, Any] = {
            "id": item_id,
            "title": "",
            "summary": "",
            "source_name": "",
            "published_at": "",
            "url": "",
            "tags": [],
            "authors": [],
            "content_excerpt": None,
            "external_links": [],
            "image_candidates": [],
            "has_materials": False,
            "source": "selected_items",
        }

        selected_item = None
        for item in selected_items:
            if item.get("id") == item_id:
                selected_item = item
                break
        if selected_item is None:
            return materials

        tags = selected_item.get("tags", [])
        if not isinstance(tags, list):
            tags = []
        authors = selected_item.get("authors", [])
        if not isinstance(authors, list):
            authors = []
        external_links = selected_item.get("external_links", [])
        if not isinstance(external_links, list):
            external_links = []
        image_candidates = selected_item.get("image_candidates", [])
        if not isinstance(image_candidates, list):
            image_candidates = []

        materials.update(
            {
                "title": selected_item.get("title", ""),
                "summary": selected_item.get("summary", ""),
                "source_name": selected_item.get("source_name", ""),
                "published_at": selected_item.get("published_at", ""),
                "url": selected_item.get("url", ""),
                "tags": tags,
                "authors": authors,
                "content_excerpt": selected_item.get("content_excerpt"),
                "external_links": external_links,
                "image_candidates": image_candidates,
                "has_materials": bool(selected_item.get("has_materials")),
            }
        )

        news_context_path = self.paths.ppt_project_dir / "analysis" / "news_context.json"
        if not news_context_path.exists():
            return materials

        try:
            from news_from_ai.storage.json_io import read_json

            context_items = read_json(news_context_path)
        except (FileNotFoundError, ValueError):
            return materials

        if not isinstance(context_items, list):
            return materials

        for ctx_item in context_items:
            if not isinstance(ctx_item, dict):
                continue
            if ctx_item.get("item_id") != item_id and ctx_item.get("id") != item_id:
                continue
            try:
                validated_ctx = NewsContextItem.from_dict(ctx_item)
            except (TypeError, ValueError):
                return materials
            materials.update(
                {
                    "tags": validated_ctx.tags,
                    "authors": validated_ctx.authors,
                    "content_excerpt": validated_ctx.content_excerpt,
                    "external_links": validated_ctx.external_links,
                    "image_candidates": validated_ctx.image_candidates,
                    "has_materials": bool(
                        validated_ctx.tags or validated_ctx.authors or validated_ctx.content_excerpt
                    ),
                    "source": "news_context",
                }
            )
            break

        return materials

    def _production_generate_final_script(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/generate-final-script - 生成总播报稿"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            from news_from_ai.production.state import build_progress, load_production_state

            state = load_production_state(self.paths)
            if state is None:
                return HTTPStatus.BAD_REQUEST, {"error": "制作项目未初始化"}

            progress = build_progress(state)
            if not progress["all_enabled_confirmed"]:
                return HTTPStatus.BAD_REQUEST, {
                    "error": "请先确认所有已启用的新闻",
                    "progress": progress,
                }
        finally:
            task_state_manager.release_write_lock()

        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        task_state_manager.reset_should_stop()

        try:
            import threading

            from news_from_ai.serve.server import render_final_script_task

            task_state_manager.update(
                status="running",
                task_type="render-final-script",
                step="generate-final-script",
                message="开始生成总播报稿",
            )

            thread = threading.Thread(
                target=render_final_script_task,
                args=(self.config, self.paths),
                daemon=True,
            )
            task_state_manager.set_background_thread(thread)
            thread.start()
        except Exception:
            task_state_manager.release_write_lock()
            raise

        return HTTPStatus.OK, task_state_manager.get_status()

    # ── v0.14 PPT Outline API Handlers ────────────────────────────────────

    def _production_generate_ppt_outline(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/generate-ppt-outline - 生成 PPT 大纲（后台）"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        # 校验请求参数
        force = body.get("force", False)
        if not isinstance(force, bool):
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "force 必须是布尔值"}

        slide_mode = body.get("slide_mode", "standard")
        if not isinstance(slide_mode, str) or not slide_mode:
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "slide_mode 必须是非空字符串"}

        style_name = body.get("style_name", "ai_news_editorial")
        if not isinstance(style_name, str) or not style_name:
            task_state_manager.release_write_lock()
            return HTTPStatus.BAD_REQUEST, {"error": "style_name 必须是非空字符串"}

        try:
            from news_from_ai.production.state import (
                build_progress,
                load_production_state,
            )

            state = load_production_state(self.paths)
            if state is None:
                return HTTPStatus.BAD_REQUEST, {"error": "制作项目未初始化"}

            if state.final_script_status != "ready":
                return HTTPStatus.BAD_REQUEST, {
                    "error": "请先生成总播报稿后再生成 PPT 大纲",
                    "final_script_status": state.final_script_status,
                }

            progress = build_progress(state)
            if not progress["all_enabled_confirmed"]:
                return HTTPStatus.BAD_REQUEST, {
                    "error": "请先确认所有已启用的新闻",
                    "progress": progress,
                }

            # 检查是否已有可用大纲
            from news_from_ai.serve.bundle_loader import (
                check_ppt_bundle,
                is_bundle_usable,
            )

            if not force:
                bundle = check_ppt_bundle(self.paths)
                if is_bundle_usable(bundle.status) and state.ppt_outline_status in (
                    "draft",
                    "ready",
                ):
                    return HTTPStatus.OK, {
                        "status": "unchanged",
                        "message": "PPT 大纲已存在，无需重复生成",
                        "ppt_outline_status": state.ppt_outline_status,
                        "slide_count": 0,
                        "image_prompt_count": 0,
                    }

            # 创建任务身份
            from news_from_ai.serve.generation_coordinator import (
                TASK_TYPE_GENERATE_OUTLINE,
                _generate_generation_id,
                _generate_task_id,
                run_generate_ppt_outline,
            )

            task_id = _generate_task_id()
            generation_id = _generate_generation_id()

            # 初始化 TaskState
            task_state_manager.reset()
            task_state_manager.set_task_id(task_id)
            task_state_manager.update(
                status="running",
                task_type=TASK_TYPE_GENERATE_OUTLINE,
                step="initializing",
                progress_percent=0,
                step_label="正在启动 PPT 大纲生成任务",
            )

            # 创建并启动后台线程
            try:
                thread = threading.Thread(
                    target=run_generate_ppt_outline,
                    args=(
                        task_id,
                        generation_id,
                        self.paths,
                        self.config,
                        force,
                        slide_mode,
                        style_name,
                    ),
                    daemon=True,
                )
                task_state_manager.set_background_thread(thread)
                thread.start()
            except Exception:
                task_state_manager.set_task_id(None)
                task_state_manager.release_write_lock()
                return HTTPStatus.INTERNAL_SERVER_ERROR, {
                    "error": "启动后台任务失败",
                }

            return HTTPStatus.ACCEPTED, {
                "status": "running",
                "task_id": task_id,
                "task_type": TASK_TYPE_GENERATE_OUTLINE,
                "message": "已开始生成 PPT 大纲",
            }

        except Exception as e:
            task_state_manager.release_write_lock()
            logger.exception("启动 PPT 大纲生成时异常: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {
                "error": f"启动任务失败: {e}",
            }

    def _production_save_ppt_outline(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/save-ppt-outline - 保存人工编辑后的 PPT 大纲"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            ppt_outline_data = body.get("ppt_outline")
            if not isinstance(ppt_outline_data, dict):
                return HTTPStatus.BAD_REQUEST, {"error": "ppt_outline 必须是对象"}

            from news_from_ai.ppt_outline.validators import (
                validate_save_ppt_outline_request,
            )

            errors = validate_save_ppt_outline_request(body)
            if errors:
                return HTTPStatus.BAD_REQUEST, {
                    "error": "PPT 大纲校验失败",
                    "details": errors,
                }

            if "date" not in ppt_outline_data:
                ppt_outline_data["date"] = self.paths.date
            if "version" not in ppt_outline_data:
                ppt_outline_data["version"] = 1
            from datetime import datetime

            try:
                utc = UTC
            except NameError:
                from datetime import timezone

                utc = timezone.utc  # noqa: UP017
            now_str = datetime.now(utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            if "created_at" not in ppt_outline_data:
                ppt_outline_data["created_at"] = now_str
            ppt_outline_data["updated_at"] = now_str

            from news_from_ai.ppt_outline.models import PptOutlineFile

            try:
                PptOutlineFile.from_dict(ppt_outline_data)
            except (TypeError, ValueError) as e:
                return HTTPStatus.BAD_REQUEST, {
                    "error": f"PPT 大纲数据校验失败: {e}",
                }

            from news_from_ai.storage.json_io import write_json_atomic

            self.paths.ensure_output_dir()
            write_json_atomic(self.paths.ppt_outline_json, ppt_outline_data)

            # v0.14.6: 生成新 generation_id 同步状态
            from news_from_ai.serve.generation_coordinator import _generate_generation_id

            generation_id = _generate_generation_id()
            ppt_outline_data["generation_id"] = generation_id
            write_json_atomic(self.paths.ppt_outline_json, ppt_outline_data)

            from news_from_ai.production.state import load_production_state, save_production_state

            state = load_production_state(self.paths)
            if state:
                state.ppt_generation_id = generation_id
                state.ppt_outline_status = "draft"
                save_production_state(self.paths, state)

            # 同时更新 ppt_style.json 的 generation_id
            if self.paths.ppt_style_json.exists():
                try:
                    from news_from_ai.storage.json_io import read_json as _rjs

                    style_data = _rjs(self.paths.ppt_style_json)
                    if isinstance(style_data, dict):
                        style_data["generation_id"] = generation_id
                        write_json_atomic(self.paths.ppt_style_json, style_data)
                except (FileNotFoundError, ValueError):
                    pass

            # 标记所有 image prompt 为 stale
            if self.paths.image_prompts_json.exists():
                try:
                    from news_from_ai.storage.json_io import read_json as _rjp

                    prompts_data = _rjp(self.paths.image_prompts_json)
                    if isinstance(prompts_data, dict):
                        prompts_data["generation_id"] = generation_id
                        changed = True
                        items = prompts_data.get("items", [])
                        if isinstance(items, list):
                            for item in items:
                                if isinstance(item, dict):
                                    item["status"] = "stale"
                                    changed = True
                            if changed:
                                write_json_atomic(self.paths.image_prompts_json, prompts_data)
                except (FileNotFoundError, ValueError):
                    pass

            return HTTPStatus.OK, {
                "message": "PPT 大纲已保存，图片提示词已标记为 stale，建议重新生成",
                "ppt_outline_status": "draft",
            }
        finally:
            task_state_manager.release_write_lock()

    def _production_confirm_ppt_outline(self, body: dict[str, Any]) -> tuple[int, dict[str, Any]]:
        """POST /api/production/confirm-ppt-outline - 确认 PPT 大纲"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
        try:
            from news_from_ai.production.state import load_production_state

            state = load_production_state(self.paths)
            if state is None:
                return HTTPStatus.BAD_REQUEST, {
                    "error": "制作项目未初始化，无法确认 PPT 大纲",
                }

            if state.ppt_outline_status == "stale":
                return HTTPStatus.BAD_REQUEST, {
                    "error": "PPT 大纲已过期，请先重新生成",
                }

            if state.ppt_outline_status != "draft":
                return HTTPStatus.BAD_REQUEST, {
                    "error": "请先生成 PPT 大纲后再确认",
                    "ppt_outline_status": state.ppt_outline_status,
                }

            if not self.paths.ppt_outline_json.exists():
                return HTTPStatus.BAD_REQUEST, {
                    "error": "ppt_outline.json 不存在，请先生成 PPT 大纲"
                }

            from news_from_ai.storage.json_io import read_json

            outline_data = read_json(self.paths.ppt_outline_json)
            if not isinstance(outline_data, dict):
                return HTTPStatus.BAD_REQUEST, {"error": "ppt_outline.json 结构异常"}

            from news_from_ai.ppt_outline.models import ImagePromptsFile, PptOutlineFile
            from news_from_ai.ppt_outline.validators import (
                validate_image_prompts,
                validate_ppt_outline,
            )

            try:
                outline = PptOutlineFile.from_dict(outline_data)
            except (TypeError, ValueError) as e:
                return HTTPStatus.BAD_REQUEST, {"error": f"PPT 大纲数据校验失败: {e}"}

            if state is not None:
                enabled_ids = [it.item_id for it in state.items if it.enabled]
                outline_errors = validate_ppt_outline(outline, enabled_ids)
                if outline_errors:
                    return HTTPStatus.BAD_REQUEST, {
                        "error": "PPT 大纲校验失败",
                        "details": outline_errors,
                    }

            if not self.paths.image_prompts_json.exists():
                return HTTPStatus.BAD_REQUEST, {
                    "error": "image_prompts.json 不存在，请先生成图片提示词",
                }

            try:
                prompts_data = read_json(self.paths.image_prompts_json)
            except (FileNotFoundError, ValueError):
                return HTTPStatus.BAD_REQUEST, {
                    "error": "image_prompts.json 结构异常",
                }
            if not isinstance(prompts_data, dict):
                return HTTPStatus.BAD_REQUEST, {"error": "image_prompts.json 结构异常"}

            try:
                prompts = ImagePromptsFile.from_dict(prompts_data)
            except (TypeError, ValueError) as e:
                return HTTPStatus.BAD_REQUEST, {"error": f"图片提示词数据校验失败: {e}"}

            prompt_errors = validate_image_prompts(prompts, outline)
            if prompt_errors:
                return HTTPStatus.BAD_REQUEST, {
                    "error": "图片提示词校验失败",
                    "details": prompt_errors,
                }

            from news_from_ai.production.state import set_ppt_outline_status

            if not set_ppt_outline_status(self.paths, "ready"):
                return HTTPStatus.INTERNAL_SERVER_ERROR, {
                    "error": "更新 PPT 大纲状态失败",
                }

            return HTTPStatus.OK, {
                "message": "PPT 大纲已确认",
                "ppt_outline_status": "ready",
            }
        finally:
            task_state_manager.release_write_lock()

    def _production_regenerate_image_prompts(
        self, body: dict[str, Any]
    ) -> tuple[int, dict[str, Any]]:
        """POST /api/production/regenerate-image-prompts - 重新生成图片提示词（后台）"""
        if not task_state_manager.try_acquire_write_lock():
            return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}

        try:
            if not self.paths.ppt_outline_json.exists():
                return HTTPStatus.BAD_REQUEST, {
                    "error": "ppt_outline.json 不存在，请先生成 PPT 大纲"
                }

            # 检查 bundle 状态
            from news_from_ai.serve.bundle_loader import (
                check_ppt_bundle,
                is_bundle_invalid,
            )

            bundle = check_ppt_bundle(self.paths)
            if is_bundle_invalid(bundle.status):
                return HTTPStatus.BAD_REQUEST, {
                    "error": "当前 PPT 产物状态不完整/不一致，请执行强制完整生成",
                    "ppt_artifact_state": bundle.to_dict(),
                }

            from news_from_ai.production.state import load_production_state

            if load_production_state(self.paths) is None:
                return HTTPStatus.BAD_REQUEST, {
                    "error": "production_state.json 不存在或结构异常，请先完成制作初始化",
                }

            # 创建任务身份
            from news_from_ai.serve.generation_coordinator import (
                TASK_TYPE_REGENERATE_PROMPTS,
                _generate_generation_id,
                _generate_task_id,
                run_regenerate_image_prompts,
            )

            task_id = _generate_task_id()
            generation_id = _generate_generation_id()

            task_state_manager.reset()
            task_state_manager.set_task_id(task_id)
            task_state_manager.update(
                status="running",
                task_type=TASK_TYPE_REGENERATE_PROMPTS,
                step="initializing",
                progress_percent=0,
                step_label="正在启动图片提示词重新生成任务",
            )

            try:
                thread = threading.Thread(
                    target=run_regenerate_image_prompts,
                    args=(
                        task_id,
                        generation_id,
                        self.paths,
                        self.config,
                    ),
                    daemon=True,
                )
                task_state_manager.set_background_thread(thread)
                thread.start()
            except Exception:
                task_state_manager.set_task_id(None)
                task_state_manager.release_write_lock()
                return HTTPStatus.INTERNAL_SERVER_ERROR, {
                    "error": "启动后台任务失败",
                }

            return HTTPStatus.ACCEPTED, {
                "status": "running",
                "task_id": task_id,
                "task_type": TASK_TYPE_REGENERATE_PROMPTS,
                "message": "已开始重新生成图片提示词",
            }

        except Exception as e:
            task_state_manager.release_write_lock()
            logger.exception("启动图片提示词重生成时异常: %s", e)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {
                "error": f"启动任务失败: {e}",
            }

    def _get_production_detail(self) -> tuple[int, dict[str, Any]]:
        """GET /api/production-detail - 获取制作详情"""
        from news_from_ai.storage.json_io import read_json

        # 产物存在状态
        artifacts = {
            "selected_json": self.paths.selected_json.exists(),
            "ppt_html": self.paths.ppt_html.exists(),
            "script_parts_json": self.paths.script_parts_json.exists(),
            "audio_manifest_json": self.paths.audio_manifest_json.exists(),
            "audio_mp3": self.paths.audio_mp3.exists(),
            "ppt_project_dir": self.paths.ppt_project_dir.exists(),
        }

        # 获取时间戳
        timestamps: dict[str, str | None] = {}
        for key, path in [
            ("selected_json", self.paths.selected_json),
            ("ppt_html", self.paths.ppt_html),
            ("script_parts_json", self.paths.script_parts_json),
            ("audio_manifest_json", self.paths.audio_manifest_json),
            ("audio_mp3", self.paths.audio_mp3),
            ("ppt_project_dir", self.paths.ppt_project_dir),
        ]:
            if artifacts[key]:
                try:
                    if path.is_dir():
                        # 取目录下最新修改时间
                        mtimes = [p.stat().st_mtime for p in path.rglob("*") if p.is_file()]
                        if mtimes:
                            ts = datetime.fromtimestamp(max(mtimes), tz=UTC).isoformat()
                        else:
                            ts = None
                    else:
                        ts = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC).isoformat()
                except OSError:
                    ts = None
                timestamps[key] = ts
            else:
                timestamps[key] = None

        # selected 信息
        selected_exists = artifacts["selected_json"]
        selected_data = None
        items: list[dict[str, Any]] = []
        materials_by_item_id: dict[str, dict[str, Any]] = {}

        if selected_exists:
            try:
                selected_data = read_json(self.paths.selected_json)
                if not isinstance(selected_data, dict):
                    logger.warning(
                        "selected.json root is not a dict: %s",
                        type(selected_data).__name__,
                    )
                    selected_exists = False
                    selected_data = None
                    items = []
                else:
                    # v0.12 contract reinforcement: validate full structure
                    # and use validated dicts (proper types) for downstream processing.
                    from news_from_ai.models.selected import SelectedFile

                    try:
                        validated_selected = SelectedFile.from_dict(selected_data)
                    except (TypeError, ValueError) as e:
                        logger.error("selected.json structure validation failed: %s", e)
                        selected_exists = False
                        selected_data = None
                        items = []
                    else:
                        # to_dict() produces properly-typed fields (e.g.
                        # repeat_count=int, score=int) even if the source JSON
                        # had strings. The raw selected_data dict is discarded.
                        selected_data = validated_selected.to_dict()
                        items = selected_data.get("items", [])
            except (FileNotFoundError, ValueError) as e:
                logger.warning(f"读取 selected.json 时文件已变更: {e}")
                selected_exists = False
                selected_data = None
                items = []

            # 尝试从 news_context.json（PPT 项目包中）获取增强素材
            # 通过 NewsContextItem.from_dict() 校验，遇到坏类型尽早报错而非传递非法结构
            news_context_path = self.paths.ppt_project_dir / "analysis" / "news_context.json"
            if news_context_path.exists():
                try:
                    context_items = read_json(news_context_path)
                    if isinstance(context_items, list):
                        for ctx_item in context_items:
                            try:
                                validated_ctx = NewsContextItem.from_dict(ctx_item)
                            except (TypeError, ValueError) as e:
                                logger.warning(f"news_context 条目校验失败: {e}")
                                continue
                            item_id = validated_ctx.item_id
                            # 以 selected item 的字段为基底，叠加 news_context 增强字段
                            base: dict[str, Any] = {"id": item_id}
                            # 从 items 中找对应条目补充展示字段
                            for si in items:
                                if not isinstance(si, dict):
                                    continue
                                if si.get("id") == item_id:
                                    base = {
                                        "id": item_id,
                                        "title": si.get("title", ""),
                                        "summary": si.get("summary", ""),
                                        "source_name": si.get("source_name", ""),
                                        "published_at": si.get("published_at", ""),
                                        "url": si.get("url", ""),
                                    }
                                    break
                            # 叠加 NewsContextItem 的增强素材字段（类型已由 from_dict 保障）
                            base["tags"] = validated_ctx.tags
                            base["authors"] = validated_ctx.authors
                            base["has_materials"] = bool(
                                validated_ctx.tags
                                or validated_ctx.authors
                                or validated_ctx.content_excerpt
                            )
                            base["content_excerpt"] = validated_ctx.content_excerpt
                            base["external_links"] = validated_ctx.external_links
                            base["image_candidates"] = validated_ctx.image_candidates
                            base["source"] = "news_context"
                            materials_by_item_id[item_id] = base
                except Exception as e:
                    logger.warning(f"读取 news_context.json 失败: {e}")

            # 回退：对 news_context.json 未覆盖的条目，从 selected items 构建素材
            # 逐个检查，避免 news_context 只覆盖部分条目时其他条目缺失
            for item in items:
                if not isinstance(item, dict):
                    logger.warning(
                        "selected.json item skipped: not a dict (%s)",
                        type(item).__name__,
                    )
                    continue
                item_id = item.get("id", "")
                if not item_id or item_id in materials_by_item_id:
                    if not item_id:
                        logger.warning("selected.json item skipped: missing empty id")
                    continue

                # 类型安全地获取列表字段
                def _safe_list(val: Any) -> list:
                    if isinstance(val, list):
                        return val
                    return []

                materials_by_item_id[item_id] = {
                    "id": item_id,
                    "title": item.get("title", ""),
                    "summary": item.get("summary", ""),
                    "source_name": item.get("source_name", ""),
                    "published_at": item.get("published_at", ""),
                    "url": item.get("url", ""),
                    "tags": _safe_list(item.get("tags")),
                    "authors": _safe_list(item.get("authors")),
                    "has_materials": isinstance(item.get("has_materials"), bool)
                    and item["has_materials"],
                    "content_excerpt": item.get("content_excerpt"),
                    "external_links": _safe_list(item.get("external_links")),
                    "image_candidates": _safe_list(item.get("image_candidates")),
                    "source": "selected_items",
                }

        # ppt_master 状态
        ppt_master_status = self._get_ppt_master_status()[1]

        # build_progress 计算
        from news_from_ai.production.state import (
            build_progress,
            load_production_state,
            load_scripts,
            load_translations,
        )

        production_state = load_production_state(self.paths)
        progress = build_progress(production_state) if production_state else None
        translations = load_translations(self.paths)
        scripts = load_scripts(self.paths)

        # 构造 translations_by_item_id / scripts_by_item_id
        translations_by_item_id: dict[str, dict[str, Any]] = {}
        if translations:
            for t in translations.items:
                translations_by_item_id[t.item_id] = t.to_dict()

        scripts_by_item_id: dict[str, dict[str, Any]] = {}
        if scripts:
            for s in scripts.items:
                scripts_by_item_id[s.item_id] = s.to_dict()

        # v0.14: PPT 相关内容
        ppt_outline = None
        image_prompts_by_slide_id: dict[str, dict[str, Any]] = {}
        ppt_style = None
        ppt_outline_status = "not_started"
        ppt_progress: dict[str, Any] | None = None

        if production_state:
            ppt_outline_status = production_state.ppt_outline_status

        # 加载 ppt_outline.json
        from news_from_ai.production.state import (
            load_image_prompts,
            load_ppt_outline,
            load_ppt_style,
        )

        outline_raw = load_ppt_outline(self.paths)
        if outline_raw is not None and isinstance(outline_raw, dict):
            ppt_outline = outline_raw

        # 加载 image_prompts.json，按 slide_id 索引
        prompts_raw = load_image_prompts(self.paths)
        if prompts_raw is not None and isinstance(prompts_raw, dict):
            items = prompts_raw.get("items", [])
            if isinstance(items, list):
                for item in items:
                    if isinstance(item, dict):
                        sid = item.get("slide_id", "")
                        if sid:
                            image_prompts_by_slide_id[sid] = item

        # 加载 ppt_style.json
        style_raw = load_ppt_style(self.paths)
        if style_raw is not None and isinstance(style_raw, dict):
            ppt_style = style_raw

        # 计算 PPT 进度
        if ppt_outline is not None:
            slides = ppt_outline.get("slides", [])
            if isinstance(slides, list):
                news_slides = [
                    s for s in slides if isinstance(s, dict) and s.get("type") == "news_event"
                ]
                slide_count = len(slides)
                news_slide_count = len(news_slides)
                image_prompt_count = len(image_prompts_by_slide_id)
                has_cover = any(isinstance(s, dict) and s.get("type") == "cover" for s in slides)
                has_key_signals = any(
                    isinstance(s, dict) and s.get("type") == "key_signals" for s in slides
                )
                has_outro = any(isinstance(s, dict) and s.get("type") == "outro" for s in slides)

                # 检查所有 enabled 新闻是否被覆盖
                enabled_ids: set[str] = set()
                if production_state:
                    enabled_ids = {it.item_id for it in production_state.items if it.enabled}
                covered_ids = {
                    s.get("item_id")
                    for s in news_slides
                    if isinstance(s, dict) and s.get("item_id")
                }
                all_enabled_news_covered = (
                    enabled_ids.issubset(covered_ids) if enabled_ids else False
                )

                ppt_progress = {
                    "slide_count": slide_count,
                    "news_slide_count": news_slide_count,
                    "image_prompt_count": image_prompt_count,
                    "has_cover": has_cover,
                    "has_key_signals": has_key_signals,
                    "has_outro": has_outro,
                    "all_enabled_news_covered": all_enabled_news_covered,
                }

        # 构建返回
        # 加载 script_parts.json（如果存在）
        script_parts = []
        if artifacts.get("script_parts_json"):
            try:
                script_parts = read_json(self.paths.script_parts_json)
                if not isinstance(script_parts, list):
                    script_parts = []
            except Exception as e:
                logger.warning(f"读取 script_parts.json 失败: {e}")
                script_parts = []

        # v0.14.6: 通过统一 Bundle Loader 获取产物一致性状态
        from news_from_ai.serve.bundle_loader import check_ppt_bundle

        ppt_artifact_state = check_ppt_bundle(self.paths).to_dict()

        response = {
            "selected_exists": selected_exists,
            "selected": selected_data,
            "items": items,
            "materials_by_item_id": materials_by_item_id,
            "artifacts": artifacts,
            "timestamps": timestamps,
            "ppt_master_status": ppt_master_status,
            "production_state": production_state.to_dict() if production_state else None,
            "progress": progress,
            "translations_by_item_id": translations_by_item_id,
            "scripts_by_item_id": scripts_by_item_id,
            "script_parts": script_parts,
            # v0.14 PPT 字段
            "ppt_outline": ppt_outline,
            "image_prompts_by_slide_id": image_prompts_by_slide_id,
            "ppt_style": ppt_style,
            "ppt_outline_status": ppt_outline_status,
            "ppt_progress": ppt_progress,
            # v0.14.6 产物一致性状态
            "ppt_artifact_state": ppt_artifact_state,
        }

        violations = check_production_detail_response(response)
        if violations:
            logger.error("/api/production-detail response structure violation: %s", violations)
            return HTTPStatus.INTERNAL_SERVER_ERROR, {
                "error": f"response structure violation: {violations}",
            }

        return HTTPStatus.OK, response

    def _get_production_page(self) -> tuple[int, str]:
        """GET /production - 返回制作详情页"""
        template_path = Path(__file__).parent / "templates" / "production.html"
        if not template_path.exists():
            return HTTPStatus.INTERNAL_SERVER_ERROR, "制作详情页模板不存在"

        html = template_path.read_text(encoding="utf-8")
        return HTTPStatus.OK, html

    def _get_workbench(self) -> tuple[int, str]:
        """GET / - 返回工作台页面"""
        template_path = Path(__file__).parent / "templates" / "workbench.html"
        if not template_path.exists():
            return HTTPStatus.INTERNAL_SERVER_ERROR, "工作台模板不存在"

        html = template_path.read_text(encoding="utf-8")
        return HTTPStatus.OK, html

    def _get_presentation_page(self) -> tuple[int, str]:
        """GET /presentation - 返回演示策划包审阅页"""
        template_path = Path(__file__).parent / "templates" / "presentation.html"
        if not template_path.exists():
            return HTTPStatus.INTERNAL_SERVER_ERROR, "演示策划页模板不存在"

        html = template_path.read_text(encoding="utf-8")
        return HTTPStatus.OK, html

    def _get_settings_page(self) -> tuple[int, str]:
        """GET /settings - 返回设置页"""
        template_path = Path(__file__).parent / "templates" / "settings.html"
        if not template_path.exists():
            return HTTPStatus.NOT_FOUND, "设置页模板不存在，请先创建"
        html = template_path.read_text(encoding="utf-8")
        return HTTPStatus.OK, html

    def _get_ppt(self) -> tuple[int, str]:
        """GET /ppt.html - 返回 PPT 页面"""
        if not self.paths.ppt_html.exists():
            return HTTPStatus.NOT_FOUND, "PPT 不存在，请先生成播报"

        html = self.paths.ppt_html.read_text(encoding="utf-8")
        return HTTPStatus.OK, html
