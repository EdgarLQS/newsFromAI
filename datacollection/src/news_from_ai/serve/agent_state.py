"""Agent runner state manager — thread-safe singleton for PPT agent state.

v0.9: Manages the PptAgentRunner and PptCommandExecutor instances,
their states, and provides thread-safe access for API handlers.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from news_from_ai.agent_runner.claude_runner import PptAgentRunner, check_artifact_status
from news_from_ai.agent_runner.command_executor import PptCommandExecutor
from news_from_ai.agent_runner.models import (
    AgentRunResult,
    AgentState,
    CommandRunResult,
    CommandState,
)

logger = logging.getLogger(__name__)


class AgentRunnerManager:
    """线程安全的 Agent 运行管理器。

    管理：
    - PptAgentRunner 实例和状态
    - PptCommandExecutor 实例和状态
    - 运行锁（防止并发执行）
    """

    def __init__(self) -> None:
        self._agent_runner: PptAgentRunner | None = None
        self._agent_result: AgentRunResult | None = None

        self._command_executor: PptCommandExecutor | None = None
        self._command_result: CommandRunResult | None = None

        self._lock = threading.Lock()
        self._last_agent_log_path: str = ""
        self._last_command_log_path: str = ""

    @property
    def is_agent_running(self) -> bool:
        """检查 Agent 是否正在运行。"""
        with self._lock:
            return self._agent_runner is not None and self._agent_runner.is_running

    @property
    def is_command_running(self) -> bool:
        """检查命令是否正在运行。"""
        with self._lock:
            return self._command_executor is not None and self._command_executor.is_running

    @property
    def is_any_running(self) -> bool:
        """检查是否有任何任务在运行。"""
        return self.is_agent_running or self.is_command_running

    def start_agent(
        self,
        config: dict[str, Any],
        project_path: Path,
        ppt_master_root: Path,
        log_dir: Path | None = None,
        on_complete: Callable[[], object] | None = None,
    ) -> AgentRunResult:
        """启动 Agent 运行。

        后台线程等待 Agent 完成后，会自动调用 on_complete 回调（如果有）。
        这用于通知调用者释放写锁等资源。回调返回值会被忽略。

        Returns:
            AgentRunResult 初始状态。
        """
        with self._lock:
            if self._agent_runner is not None and self._agent_runner.is_running:
                return AgentRunResult(
                    state=AgentState.FAILED,
                    error="Agent 已在运行中",
                )

            runner = PptAgentRunner(
                config=config,
                project_path=project_path,
                ppt_master_root=ppt_master_root,
                log_dir=log_dir,
            )

            # 启动 Agent
            result = runner.start()
            if result.state != AgentState.RUNNING:
                return result

            self._agent_runner = runner
            self._agent_result = None
            self._last_agent_log_path = result.log_path

        # 在后台线程中等待完成，完成后自动释放资源
        def _wait_and_store() -> None:
            try:
                final_result = runner.wait()
                with self._lock:
                    self._agent_result = final_result
            finally:
                if on_complete is not None:
                    on_complete()

        thread = threading.Thread(target=_wait_and_store, daemon=True)
        thread.start()

        return result

    def cancel_agent(self) -> bool:
        """取消 Agent 运行（锁内检查状态，锁外执行终止）。"""
        with self._lock:
            if self._agent_runner is None or not self._agent_runner.is_running:
                return False
            runner = self._agent_runner
        # 在锁外执行 cancel（内部可能阻塞最多 5s 等待进程退出）
        runner.cancel()
        return True

    def get_agent_progress(self) -> dict[str, Any]:
        """获取 Agent 运行进度。

        处理竞态条件：进程退出后 _wait_and_store 线程
        尚未写入 final result 时，短暂重试后返回过渡状态。
        """
        with self._lock:
            if self._agent_runner is None:
                return {
                    "state": AgentState.NOT_STARTED.value,
                    "is_running": False,
                }

            if self._agent_result is not None:
                return self._agent_result.to_dict()

            if self._agent_runner.is_running:
                progress = self._agent_runner.get_progress()
                return {
                    "state": AgentState.RUNNING.value,
                    **progress,
                }

        # 进程已退出但 final result 尚未写入（<1ms 竞态窗口）
        import time

        time.sleep(0.3)
        with self._lock:
            if self._agent_result is not None:
                return self._agent_result.to_dict()
            if self._agent_runner and self._agent_runner.is_running:
                progress = self._agent_runner.get_progress()
                return {
                    "state": AgentState.RUNNING.value,
                    **progress,
                }
            return {
                "state": AgentState.PARTIAL.value,
                "is_running": False,
                "message": "Agent 已完成，正在检查产物状态...",
            }

    def get_agent_log_tail(self, lines: int = 200) -> str:
        """获取 Agent 日志尾部。"""
        with self._lock:
            if self._agent_runner is not None:
                return self._agent_runner.get_log_tail(lines)

            # 尝试从最后的日志文件读取
            if self._last_agent_log_path:
                log_path = Path(self._last_agent_log_path)
                if log_path.exists():
                    try:
                        all_lines = log_path.read_text(encoding="utf-8").splitlines()
                        return "\n".join(all_lines[-lines:])
                    except OSError:
                        pass
            return ""

    def run_command(
        self,
        command: str,
        ppt_master_root: Path,
        project_path: Path,
        log_dir: Path | None = None,
        timeout: float | None = None,
    ) -> CommandRunResult:
        """运行后处理命令。

        Returns:
            CommandRunResult 结果。
        """
        with self._lock:
            if self._command_executor is not None and self._command_executor.is_running:
                return CommandRunResult(
                    state=CommandState.FAILED,
                    command=command,
                    error="命令已在运行中",
                )

            executor = PptCommandExecutor(
                ppt_master_root=ppt_master_root,
                project_path=project_path,
                log_dir=log_dir,
            )

            self._command_executor = executor
            self._command_result = None

        # 执行命令
        if command == "pipeline":
            result = executor.run_pipeline(timeout=timeout)
        else:
            result = executor.run_command(command, timeout=timeout)

        with self._lock:
            self._command_result = result
            self._last_command_log_path = result.log_path

        return result

    def run_command_async(
        self,
        command: str,
        ppt_master_root: Path,
        project_path: Path,
        log_dir: Path | None = None,
        timeout: float | None = None,
        on_complete: Callable[[], object] | None = None,
    ) -> CommandRunResult:
        """异步运行后处理命令（在后台线程中）。

        命令完成后会自动调用 on_complete 回调（如果有）。
        这用于通知调用者释放写锁等资源。回调返回值会被忽略。
        """
        with self._lock:
            if self._command_executor is not None and self._command_executor.is_running:
                return CommandRunResult(
                    state=CommandState.FAILED,
                    command=command,
                    error="命令已在运行中",
                )

            executor = PptCommandExecutor(
                ppt_master_root=ppt_master_root,
                project_path=project_path,
                log_dir=log_dir,
            )

            self._command_executor = executor
            self._command_result = None

        # 使用 Event 等待后台线程确认已开始执行
        started = threading.Event()

        # 在后台线程中执行
        def _run_and_store() -> None:
            try:
                started.set()
                if command == "pipeline":
                    result = executor.run_pipeline(timeout=timeout)
                else:
                    result = executor.run_command(command, timeout=timeout)
                with self._lock:
                    self._command_result = result
            finally:
                if on_complete is not None:
                    on_complete()

        thread = threading.Thread(target=_run_and_store, daemon=True)
        thread.start()
        started.wait(timeout=5)

        return CommandRunResult(
            state=CommandState.RUNNING,
            command=command,
        )

    def cancel_command(self) -> bool:
        """取消命令运行（锁内检查状态，锁外执行终止）。"""
        with self._lock:
            if self._command_executor is None or not self._command_executor.is_running:
                return False
            executor = self._command_executor
        executor.cancel()
        return True

    def get_command_progress(self) -> dict[str, Any]:
        """获取命令运行进度。

        处理竞态条件：命令退出后 _run_and_store 线程
        尚未写入 final result 时，短暂重试后返回过渡状态。
        """
        with self._lock:
            if self._command_result is not None:
                return self._command_result.to_dict()

            if self._command_executor is not None and self._command_executor.is_running:
                return {
                    "state": CommandState.RUNNING.value,
                    "is_running": True,
                }

            if self._command_executor is None:
                return {
                    "state": CommandState.NOT_STARTED.value,
                    "is_running": False,
                }

        # 命令已退出但 result 尚未写入（<1ms 竞态窗口）
        import time
        time.sleep(0.3)
        with self._lock:
            if self._command_result is not None:
                return self._command_result.to_dict()
            if self._command_executor and self._command_executor.is_running:
                return {
                    "state": CommandState.RUNNING.value,
                    "is_running": True,
                }
            return {
                "state": CommandState.NOT_STARTED.value,
                "is_running": False,
            }

    def get_command_log_tail(self, lines: int = 100) -> str:
        """获取命令日志尾部。"""
        with self._lock:
            if self._command_executor is not None:
                return self._command_executor.get_log_tail(lines)

            if self._last_command_log_path:
                log_path = Path(self._last_command_log_path)
                if log_path.exists():
                    try:
                        all_lines = log_path.read_text(encoding="utf-8").splitlines()
                        return "\n".join(all_lines[-lines:])
                    except OSError:
                        pass
            return ""

    def get_artifact_status(self, project_path: Path) -> dict[str, Any]:
        """获取项目产物状态。"""
        artifacts = check_artifact_status(project_path)
        return artifacts.to_dict()


# 全局 Agent 运行管理器实例
agent_runner_manager = AgentRunnerManager()
