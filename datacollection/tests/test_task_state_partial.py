"""Tests for partial status in TaskState."""

from __future__ import annotations

from news_from_ai.serve.task_state import TaskState


def test_partial_status_is_valid() -> None:
    state = TaskState()
    state.update(status="partial", message="部分产物可用")
    assert state.status == "partial"
    d = state.to_dict()
    assert d["status"] == "partial"


def test_render_audio_task_type() -> None:
    state = TaskState()
    state.update(status="running", task_type="render-audio", step="render-audio")
    assert state.task_type == "render-audio"
    assert state.step == "render-audio"


def test_progress_fields_defaults() -> None:
    """v0.11: progress 字段默认值"""
    state = TaskState()
    assert state.progress_percent == 0
    assert state.current_step_index is None
    assert state.total_steps is None
    assert state.step_label is None


def test_progress_fields_update() -> None:
    """v0.11: progress 字段更新"""
    state = TaskState()
    state.update(
        status="running",
        progress_percent=33,
        current_step_index=1,
        total_steps=3,
        step_label="正在采集数据",
    )
    assert state.progress_percent == 33
    assert state.current_step_index == 1
    assert state.total_steps == 3
    assert state.step_label == "正在采集数据"

    d = state.to_dict()
    assert d["progress_percent"] == 33
    assert d["current_step_index"] == 1
    assert d["total_steps"] == 3
    assert d["step_label"] == "正在采集数据"


def test_progress_fields_in_to_dict_when_none() -> None:
    """v0.11: progress 为 None 时不包含在 to_dict 中"""
    state = TaskState()
    d = state.to_dict()
    assert d["progress_percent"] == 0
    assert d["step_label"] is None
    assert "current_step_index" not in d
    assert "total_steps" not in d


def test_progress_fields_reset() -> None:
    """v0.11: reset 后 progress 字段归零"""
    state = TaskState()
    state.update(
        status="running",
        progress_percent=50,
        current_step_index=2,
        total_steps=4,
        step_label="处理中",
    )
    state.reset()
    assert state.progress_percent == 0
    assert state.current_step_index is None
    assert state.total_steps is None
    assert state.step_label is None
