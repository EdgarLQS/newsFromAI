"""PPT 后处理命令执行器。

v0.9: 支持白名单命令（validate, notes, finalize, export, pipeline）的
执行、取消、超时和日志记录。
"""

from __future__ import annotations

import json
import logging
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from news_from_ai.agent_runner.claude_runner import check_artifact_status
from news_from_ai.agent_runner.models import (
    ArtifactStatus,
    CommandRunResult,
    CommandState,
    now_iso,
)

logger = logging.getLogger(__name__)

# 白名单命令
ALLOWED_COMMANDS = frozenset({"validate", "notes", "finalize", "export"})

# pipeline 伪命令 = 顺序执行 notes → finalize → export
PIPELINE_COMMANDS = ["notes", "finalize", "export"]

# 命令预期产物检查
COMMAND_ARTIFACT_CHECKS: dict[str, str] = {
    "validate": "",  # 只检查退出码
    "notes": "notes/*.md",
    "finalize": "svg_final/",
    "export": "exports/*.pptx",
}

# 默认命令超时（秒）
DEFAULT_COMMAND_TIMEOUT = 600  # 10 分钟


def is_allowed_command(command: str) -> bool:
    """检查命令是否在白名单中。"""
    return command in ALLOWED_COMMANDS or command == "pipeline"


def _find_ppt_master_scripts(ppt_master_root: Path) -> dict[str, str]:
    """在 ppt-master 中查找后处理脚本路径。

    查找顺序：
    1. ppt-master/scripts/ppt（统一入口，调用方式 [scripts/ppt, command, project_path]）
    2. ppt-master/scripts/{command}.sh 或 {command}.py（独立脚本）

    回退：npm run / npx / ppt-master CLI。
    """
    scripts: dict[str, str] = {}
    scripts_dir = ppt_master_root / "scripts"

    # 优先检测 scripts/ppt 统一入口
    ppt_bin = scripts_dir / "ppt"
    if ppt_bin.exists() and ppt_bin.is_file():
        for cmd_name in ALLOWED_COMMANDS:
            scripts[cmd_name] = str(ppt_bin)
        return scripts

    # 逐个查找独立脚本
    for cmd_name in ALLOWED_COMMANDS:
        for ext in (".sh", ".py", ""):
            candidate = scripts_dir / f"{cmd_name}{ext}"
            if candidate.exists() and candidate.is_file():
                scripts[cmd_name] = str(candidate)
                break

    return scripts


def _build_command_args(
    command: str,
    ppt_master_root: Path,
    project_path: Path,
) -> list[str]:
    """构建命令参数列表。

    优先使用 scripts/ 下的脚本，否则尝试 npx ppt-master <command>。
    """
    scripts = _find_ppt_master_scripts(ppt_master_root)

    if command in scripts:
        script_path = scripts[command]
        if script_path.endswith(".sh"):
            return ["bash", script_path, str(project_path)]
        elif script_path.endswith(".py"):
            return ["python3", script_path, str(project_path)]
        else:
            # 统一入口（如 scripts/ppt），调用方式：<entry> <command> <project_path>
            return [script_path, command, str(project_path)]

    # 尝试 npx ppt-master 或 npm run
    # 检查 ppt-master 是否有 package.json 且有对应的 npm script
    package_json = ppt_master_root / "package.json"
    if package_json.exists():
        try:
            with open(package_json, encoding="utf-8") as f:
                pkg = json.load(f)
            npm_scripts = pkg.get("scripts", {})
            if command in npm_scripts:
                return ["npm", "run", command, "--", str(project_path)]
        except (json.JSONDecodeError, OSError):
            pass

    # 回退：直接调用 ppt-master CLI（假设全局安装或在 PATH 中）
    return ["ppt-master", command, str(project_path)]


