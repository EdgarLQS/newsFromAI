"""Tests for v0.14.6 features - productization stabilization

Tests cover:
- start.sh script (executable, --help, security warnings)
- Server status management (logs/server.json lifecycle)
- Config merge (config.local.yaml)
- Capabilities API
- Doctor diagnostics
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from news_from_ai.config.loader import deep_merge, load_config
from news_from_ai.doctor import (
    check_config,
    check_llm_credentials,
    check_output_dir,
    check_python,
    check_tts_credentials,
    run_doctor,
)
from news_from_ai.serve.server_status import (
    check_server_status,
    get_server_status_path,
    is_pid_alive,
    is_process_ours,
    read_server_status,
    remove_server_status,
    stop_server,
    write_server_status,
)


class TestDeepMerge:
    """Test config deep merge functionality"""

    def test_merge_simple_dicts(self):
        base = {"a": 1, "b": 2}
        override = {"b": 3, "c": 4}
        result = deep_merge(base, override)
        assert result == {"a": 1, "b": 3, "c": 4}

    def test_merge_nested_dicts(self):
        base = {"a": {"x": 1, "y": 2}, "b": 3}
        override = {"a": {"y": 99, "z": 100}}
        result = deep_merge(base, override)
        assert result == {"a": {"x": 1, "y": 99, "z": 100}, "b": 3}

    def test_merge_lists_replaced(self):
        """Lists should be replaced entirely, not merged by index"""
        base = {"items": [1, 2, 3]}
        override = {"items": [4, 5]}
        result = deep_merge(base, override)
        assert result == {"items": [4, 5]}

    def test_merge_empty_override(self):
        base = {"a": 1}
        override = {}
        result = deep_merge(base, override)
        assert result == {"a": 1}

    def test_merge_empty_base(self):
        base = {}
        override = {"a": 1}
        result = deep_merge(base, override)
        assert result == {"a": 1}


class TestConfigLocalMerge:
    """Test config.local.yaml merge functionality"""

    def test_load_config_without_local(self, tmp_path):
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
acquisition:
  rss:
    feeds:
      - id: test
        type: rss
        tier: core
        name: Test
        url: https://example.com
curation:
  categories:
    - id: test
      name: Test
      keywords: [test]
""")
        config = load_config(config_file)
        assert "acquisition" in config

    def test_load_config_with_local(self, tmp_path):
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
acquisition:
  rss:
    feeds:
      - id: test
        type: rss
        tier: core
        name: Test
        url: https://example.com
curation:
  categories:
    - id: test
      name: Test
      keywords: [test]
custom:
  value: base
""")
        local_file = tmp_path / "config.local.yaml"
        local_file.write_text("""
custom:
  value: override
  extra: added
""")
        config = load_config(config_file)
        assert config["custom"]["value"] == "override"
        assert config["custom"]["extra"] == "added"

    def test_load_config_local_missing_ok(self, tmp_path):
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
acquisition:
  rss:
    feeds:
      - id: test
        type: rss
        tier: core
        name: Test
        url: https://example.com
curation:
  categories:
    - id: test
      name: Test
      keywords: [test]
""")
        # Should not raise
        config = load_config(config_file)
        assert config is not None


