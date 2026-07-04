"""Tests for audio-related serve API endpoints."""

from __future__ import annotations

from pathlib import Path

import pytest

from news_from_ai.serve.handlers import APIHandler
from news_from_ai.serve.task_state import task_state_manager
from news_from_ai.storage.paths import DatePaths


@pytest.fixture(autouse=True)
def _reset_task_state() -> None:
    """Reset task state before each test."""
    task_state_manager.reset()
    if task_state_manager.is_write_lock_available():
        pass  # lock is free
    else:
        try:
            task_state_manager.release_write_lock()
        except Exception:
            pass


def test_get_status_includes_audio_artifacts(tmp_path: Path) -> None:
    config: dict = {}
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    handler = APIHandler(config, paths)

    status_code, response = handler.handle_request("GET", "/api/status")

    assert status_code == 200
    assert "script_parts_json" in response["artifacts"]
    assert "audio_manifest_json" in response["artifacts"]
    assert "audio_mp3" in response["artifacts"]


def test_render_audio_missing_script_parts(tmp_path: Path) -> None:
    config = {
        "tts": {
            "enabled": True,
            "base_url": "https://api.siliconflow.cn/v1",
            "model": "FunAudioLLM/CosyVoice2-0.5B",
            "voice": "alex",
            "timeout": 60,
            "max_retries": 2,
        }
    }
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    handler = APIHandler(config, paths)

    status_code, response = handler.handle_request("POST", "/api/render-audio", {})

    assert status_code == 400
    assert "script_parts.json" in response["error"]


def test_render_audio_conflict(tmp_path: Path) -> None:
    """When another task is running, render-audio returns 409."""
    config = {
        "tts": {
            "enabled": True,
            "base_url": "https://api.siliconflow.cn/v1",
            "model": "FunAudioLLM/CosyVoice2-0.5B",
            "voice": "alex",
            "timeout": 60,
            "max_retries": 2,
        }
    }
    paths = DatePaths(root=tmp_path, date="2026-06-24")
    handler = APIHandler(config, paths)

    # Acquire write lock to simulate a running task
    task_state_manager.acquire_write_lock(blocking=True)

    try:
        status_code, response = handler.handle_request("POST", "/api/render-audio", {})
        assert status_code == 409
    finally:
        task_state_manager.release_write_lock()
