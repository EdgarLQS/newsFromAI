"""Tests for v0.9 agent runner API endpoints.

v0.9: Tests the new API endpoints for PPT agent runner and command executor.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from news_from_ai.serve.handlers import APIHandler


@pytest.fixture
def mock_config() -> dict[str, Any]:
    return {
        "agent_runner": {
            "enabled": True,
            "command": "/usr/bin/claude",
            "permission_mode": "acceptEdits",
            "max_runtime_minutes": 5,
        },
        "ppt_master": {"root": "/tmp/ppt-master"},
    }


@pytest.fixture
def mock_paths(tmp_path: Path) -> MagicMock:
    paths = MagicMock()
    paths.date = "2026-06-25"
    paths.selected_json = tmp_path / "output" / "2026-06-25" / "selected.json"
    paths.selected_json.parent.mkdir(parents=True, exist_ok=True)
    paths.selected_json.write_text(
        json.dumps({"date": "2026-06-25", "items": [{"id": "1"}]}),
        encoding="utf-8",
    )
    return paths


class TestPptAgentRunAPI:
    """Tests for POST /api/ppt-agent-run."""

    @patch(
        "news_from_ai.ppt.ppt_master.resolve_ppt_master_root",
        return_value=("/tmp/ppt-master", True, ""),
    )
    def test_missing_selected_json(self, mock_config: dict, tmp_path: Path) -> None:
        """Should fail when selected.json is missing."""
        paths = MagicMock()
        paths.selected_json = tmp_path / "nonexistent" / "selected.json"

        handler = APIHandler(mock_config, paths)
        status, response = handler.handle_request("POST", "/api/ppt-agent-run")
        assert status == 400
        assert "selected.json" in response["error"]

    def test_agent_runner_disabled(self, tmp_path: Path) -> None:
        """Should fail when agent_runner is disabled."""
        config: dict[str, Any] = {
            "agent_runner": {"enabled": False},
        }
        paths = MagicMock()
        paths.selected_json = tmp_path / "selected.json"
        paths.selected_json.write_text(
            json.dumps({"date": "2026-06-25", "items": []}),
            encoding="utf-8",
        )

        handler = APIHandler(config, paths)
        status, response = handler.handle_request("POST", "/api/ppt-agent-run")
        assert status == 400
        assert "未启用" in response["error"]


class TestPptAgentCancelAPI:
    """Tests for POST /api/ppt-agent-cancel."""

    def test_cancel_when_not_running(self, mock_config: dict, mock_paths: MagicMock) -> None:
        """Should return error when agent is not running."""
        handler = APIHandler(mock_config, mock_paths)
        status, response = handler.handle_request("POST", "/api/ppt-agent-cancel")
        assert status == 400
        assert "未在运行" in response["error"]


class TestPptAgentProgressAPI:
    """Tests for GET /api/ppt-agent-progress."""

    def test_progress_when_not_started(self, mock_config: dict, mock_paths: MagicMock) -> None:
        """Should return not_started state when no agent has run."""
        handler = APIHandler(mock_config, mock_paths)
        status, response = handler.handle_request("GET", "/api/ppt-agent-progress")
        assert status == 200
        assert response["state"] == "not_started"
        assert response["is_running"] is False


class TestPptAgentLogAPI:
    """Tests for GET /api/ppt-agent-log."""

    def test_log_when_no_agent_run(self, mock_config: dict, mock_paths: MagicMock) -> None:
        """Should return empty log when no agent has run."""
        handler = APIHandler(mock_config, mock_paths)
        status, response = handler.handle_request("GET", "/api/ppt-agent-log?lines=50")
        assert status == 200
        assert response["log"] == ""
        assert response["lines"] == 50


class TestPptMasterCommandAPI:
    """Tests for POST /api/ppt-master-command."""

    def test_disallowed_command(self, mock_config: dict, mock_paths: MagicMock) -> None:
        """Should reject non-whitelisted commands."""
        handler = APIHandler(mock_config, mock_paths)
        status, response = handler.handle_request(
            "POST",
            "/api/ppt-master-command",
            {"command": "rm -rf /"},
        )
        assert status == 400
        assert "不允许" in response["error"]

    @patch(
        "news_from_ai.ppt.ppt_master.resolve_ppt_master_root",
        side_effect=FileNotFoundError("mock"),
    )
    def test_valid_command_names(self, mock_config: dict, mock_paths: MagicMock) -> None:
        """Should accept whitelisted command names."""
        handler = APIHandler(mock_config, mock_paths)
        for cmd in ("validate", "notes", "finalize", "export", "pipeline"):
            status, response = handler.handle_request(
                "POST",
                "/api/ppt-master-command",
                {"command": cmd},
            )
            # The command name should be accepted
            if "不允许" in str(response.get("error", "")):
                pytest.fail(f"Command {cmd} should be allowed")


class TestPptMasterLogAPI:
    """Tests for GET /api/ppt-master-log."""

    def test_log_when_no_command_run(self, mock_config: dict, mock_paths: MagicMock) -> None:
        """Should return empty log when no command has run."""
        handler = APIHandler(mock_config, mock_paths)
        status, response = handler.handle_request("GET", "/api/ppt-master-log?lines=100")
        assert status == 200
        assert response["log"] == ""
        assert response["lines"] == 100