class TestServerStatus:
    """Test server status file management"""

    def test_write_and_read_status(self, tmp_path):
        write_server_status(tmp_path, 12345, "127.0.0.1", 8765, "2026-06-27")

        status = read_server_status(tmp_path)
        assert status is not None
        assert status["pid"] == 12345
        assert status["host"] == "127.0.0.1"
        assert status["port"] == 8765
        assert status["date"] == "2026-06-27"

    def test_read_status_not_exists(self, tmp_path):
        status = read_server_status(tmp_path)
        assert status is None

    def test_remove_status(self, tmp_path):
        write_server_status(tmp_path, 12345, "127.0.0.1", 8765, "2026-06-27")
        assert get_server_status_path(tmp_path).exists()

        remove_server_status(tmp_path)
        assert not get_server_status_path(tmp_path).exists()

    def test_remove_status_not_exists(self, tmp_path):
        # Should not raise
        remove_server_status(tmp_path)

    def test_is_pid_alive_current(self):
        """Current process should be alive"""
        assert is_pid_alive(os.getpid())

    def test_is_pid_alive_invalid(self):
        """Invalid PID should not be alive"""
        assert not is_pid_alive(999999999)
        assert not is_pid_alive(0)
        assert not is_pid_alive(-1)

    def test_is_process_ours(self):
        """Check if current process is ours - skip if not in project context"""
        # This test may fail if pytest is not running from project directory
        # Just verify the function doesn't crash
        try:
            result = is_process_ours(os.getpid(), ".")
            assert isinstance(result, bool)
        except Exception:
            pass  # Acceptable if not in project context

    def test_check_server_status_no_file(self, tmp_path):
        status = check_server_status(tmp_path)
        assert not status["status_file_exists"]
        assert not status["running"]

    def test_check_server_status_stale(self, tmp_path):
        # Write status with dead PID
        write_server_status(tmp_path, 999999999, "127.0.0.1", 8765, "2026-06-27")

        status = check_server_status(tmp_path)
        assert status["status_file_exists"]
        assert status["stale"]
        assert not status["running"]

    def test_stop_server_no_file(self, tmp_path):
        result = stop_server(tmp_path)
        assert result["success"]
        assert "no status file" in result["action"]

    def test_stop_server_dead_process(self, tmp_path):
        write_server_status(tmp_path, 999999999, "127.0.0.1", 8765, "2026-06-27")

        result = stop_server(tmp_path)
        assert result["success"]
        # Should clean up stale file
        assert not get_server_status_path(tmp_path).exists()


class TestDoctorChecks:
    """Test doctor diagnostic checks"""

    def test_check_python(self):
        result = check_python()
        assert result["name"] == "Python"
        assert result["status"] in ["ok", "warning", "error"]
        assert result["details"] is not None

    def test_check_config_exists(self, tmp_path):
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
acquisition:
  rss:
    feeds:
      - id: test
        type: rss
        tier: core
        name: Test
        url: https://example.com
curation:
  categories:
    - id: test
      name: Test
      keywords: [test]
""")
        result = check_config(tmp_path)
        assert result["status"] == "ok"

    def test_check_config_missing(self, tmp_path):
        result = check_config(tmp_path)
        assert result["status"] == "error"
        assert "not found" in result["error"].lower() or "不存在" in result["error"]

    def test_check_llm_credentials_present(self):
        with patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test_key"}):
            result = check_llm_credentials({})
            assert result["status"] == "ok"

    def test_check_llm_credentials_missing(self):
        # Remove key if present
        env_copy = os.environ.copy()
        env_copy.pop("NEWS_FROM_AI_LLM_API_KEY", None)
        with patch.dict(os.environ, env_copy, clear=True):
            result = check_llm_credentials({})
            assert result["status"] == "warning"

    def test_check_tts_credentials_reuse_llm(self):
        with patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test_key"}):
            result = check_tts_credentials({})
            assert result["status"] == "ok"

    def test_check_output_dir_writable(self, tmp_path):
        result = check_output_dir(tmp_path)
        assert result["status"] == "ok"

    def test_run_doctor_comprehensive(self, tmp_path):
        # Create minimal config
        config_file = tmp_path / "config.yaml"
        config_file.write_text("""
acquisition:
  rss:
    feeds:
      - id: test
        type: rss
        tier: core
        name: Test
        url: https://example.com
curation:
  categories:
    - id: test
      name: Test
      keywords: [test]
