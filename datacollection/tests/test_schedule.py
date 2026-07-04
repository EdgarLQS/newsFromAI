from __future__ import annotations

import os
import platform
from pathlib import Path
from unittest.mock import patch

import pytest

from news_from_ai.config.loader import schedule_daily_time
from news_from_ai.scheduling import get_scheduler_backend
from news_from_ai.scheduling.launchd import LaunchdSchedule, build_plist, parse_time


def test_parse_time_accepts_valid_time() -> None:
    assert parse_time("12:00") == (12, 0)


def test_parse_time_rejects_invalid_time() -> None:
    with pytest.raises(ValueError, match="00:00"):
        parse_time("24:00")


@pytest.mark.skipif(platform.system() == "Windows", reason="macOS-only test")
def test_build_plist_contains_launchd_schedule_and_conda_command(tmp_path) -> None:
    plist = build_plist(
        LaunchdSchedule(
            hour=12,
            minute=0,
            mode="auto",
            count=8,
            root=tmp_path,
            config=tmp_path / "config.yaml",
            conda_bin=Path("/Users/edgarlqs/miniforge3/bin/conda"),
        )
    )

    assert plist["StartCalendarInterval"] == {"Hour": 12, "Minute": 0}
    assert plist["ProgramArguments"] == [
        "/Users/edgarlqs/miniforge3/bin/conda",
        "run",
        "-n",
        "news-from-ai",
        "news-ai",
        "--root",
        str(tmp_path),
        "--config",
        str(tmp_path / "config.yaml"),
        "daily",
        "--mode",
        "auto",
        "--count",
        "8",
    ]
    assert plist["StandardOutPath"] == str(tmp_path / "logs" / "daily.out.log")
    assert plist["StandardErrorPath"] == str(tmp_path / "logs" / "daily.err.log")


def test_schedule_time_reads_from_config() -> None:
    assert schedule_daily_time({"schedule": {"daily_time": "13:30"}}) == "13:30"


# Windows 调度后端测试
@pytest.mark.skipif(platform.system() != "Windows", reason="Windows-only test")
def test_windows_resolve_conda_bin_explicit() -> None:
    from news_from_ai.scheduling.windows_task import resolve_conda_bin

    assert resolve_conda_bin("C:/custom/conda.exe") == "C:/custom/conda.exe"


@pytest.mark.skipif(platform.system() != "Windows", reason="Windows-only test")
def test_windows_resolve_conda_bin_from_env() -> None:
    from news_from_ai.scheduling.windows_task import resolve_conda_bin

    with patch.dict(os.environ, {"CONDA_EXE": "C:/env/conda.exe"}):
        assert resolve_conda_bin(None) == "C:/env/conda.exe"


@pytest.mark.skipif(platform.system() != "Windows", reason="Windows-only test")
def test_windows_install_creates_batch_file(tmp_path) -> None:
    """Test that install creates a batch file with correct command and redirection."""
    from unittest.mock import patch

    from news_from_ai.scheduling.windows_task import WindowsTaskSchedule, install

    spacey_path = tmp_path / "My Project"
    spacey_path.mkdir(exist_ok=True)

    schedule = WindowsTaskSchedule(
        hour=12,
        minute=0,
        mode="auto",
        count=8,
        root=spacey_path,
        config=spacey_path / "config.yaml",
        conda_bin="C:/Program Files/Conda/conda.exe",
    )

    # Mock subprocess.run to avoid actually creating the scheduled task
    with patch("news_from_ai.scheduling.windows_task.subprocess.run") as mock_run:
        mock_run.return_value.returncode = 0
        result = install(schedule)

    # Verify the batch file was created
    batch_file = spacey_path / "run_daily.bat"
    assert batch_file.exists()

    # Verify the batch file content
    content = batch_file.read_text(encoding="utf-8")
    assert "@echo off" in content
    assert (
        "C:/Program Files/Conda/conda.exe" in content
        or "C:\\Program Files\\Conda\\conda.exe" in content
    )
    assert "news-from-ai" in content
    assert "daily" in content
    assert "daily.out.log" in content
    assert "daily.err.log" in content
    assert ">" in content
    assert "2>" in content

    # Verify the task name is correct
    assert result == "NewsFromAI Daily"

    # Verify schtasks was called with the batch file
    mock_run.assert_called_once()
    call_args = mock_run.call_args[0][0]
    assert "schtasks" in call_args
    assert "/Create" in call_args
    assert str(batch_file) in call_args


@pytest.mark.skipif(platform.system() != "Windows", reason="Windows-only test")
def test_windows_build_program_arguments(tmp_path) -> None:
    from news_from_ai.scheduling.windows_task import (
        WindowsTaskSchedule,
        build_program_arguments,
    )

    schedule = WindowsTaskSchedule(
        hour=12,
        minute=0,
        mode="auto",
        count=8,
        root=tmp_path,
        config=tmp_path / "config.yaml",
        conda_bin="C:/conda.exe",
    )

    args = build_program_arguments(schedule)

    assert args[0] == "C:/conda.exe"
    assert args[1] == "run"
    assert args[2] == "-n"
    assert args[3] == "news-from-ai"
    assert args[4] == "news-ai"
    assert "--root" in args
    assert "--config" in args
    assert "daily" in args
    assert "--mode" in args
    assert "auto" in args
    assert "--count" in args
    assert "8" in args


def test_get_scheduler_backend_returns_correct_module() -> None:
    """Test that get_scheduler_backend returns the correct module for the platform."""
    backend = get_scheduler_backend()
    if platform.system() == "Windows":
        assert backend.__name__ == "news_from_ai.scheduling.windows_task"
    else:
        assert backend.__name__ == "news_from_ai.scheduling.launchd"
