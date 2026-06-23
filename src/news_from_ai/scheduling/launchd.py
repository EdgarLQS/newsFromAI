from __future__ import annotations

import plistlib
import subprocess
from dataclasses import dataclass
from pathlib import Path

LABEL = "com.news-from-ai.daily"
DEFAULT_CONDA_BIN = Path("/Users/edgarlqs/miniforge3/bin/conda")
DEFAULT_ENV_NAME = "news-from-ai"


@dataclass(frozen=True)
class LaunchdSchedule:
    hour: int
    minute: int
    mode: str
    count: int
    root: Path
    config: Path
    conda_bin: Path = DEFAULT_CONDA_BIN
    env_name: str = DEFAULT_ENV_NAME
    label: str = LABEL


DailySchedule = LaunchdSchedule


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


def launch_agents_dir(home: Path | None = None) -> Path:
    return (home or Path.home()) / "Library" / "LaunchAgents"


def plist_path(home: Path | None = None) -> Path:
    return launch_agents_dir(home) / f"{LABEL}.plist"


def build_plist(schedule: LaunchdSchedule) -> dict[str, object]:
    logs_dir = schedule.root / "logs"
    # launchd 只负责按时启动命令；真正的执行逻辑仍然交给 news-ai。
    return {
        "Label": schedule.label,
        "ProgramArguments": [
            str(schedule.conda_bin),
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
        ],
        "StartCalendarInterval": {"Hour": schedule.hour, "Minute": schedule.minute},
        "StandardOutPath": str(logs_dir / "daily.out.log"),
        "StandardErrorPath": str(logs_dir / "daily.err.log"),
        "WorkingDirectory": str(schedule.root),
        "RunAtLoad": False,
    }


def install(schedule: LaunchdSchedule) -> Path:
    target = plist_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    (schedule.root / "logs").mkdir(parents=True, exist_ok=True)
    with target.open("wb") as fh:
        plistlib.dump(build_plist(schedule), fh, sort_keys=False)
    subprocess.run(
        ["launchctl", "bootstrap", f"gui/{_uid()}", str(target)],
        check=False,
        capture_output=True,
        text=True,
    )
    subprocess.run(
        ["launchctl", "enable", f"gui/{_uid()}/{schedule.label}"],
        check=False,
        capture_output=True,
        text=True,
    )
    return target


def uninstall() -> Path:
    target = plist_path()
    subprocess.run(
        ["launchctl", "bootout", f"gui/{_uid()}", str(target)],
        check=False,
        capture_output=True,
        text=True,
    )
    if target.exists():
        target.unlink()
    return target


def status() -> str:
    target = plist_path()
    if not target.exists():
        return f"未安装: {target}"
    return f"已安装: {target}"


def _uid() -> int:
    return int(subprocess.run(["id", "-u"], check=True, capture_output=True, text=True).stdout)
