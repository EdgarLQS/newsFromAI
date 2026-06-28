"""Server context - shared state for the web application."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PluginRegistry:
    """Simple in-process plugin registry for v0.14.7+ capabilities."""

    _plugins: dict[str, dict[str, Any]] = field(default_factory=dict)

    def register(self, plugin_type: str, plugin_id: str, plugin: Any) -> None:
        """Register a plugin instance by type and ID."""
        self._plugins.setdefault(plugin_type, {})[plugin_id] = plugin

    def get(self, plugin_type: str, plugin_id: str) -> Any:
        """Get a registered plugin by type and ID."""
        type_plugins = self._plugins.get(plugin_type, {})
        if plugin_id not in type_plugins:
            raise KeyError(f"Plugin '{plugin_id}' not found in type '{plugin_type}'")
        return type_plugins[plugin_id]

    def list(self, plugin_type: str) -> list[Any]:
        """List all registered plugins of a given type."""
        return list(self._plugins.get(plugin_type, {}).values())

    def has_type(self, plugin_type: str) -> bool:
        """Check if any plugins of a type are registered."""
        return plugin_type in self._plugins and bool(self._plugins[plugin_type])


@dataclass
class ServeContext:
    """Shared server context holding config, paths, and plugin registry."""

    config: dict[str, Any]
    paths: Any
    registry: PluginRegistry = field(default_factory=PluginRegistry)


def create_serve_context(config: dict[str, Any], paths: Any) -> ServeContext:
    """Factory function to create a ServeContext with defaults."""
    return ServeContext(config=config, paths=paths)