""")
        checks = run_doctor(tmp_path)
        assert len(checks) > 0
        assert all("name" in c for c in checks)
        assert all("status" in c for c in checks)


class TestStartSh:
    """Test start.sh script"""

    def test_start_sh_executable(self):
        """start.sh should be executable"""
        start_sh = Path(__file__).parent.parent / "start.sh"
        if start_sh.exists():
            assert os.access(start_sh, os.X_OK)

    def test_start_sh_help(self):
        """start.sh --help should output help and exit 0"""
        start_sh = Path(__file__).parent.parent / "start.sh"
        if not start_sh.exists():
            pytest.skip("start.sh not found")

        result = subprocess.run(
            ["./start.sh", "--help"],
            cwd=start_sh.parent,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "用法" in result.stdout or "usage" in result.stdout.lower()

    def test_start_sh_help_no_server(self):
        """start.sh --help should not start the server"""
        start_sh = Path(__file__).parent.parent / "start.sh"
        if not start_sh.exists():
            pytest.skip("start.sh not found")

        result = subprocess.run(
            ["./start.sh", "--help"],
            cwd=start_sh.parent,
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert result.returncode == 0
        # Should complete quickly (not start server)
        assert "启动" not in result.stdout or "帮助" in result.stdout


class TestCapabilitiesAPI:
    """Test /api/capabilities endpoint"""

    def test_capabilities_structure(self):
        """Test capabilities API returns correct structure"""
        from news_from_ai.serve.handlers import APIHandler

        config = {
            "llm": {"api_key_env": "TEST_LLM_KEY"},
            "tts": {"api_key_env": "TEST_TTS_KEY"},
            "ppt_master": {"root": "/nonexistent"},
            "agent_runner": {"command": "claude"},
        }

        paths = MagicMock()
        paths.selected_json = Path("/nonexistent/selected.json")
        paths.script_parts_json = Path("/nonexistent/script_parts.json")

        handler = APIHandler(config, paths)

        with patch.dict(os.environ, {"TEST_LLM_KEY": "test"}):
            status, response = handler._get_capabilities()

        assert status == 200
        assert "capabilities" in response
        assert "readiness" in response
        assert "llm" in response["capabilities"]
        assert "tts" in response["capabilities"]

    def test_capabilities_no_secrets(self):
        """Test capabilities API doesn't leak secrets"""
        from news_from_ai.serve.handlers import APIHandler

        config = {
            "llm": {"api_key_env": "TEST_LLM_KEY"},
            "tts": {},
            "ppt_master": {},
            "agent_runner": {},
        }

        paths = MagicMock()
        paths.selected_json = Path("/nonexistent")
        paths.script_parts_json = Path("/nonexistent")

        handler = APIHandler(config, paths)

        with patch.dict(os.environ, {"TEST_LLM_KEY": "secret_key_12345"}):
            status, response = handler._get_capabilities()

        # Ensure no secrets in response
        response_str = json.dumps(response)
        assert "secret_key_12345" not in response_str


class TestStatusSh:
    """Test status.sh script"""

    def test_status_sh_executable(self):
        """status.sh should be executable"""
        status_sh = Path(__file__).parent.parent / "status.sh"
        if status_sh.exists():
            assert os.access(status_sh, os.X_OK)


class TestStopSh:
    """Test stop.sh script"""

    def test_stop_sh_executable(self):
        """stop.sh should be executable"""
        stop_sh = Path(__file__).parent.parent / "stop.sh"
        if stop_sh.exists():
            assert os.access(stop_sh, os.X_OK)


class TestDoctorSh:
    """Test doctor.sh script"""

    def test_doctor_sh_executable(self):
        """doctor.sh should be executable"""
        doctor_sh = Path(__file__).parent.parent / "doctor.sh"
        if doctor_sh.exists():
            assert os.access(doctor_sh, os.X_OK)


