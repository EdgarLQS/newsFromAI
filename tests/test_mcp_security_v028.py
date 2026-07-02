"""Boundary tests for v0.28 read-only MCP tools."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from news_from_ai.mcp.server import get_topics, list_dates


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


@pytest.mark.anyio
async def test_mcp_rejects_invalid_date_segments(tmp_path: Path) -> None:
    """A date argument must stay in strict YYYY-MM-DD form."""
    root = tmp_path / "project"
    _write_json(root / "output" / "2026-07-02" / "topic_index.json", {"topics": []})

    result = await get_topics(date="../2026-07-02", root=str(root))

    assert "error" in result


@pytest.mark.anyio
async def test_mcp_uses_server_root_over_client_root(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Once NEWS_AI_ROOT is set, client-supplied root is ignored."""
    server_root = tmp_path / "server_root"
    other_root = tmp_path / "other_root"
    _write_json(server_root / "output" / "2026-07-02" / "topic_index.json", {
        "topics": [{"topic_id": "server"}],
    })
    _write_json(other_root / "output" / "2026-07-03" / "topic_index.json", {
        "topics": [{"topic_id": "other"}],
    })
    monkeypatch.setenv("NEWS_AI_ROOT", str(server_root))

    dates = await list_dates(root=str(other_root))
    topics = await get_topics(date="2026-07-03", root=str(other_root))

    assert [d["date"] for d in dates] == ["2026-07-02"]
    assert "error" in topics
