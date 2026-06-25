"""Agent runner state models and enums.

v0.9: Defines the possible states for PPT agent runner and command executor.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any


class AgentState(StrEnum):
    """PPT Agent 运行状态。"""

    NOT_STARTED = "not_started"
    RUNNING = "running"
    NEEDS_MANUAL_PERMISSION = "needs_manual_permission"
    SVG_PARTIAL = "svg_partial"
    SVG_READY = "svg_ready"
    POSTPROCESS_READY = "postprocess_ready"
    PARTIAL = "partial"
    FAILED = "failed"
    PPTX_READY = "pptx_ready"
    STALE_PPTX = "stale_pptx"
    STALE_SVG = "stale_svg"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class CommandState(StrEnum):
    """PPT 后处理命令运行状态。"""

    NOT_STARTED = "not_started"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


# Agent 状态对应的中文显示名
AGENT_STATE_LABELS: dict[str, str] = {
    AgentState.NOT_STARTED: "未开始",
    AgentState.RUNNING: "运行中",
    AgentState.NEEDS_MANUAL_PERMISSION: "需要手动授权",
    AgentState.SVG_PARTIAL: "SVG 部分生成",
    AgentState.SVG_READY: "SVG 已生成",
    AgentState.POSTPROCESS_READY: "后处理就绪",
    AgentState.PARTIAL: "部分完成",
    AgentState.FAILED: "失败",
    AgentState.PPTX_READY: "PPTX 已就绪",
    AgentState.STALE_PPTX: "PPTX 已过期",
    AgentState.STALE_SVG: "SVG 已过期",
    AgentState.CANCELLED: "已取消",
    AgentState.TIMEOUT: "超时",
}


COMMAND_STATE_LABELS: dict[str, str] = {
    CommandState.NOT_STARTED: "未开始",
    CommandState.RUNNING: "运行中",
    CommandState.SUCCESS: "成功",
    CommandState.FAILED: "失败",
    CommandState.CANCELLED: "已取消",
    CommandState.TIMEOUT: "超时",
}


@dataclass
class ArtifactStatus:
    """PPT 项目产物状态。"""

    svg_output_count: int = 0
    notes_count: int = 0
    svg_final_count: int = 0
    pptx_files: list[str] = field(default_factory=list)
    has_manifest: bool = False
    manifest_path: str = ""
    latest_pptx: str | None = None
    is_stale_pptx: bool = False
    is_stale_svg: bool = False
    project_hash: str | None = None
    current_hash: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "svg_output_count": self.svg_output_count,
            "notes_count": self.notes_count,
            "svg_final_count": self.svg_final_count,
            "pptx_files": self.pptx_files,
            "has_manifest": self.has_manifest,
            "manifest_path": self.manifest_path,
            "latest_pptx": self.latest_pptx,
            "is_stale_pptx": self.is_stale_pptx,
            "is_stale_svg": self.is_stale_svg,
            "project_hash": self.project_hash,
        }


@dataclass
class AgentRunResult:
    """Agent 运行结果。"""

    state: AgentState
    exit_code: int | None = None
    log_path: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    duration_seconds: float = 0.0
    last_message: str = ""
    artifacts: ArtifactStatus = field(default_factory=ArtifactStatus)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "exit_code": self.exit_code,
            "log_path": self.log_path,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": self.duration_seconds,
            "last_message": self.last_message,
            "artifacts": self.artifacts.to_dict(),
            "error": self.error,
        }


@dataclass
class CommandRunResult:
    """命令运行结果。"""

    state: CommandState
    command: str = ""
    exit_code: int | None = None
    log_path: str = ""
    started_at: str | None = None
    finished_at: str | None = None
    duration_seconds: float = 0.0
    error: str | None = None
    artifacts: ArtifactStatus = field(default_factory=ArtifactStatus)

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "command": self.command,
            "exit_code": self.exit_code,
            "log_path": self.log_path,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": self.duration_seconds,
            "error": self.error,
            "artifacts": self.artifacts.to_dict(),
        }


def now_iso() -> str:
    """返回当前时间的 ISO 8601 字符串。"""
    return datetime.now().isoformat()