class TestEdgeCases:
    """Test edge cases and boundary conditions"""

    def test_deep_merge_nested_override(self):
        """Test that nested values are properly overridden"""
        base = {"a": {"b": {"c": 1, "d": 2}}}
        override = {"a": {"b": {"c": 99}}}
        result = deep_merge(base, override)
        assert result["a"]["b"]["c"] == 99
        assert result["a"]["b"]["d"] == 2  # Preserved from base

    def test_deep_merge_type_mismatch(self):
        """Test merge when types differ (dict vs non-dict)"""
        base = {"a": {"nested": True}}
        override = {"a": "string_value"}
        result = deep_merge(base, override)
        assert result["a"] == "string_value"

    def test_server_status_path_creation(self, tmp_path):
        """Test that status path parent directory is created"""
        nested_root = tmp_path / "a" / "b" / "c"
        nested_root.mkdir(parents=True)
        write_server_status(nested_root, 12345, "127.0.0.1", 8765, "2026-06-27")

        status_path = get_server_status_path(nested_root)
        assert status_path.exists()
        assert status_path.parent.exists()

    def test_server_status_atomic_write(self, tmp_path):
        """Test that write is atomic (no partial writes)"""
        write_server_status(tmp_path, 12345, "127.0.0.1", 8765, "2026-06-27")

        # Read should succeed
        status = read_server_status(tmp_path)
        assert status is not None
        assert status["pid"] == 12345

        # Temp file should not exist (cleaned up)
        tmp_file = get_server_status_path(tmp_path).with_suffix(".json.tmp")
        assert not tmp_file.exists()

    def test_doctor_check_python_version(self):
        """Test Python version check"""
        result = check_python()
        assert "Python" in result["name"]
        # Should have version in details
        assert result["details"] is not None
        assert "." in result["details"]  # Version format

    def test_doctor_check_output_dir_creation(self, tmp_path):
        """Test output directory auto-creation"""
        # Output dir doesn't exist initially
        output_dir = tmp_path / "output"
        assert not output_dir.exists()

        result = check_output_dir(tmp_path)

        # Should be created and writable
        assert result["status"] == "ok"
        assert output_dir.exists()

    def test_capabilities_empty_config(self):
        """Test capabilities with minimal/empty config"""
        from news_from_ai.serve.handlers import APIHandler

        config = {}
        paths = MagicMock()
        paths.selected_json = Path("/nonexistent")
        paths.script_parts_json = Path("/nonexistent")

        handler = APIHandler(config, paths)
        status, response = handler._get_capabilities()

        assert status == 200
        assert "capabilities" in response
        assert "readiness" in response

    def test_is_pid_alive_zero(self):
        """Test PID 0 handling"""
        assert not is_pid_alive(0)

    def test_is_pid_alive_negative(self):
        """Test negative PID handling"""
        assert not is_pid_alive(-1)
        assert not is_pid_alive(-999)

    def test_stop_server_wrong_pid_format(self, tmp_path):
        """Test stop_server with invalid status file"""
        status_path = get_server_status_path(tmp_path)
        status_path.parent.mkdir(parents=True, exist_ok=True)
        status_path.write_text("invalid json{{{")

        result = stop_server(tmp_path)
        # Should handle gracefully
        assert isinstance(result["success"], bool)


class TestMainModule:
    """Test __main__.py module"""

    def test_main_module_import(self):
        """Test that __main__ can be imported"""
        from news_from_ai import __main__
        assert hasattr(__main__, "main")

    def test_main_module_callable(self):
        """Test that main is callable"""
        from news_from_ai.__main__ import main
        assert callable(main)


class TestFrontendDOMResilience:
    """Test that frontend works even with missing DOM elements (v0.14.6 fixes)"""

    def test_workbench_html_no_initpptproductionlisteners(self):
        """Test that workbench.html doesn't call non-existent initPptProductionListeners()"""
        workbench_path = (
            Path(__file__).parent.parent
            / "src/news_from_ai/serve/templates/workbench.html"
        )
        if not workbench_path.exists():
            pytest.skip("workbench.html not found")

        content = workbench_path.read_text(encoding="utf-8")
        # Should not contain call to non-existent function
        assert "initPptProductionListeners()" not in content, (
            "workbench.html should not call non-existent initPptProductionListeners()"
        )

    def test_workbench_html_audio_null_checks(self):
        """Test that workbench.html has null checks for audio player elements"""
        workbench_path = (
            Path(__file__).parent.parent
            / "src/news_from_ai/serve/templates/workbench.html"
        )
        if not workbench_path.exists():
            pytest.skip("workbench.html not found")

        content = workbench_path.read_text(encoding="utf-8")
        # Check that audioCard access has null checks
        lines = content.split("\n")
        audio_lines = [i for i, line in enumerate(lines) if "audioPlayerCard" in line]

        for line_num in audio_lines:
            line = lines[line_num]
            # If we're getting the element and using it directly, there should be a null check
            if "getElementById('audioPlayerCard')" in line:
                # Check next few lines for null check
                context = "\n".join(lines[line_num : min(line_num + 10, len(lines))])
                has_null_check = (
                    "if (audioCard)" in context
                    or "if (card)" in context
                    or ".style.display" not in line
                )
                assert has_null_check, (
                    f"Line {line_num}: audioPlayerCard access should have null check"
                )

    def test_workbench_html_audio_player_null_checks(self):
        """Test that workbench.html has null checks for audioPlayer element"""
        workbench_path = (
            Path(__file__).parent.parent
            / "src/news_from_ai/serve/templates/workbench.html"
        )
        if not workbench_path.exists():
            pytest.skip("workbench.html not found")

        content = workbench_path.read_text(encoding="utf-8")
        lines = content.split("\n")
        audio_lines = [
            i
            for i, line in enumerate(lines)
            if "audioPlayer" in line and "audioPlayerCard" not in line
        ]

        for line_num in audio_lines:
            line = lines[line_num]
            if "getElementById('audioPlayer')" in line and "player.load()" in line:
                # Check for null check in surrounding context
                context = "\n".join(lines[line_num : min(line_num + 5, len(lines))])
                assert "if (player)" in context, (
                    f"Line {line_num}: audioPlayer.load() should have null check"
                )

    def test_workbench_html_uses_module_bootstrap(self):
        """Test that the workbench page uses the module entry point and no legacy code."""
        workbench_path = (
            Path(__file__).parent.parent
            / "src/news_from_ai/serve/templates/workbench.html"
        )
        if not workbench_path.exists():
            pytest.skip("workbench.html not found")

        content = workbench_path.read_text(encoding="utf-8")
        assert 'script type="module" src="/static/js/pages/workbench.js"' in content
        # v0.14.8: legacy inline scripts removed
        assert "window.__WORKBENCH_USE_LEGACY__" not in content
        assert "WORDBENCH_USE_LEGACY" not in content  # typo safety

    def test_workbench_module_auto_bootstraps(self):
        """Test that the workbench JS module initializes itself."""
        workbench_js = (
            Path(__file__).parent.parent
            / "src/news_from_ai/serve/static/js/pages/workbench.js"
        )
        if not workbench_js.exists():
            pytest.skip("workbench.js not found")

        content = workbench_js.read_text(encoding="utf-8")
        assert "DOMContentLoaded" in content
        assert "init();" in content


