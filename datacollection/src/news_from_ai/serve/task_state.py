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
        progress_percent: 进度百分比 0-100
        current_step_index: 当前步骤索引（从 1 开始）
        total_steps: 总步骤数
        step_label: 当前步骤标签（如"正在生成 PPT"）
        task_id: 可选任务身份标识，用于后台线程隔离更新
    """

    status: str = "idle"
    task_type: str | None = None
    step: str | None = None
    message: str | None = None
    error: str | None = None
    result: dict[str, Any] | None = None
    updated_at: str | None = None
    should_stop: bool = False
    # v0.11 progress fields
    progress_percent: int = 0
    current_step_index: int | None = None
    total_steps: int | None = None
    step_label: str | None = None
    # v0.14.6 task identity fields
    task_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """转换为字典格式"""
        d: dict[str, Any] = {
            "status": self.status,
            "task_type": self.task_type,
            "step": self.step,
            "message": self.message,
            "error": self.error,
            "updated_at": self.updated_at,
            # v0.11 progress fields
            "progress_percent": self.progress_percent,
            "step_label": self.step_label,
        }
        if self.current_step_index is not None:
            d["current_step_index"] = self.current_step_index
        if self.total_steps is not None:
            d["total_steps"] = self.total_steps
        if self.result is not None:
            d["result"] = self.result
        if self.task_id is not None:
            d["task_id"] = self.task_id
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TaskState:
        """从字典创建 TaskState，带类型校验"""
        state = cls()

        # status: must be str (reject int, list, etc.)
        raw_status = data.get("status", "idle")
        if not isinstance(raw_status, str):
            raise TypeError(
                f"status: expected str, got {type(raw_status).__name__} ({raw_status!r})"
            )
        state.status = raw_status

        state.task_type = data.get("task_type")
        if state.task_type is not None and not isinstance(state.task_type, str):
            raise TypeError(
                f"task_type: expected str/None, "
                f"got {type(state.task_type).__name__} ({state.task_type!r})"
            )

        state.step = data.get("step")
        if state.step is not None and not isinstance(state.step, str):
            raise TypeError(
                f"step: expected str/None, "
                f"got {type(state.step).__name__} ({state.step!r})"
            )

        state.message = data.get("message")
        if state.message is not None and not isinstance(state.message, str):
            raise TypeError(
                f"message: expected str/None, "
                f"got {type(state.message).__name__} ({state.message!r})"
            )

        state.error = data.get("error")
        if state.error is not None and not isinstance(state.error, str):
            raise TypeError(
                f"error: expected str/None, "
                f"got {type(state.error).__name__} ({state.error!r})"
            )

        # result: must be dict or None, not list, str, etc.
        raw_result = data.get("result")
        if raw_result is not None and not isinstance(raw_result, dict):
            raise TypeError(
                f"result: expected dict/None, "
                f"got {type(raw_result).__name__} ({raw_result!r})"
            )
        state.result = raw_result

        state.updated_at = data.get("updated_at")
        if state.updated_at is not None and not isinstance(state.updated_at, str):
            raise TypeError(
                f"updated_at: expected str/None, "
                f"got {type(state.updated_at).__name__} ({state.updated_at!r})"
            )

        # should_stop: must be literal bool, not string or int
        raw_stop = data.get("should_stop", False)
        if isinstance(raw_stop, bool):
            state.should_stop = raw_stop
        elif raw_stop is not None:
            raise TypeError(
                f"should_stop: expected bool, "
                f"got {type(raw_stop).__name__} ({raw_stop!r})"
            )
        # If missing or None, keep default False

        pp = data.get("progress_percent", 0)
        if isinstance(pp, bool):
            raise TypeError(
                f"progress_percent: expected int/float, got bool ({pp!r})"
            )
        if isinstance(pp, (int, float)):
            state.progress_percent = max(0, min(100, int(pp)))
        elif pp is not None:
            raise TypeError(
                f"progress_percent: expected int/float/None, "
                f"got {type(pp).__name__} ({pp!r})"
            )

        csi = data.get("current_step_index")
        if csi is not None:
            if isinstance(csi, bool):
                raise TypeError(
                    f"current_step_index: expected int/float/None, got bool ({csi!r})"
                )
            if isinstance(csi, (int, float)):
                if isinstance(csi, float) and csi != int(csi):
                    raise TypeError(
                        "current_step_index: expected int, "
                        f"got float with fractional part ({csi!r})"
                    )
                state.current_step_index = int(csi)
            elif isinstance(csi, str):
                try:
                    state.current_step_index = int(csi.strip())
                except (ValueError, TypeError):
                    raise TypeError(
                        f"current_step_index: expected int/float/None, "
                        f"got str ({csi!r}) — cannot parse as int"
                    ) from None
            else:
                raise TypeError(
                    f"current_step_index: expected int/float/str/None, "
                    f"got {type(csi).__name__} ({csi!r})"
                )
        ts = data.get("total_steps")
        if ts is not None:
            if isinstance(ts, bool):
                raise TypeError(
                    f"total_steps: expected int/float/None, got bool ({ts!r})"
                )
            if isinstance(ts, (int, float)):
                if isinstance(ts, float) and ts != int(ts):
                    raise TypeError(
                        "total_steps: expected int, "
                        f"got float with fractional part ({ts!r})"
                    )
                state.total_steps = int(ts)
            elif isinstance(ts, str):
                try:
                    state.total_steps = int(ts.strip())
                except (ValueError, TypeError):
                    raise TypeError(
                        f"total_steps: expected int/float/None, "
                        f"got str ({ts!r}) — cannot parse as int"
                    ) from None
            else:
                raise TypeError(
                    f"total_steps: expected int/float/str/None, "
                    f"got {type(ts).__name__} ({ts!r})"
                )
        # step_label: must be str or None
        raw_step_label = data.get("step_label")
        if raw_step_label is not None and not isinstance(raw_step_label, str):
            raise TypeError(
                f"step_label: expected str/None, "
                f"got {type(raw_step_label).__name__} ({raw_step_label!r})"
            )
        state.step_label = raw_step_label

        # task_id: must be str or None
        raw_task_id = data.get("task_id")
        if raw_task_id is not None and not isinstance(raw_task_id, str):
            raise TypeError(
                f"task_id: expected str/None, "
                f"got {type(raw_task_id).__name__} ({raw_task_id!r})"
            )
        state.task_id = raw_task_id

        return state

    def reset(self) -> None:
        """重置状态到 idle"""
        self.status = "idle"
        self.task_type = None
        self.step = None
        self.message = None
        self.error = None
        self.result = None
        self.updated_at = None
        self.progress_percent = 0
        self.current_step_index = None
        self.total_steps = None
        self.step_label = None
        self.task_id = None

    def update(
        self,
        status: str | None = None,
        task_type: str | None = None,
        step: str | None = None,
        message: str | None = None,
        error: Any = _UNSET,
        result: Any = _UNSET,
        progress_percent: int | None = None,
        current_step_index: int | None = None,
        total_steps: int | None = None,
        step_label: str | None = None,
    ) -> None:
        """更新状态

        Args:
            result: 结构化结果。传入 dict 设置结果，传入 None 清除结果，
                   不传（_UNSET）保持不变。
            error: 错误信息。传入 str 设置错误，传入 None 清除错误，
                   不传（_UNSET）保持不变。
            progress_percent: 进度百分比 0-100
            current_step_index: 当前步骤索引
            total_steps: 总步骤数
            step_label: 当前步骤标签
        """
        if status is not None:
            if not isinstance(status, str):
                raise TypeError(
                    f"status: expected str, got {type(status).__name__} ({status!r})"
                )
            self.status = status
        if task_type is not None:
            if not isinstance(task_type, str):
                raise TypeError(
                    f"task_type: expected str, got {type(task_type).__name__} ({task_type!r})"
                )
            self.task_type = task_type
        if step is not None:
            if not isinstance(step, str):
                raise TypeError(
                    f"step: expected str, got {type(step).__name__} ({step!r})"
                )
            self.step = step
        if message is not None:
            if not isinstance(message, str):
                raise TypeError(
                    f"message: expected str, got {type(message).__name__} ({message!r})"
                )
            self.message = message
        if error is not _UNSET:
            # error=None clears the error; error=str sets it;
            # only _UNSET leaves it unchanged.
            if error is not None and not isinstance(error, str):
                raise TypeError(
                    f"error: expected str/None, got {type(error).__name__} ({error!r})"
                )
            self.error = error
        if result is not _UNSET:
            if result is not None and not isinstance(result, dict):
                raise TypeError(
                    f"result: expected dict/None, got {type(result).__name__} ({result!r})"
                )
            self.result = result
        if progress_percent is not None:
            if isinstance(progress_percent, bool):
                raise ValueError(
                    f"progress_percent must be int or float, got bool ({progress_percent!r})"
                )
            if not isinstance(progress_percent, (int, float)):
                raise ValueError(
                    f"progress_percent must be int or float, "
                    f"got {type(progress_percent).__name__} ({progress_percent!r})"
                )
            if not 0 <= progress_percent <= 100:
                raise ValueError(
                    f"progress_percent must be int or float in 0-100, got {progress_percent!r}"
                )
            self.progress_percent = int(progress_percent)
        if current_step_index is not None:
            if isinstance(current_step_index, bool):
                raise ValueError(
                    f"current_step_index must be int/float, got bool ({current_step_index!r})"
                )
            if isinstance(current_step_index, (int, float)):
                if isinstance(current_step_index, float) \
                        and current_step_index != int(current_step_index):
                    raise ValueError(
                        "current_step_index must be int, "
                        f"got float with fractional part ({current_step_index!r})"
                    )
                self.current_step_index = int(current_step_index)
            else:
                raise ValueError(
                    f"current_step_index must be int or float, "
                    f"got {type(current_step_index).__name__} ({current_step_index!r})"
                )
        if total_steps is not None:
            if isinstance(total_steps, bool):
                raise ValueError(
                    f"total_steps must be int/float, got bool ({total_steps!r})"
                )
            if isinstance(total_steps, (int, float)):
                if isinstance(total_steps, float) and total_steps != int(total_steps):
                    raise ValueError(
                        f"total_steps must be int, got float with fractional part ({total_steps!r})"
                    )
                self.total_steps = int(total_steps)
            else:
                raise ValueError(
                    f"total_steps must be int or float, "
                    f"got {type(total_steps).__name__} ({total_steps!r})"
                )
        if step_label is not None:
            if not isinstance(step_label, str):
                raise TypeError(
                    f"step_label: expected str, got {type(step_label).__name__} ({step_label!r})"
                )
            self.step_label = step_label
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
        error: Any = _UNSET,
        result: Any = _UNSET,
        progress_percent: int | None = None,
        current_step_index: int | None = None,
        total_steps: int | None = None,
        step_label: str | None = None,
    ) -> None:
        """更新状态（无身份校验）

        Args:
            result: 结构化结果。传入 dict 设置结果，传入 None 清除结果，
                   不传（_UNSET）保持不变。
            error: 错误信息。传入 str 设置错误，传入 None 清除错误，
                   不传（_UNSET）保持不变。
        """
        with self._lock:
            self._state.update(
                status, task_type, step, message, error, result,
                progress_percent, current_step_index, total_steps, step_label,
            )

    def update_for_task(
        self,
        task_id: str,
        status: str | None = None,
        task_type: str | None = None,
        step: str | None = None,
        message: str | None = None,
        error: Any = _UNSET,
        result: Any = _UNSET,
        progress_percent: int | None = None,
        current_step_index: int | None = None,
        total_steps: int | None = None,
        step_label: str | None = None,
    ) -> bool:
        """按任务身份更新状态

        仅当当前 task_id 匹配时才执行更新，防止迟到线程覆盖状态。

        Returns:
            是否成功执行了更新
        """
        with self._lock:
            if self._state.task_id != task_id:
                return False
            self._state.update(
                status, task_type, step, message, error, result,
                progress_percent, current_step_index, total_steps, step_label,
            )
            return True

    def set_task_id(self, task_id: str | None) -> None:
        """设置当前任务身份 ID"""
        with self._lock:
            self._state.task_id = task_id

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

    def release_write_lock(self) -> bool:
        """释放写任务锁。

        返回是否实际释放了锁。重复释放属于可恢复的清理竞争，不应让
        请求在 ``finally`` 阶段从成功响应变成 500。
        """
        try:
            self._write_lock.release()
        except RuntimeError:
            return False
        return True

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
