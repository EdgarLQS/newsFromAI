"""Route registration aggregator with route table.

v0.14.8: Route table dispatch for migrated routes. Exact match first,
then prefix match for routes ending with '/'. Unregistered routes fall
through to the legacy if/elif chain in handlers.py.
"""

from __future__ import annotations

import logging
from enum import Enum, auto
from typing import Any

logger = logging.getLogger(__name__)


class MatchMode(Enum):
    EXACT = auto()
    PREFIX = auto()  # path is a prefix, handler receives full path


# Route entry: (handler_method_name, match_mode)
_RouteEntry = tuple[str, MatchMode]

# Route table: method -> path -> handler info
_ROUTES: dict[str, dict[str, _RouteEntry]] = {}


def register_route(
    method: str,
    path: str,
    handler_name: str,
    match_mode: MatchMode = MatchMode.EXACT,
) -> None:
    """Register a route in the route table.

    Args:
        method: HTTP method (GET, POST, HEAD).
        path: Route path. For EXACT match, this is the full path.
              For PREFIX match, trailing part is stripped and full path
              is passed to the handler.
        handler_name: Method name on APIHandler to call.
        match_mode: EXACT (default) or PREFIX for parameterized paths.
    """
    method_upper = method.upper()
    if method_upper not in _ROUTES:
        _ROUTES[method_upper] = {}
    _ROUTES[method_upper][path] = (handler_name, match_mode)
    mode_label = match_mode.name.lower()
    logger.debug("Route registered: %s %s -> %s (%s)", method_upper, path, handler_name, mode_label)


def get_route_handler(method: str, path: str) -> str | None:
    """Look up the handler method name for a method+path combination.

    Exact match first, then prefix match. Returns None if no match found.

    Args:
        method: HTTP method.
        path: Full request path.

    Returns:
        Handler method name, or None.
    """
    method_upper = method.upper()
    path_base = path.split("?")[0]
    routes = _ROUTES.get(method_upper, {})
    if not routes:
        return None

    # Exact match first
    result = routes.get(path_base)
    if result:
        return result[0]

    # Prefix match for parameterized paths (e.g. /api/ppt-master-log/filename)
    for route_path, (handler_name, match_mode) in routes.items():
        if match_mode == MatchMode.PREFIX and path_base.startswith(route_path + "/"):
            return handler_name

    return None


def needs_full_path(method: str, path: str) -> bool:
    """Check if the matched handler needs the full request path.

    Returns True for PREFIX-matched routes (the handler parses the URL itself).
    """
    method_upper = method.upper()
    path_base = path.split("?")[0]
    routes = _ROUTES.get(method_upper, {})

    result = routes.get(path_base)
    if result:
        return False  # EXACT match doesn't need full path

    for route_path, (_handler_name, match_mode) in routes.items():
        if match_mode == MatchMode.PREFIX and path_base.startswith(route_path + "/"):
            return True

    return False


def register_routes(app: Any, context: Any) -> None:
    """Register all API routes with the application."""
    from news_from_ai.serve.api.audio import register_audio_routes
    from news_from_ai.serve.api.handoff import register_handoff_routes
    from news_from_ai.serve.api.pipeline import register_pipeline_routes
    from news_from_ai.serve.api.ppt_project import register_ppt_project_routes
    from news_from_ai.serve.api.presentation import register_presentation_routes
    from news_from_ai.serve.api.production import register_production_routes
    from news_from_ai.serve.api.selection import register_selection_routes
    from news_from_ai.serve.api.settings import register_settings_routes
    from news_from_ai.serve.api.status import register_status_routes
    from news_from_ai.serve.api.synthesis import register_synthesis_routes

    register_status_routes(app, context)
    register_pipeline_routes(app, context)
    register_selection_routes(app, context)
    register_production_routes(app, context)
    register_audio_routes(app, context)
    register_ppt_project_routes(app, context)
    register_presentation_routes(app, context)
    register_handoff_routes(app, context)
    register_settings_routes(app, context)
    register_synthesis_routes(app, context)

    logger.info("All API routes registered (%d total)",
                 sum(len(r) for r in _ROUTES.values()))


def clear_routes() -> None:
    """Clear all registered routes (useful for testing)."""
    _ROUTES.clear()
