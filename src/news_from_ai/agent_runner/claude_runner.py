"""PPT Agent Runner — launches Claude Code CLI to generate PPT.

v0.9: Manages subprocess lifecycle, log capture, cancellation, timeout,
and artifact status checking after Claude completes.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from news_from_ai.agent_runner.models import (
    AgentRunResult,
    AgentState,
    ArtifactStatus,
    now_iso,
)

logger = logging.getLogger(__name__)

# stream-json 事件类型中可能包含消息的字段
_STREAM_MSG_KEYS = ("message", "content", "text", "assistant", "result")


def resolve_claude_command(config: dict[str, Any]) -> str:
    """从配置中解析 Claude CLI 路径。

    优先级：
    1. agent_runner.command 配置
    2. NEWS_FROM_AI_CLAUDE_COMMAND 环境变量
    3. shutil.which("claude")
    4. 常见默认路径

    Raises:
        FileNotFoundError: 找不到 Claude CLI
    """
    runner_cfg = config.get("agent_runner", {}) or {}

    # 1. 配置文件
    cfg_cmd = runner_cfg.get("command")
    if cfg_cmd:
        cmd_path = Path(str(cfg_cmd)).expanduser()
        if cmd_path.exists():
            return str(cmd_path)

    # 2. 环境变量
    env_cmd = os.environ.get("NEWS_FROM_AI_CLAUDE_COMMAND")
    if env_cmd:
        env_path = Path(env_cmd).expanduser()
        if env_path.exists():
            return str(env_path)

    # 3. which
    which_cmd = shutil.which("claude")
    if which_cmd:
        return which_cmd

    # 4. 常见默认路径
    default_paths = [
        Path.home() / ".nvm/versions/node/v24.14.1/bin/claude",
        Path.home() / ".nvm/versions/node/v22.0.0/bin/claude",
        Path("/usr/local/bin/claude"),
        Path("/opt/homebrew/bin/claude"),
    ]
    for p in default_paths:
        if p.exists():
            return str(p)

    raise FileNotFoundError(
        "找不到 Claude CLI。请通过以下任一方式指定：\n"
        "  1. 在 config.yaml 中设置 agent_runner.command\n"
        "  2. 设置环境变量 NEWS_FROM_AI_CLAUDE_COMMAND\n"
        "  3. 确保 claude 在 PATH 中"
    )


def check_artifact_status(
    project_path: Path,
    manifest_data: dict[str, Any] | None = None,
) -> ArtifactStatus:
    """检查 PPT 项目的产物状态。

    检查 svg_output/, notes/, svg_final/, exports/*.pptx 目录和文件。

    Args:
        project_path: 项目包目录路径
        manifest_data: 已加载的 manifest 数据（可选，用于陈旧检测）

    Returns:
        ArtifactStatus 对象
    """
    status = ArtifactStatus()

    # svg_output/
    svg_output_dir = project_path / "svg_output"
    if svg_output_dir.exists():
        status.svg_output_count = len(list(svg_output_dir.glob("*.svg")))

    # notes/
    notes_dir = project_path / "notes"
    if notes_dir.exists():
        status.notes_count = len(list(notes_dir.glob("*.md")))

    # svg_final/
    svg_final_dir = project_path / "svg_final"
    if svg_final_dir.exists():
        status.svg_final_count = len(list(svg_final_dir.glob("*.svg")))

    # exports/*.pptx
    exports_dir = project_path / "exports"
    if exports_dir.exists():
        pptx_files = sorted(
            exports_dir.glob("*.pptx"),
            key=lambda f: f.stat().st_mtime,
            reverse=True,
        )
        status.pptx_files = [str(f) for f in pptx_files]
        if pptx_files:
            status.latest_pptx = str(pptx_files[0])

    # manifest
    manifest_path = project_path / "ppt_master_manifest.json"
    if manifest_path.exists():
        status.has_manifest = True
        status.manifest_path = str(manifest_path)

        # 加载 manifest 获取 project_hash
        if manifest_data is None:
            try:
                with open(manifest_path, encoding="utf-8") as f:
                    manifest_data = json.load(f)
            except (json.JSONDecodeError, OSError):
                manifest_data = {}

        status.project_hash = manifest_data.get("project_hash")

    # 陈旧检测 — 比较 mtime
    if manifest_path.exists() and manifest_data:
        try:
            manifest_mtime = manifest_path.stat().st_mtime
        except OSError:
            manifest_mtime = 0

        # PPTX 陈旧检测
        if status.latest_pptx:
            try:
                pptx_mtime = Path(status.latest_pptx).stat().st_mtime
                if pptx_mtime < manifest_mtime:
                    status.is_stale_pptx = True
            except OSError:
                pass

        # SVG 陈旧检测
        if status.svg_output_count > 0 and svg_output_dir.exists():
            try:
                latest_svg = max(
                    svg_output_dir.glob("*.svg"),
                    key=lambda f: f.stat().st_mtime,
                )
                svg_mtime = latest_svg.stat().st_mtime
                if svg_mtime < manifest_mtime:
                    status.is_stale_svg = True
            except (OSError, ValueError):
                pass

    return status


def determine_agent_state(
    exit_code: int | None,
    artifacts: ArtifactStatus,
    was_cancelled: bool = False,
    was_timeout: bool = False,
) -> AgentState:
    """根据退出码和产物状态确定最终 Agent 状态。

    判断原则：
    - 取消 → cancelled
    - 超时 → timeout
    - 退出码非 0 且无 PPTX → failed
    - 退出码为 0 但有 PPTX → pptx_ready
    - 退出码为 0 但只有 SVG → svg_ready 或 svg_partial
    - 退出码为 0 有 SVG + notes + finalize 产物 → postprocess_ready
    """
    if was_cancelled:
        return AgentState.CANCELLED
    if was_timeout:
        return AgentState.TIMEOUT

    has_pptx = len(artifacts.pptx_files) > 0
    has_svg = artifacts.svg_output_count > 0 or artifacts.svg_final_count > 0
    has_notes = artifacts.notes_count > 0

    if has_pptx:
        if artifacts.is_stale_pptx:
            return AgentState.STALE_PPTX
        return AgentState.PPTX_READY

    if exit_code is not None and exit_code != 0:
        # 非零退出码
        if has_svg:
            if artifacts.is_stale_svg:
                return AgentState.STALE_SVG
            if artifacts.svg_output_count < 3:
                return AgentState.SVG_PARTIAL
            return AgentState.SVG_READY
        return AgentState.FAILED

    # 退出码为 0（或 None — 进程被重定向结束）
    if has_svg and has_notes:
        # 检查是否有 finalize 产物（svg_final/ 目录非空）
        if artifacts.svg_final_count > 0:
            return AgentState.POSTPROCESS_READY
        if artifacts.is_stale_svg:
            return AgentState.STALE_SVG
        return AgentState.SVG_READY

    if has_svg:
        if artifacts.is_stale_svg:
            return AgentState.STALE_SVG
        if artifacts.svg_output_count < 3:
            return AgentState.SVG_PARTIAL
        return AgentState.SVG_READY

    return AgentState.PARTIAL


class PptAgentRunner:
    """PPT Agent 运行器 — 管理 Claude Code CLI 子进程。

    功能：
    - 启动 Claude Code CLI 并通过 stdin 传入 prompt
    - 实时读取 stdout/stderr 写入日志
    - 解析 stream-json 输出
    - 支持取消（terminate → kill）
    - 支持最长运行时间超时
    - 结束后检查产物状态
    """

    def __init__(
        self,
        config: dict[str, Any],
        project_path: Path,
        ppt_master_root: Path,
        log_dir: Path | None = None,
    ) -> None:
        self.config = config
        self.project_path = project_path
        self.ppt_master_root = ppt_master_root
        self.log_dir = log_dir or (Path.cwd() / "logs")

        runner_cfg = config.get("agent_runner", {}) or {}
        self.permission_mode = runner_cfg.get("permission_mode", "acceptEdits")
        self.model = runner_cfg.get("model")
        self.max_runtime_minutes = runner_cfg.get("max_runtime_minutes", 45)

        self._process: subprocess.Popen[str] | None = None
        self._log_file: Path | None = None
        self._log_fh: Any = None
        self._reader_thread: threading.Thread | None = None
        self._last_message: str = ""
        self._started_at: str | None = None
        self._finished_at: str | None = None
        self._was_cancelled = False
        self._was_timeout = False
        self._exit_code: int | None = None
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        """检查是否正在运行。"""
        return self._process is not None and self._process.poll() is None

    def _build_command(self) -> list[str]:
        """构建 Claude CLI 命令。"""
        claude_cmd = resolve_claude_command(self.config)
        cmd = [
            claude_cmd,
            "-p",
            "--verbose",
            "--output-format", "stream-json",
            "--permission-mode", self.permission_mode,
            "--add-dir", str(self.ppt_master_root),
            "--add-dir", str(self.project_path),
        ]
        if self.model:
            cmd.extend(["--model", str(self.model)])
        return cmd

    def _read_prompt(self) -> str:
        """从项目包读取 ppt_master_prompt.md。"""
        prompt_path = self.project_path / "ppt_master_prompt.md"
        if not prompt_path.exists():
            raise FileNotFoundError(
                f"缺少 Agent 提示词文件: {prompt_path}\n"
                "请先导出 PPT 项目包。"
            )
        return prompt_path.read_text(encoding="utf-8")

    def _init_log(self) -> Path:
        """初始化日志文件。"""
        self.log_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = self.log_dir / f"{timestamp}_ppt-agent.log"
        self._log_file = log_path
        self._log_fh = open(log_path, "w", encoding="utf-8")  # noqa: SIM115
        return log_path

    def _write_log(self, line: str) -> None:
        """写入一行日志。"""
        if self._log_fh:
            self._log_fh.write(line + "\n")
            self._log_fh.flush()

    def _parse_stream_json(self, line: str) -> str | None:
        """解析 stream-json 行，提取最后消息。

        stream-json 格式示例：
        {"type": "assistant", "message": {"content": [{"type": "text", "text": "..." }]}}
        {"type": "result", "result": "..."}
        """
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return None

        event_type = data.get("type", "")

        # 提取消息文本
        text_parts: list[str] = []

        if event_type == "assistant":
            message = data.get("message", {})
            content = message.get("content", [])
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        text_parts.append(block.get("text", ""))
            elif isinstance(content, str):
                text_parts.append(content)
        elif event_type == "result":
            result = data.get("result", "")
            if isinstance(result, str):
                text_parts.append(result)
        else:
            # 其他事件类型，尝试提取通用字段
            for key in _STREAM_MSG_KEYS:
                val = data.get(key)
                if isinstance(val, str) and val.strip():
                    text_parts.append(val)

        if text_parts:
            return "\n".join(text_parts)
        return None

    def _reader_worker(self) -> None:
        """后台线程：读取子进程 stdout 并写入日志。"""
        if self._process is None or self._process.stdout is None:
            return

        try:
            for raw_line in self._process.stdout:
                line = raw_line.rstrip("\n\r")
                if not line:
                    continue

                # 写入原始日志
                self._write_log(line)

                # 尝试解析 stream-json
                msg = self._parse_stream_json(line)
                if msg:
                    with self._lock:
                        self._last_message = msg
        except Exception as e:
            logger.warning(f"读取 Agent 输出时出错: {e}")

    def start(self) -> AgentRunResult:
        """启动 Agent 运行。

        Returns:
            AgentRunResult（初始状态，state=RUNNING 或错误）
        """
        self._started_at = now_iso()

        # 读取 prompt
        try:
            prompt = self._read_prompt()
        except FileNotFoundError as e:
            return AgentRunResult(
                state=AgentState.FAILED,
                error=str(e),
                started_at=self._started_at,
            )

        # 解析 Claude CLI 路径
        try:
            cmd = self._build_command()
        except FileNotFoundError as e:
            return AgentRunResult(
                state=AgentState.FAILED,
                error=str(e),
                started_at=self._started_at,
            )

        # 初始化日志
        log_path = self._init_log()
        self._write_log(f"# PPT Agent Run started at {self._started_at}")
        self._write_log(f"# Command: {' '.join(cmd)}")
        self._write_log(f"# Project: {self.project_path}")
        self._write_log(f"# ppt-master root: {self.ppt_master_root}")
        self._write_log("---")

        # 启动子进程
        try:
            self._process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=str(self.ppt_master_root),
                text=True,
                bufsize=1,
            )
        except Exception as e:
            self._write_log(f"[ERROR] 启动 Claude CLI 失败: {e}")
            self._cleanup()
            return AgentRunResult(
                state=AgentState.FAILED,
                error=f"启动 Claude CLI 失败: {e}",
                log_path=str(log_path),
                started_at=self._started_at,
            )

        # 启动后台读取线程（先启动 reader，避免 stdin 写入阻塞时无人读 stdout）
        self._reader_thread = threading.Thread(
            target=self._reader_worker,
            daemon=True,
        )
        self._reader_thread.start()

        # 在后台线程中写入 stdin，防止 prompt 超过 64KB 管道缓冲区时死锁
        def _write_stdin() -> None:
            try:
                if self._process and self._process.stdin:
                    self._process.stdin.write(prompt)
                    self._process.stdin.close()
            except Exception as e:
                logger.warning(f"写入 prompt 到 stdin 失败: {e}")

        stdin_thread = threading.Thread(target=_write_stdin, daemon=True)
        stdin_thread.start()

        return AgentRunResult(
            state=AgentState.RUNNING,
            log_path=str(log_path),
            started_at=self._started_at,
        )

    def wait(self, timeout: float | None = None) -> AgentRunResult:
        """等待 Agent 完成并返回结果。

        Args:
            timeout: 可选的等待超时（秒）。如果不指定，使用 max_runtime_minutes。

        Returns:
            AgentRunResult 最终结果
        """
        if self._process is None:
            return AgentRunResult(
                state=AgentState.FAILED,
                error="Agent 未启动",
            )

        max_seconds = (timeout or self.max_runtime_minutes * 60)

        # 等待进程完成，同时检查超时
        start_time = time.monotonic()
        while True:
            poll = self._process.poll()
            if poll is not None:
                self._exit_code = poll
                break

            elapsed = time.monotonic() - start_time
            if elapsed > max_seconds:
                self._was_timeout = True
                self._terminate_process()
                break

            time.sleep(0.5)

        self._finished_at = now_iso()

        # 等待 reader 线程完成（stdout 已含 stderr 输出）
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=5)

        # 计算持续时间
        duration = 0.0
        if self._started_at:
            try:
                started = datetime.fromisoformat(self._started_at)
                finished = datetime.fromisoformat(self._finished_at or now_iso())
                duration = (finished - started).total_seconds()
            except ValueError:
                pass

        # 检查产物状态
        manifest_data = self._load_manifest()
        artifacts = check_artifact_status(self.project_path, manifest_data)

        with self._lock:
            last_msg = self._last_message

        # 确定最终状态
        state = determine_agent_state(
            exit_code=self._exit_code,
            artifacts=artifacts,
            was_cancelled=self._was_cancelled,
            was_timeout=self._was_timeout,
        )

        # 检查是否遇到权限问题
        if state == AgentState.FAILED and self._check_permission_issue():
            state = AgentState.NEEDS_MANUAL_PERMISSION

        self._write_log("---")
        self._write_log(f"# Agent finished at {self._finished_at}")
        self._write_log(f"# State: {state.value}")
        self._write_log(f"# Exit code: {self._exit_code}")
        self._write_log(f"# Duration: {duration:.1f}s")

        self._cleanup()

        return AgentRunResult(
            state=state,
            exit_code=self._exit_code,
            log_path=str(self._log_file) if self._log_file else "",
            started_at=self._started_at,
            finished_at=self._finished_at,
            duration_seconds=duration,
            last_message=last_msg,
            artifacts=artifacts,
            error=self._get_error_message(state),
        )

    def cancel(self) -> None:
        """取消 Agent 运行。

        先 terminate()，等待短超时，未退出则 kill()。
        """
        self._was_cancelled = True
        self._terminate_process()

    def _terminate_process(self) -> None:
        """终止子进程。"""
        if self._process is None:
            return

        if self._process.poll() is not None:
            return

        # 先尝试 terminate
        try:
            self._process.terminate()
        except OSError:
            pass

        # 等待短暂超时
        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            # 强制 kill
            try:
                self._process.kill()
            except OSError:
                pass

    def _check_permission_issue(self) -> bool:
        """检查子进程输出正文中是否有明确的权限阻塞语句。

        只扫描非日志头（非 # 开头）行，避免 --permission-mode 触发误判。
        使用多词短语匹配，避免 "allow"、"permission" 等宽泛词触发误报。
        """
        if not self._log_file or not self._log_file.exists():
            return False

        try:
            # 只读日志尾部，避免 45 分钟会话全量读取
            tail = self.get_log_tail(lines=200)

            # 排除日志头部注释行（# 开头），只检查子进程输出正文
            body_lines = [
                line for line in tail.splitlines()
                if not line.startswith("#") and line.strip()
            ]
            body = "\n".join(body_lines)

            # 使用明确的多词短语，避免 "allow"、"permission" 等宽泛词误报
            permission_keywords = [
                "permission denied",
                "blocked by permission",
                "requires permission",
                "needs your permission",
                "approve this request",
                "permission required",
                "authorize this operation",
            ]
            return any(kw.lower() in body.lower() for kw in permission_keywords)
        except OSError:
            return False

    def _get_error_message(self, state: AgentState) -> str | None:
        """根据状态生成错误消息。"""
        if state == AgentState.CANCELLED:
            return "用户取消了 Agent 运行"
        if state == AgentState.TIMEOUT:
            return f"Agent 运行超时（超过 {self.max_runtime_minutes} 分钟）"
        if state == AgentState.NEEDS_MANUAL_PERMISSION:
            return (
                "Claude 非交互模式遇到权限阻塞。\n"
                "请改用手动 Agent 或在配置中调整权限模式。"
            )
        if state == AgentState.FAILED:
            with self._lock:
                last = self._last_message
            msg = last[:200] if last else "无详细信息"
            return f"Agent 运行失败（退出码: {self._exit_code}）: {msg}"
        return None

    def _load_manifest(self) -> dict[str, Any] | None:
        """加载项目 manifest。"""
        manifest_path = self.project_path / "ppt_master_manifest.json"
        if not manifest_path.exists():
            return None
        try:
            with open(manifest_path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    def _cleanup(self) -> None:
        """清理资源。"""
        if self._log_fh:
            try:
                self._log_fh.close()
            except Exception:
                pass
            self._log_fh = None

    def get_progress(self) -> dict[str, Any]:
        """获取当前运行进度（用于 API 轮询）。"""
        with self._lock:
            last_msg = self._last_message

        elapsed = 0.0
        if self._started_at:
            try:
                started = datetime.fromisoformat(self._started_at)
                elapsed = (datetime.now() - started).total_seconds()
            except ValueError:
                pass

        return {
            "is_running": self.is_running,
            "started_at": self._started_at,
            "elapsed_seconds": elapsed,
            "last_message": last_msg,
            "log_path": str(self._log_file) if self._log_file else "",
        }

    def get_log_tail(self, lines: int = 200) -> str:
        """获取日志尾部内容。"""
        if not self._log_file or not self._log_file.exists():
            return ""
        try:
            all_lines = self._log_file.read_text(encoding="utf-8").splitlines()
            return "\n".join(all_lines[-lines:])
        except OSError:
            return ""
