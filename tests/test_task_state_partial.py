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
