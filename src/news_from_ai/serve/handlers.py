"""API 请求处理器"""

from __future__ import annotations

import logging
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

    def __init__(self, config: dict[str, Any], paths: Any) -> None:
        self.config = config
        self.paths = paths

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
            else:
                return HTTPStatus.METHOD_NOT_ALLOWED, {"error": "不支持的 HTTP 方法"}
        except Exception as e:
            logger.exception(f"处理请求时发生错误: {e}")
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"服务器内部错误: {str(e)}"}

    def _handle_get(self, path: str) -> tuple[int, dict[str, Any] | str]:
        """处理 GET 请求"""
        # 解析带参数的路径
        path_base = path.split("?")[0]

        if path_base == "/api/status":
            return self._get_status()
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
        elif path_base == "/":
            return self._get_workbench()
        elif path_base == "/production":
            return self._get_production_page()
        elif path_base == "/ppt.html":
            return self._get_ppt()
        else:
            return HTTPStatus.NOT_FOUND, {"error": "资源不存在"}

    def _handle_post(self, path: str, body: dict[str, Any]) -> tuple[int, dict[str, Any] | str]:
        """处理 POST 请求"""
        if path == "/api/run-pipeline":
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
        else:
            return HTTPStatus.NOT_FOUND, {"error": "资源不存在"}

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
        }

        # 获取任务状态
        task_status = task_state_manager.get_status()

        response = {
            "artifacts": artifacts,
            **task_status,
        }

        violations = check_status_response(response)
        if violations:
            logger.error(
                "/api/status response structure violation: %s", violations
            )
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
            ppt_master_root, root_exists, trailing_space_warning = (
                resolve_ppt_master_root(self.config)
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
                "未配置 ppt-master 根目录"
                if ppt_master_root is None
                else "ppt-master 根目录不存在"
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
            logger.error(
                "/api/candidate response structure violation: %s", violations
            )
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
            from news_from_ai.storage.json_io import write_json

            self.paths.ensure_output_dir()
            selected_at = (
                datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            )
            selected_file = SelectedFile(
                date=self.paths.date,
                selected_at=selected_at,
                items=selected_items,
            )
            write_json(self.paths.selected_json, selected_file.to_dict())

            logger.info(f"已保存选择: {self.paths.selected_json} ({len(selected_items)} 条)")

            return HTTPStatus.OK, {
                "message": "选择已保存，可以点击生成播报",
                "count": len(selected_items),
            }
        finally:
            task_state_manager.release_write_lock()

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
                    f"不允许的命令: {command}。"
                    "白名单: validate, notes, finalize, export, pipeline"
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
                        mtimes = [
                            p.stat().st_mtime
                            for p in path.rglob("*")
                            if p.is_file()
                        ]
                        if mtimes:
                            ts = datetime.fromtimestamp(max(mtimes), tz=UTC).isoformat()
                        else:
                            ts = None
                    else:
                        ts = datetime.fromtimestamp(
                            path.stat().st_mtime, tz=UTC
                        ).isoformat()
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
                        logger.error(
                            "selected.json structure validation failed: %s", e
                        )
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
            news_context_path = (
                self.paths.ppt_project_dir / "analysis" / "news_context.json"
            )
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
                                validated_ctx.tags or validated_ctx.authors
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
                    "has_materials": isinstance(
                        item.get("has_materials"), bool
                    ) and item["has_materials"],
                    "content_excerpt": item.get("content_excerpt"),
                    "external_links": _safe_list(item.get("external_links")),
                    "image_candidates": _safe_list(item.get("image_candidates")),
                    "source": "selected_items",
                    }

        # ppt_master 状态
        ppt_master_status = self._get_ppt_master_status()[1]

        # 构建返回
        response = {
            "selected_exists": selected_exists,
            "selected": selected_data,
            "items": items,
            "materials_by_item_id": materials_by_item_id,
            "artifacts": artifacts,
            "timestamps": timestamps,
            "ppt_master_status": ppt_master_status,
        }

        violations = check_production_detail_response(response)
        if violations:
            logger.error(
                "/api/production-detail response structure violation: %s", violations
            )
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

    def _get_ppt(self) -> tuple[int, str]:
        """GET /ppt.html - 返回 PPT 页面"""
        if not self.paths.ppt_html.exists():
            return HTTPStatus.NOT_FOUND, "PPT 不存在，请先生成播报"

        html = self.paths.ppt_html.read_text(encoding="utf-8")
        return HTTPStatus.OK, html