class PptCommandExecutor:
    """PPT 后处理命令执行器。

    管理子进程执行白名单命令，支持：
    - 实时日志记录
    - 取消（terminate → kill）
    - 超时
    - 产物校验
    - pipeline 模式（顺序执行多个命令）
    """

    def __init__(
        self,
        ppt_master_root: Path,
        project_path: Path,
        log_dir: Path | None = None,
        default_timeout: float = DEFAULT_COMMAND_TIMEOUT,
    ) -> None:
        self.ppt_master_root = ppt_master_root
        self.project_path = project_path
        self.log_dir = log_dir or (Path.cwd() / "logs")
        self.default_timeout = default_timeout

        self._process: subprocess.Popen[str] | None = None
        self._log_file: Path | None = None
        self._log_fh: Any = None
        self._reader_thread: threading.Thread | None = None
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

    def _init_log(self, command: str) -> Path:
        """初始化日志文件。"""
        self.log_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        log_path = self.log_dir / f"{timestamp}_ppt-cmd-{command}.log"
        self._log_file = log_path
        self._log_fh = open(log_path, "w", encoding="utf-8")  # noqa: SIM115
        return log_path

    def _write_log(self, line: str) -> None:
        """写入一行日志。"""
        if self._log_fh:
            self._log_fh.write(line + "\n")
            self._log_fh.flush()

    def _reader_worker(self) -> None:
        """后台线程：读取子进程 stdout（含 stderr）并写入日志。"""
        if self._process is None:
            return

        # 读取 stdout（stderr 已合并到 stdout）
        if self._process.stdout:
            try:
                for raw_line in self._process.stdout:
                    line = raw_line.rstrip("\n\r")
                    if line:
                        self._write_log(line)
            except Exception as e:
                logger.warning(f"读取命令输出时出错: {e}")

    def run_command(
        self,
        command: str,
        timeout: float | None = None,
    ) -> CommandRunResult:
        """执行单个白名单命令。

        Args:
            command: 命令名（validate/notes/finalize/export）
            timeout: 超时秒数

        Returns:
            CommandRunResult 结果
        """
        if not is_allowed_command(command):
            return CommandRunResult(
                state=CommandState.FAILED,
                command=command,
                error=f"不允许的命令: {command}。白名单: {', '.join(sorted(ALLOWED_COMMANDS))}",
            )

        # 重置跨调用状态，避免前一次调用的 was_cancelled/was_timeout 残留
        self._was_cancelled = False
        self._was_timeout = False

        self._started_at = now_iso()
        log_path = self._init_log(command)

        self._write_log(f"# PPT Command: {command}")
        self._write_log(f"# Started at: {self._started_at}")
        self._write_log(f"# Project: {self.project_path}")
        self._write_log(f"# ppt-master root: {self.ppt_master_root}")
        self._write_log("---")

        # 构建命令
        cmd_args = _build_command_args(command, self.ppt_master_root, self.project_path)
        self._write_log(f"# Command args: {' '.join(cmd_args)}")

        # 启动子进程
        try:
            self._process = subprocess.Popen(
                cmd_args,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=str(self.ppt_master_root),
                text=True,
                bufsize=1,
            )
        except Exception as e:
            self._write_log(f"[ERROR] 启动命令失败: {e}")
            self._cleanup()
            self._finished_at = now_iso()
            return CommandRunResult(
                state=CommandState.FAILED,
                command=command,
                error=f"启动命令失败: {e}",
                log_path=str(log_path),
                started_at=self._started_at,
                finished_at=self._finished_at,
            )

        # 后台读取输出
        self._reader_thread = threading.Thread(
            target=self._reader_worker,
            daemon=True,
        )
        self._reader_thread.start()

        # 等待完成
        max_seconds = timeout or self.default_timeout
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

            time.sleep(0.3)

        self._finished_at = now_iso()

        # 等待 reader 线程
        if self._reader_thread and self._reader_thread.is_alive():
            self._reader_thread.join(timeout=5)

        # 计算持续时间
        duration = 0.0
        try:
            started = datetime.fromisoformat(self._started_at)
            finished = datetime.fromisoformat(self._finished_at)
            duration = (finished - started).total_seconds()
        except ValueError:
            pass

        # 检查产物
        manifest_data = self._load_manifest()
        artifacts = check_artifact_status(self.project_path, manifest_data)

        # 确定状态
        if self._was_cancelled:
            state = CommandState.CANCELLED
        elif self._was_timeout:
            state = CommandState.TIMEOUT
        elif self._exit_code == 0:
            state = CommandState.SUCCESS
        else:
            state = CommandState.FAILED

        # 验证产物
        error: str | None = None
        if state == CommandState.SUCCESS:
            artifact_check = COMMAND_ARTIFACT_CHECKS.get(command, "")
            if artifact_check and not self._check_artifact(artifact_check):
                error = f"命令 {command} 成功但预期产物不存在: {artifact_check}"
                state = CommandState.FAILED
        elif state == CommandState.FAILED:
            error = f"命令 {command} 失败（退出码: {self._exit_code}）"
        elif state == CommandState.TIMEOUT:
            error = f"命令 {command} 超时（超过 {max_seconds} 秒）"
        elif state == CommandState.CANCELLED:
            error = "用户取消了命令"

        self._write_log("---")
        self._write_log(f"# Command finished at {self._finished_at}")
        self._write_log(f"# State: {state.value}")
        self._write_log(f"# Exit code: {self._exit_code}")

        self._cleanup()

        return CommandRunResult(
            state=state,
            command=command,
            exit_code=self._exit_code,
            log_path=str(log_path),
            started_at=self._started_at,
            finished_at=self._finished_at,
            duration_seconds=duration,
            error=error,
            artifacts=artifacts,
        )

    def _pipeline_write_log(self, text: str) -> None:
        """写入 pipeline 日志（不受 run_command 日志覆盖影响）。"""
        if self._log_fh:
            self._log_fh.write(text + "\n")
            self._log_fh.flush()

    def run_pipeline(self, timeout: float | None = None) -> CommandRunResult:
        """执行推荐流水线：notes → finalize → export。

        任一命令失败则停止并返回该命令的结果。
        """
        # Save pipeline start time BEFORE any run_command calls
        # (run_command overwrites self._started_at on each invocation)
        pipeline_started_at = now_iso()
        self._started_at = pipeline_started_at
        log_path = self._init_log("pipeline")

        self._pipeline_write_log("# PPT Pipeline: notes → finalize → export")
        self._pipeline_write_log(f"# Started at: {self._started_at}")
        self._pipeline_write_log("---")

        all_artifacts = ArtifactStatus()
        total_duration = 0.0

        for cmd in PIPELINE_COMMANDS:
            if self._was_cancelled:
                self._finished_at = now_iso()
                self._cleanup()
                return CommandRunResult(
                    state=CommandState.CANCELLED,
                    command="pipeline",
                    error="流水线被用户取消",
                    log_path=str(log_path),
                    started_at=pipeline_started_at,
                    finished_at=self._finished_at,
                    duration_seconds=total_duration,
                    artifacts=all_artifacts,
                )

            self._pipeline_write_log(f"\n## Running: {cmd}")

            # run_command 会覆盖 self._log_fh 和 self._log_file，
            # 需要在前后保存/恢复
            saved_log_fh = self._log_fh
            saved_log_file = self._log_file
            self._log_fh = None
            self._log_file = None

            result = self.run_command(cmd, timeout=timeout)
            total_duration += result.duration_seconds

            # 恢复 pipeline 日志句柄和文件路径
            self._log_fh = saved_log_fh
            self._log_file = saved_log_file

            self._pipeline_write_log(f"## {cmd} finished: {result.state.value}")

            # 保留从上次成功步骤累积的产物
            if result.state == CommandState.SUCCESS:
                all_artifacts = result.artifacts

            if result.state != CommandState.SUCCESS:
                self._finished_at = now_iso()
                self._cleanup()
                return CommandRunResult(
                    state=result.state,
                    command="pipeline",
                    exit_code=result.exit_code,
                    log_path=str(log_path),
                    started_at=pipeline_started_at,
                    finished_at=self._finished_at,
                    duration_seconds=total_duration,
                    error=f"流水线在 {cmd} 步骤失败: {result.error or ''}",
                    artifacts=all_artifacts,
                )

        self._finished_at = now_iso()
        self._cleanup()

        return CommandRunResult(
            state=CommandState.SUCCESS,
            command="pipeline",
            exit_code=0,
            log_path=str(log_path),
            started_at=pipeline_started_at,
            finished_at=self._finished_at,
            duration_seconds=total_duration,
            artifacts=all_artifacts,
        )

    def cancel(self) -> None:
        """取消命令运行。"""
        self._was_cancelled = True
        self._terminate_process()

    def _terminate_process(self) -> None:
        """终止子进程。"""
        if self._process is None:
            return
        if self._process.poll() is not None:
            return

        try:
            self._process.terminate()
        except OSError:
            pass

        try:
            self._process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                self._process.kill()
            except OSError:
                pass

    def _check_artifact(self, pattern: str) -> bool:
        """检查预期产物是否存在。"""
        if pattern == "notes/*.md":
            notes_dir = self.project_path / "notes"
            return notes_dir.exists() and len(list(notes_dir.glob("*.md"))) > 0
        elif pattern == "svg_final/":
            svg_dir = self.project_path / "svg_final"
            return svg_dir.exists() and len(list(svg_dir.glob("*.svg"))) > 0
        elif pattern == "exports/*.pptx":
            exports_dir = self.project_path / "exports"
            return exports_dir.exists() and len(list(exports_dir.glob("*.pptx"))) > 0
        else:
            # 目录或文件（仅当 is_file() 时为有效产物）
            candidate = self.project_path / pattern
            return candidate.exists() and candidate.is_file()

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

    def get_log_tail(self, lines: int = 100) -> str:
        """获取日志尾部内容。"""
        if not self._log_file or not self._log_file.exists():
            return ""
        try:
            all_lines = self._log_file.read_text(encoding="utf-8").splitlines()
            return "\n".join(all_lines[-lines:])
        except OSError:
            return ""
