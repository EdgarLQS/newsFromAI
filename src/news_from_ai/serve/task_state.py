"""任务状态管理模块"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from datetime import datetime
from typing import Any

# Sentinel value to distinguish "not provided" from "explicitly None"
_UNSET = object()


@dataclass
class TaskState:
    """写任务状态对象

    Attributes:
        status: 任务状态 idle/running/success/failed
        task_type: 任务类型 pipeline/run-step/save-selected/render-output
        step: 当前步骤 collect/curate/localize/save-selected/render-output
        message: 完成消息
        error: 错误信息
        result: 结构化结果字典（export-ppt-project 等任务使用）
        updated_at: 更新时间（ISO 8601）
        should_stop: 优雅关闭标志
    """

    status: str = "idle"
    task_type: str | None = None
    step: str | None = None
    message: str | None = None
    error: str | None = None
    result: dict[str, Any] | None = None
    updated_at: str | None = None
    should_stop: bool = False

    def to_dict(self) -> dict[str, Any]:
        """转换为字典格式"""
        d: dict[str, Any] = {
            "status": self.status,
            "task_type": self.task_type,
            "step": self.step,
            "message": self.message,
            "error": self.error,
            "updated_at": self.updated_at,
        }
        if self.result is not None:
            d["result"] = self.result
        return d

    def reset(self) -> None:
        """重置状态到 idle"""
        self.status = "idle"
        self.task_type = None
        self.step = None
        self.message = None
        self.error = None
        self.result = None
        self.updated_at = None

    def update(
        self,
        status: str | None = None,
        task_type: str | None = None,
        step: str | None = None,
        message: str | None = None,
        error: str | None = None,
        result: Any = _UNSET,
    ) -> None:
        """更新状态

        Args:
            result: 结构化结果。传入 dict 设置结果，传入 None 清除结果，
                   不传（_UNSET）保持不变。
        """
        if status is not None:
            self.status = status
        if task_type is not None:
            self.task_type = task_type
        if step is not None:
            self.step = step
        if message is not None:
            self.message = message
        if error is not None:
            self.error = error
        if result is not _UNSET:
            self.result = result
        self.updated_at = datetime.now().isoformat()


class TaskStateManager:
    """任务状态管理器，线程安全"""

    def __init__(self) -> None:
        self._state = TaskState()
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()
        self._background_thread: threading.Thread | None = None

    @property
    def state(self) -> TaskState:
        """获取当前状态（只读）"""
        with self._lock:
            return self._state

    def get_status(self) -> dict[str, Any]:
        """获取状态字典"""
        with self._lock:
            return self._state.to_dict()

    def update(
        self,
        status: str | None = None,
        task_type: str | None = None,
        step: str | None = None,
        message: str | None = None,
        error: str | None = None,
        result: Any = _UNSET,
    ) -> None:
        """更新状态

        Args:
            result: 结构化结果。传入 dict 设置结果，传入 None 清除结果，
                   不传（_UNSET）保持不变。
        """
        with self._lock:
            self._state.update(status, task_type, step, message, error, result)

    def reset(self) -> None:
        """重置状态"""
        with self._lock:
            self._state.reset()

    def set_should_stop(self) -> None:
        """设置优雅关闭标志"""
        with self._lock:
            self._state.should_stop = True

    def get_should_stop(self) -> bool:
        """获取优雅关闭标志"""
        with self._lock:
            return self._state.should_stop

    def reset_should_stop(self) -> None:
        """重置优雅关闭标志"""
        with self._lock:
            self._state.should_stop = False

    def try_acquire_write_lock(self) -> bool:
        """非阻塞尝试获取写任务锁

        Returns:
            是否成功获取锁
        """
        return self._write_lock.acquire(blocking=False)

    def acquire_write_lock(self, blocking: bool = False) -> bool:
        """获取写任务锁

        Args:
            blocking: 是否阻塞等待

        Returns:
            是否成功获取锁
        """
        return self._write_lock.acquire(blocking=blocking)

    def release_write_lock(self) -> None:
        """释放写任务锁"""
        self._write_lock.release()

    def is_write_lock_available(self) -> bool:
        """检查写任务锁是否可用"""
        # 尝试非阻塞获取锁
        acquired = self._write_lock.acquire(blocking=False)
        if acquired:
            self._write_lock.release()
        return acquired

    def set_background_thread(self, thread: threading.Thread | None) -> None:
        """保存后台任务线程引用"""
        with self._lock:
            self._background_thread = thread

    def join_background_thread(self, timeout: float = 30) -> None:
        """等待后台线程结束"""
        with self._lock:
            thread = self._background_thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)


# 全局任务状态管理器实例
task_state_manager = TaskStateManager()
