from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

TASK_NAME = "NewsFromAI Daily"
DEFAULT_ENV_NAME = "news-from-ai"


@dataclass(frozen=True)
class WindowsTaskSchedule:
    hour: int
    minute: int
    mode: str
    count: int
    root: Path
    config: Path
    conda_bin: str | Path | None = None
    env_name: str = DEFAULT_ENV_NAME
    task_name: str = TASK_NAME


DailySchedule = WindowsTaskSchedule


def parse_time(value: str) -> tuple[int, int]:
    parts = value.split(":")
    if len(parts) != 2:
        raise ValueError("时间格式应为 HH:MM，例如 12:00")
    try:
        hour = int(parts[0])
        minute = int(parts[1])
    except ValueError as exc:
        raise ValueError("时间格式应为 HH:MM，例如 12:00") from exc
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        raise ValueError("时间必须在 00:00 到 23:59 之间")
    return hour, minute


def resolve_conda_bin(explicit: str | Path | None = None) -> str:
    if explicit:
        return str(explicit)
    conda_exe = os.environ.get("CONDA_EXE")
    if conda_exe:
        return conda_exe
    return shutil.which("conda") or "conda"


def build_program_arguments(schedule: WindowsTaskSchedule) -> list[str]:
    return [
        resolve_conda_bin(schedule.conda_bin),
        "run",
        "-n",
        schedule.env_name,
        "news-ai",
        "--root",
        str(schedule.root),
        "--config",
        str(schedule.config),
        "daily",
        "--mode",
        schedule.mode,
        "--count",
        str(schedule.count),
    ]


def install(schedule: WindowsTaskSchedule) -> str:
    """Install the scheduled task by creating a batch file and registering it with schtasks."""
    log_dir = schedule.root / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # Create a batch file to run the command with proper log redirection
    batch_file = schedule.root / "run_daily.bat"
    program_args = build_program_arguments(schedule)
    stdout_log = log_dir / "daily.out.log"
    stderr_log = log_dir / "daily.err.log"

    # Build the batch file content
    # Use quoted arguments for paths with spaces
    quoted_args = []
    for arg in program_args:
        if " " in arg:
            quoted_args.append(f'"{arg}"')
        else:
            quoted_args.append(arg)

    command = " ".join(quoted_args)
    batch_content = f'@echo off\n{command} > "{stdout_log}" 2> "{stderr_log}"\n'
    batch_file.write_text(batch_content, encoding="utf-8")

    # Create the scheduled task that runs the batch file
    create_args = [
        "schtasks",
        "/Create",
        "/F",
        "/SC",
        "DAILY",
        "/TN",
        schedule.task_name,
        "/TR",
        str(batch_file),
        "/ST",
        f"{schedule.hour:02d}:{schedule.minute:02d}",
    ]

    result = subprocess.run(create_args, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Failed to create scheduled task: {result.stderr}")

    return schedule.task_name


def uninstall() -> str:
    subprocess.run(
        ["schtasks", "/Delete", "/F", "/TN", TASK_NAME],
        check=False,
        capture_output=True,
        text=True,
    )
    return TASK_NAME


def status() -> str:
    result = subprocess.run(
        ["schtasks", "/Query", "/TN", TASK_NAME],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return f"已安装: {TASK_NAME}"
    return f"未安装: {TASK_NAME}"
