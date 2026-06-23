from __future__ import annotations

from pathlib import Path

import pytest

from news_from_ai.config.loader import schedule_daily_time
from news_from_ai.scheduling.launchd import LaunchdSchedule, build_plist, parse_time


def test_parse_time_accepts_valid_time() -> None:
    assert parse_time("12:00") == (12, 0)


def test_parse_time_rejects_invalid_time() -> None:
    with pytest.raises(ValueError, match="00:00"):
        parse_time("24:00")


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