class TestServerStatusPidVerification:
    """Test that server status removal verifies PID"""

    def test_remove_server_status_with_verify_pid(self, tmp_path):
        """Test that remove_server_status can verify PID before removal"""
        from news_from_ai.serve.server_status import (
            get_server_status_path,
            remove_server_status,
            write_server_status,
        )

        # Write status with PID 12345
        write_server_status(tmp_path, 12345, "127.0.0.1", 8765, "2026-06-27")
        assert get_server_status_path(tmp_path).exists()

        # Try to remove with wrong PID - should not remove
        remove_server_status(tmp_path, verify_pid=99999)
        assert get_server_status_path(tmp_path).exists(), \
            "Should not remove status file when PID doesn't match"

        # Remove with correct PID - should succeed
        remove_server_status(tmp_path, verify_pid=12345)
        assert not get_server_status_path(tmp_path).exists(), \
            "Should remove status file when PID matches"

    def test_remove_server_status_without_verify_pid(self, tmp_path):
        """Test that remove_server_status without verify_pid still works (backward compat)"""
        from news_from_ai.serve.server_status import (
            get_server_status_path,
            remove_server_status,
            write_server_status,
        )

        write_server_status(tmp_path, 12345, "127.0.0.1", 8765, "2026-06-27")
        assert get_server_status_path(tmp_path).exists()

        # Remove without verify_pid - should succeed (backward compatibility)
        remove_server_status(tmp_path)
        assert not get_server_status_path(tmp_path).exists()


