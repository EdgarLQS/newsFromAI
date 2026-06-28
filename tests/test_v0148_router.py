"""Tests for the route table dispatching system (v0.14.8).

Tests cover:
- Exact match routing
- Prefix match routing
- Fallback (unregistered routes return None)
- needs_full_path detection
- clear_routes isolation
- Case sensitivity (method)
- Query parameter handling
"""
from __future__ import annotations

from typing import Any

import pytest

from news_from_ai.serve.router import (
    MatchMode,
    clear_routes,
    get_route_handler,
    needs_full_path,
    register_route,
)


@pytest.fixture(autouse=True)
def reset_routes() -> Any:
    """Clear routes before and after each test."""
    clear_routes()
    yield
    clear_routes()


class TestRouteRegistration:
    """Tests for route registration and dispatching."""

    def test_exact_match_get(self) -> None:
        """GET route matches exact path."""
        register_route("GET", "/api/status", "_get_status")
        assert get_route_handler("GET", "/api/status") == "_get_status"

    def test_exact_match_post(self) -> None:
        """POST route matches exact path."""
        register_route("POST", "/api/settings/preferences", "_save_prefs")
        assert get_route_handler("POST", "/api/settings/preferences") == "_save_prefs"

    def test_method_case_insensitive(self) -> None:
        """Method is case-insensitive in registration."""
        register_route("get", "/api/status", "_get_status")
        register_route("Post", "/api/save", "_save")
        assert get_route_handler("GET", "/api/status") == "_get_status"
        assert get_route_handler("get", "/api/status") == "_get_status"
        assert get_route_handler("POST", "/api/save") == "_save"

    def test_unregistered_route_returns_none(self) -> None:
        """Unregistered route returns None."""
        assert get_route_handler("GET", "/api/nonexistent") is None

    def test_unregistered_method_returns_none(self) -> None:
        """Unregistered method for known path returns None."""
        register_route("GET", "/api/status", "_get_status")
        assert get_route_handler("POST", "/api/status") is None

    def test_prefix_match(self) -> None:
        """PREFIX match succeeds for sub-paths."""
        register_route("GET", "/api/ppt-master-log", "_get_ppt_log", MatchMode.PREFIX)
        assert get_route_handler("GET", "/api/ppt-master-log/filename.txt") == "_get_ppt_log"
        assert get_route_handler("GET", "/api/ppt-master-log/") == "_get_ppt_log"

    def test_prefix_exact_path_not_matched_as_prefix(self) -> None:
        """PREFIX match does not match unrelated sub-paths."""
        register_route("GET", "/api/ppt-master-log", "_get_ppt_log", MatchMode.PREFIX)
        # Should not match /api/ppt-master-status (different prefix)
        assert get_route_handler("GET", "/api/ppt-master-status") is None

    def test_exact_match_preferred_over_prefix(self) -> None:
        """Exact match takes priority over prefix match."""
        register_route("GET", "/api/status", "_get_status_prefix", MatchMode.PREFIX)
        register_route("GET", "/api/status", "_get_status_exact")
        assert get_route_handler("GET", "/api/status") == "_get_status_exact"

    def test_needs_full_path_for_exact(self) -> None:
        """EXACT match does not need full path."""
        register_route("GET", "/api/status", "_get_status")
        assert not needs_full_path("GET", "/api/status")

    def test_needs_full_path_for_prefix(self) -> None:
        """PREFIX match needs full path."""
        register_route("GET", "/api/ppt-master-log", "_get_ppt_log", MatchMode.PREFIX)
        assert needs_full_path("GET", "/api/ppt-master-log/filename.txt")

    def test_needs_full_path_unregistered(self) -> None:
        """needs_full_path returns False for unregistered routes."""
        assert not needs_full_path("GET", "/api/nonexistent")

    def test_query_parameters_stripped_for_match(self) -> None:
        """Query parameters are stripped before path matching."""
        register_route("GET", "/api/status", "_get_status")
        assert get_route_handler("GET", "/api/status?date=2026-06-28") == "_get_status"

    def test_multiple_routes_same_method(self) -> None:
        """Multiple routes with same method don't conflict."""
        register_route("GET", "/api/status", "_get_status")
        register_route("GET", "/api/capabilities", "_get_caps")
        register_route("GET", "/api/settings/preferences", "_get_prefs")
        assert get_route_handler("GET", "/api/status") == "_get_status"
        assert get_route_handler("GET", "/api/capabilities") == "_get_caps"
        assert get_route_handler("GET", "/api/settings/preferences") == "_get_prefs"

    def test_clear_routes_isolation(self) -> None:
        """clear_routes removes all registered routes."""
        register_route("GET", "/api/status", "_get_status")
        assert get_route_handler("GET", "/api/status") == "_get_status"
        clear_routes()
        assert get_route_handler("GET", "/api/status") is None

    def test_register_with_same_handler_doesnt_duplicate(self) -> None:
        """Registering same route twice overwrites previous handler."""
        register_route("GET", "/api/status", "_handler_v1")
        register_route("GET", "/api/status", "_handler_v2")
        assert get_route_handler("GET", "/api/status") == "_handler_v2"

    def test_prefix_match_also_matches_root(self) -> None:
        """PREFIX match also matches the root path itself (not just sub-paths)."""
        register_route("GET", "/api/ppt-master-log", "_get_ppt_log", MatchMode.PREFIX)
        result = get_route_handler("GET", "/api/ppt-master-log")
        assert result == "_get_ppt_log"
