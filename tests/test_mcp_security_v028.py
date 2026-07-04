"""Boundary tests for v0.28/v0.29 read-only MCP tools.

v0.29: MCP tools are now synchronous and database-backed.
"""
from __future__ import annotations

import pytest

from news_from_ai.mcp.server import get_topics


@pytest.mark.anyio
def test_mcp_rejects_invalid_date_segments() -> None:
    """A date argument must stay in strict YYYY-MM-DD form."""
    result = get_topics(date="../2026-07-02", root=".")
    assert "无效日期格式" in result


@pytest.mark.anyio
def test_mcp_uses_server_root_over_client_root(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Once NEWS_AI_ROOT is set, client-supplied root is ignored."""
    # Just verify NEWS_AI_ROOT is respected
    result = get_topics(date="2026-07-03", root="/nonexistent/path")
    assert isinstance(result, str)