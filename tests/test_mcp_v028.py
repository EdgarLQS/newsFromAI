"""Tests for v0.28 read-only MCP server tools."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from news_from_ai.mcp.server import (
    get_bundle,
    get_handoff,
    get_topics,
    list_dates,
    search_evidence,
)


@pytest.fixture
def empty_output(tmp_path: Path) -> str:
    """A directory with no output subdirectories."""
    d = tmp_path / "empty_output"
    d.mkdir(parents=True)
    return str(d)


@pytest.fixture
def sample_output(tmp_path: Path) -> str:
    """A sample output/{date}/ directory with minimal test data files."""
    root = tmp_path / "sample_root"
    out = root / "output" / "2026-07-02"
    out.mkdir(parents=True)

    # Minimal presentation_pack_state (triggers has_outputs)
    _write_json(out / "presentation_pack_state.json", {
        "revision": 1, "status": "ready"
    })

    # Minimal topic_index.json
    topic_data = {
        "date": "2026-07-02",
        "generation_id": "syn-abc",
        "selection_generation_id": "sel-123",
        "schema_version": "1.0",
        "topics": [
            {
                "topic_id": "t1",
                "title": "AI Developments",
                "item_ids": ["i1", "i2"],
                "tags": ["AI", "ML"],
                "source_count": 2,
                "priority": "high",
            }
        ],
    }
    _write_json(out / "topic_index.json", topic_data)

    # Minimal evidence_index.json
    evidence_data = {
        "date": "2026-07-02",
        "generation_id": "syn-abc",
        "selection_generation_id": "sel-123",
        "schema_version": "1.0",
        "facts": [
            {
                "fact_id": "f1",
                "fact": "OpenAI released GPT-5",
                "item_id": "i1",
                "source_name": "TechCrunch",
                "source_url": "https://techcrunch.com/gpt5",
                "excerpt": "OpenAI announced the release of GPT-5...",
                "published_at": "2026-07-02T08:00:00Z",
                "confidence": "high",
            },
            {
                "fact_id": "f2",
                "fact": "Google launched Gemini 3",
                "item_id": "i2",
                "source_name": "The Verge",
                "source_url": "https://theverge.com/gemini3",
                "excerpt": "Google's latest model...",
                "published_at": "2026-07-02T09:00:00Z",
                "confidence": "medium",
            },
        ],
    }
    _write_json(out / "evidence_index.json", evidence_data)

    return str(root)


def _write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _minimal_handoff(revision: int) -> dict[str, Any]:
    return {
        "version": "presentation_handoff.v1",
        "pack_id": "pack-1",
        "revision": revision,
        "synthesis_generation_id": "syn-1",
        "files": {
            "presentation_pack": "presentation_pack.json",
            "markdown_deck": f"presentation_deck.r{revision}.md",
            "asset_manifest": f"presentation_asset_manifest.r{revision}.json",
        },
        "presentation": {"slides": []},
        "assets": [],
        "evidence": {"source_refs": []},
        "quality": {},
    }


# ─── list_dates ─────────────────────────────────────────────


@pytest.mark.anyio
async def test_list_dates_empty(empty_output: str) -> None:
    """No output dir returns empty list."""
    result = await list_dates(root=empty_output)
    assert result == []


@pytest.mark.anyio
async def test_list_dates_with_output(sample_output: str) -> None:
    """Output with data returns date info."""
    result = await list_dates(root=sample_output)
    assert len(result) >= 1
    dates = {d["date"] for d in result}
    assert "2026-07-02" in dates
    entry = next(d for d in result if d["date"] == "2026-07-02")
    assert entry["has_outputs"] is True
    assert entry["revision"] == 1


# ─── get_topics ─────────────────────────────────────────────


@pytest.mark.anyio
async def test_get_topics_found(sample_output: str) -> None:
    """get_topics returns topic data for valid date."""
    result = await get_topics(date="2026-07-02", root=sample_output)
    assert "error" not in result
    assert result["date"] == "2026-07-02"
    assert "topic_index" in result
    topics = result["topic_index"].get("topics", [])
    assert len(topics) == 1


@pytest.mark.anyio
async def test_get_topics_missing_date() -> None:
    """get_topics returns error for nonexistent date."""
    result = await get_topics(date="2099-01-01", root=".")
    assert "error" in result


@pytest.mark.anyio
async def test_get_topics_missing_file(sample_output: str, tmp_path: Path) -> None:
    """get_topics returns error when topic_index.json is missing."""
    root = tmp_path / "missing"
    out = root / "output" / "2026-07-02"
    out.mkdir(parents=True)
    # Create the output dir but no topic_index.json
    result = await get_topics(date="2026-07-02", root=str(root))
    assert "error" in result


# ─── search_evidence ────────────────────────────────────────


@pytest.mark.anyio
async def test_search_evidence_found(sample_output: str) -> None:
    """search_evidence finds matching facts."""
    result = await search_evidence(date="2026-07-02", keyword="OpenAI", root=sample_output)
    assert "error" not in result
    assert result["keyword"] == "OpenAI"
    assert result["total"] == 1
    assert result["matches"][0]["fact_id"] == "f1"


@pytest.mark.anyio
async def test_search_evidence_not_found(sample_output: str) -> None:
    """search_evidence returns empty matches for non-matching keyword."""
    result = await search_evidence(date="2026-07-02", keyword="Nonexistent", root=sample_output)
    assert result["total"] == 0
    assert result["matches"] == []


@pytest.mark.anyio
async def test_search_evidence_missing_date() -> None:
    """search_evidence returns error for missing date."""
    result = await search_evidence(date="2099-01-01", keyword="AI", root=".")
    assert "error" in result


@pytest.mark.anyio
async def test_search_evidence_rejects_invalid_shape(tmp_path: Path) -> None:
    root = tmp_path / "root"
    out = root / "output" / "2026-07-02"
    out.mkdir(parents=True)
    _write_json(out / "evidence_index.json", ["not", "an", "object"])

    result = await search_evidence(date="2026-07-02", keyword="AI", root=str(root))

    assert "error" in result
    assert "corrupt" in result["error"]


# ─── get_bundle ─────────────────────────────────────────────


@pytest.mark.anyio
async def test_get_bundle_missing(sample_output: str) -> None:
    """get_bundle returns error when no bundle exists."""
    result = await get_bundle(date="2026-07-02", root=sample_output)
    # Should return error since no materials bundle exists
    assert "error" in result or not result.get("is_valid", True)


# ─── get_handoff ────────────────────────────────────────────


@pytest.mark.anyio
async def test_get_handoff_missing(sample_output: str) -> None:
    """get_handoff returns error when no handoff exists."""
    result = await get_handoff(date="2026-07-02", root=sample_output)
    assert "error" in result


@pytest.mark.anyio
async def test_get_handoff_uses_validator_revision_when_state_is_missing(tmp_path: Path) -> None:
    root = tmp_path / "root"
    out = root / "output" / "2026-07-02"
    out.mkdir(parents=True)
    revision = 2
    _write_json(out / "presentation_pack.json", {})
    _write_json(out / f"presentation_handoff.r{revision}.json", _minimal_handoff(revision))
    _write_json(
        out / f"presentation_asset_manifest.r{revision}.json",
        {"revision": revision, "assets": []},
    )
    (out / f"presentation_handoff.r{revision}.md").write_text("# handoff\n", encoding="utf-8")
    (out / f"presentation_deck.r{revision}.md").write_text("# deck\n", encoding="utf-8")

    result = await get_handoff(date="2026-07-02", root=str(root))

    assert result["revision"] == revision
    assert result["is_valid"] is True
    assert result["handoff"]["revision"] == revision


# ─── CLI entry point (import test) ──────────────────────────


def test_run_mcp_server_import() -> None:
    """Ensure run_mcp_server can be imported and called."""
    from news_from_ai.mcp.server import run_mcp_server

    assert callable(run_mcp_server)


def test_fastmcp_import() -> None:
    """Ensure FastMCP is properly initialized."""
    from news_from_ai.mcp.server import mcp

    assert mcp is not None
    assert mcp.name == "news-ai-mcp"
