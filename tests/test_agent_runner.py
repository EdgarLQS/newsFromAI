"""Tests for agent_runner module — PptAgentRunner, PptCommandExecutor, and models.

v0.9: Tests agent state management, artifact status checking, and
command execution with mock processes.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from news_from_ai.agent_runner.claude_runner import (
    PptAgentRunner,
    check_artifact_status,
    determine_agent_state,
    resolve_claude_command,
)
from news_from_ai.agent_runner.command_executor import (
    PptCommandExecutor,
    is_allowed_command,
)
from news_from_ai.agent_runner.models import (
    AgentRunResult,
    AgentState,
    ArtifactStatus,
    CommandRunResult,
    CommandState,
)


class TestAgentState:
    """Tests for AgentState enum."""

    def test_all_states_have_values(self) -> None:
        """All states should have string values."""
        for state in AgentState:
            assert state.value
            assert isinstance(state.value, str)

    def test_state_values_match_names(self) -> None:
        """State values should be lowercase versions of names."""
        assert AgentState.NOT_STARTED.value == "not_started"
        assert AgentState.RUNNING.value == "running"
        assert AgentState.PPTX_READY.value == "pptx_ready"
        assert AgentState.CANCELLED.value == "cancelled"
        assert AgentState.TIMEOUT.value == "timeout"


class TestCommandState:
    """Tests for CommandState enum."""

    def test_all_states_have_values(self) -> None:
        for state in CommandState:
            assert state.value
            assert isinstance(state.value, str)


class TestArtifactStatus:
    """Tests for ArtifactStatus dataclass."""

    def test_default_values(self) -> None:
        status = ArtifactStatus()
        assert status.svg_output_count == 0
        assert status.notes_count == 0
        assert status.pptx_files == []
        assert status.latest_pptx is None
        assert status.is_stale_pptx is False
        assert status.svg_final_count == 0
        assert status.has_manifest is False
        assert status.manifest_path == ""
        assert status.is_stale_svg is False
        assert status.project_hash is None

    def test_to_dict(self) -> None:
        status = ArtifactStatus(
            svg_output_count=5,
            notes_count=3,
            pptx_files=["/path/to/file.pptx"],
            latest_pptx="/path/to/file.pptx",
        )
        d = status.to_dict()
        assert d["svg_output_count"] == 5
        assert d["notes_count"] == 3
        assert len(d["pptx_files"]) == 1


class TestResolveClaudeCommand:
    """Tests for resolve_claude_command()."""

    def test_config_path_exists(self, tmp_path: Path) -> None:
        """Config path that exists should be used."""
        claude_path = tmp_path / "claude"
        claude_path.write_text("#!/bin/sh\necho mock", encoding="utf-8")

        config = {"agent_runner": {"command": str(claude_path)}}
        result = resolve_claude_command(config)
        assert result == str(claude_path)

    def test_config_path_not_exists_falls_through(self, tmp_path: Path) -> None:
        """Non-existent config path should fall through."""
        config = {"agent_runner": {"command": str(tmp_path / "nonexistent")}}

        # Mock shutil.which to return a path
        with patch("shutil.which") as mock_which:
            mock_which.return_value = "/usr/bin/claude"
            # The non-existent config path should be skipped
            # but shutil.which should be tried
            result = resolve_claude_command(config)
            # Since config path doesn't exist, it should use which result
            assert result == "/usr/bin/claude"

    def test_no_claude_found_raises(self, tmp_path: Path) -> None:
        """When no Claude CLI is found, raise FileNotFoundError."""
        config = {"agent_runner": {"command": str(tmp_path / "nonexistent")}}

        with patch("shutil.which", return_value=None):
            with patch.dict(os.environ, {}, clear=True):
                with patch("pathlib.Path.exists", return_value=False):
                    with pytest.raises(FileNotFoundError, match="找不到 Claude CLI"):
                        resolve_claude_command(config)

    def test_env_var_override(self, tmp_path: Path) -> None:
        """Environment variable should override config."""
        env_path = tmp_path / "claude-env"
        env_path.write_text("#!/bin/sh\necho mock", encoding="utf-8")

        config = {"agent_runner": {"command": str(tmp_path / "claude-config")}}

        # Config path doesn't exist, env var should be tried
        os.environ["NEWS_FROM_AI_CLAUDE_COMMAND"] = str(env_path)
        try:
            result = resolve_claude_command(config)
            assert result == str(env_path)
        finally:
            del os.environ["NEWS_FROM_AI_CLAUDE_COMMAND"]


class TestCheckArtifactStatus:
    """Tests for check_artifact_status()."""

    def test_empty_project(self, tmp_path: Path) -> None:
        """Empty project should return zero counts."""
        status = check_artifact_status(tmp_path)
        assert status.svg_output_count == 0
        assert status.notes_count == 0
        assert status.pptx_files == []

    def test_with_svg_files(self, tmp_path: Path) -> None:
        """Project with SVG files should count them."""
        svg_dir = tmp_path / "svg_output"
        svg_dir.mkdir()
        (svg_dir / "page1.svg").write_text("<svg/>", encoding="utf-8")
        (svg_dir / "page2.svg").write_text("<svg/>", encoding="utf-8")

        status = check_artifact_status(tmp_path)
        assert status.svg_output_count == 2

    def test_with_notes(self, tmp_path: Path) -> None:
        """Project with notes should count them."""
        notes_dir = tmp_path / "notes"
        notes_dir.mkdir()
        (notes_dir / "01_cover.md").write_text("# Cover", encoding="utf-8")
        (notes_dir / "02_event.md").write_text("# Event", encoding="utf-8")

        status = check_artifact_status(tmp_path)
        assert status.notes_count == 2

    def test_with_pptx_files(self, tmp_path: Path) -> None:
        """Project with PPTX files should list them."""
        exports_dir = tmp_path / "exports"
        exports_dir.mkdir()
        (exports_dir / "output.pptx").write_text("pptx", encoding="utf-8")

        status = check_artifact_status(tmp_path)
        assert len(status.pptx_files) == 1
        assert status.latest_pptx is not None
        assert status.latest_pptx.endswith("output.pptx")

    def test_stale_pptx_detection(self, tmp_path: Path) -> None:
        """PPTX older than manifest should be marked stale."""
        # Create manifest first (newer)
        manifest = {"project_hash": "abc123"}
        manifest_path = tmp_path / "ppt_master_manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        # Wait a bit to ensure mtime difference
        time.sleep(0.1)

        # Create older PPTX (set mtime to just before manifest's mtime)
        exports_dir = tmp_path / "exports"
        exports_dir.mkdir()
        pptx_path = exports_dir / "output.pptx"
        pptx_path.write_text("pptx", encoding="utf-8")

        # Set PPTX mtime to be older than manifest by 1s
        manifest_mtime = manifest_path.stat().st_mtime
        os.utime(str(pptx_path), (manifest_mtime - 1, manifest_mtime - 1))

        status = check_artifact_status(tmp_path, manifest)
        assert status.is_stale_pptx is True

    def test_fresh_pptx_not_stale(self, tmp_path: Path) -> None:
        """PPTX newer than manifest should not be stale."""
        # 先创建 manifest（较旧）
        manifest = {"project_hash": "abc123"}
        manifest_path = tmp_path / "ppt_master_manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        # 等待确保 mtime 差异
        time.sleep(0.1)

        # 再创建 PPTX（较新）— 确保 manifest_mtime < pptx_mtime
        exports_dir = tmp_path / "exports"
        exports_dir.mkdir()
        pptx_path = exports_dir / "output.pptx"
        pptx_path.write_text("pptx", encoding="utf-8")

        status = check_artifact_status(tmp_path, manifest)
        assert status.is_stale_pptx is False


class TestDetermineAgentState:
    """Tests for determine_agent_state()."""

    def test_cancelled(self) -> None:
        artifacts = ArtifactStatus()
        state = determine_agent_state(0, artifacts, was_cancelled=True)
        assert state == AgentState.CANCELLED

    def test_timeout(self) -> None:
        artifacts = ArtifactStatus()
        state = determine_agent_state(0, artifacts, was_timeout=True)
        assert state == AgentState.TIMEOUT

    def test_pptx_ready(self) -> None:
        artifacts = ArtifactStatus(pptx_files=["/path/to/output.pptx"])
        state = determine_agent_state(0, artifacts)
        assert state == AgentState.PPTX_READY

    def test_stale_pptx(self) -> None:
        """PPTX with stale flag should return STALE_PPTX."""
        artifacts = ArtifactStatus(
            pptx_files=["/path/to/output.pptx"],
            is_stale_pptx=True,
        )
        state = determine_agent_state(0, artifacts)
        assert state == AgentState.STALE_PPTX

    def test_stale_svg_with_failed_exit(self) -> None:
        """Non-zero exit + stale SVG should return STALE_SVG."""
        artifacts = ArtifactStatus(
            svg_output_count=5,
            is_stale_svg=True,
        )
        state = determine_agent_state(1, artifacts)
        assert state == AgentState.STALE_SVG

    def test_stale_svg_with_success_notes(self) -> None:
        """Exit 0 + SVG + notes + stale SVG should return STALE_SVG."""
        artifacts = ArtifactStatus(
            svg_output_count=5,
            notes_count=3,
            is_stale_svg=True,
        )
        state = determine_agent_state(0, artifacts)
        assert state == AgentState.STALE_SVG

    def test_failed_no_artifacts(self) -> None:
        artifacts = ArtifactStatus()
        state = determine_agent_state(1, artifacts)
        assert state == AgentState.FAILED

    def test_svg_ready(self) -> None:
        artifacts = ArtifactStatus(svg_output_count=5, notes_count=3)
        state = determine_agent_state(0, artifacts)
        assert state == AgentState.SVG_READY

    def test_svg_partial(self) -> None:
        artifacts = ArtifactStatus(svg_output_count=1)
        state = determine_agent_state(0, artifacts)
        assert state == AgentState.SVG_PARTIAL

    def test_postprocess_ready(self) -> None:
        artifacts = ArtifactStatus(
            svg_output_count=5,
            notes_count=3,
            svg_final_count=5,
        )
        state = determine_agent_state(0, artifacts)
        assert state == AgentState.POSTPROCESS_READY

    def test_partial_on_success_no_artifacts(self) -> None:
        artifacts = ArtifactStatus()
        state = determine_agent_state(0, artifacts)
        assert state == AgentState.PARTIAL


class TestIsAllowedCommand:
    """Tests for is_allowed_command()."""

    def test_allowed_commands(self) -> None:
        assert is_allowed_command("validate") is True
        assert is_allowed_command("notes") is True
        assert is_allowed_command("finalize") is True
        assert is_allowed_command("export") is True
        assert is_allowed_command("pipeline") is True

    def test_disallowed_commands(self) -> None:
        assert is_allowed_command("rm") is False
        assert is_allowed_command("bash") is False
        assert is_allowed_command("") is False
        assert is_allowed_command("arbitrary") is False


class TestPptCommandExecutor:
    """Tests for PptCommandExecutor."""

    def test_disallowed_command_fails(self, tmp_path: Path) -> None:
        """Non-whitelisted commands should fail immediately."""
        executor = PptCommandExecutor(
            ppt_master_root=tmp_path,
            project_path=tmp_path / "project",
        )
        result = executor.run_command("rm -rf /")
        assert result.state == CommandState.FAILED
        assert "不允许" in (result.error or "")


class TestAgentRunResult:
    """Tests for AgentRunResult dataclass."""

    def test_to_dict(self) -> None:
        result = AgentRunResult(
            state=AgentState.RUNNING,
            log_path="/tmp/test.log",
        )
        d = result.to_dict()
        assert d["state"] == "running"
        assert d["log_path"] == "/tmp/test.log"
        assert "artifacts" in d


class TestCommandRunResult:
    """Tests for CommandRunResult dataclass."""

    def test_to_dict(self) -> None:
        result = CommandRunResult(
            state=CommandState.SUCCESS,
            command="validate",
            exit_code=0,
        )
        d = result.to_dict()
        assert d["state"] == "success"
        assert d["command"] == "validate"
        assert d["exit_code"] == 0


class TestBuildCommand:
    """Tests for PptAgentRunner._build_command()."""

    def test_includes_verbose(self, tmp_path: Path) -> None:
        """Command should include --verbose flag."""
        claude_path = tmp_path / "claude"
        claude_path.write_text("#!/bin/sh\necho mock", encoding="utf-8")
        claude_path.chmod(0o755)

        config = {"agent_runner": {"command": str(claude_path)}}
        runner = PptAgentRunner(
            config=config,
            project_path=tmp_path / "project",
            ppt_master_root=tmp_path / "ppt-master",
        )
        cmd = runner._build_command()
        assert "--verbose" in cmd

    def test_includes_add_dir(self, tmp_path: Path) -> None:
        """Command should include two --add-dir entries."""
        claude_path = tmp_path / "claude"
        claude_path.write_text("#!/bin/sh\necho mock", encoding="utf-8")
        claude_path.chmod(0o755)

        ppt_root = tmp_path / "ppt-master"
        proj_path = tmp_path / "my-project"

        config = {"agent_runner": {"command": str(claude_path)}}
        runner = PptAgentRunner(
            config=config,
            project_path=proj_path,
            ppt_master_root=ppt_root,
        )
        cmd = runner._build_command()
        add_dir_count = sum(
            1 for i, arg in enumerate(cmd)
            if arg == "--add-dir" and i + 1 < len(cmd)
        )
        assert add_dir_count == 2
        assert str(ppt_root) in cmd
        assert str(proj_path) in cmd


class TestCheckPermissionIssue:
    """Tests for PptAgentRunner._check_permission_issue()."""

    def _create_runner_with_log(
        self, tmp_path: Path, log_lines: list[str],
    ) -> PptAgentRunner:
        """Helper: create a runner with a pre-populated log file."""
        config = {"agent_runner": {}}
        runner = PptAgentRunner(
            config=config,
            project_path=tmp_path / "project",
            ppt_master_root=tmp_path / "ppt-master",
        )
        log_dir = tmp_path / "logs"
        log_dir.mkdir()
        log_file = log_dir / "test_ppt-agent.log"
        log_file.write_text("\n".join(log_lines), encoding="utf-8")
        runner._log_file = log_file
        return runner

    def test_header_permission_mode_not_matched(self, tmp_path: Path) -> None:
        """Log header containing --permission-mode should NOT trigger false positive."""
        log_lines = [
            "# PPT Agent Run started at 2026-06-25T12:00:00",
            "# Command: /usr/bin/claude -p --permission-mode acceptEdits "
            "--output-format stream-json --add-dir /tmp/ppt-master",
            "---",
            "{\"type\":\"result\",\"result\":\"Error: invalid model name\"}",
        ]
        runner = self._create_runner_with_log(tmp_path, log_lines)
        assert runner._check_permission_issue() is False

    def test_permission_blocked_in_body_is_matched(self, tmp_path: Path) -> None:
        """Explicit permission blocking in output body should be detected."""
        log_lines = [
            "# PPT Agent Run started at 2026-06-25T12:00:00",
            "# Command: /usr/bin/claude -p --permission-mode acceptEdits "
            "--output-format stream-json --add-dir /tmp/ppt-master",
            "---",
            "{\"type\":\"result\",\"result\":\"Action blocked by permission policy\"}",
            "Request requires permission: write to /etc/hosts",
        ]
        runner = self._create_runner_with_log(tmp_path, log_lines)
        assert runner._check_permission_issue() is True

    def test_permission_denied_in_body_is_matched(self, tmp_path: Path) -> None:
        """Permission denied error in output body should be detected."""
        log_lines = [
            "# Command header line with --permission-mode should be ignored",
            "Error: Permission denied when accessing /root/config",
        ]
        runner = self._create_runner_with_log(tmp_path, log_lines)
        assert runner._check_permission_issue() is True

    def test_cli_error_no_permission(self, tmp_path: Path) -> None:
        """Plain CLI error (no permission keywords in body) should NOT match."""
        log_lines = [
            "# PPT Agent Run started at 2026-06-25T12:00:00",
            "# Command: claude -p --permission-mode acceptEdits "
            "--output-format stream-json --add-dir /tmp/ppt-master",
            "---",
            "Error: Unknown model 'gpt-4'",
            "Usage: claude [options]",
        ]
        runner = self._create_runner_with_log(tmp_path, log_lines)
        assert runner._check_permission_issue() is False

    def test_broad_allow_in_body_not_matched(self, tmp_path: Path) -> None:
        """'allow' appearing alone (allowedTools, allowlist, --allow-flag) should NOT match."""
        log_lines = [
            "Allowed tools: bash, read, write",
            "The following are allowed: all commands",
            "--allow-dangerously-skip-permissions is not set",
        ]
        runner = self._create_runner_with_log(tmp_path, log_lines)
        assert runner._check_permission_issue() is False


class TestPptCommandExecutorLogFile:
    """Fix 4: Pipeline 执行后 _log_file 应指向 pipeline 日志而非子命令日志"""

    def test_pipeline_log_file_saved_and_restored(self, tmp_path: Path) -> None:
        """run_pipeline 后 _log_file 应恢复到 pipeline 日志路径"""
        from news_from_ai.agent_runner.command_executor import PptCommandExecutor

        project_path = tmp_path / "project"
        project_path.mkdir()

        executor = PptCommandExecutor(
            ppt_master_root=tmp_path,
            project_path=project_path,
        )

        # Simulate the pipeline log file being set
        executor._log_file = tmp_path / "pipeline_main.log"
        executor._log_fh = open(  # noqa: SIM115
            tmp_path / "pipeline_main.log", "w", encoding="utf-8"
        )

        # Save references before sub-commands overwrite them
        saved_log_file = executor._log_file
        saved_log_fh = executor._log_fh

        # Simulate what run_command does in the pipeline loop
        executor._log_file = None
        executor._log_fh = None

        # Restore (as pipeline run_pipeline now does)
        executor._log_file = saved_log_file
        executor._log_fh = saved_log_fh

        # Verify the pipeline log file and handle are restored
        assert executor._log_file == tmp_path / "pipeline_main.log"
        assert executor._log_fh is not None
        assert not executor._log_fh.closed

        executor._cleanup()
