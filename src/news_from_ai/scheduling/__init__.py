"""Scheduling helpers for local daily runs."""

from __future__ import annotations

import platform
from types import ModuleType


def get_scheduler_backend() -> ModuleType:
    """Return the scheduler backend for the current platform."""
    if platform.system() == "Windows":
        from news_from_ai.scheduling import windows_task

        return windows_task

    from news_from_ai.scheduling import launchd

    return launchd
