"""Capability plugin base classes for use with PluginRegistry."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class CapabilityPlugin(ABC):
    """Base class for registered capabilities.

    Subclasses implement describe() and check() for capability introspection.
    """

    @property
    @abstractmethod
    def id(self) -> str:
        """Unique plugin identifier (e.g. 'llm', 'tts')."""

    @property
    def enabled(self) -> bool:
        """Whether this capability is enabled in configuration."""
        return True

    @abstractmethod
    def describe(self) -> dict[str, Any]:
        """Return a safe description dict (no secrets, no paths)."""

    def check(self) -> dict[str, Any]:
        """Run a readiness check and return status.

        Returns: { status: 'ok'|'unconfigured'|'misconfigured'|'error',
                    message: str, detail: Any }
        """
        return {"status": "ok", "message": "ready", "detail": None}