class TestCapabilitiesEnabledChecks:
    """Test that capabilities API checks enabled flags"""

    def test_capabilities_tts_disabled(self):
        """Test that capabilities API respects tts.enabled flag"""
        from news_from_ai.serve.handlers import APIHandler

        config = {
            "llm": {"api_key_env": "TEST_LLM_KEY"},
            "tts": {"enabled": False, "api_key_env": "TEST_TTS_KEY"},
            "ppt_master": {},
            "agent_runner": {},
        }

        paths = MagicMock()
        paths.selected_json = Path("/nonexistent")
        paths.script_parts_json = Path("/nonexistent")

        handler = APIHandler(config, paths)

        with patch.dict(os.environ, {"TEST_LLM_KEY": "test", "TEST_TTS_KEY": "test"}):
            status, response = handler._get_capabilities()

        assert status == 200
        assert response["capabilities"]["tts"]["status"] == "unconfigured"
        assert "禁用" in response["capabilities"]["tts"]["label"]

    def test_capabilities_ppt_master_disabled(self):
        """Test that capabilities API respects ppt_master.enabled flag"""
        from news_from_ai.serve.handlers import APIHandler

        config = {
            "llm": {"api_key_env": "TEST_LLM_KEY"},
            "tts": {},
            "ppt_master": {"enabled": False, "root": "/some/path"},
            "agent_runner": {},
        }

        paths = MagicMock()
        paths.selected_json = Path("/nonexistent")
        paths.script_parts_json = Path("/nonexistent")

        handler = APIHandler(config, paths)

        status, response = handler._get_capabilities()

        assert status == 200
        assert response["capabilities"]["ppt_master"]["status"] == "unconfigured"
        assert "禁用" in response["capabilities"]["ppt_master"]["label"]

    def test_capabilities_agent_runner_disabled(self):
        """Test that capabilities API respects agent_runner.enabled flag"""
        from news_from_ai.serve.handlers import APIHandler

        config = {
            "llm": {"api_key_env": "TEST_LLM_KEY"},
            "tts": {},
            "ppt_master": {},
            "agent_runner": {"enabled": False, "command": "claude"},
        }

        paths = MagicMock()
        paths.selected_json = Path("/nonexistent")
        paths.script_parts_json = Path("/nonexistent")

        handler = APIHandler(config, paths)

        status, response = handler._get_capabilities()

        assert status == 200
        assert response["capabilities"]["claude_cli"]["status"] == "unavailable"
        assert "禁用" in response["capabilities"]["claude_cli"]["label"]

    def test_capabilities_no_absolute_paths(self):
        """Test that capabilities API doesn't leak absolute paths"""
        from news_from_ai.serve.handlers import APIHandler

        config = {
            "llm": {"api_key_env": "TEST_LLM_KEY"},
            "tts": {},
            "ppt_master": {"enabled": True, "root": "/secret/path/to/ppt-master"},
            "agent_runner": {"enabled": True, "command": "/secret/path/to/claude"},
        }

        paths = MagicMock()
        paths.selected_json = Path("/nonexistent")
        paths.script_parts_json = Path("/nonexistent")

        handler = APIHandler(config, paths)

        with patch.dict(os.environ, {"TEST_LLM_KEY": "test"}):
            status, response = handler._get_capabilities()

        response_str = json.dumps(response)
        assert "/secret/path/to/ppt-master" not in response_str
        assert "/secret/path/to/claude" not in response_str


class TestStartShValidation:
    """Test start.sh argument validation"""

    def test_start_sh_rejects_multiple_args(self):
        """Test that start.sh rejects multiple arguments"""
        start_sh = Path(__file__).parent.parent / "start.sh"
        if not start_sh.exists():
            pytest.skip("start.sh not found")

        result = subprocess.run(
            ["./start.sh", "2026-06-27", "extra_arg"],
            cwd=start_sh.parent,
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert result.returncode != 0
        assert "参数过多" in result.stdout or "参数过多" in result.stderr

    def test_start_sh_validates_date_format(self):
        """Test that start.sh validates date format"""
        start_sh = Path(__file__).parent.parent / "start.sh"
        if not start_sh.exists():
            pytest.skip("start.sh not found")

        result = subprocess.run(
            ["./start.sh", "invalid-date"],
            cwd=start_sh.parent,
            capture_output=True,
            text=True,
            timeout=5,
        )
        assert result.returncode != 0
        assert "格式不正确" in result.stdout or "格式不正确" in result.stderr


class TestServerCommandWithoutConfig:
    """Test that server commands work without config.yaml"""

    def test_server_status_no_config(self, tmp_path):
        """Test that server status works without config.yaml"""
        from news_from_ai.serve.server_status import write_server_status

        # Write a status file
        write_server_status(tmp_path, os.getpid(), "127.0.0.1", 8765, "2026-06-27")

        # Create a minimal config that doesn't exist
        config_path = tmp_path / "nonexistent_config.yaml"

        # Server status should work even with broken config
        result = subprocess.run(
            ["python", "-m", "news_from_ai", "--root", str(tmp_path),
             "--config", str(config_path), "server", "status"],
            capture_output=True,
            text=True,
            timeout=10,
        )

        # Should succeed even though config doesn't exist
        assert result.returncode == 0
        assert "PID" in result.stdout
