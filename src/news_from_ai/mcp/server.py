"""Read-only MCP server for safe external AI client queries.

Provides 5 tools that consume already-validated materials:
- list_dates: available dates with completed bundles
- get_topics: topic_index for a date
- search_evidence: search evidence_index by keyword
- get_bundle: materials_bundle with validation
- get_handoff: presentation_handoff with validation

All tools are strictly read-only: no writes, no state changes.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from news_from_ai.features.materials_bundle import (
    validate_materials_bundle,
)
from news_from_ai.features.presentation.handoff_contract import (
    validate_handoff_bundle,
)
from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.paths import DatePaths, date_paths

mcp = FastMCP("news-ai-mcp")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


# ─── Helpers ─────────────────────────────────────────────


def _project_root(root: str = ".") -> Path:
    """Resolve the only project root an MCP call may read from.

    When the server is launched by ``run_mcp_server()``, NEWS_AI_ROOT becomes the
    authority.  Client-supplied root arguments are then ignored so an external MCP
    client cannot pivot the read-only tools to another directory.
    """
    configured_root = os.environ.get("NEWS_AI_ROOT")
    return Path(configured_root if configured_root else root).resolve()


def _is_within(path: Path, parent: Path) -> bool:
    """Return True if path is inside parent after resolution."""
    try:
        path.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _resolve_paths(date: str, root: str = ".") -> DatePaths | None:
    """Resolve DatePaths for a safe date; return None if output dir missing."""
    if not _DATE_RE.fullmatch(date):
        return None

    project_root = _project_root(root)
    paths = date_paths(date, project_root)
    output_root = project_root / "output"
    output_dir = paths.output_dir
    if not _is_within(output_dir, output_root):
        return None
    if not output_dir.is_dir():
        return None
    return paths


def _read_json_safe(path: Path) -> Any:
    """Read JSON file; return None if missing or broken."""
    if not path.exists():
        return None
    try:
        return read_json(str(path))
    except (OSError, ValueError, json.JSONDecodeError):
        return None


# ─── Tools ────────────────────────────────────────────────


@mcp.tool()
async def list_dates(root: str = ".") -> list[dict[str, Any]]:
    """List available dates with completed outputs."""
    output_root = _project_root(root) / "output"
    if not output_root.is_dir():
        return []

    results: list[dict[str, Any]] = []
    for entry in sorted(output_root.iterdir()):
        if not entry.is_dir():
            continue
        date_name = entry.name
        # Validate YYYY-MM-DD format
        if not _DATE_RE.fullmatch(date_name):
            continue

        assets = []
        for key in (
            "selected.json",
            "synthesis_pack.json",
            "presentation_pack_state.json",
            "materials_bundle.r*.json",
        ):
            if list(entry.glob(key)):
                assets.append(key.split(".")[0])

        state_path = entry / "presentation_pack_state.json"
        revision = None
        if state_path.exists():
            try:
                data = json.loads(state_path.read_text(encoding="utf-8"))
                revision = int(data.get("revision", 0)) or None
            except (OSError, ValueError, json.JSONDecodeError):
                pass

        results.append({
            "date": date_name,
            "has_outputs": len(assets) > 0,
            "revision": revision,
            "assets": sorted(set(assets)),
        })
    return results


@mcp.tool()
async def get_topics(
    date: str,
    root: str = ".",
) -> dict[str, Any]:
    """Get the topic index for a given date.

    Args:
        date: YYYY-MM-DD format date string.
        root: Project root directory (default: current dir).

    Returns topic index data or an error dict.
    """
    paths = _resolve_paths(date, root)
    if paths is None:
        return {"error": f"No output directory for date: {date}", "date": date}

    data = _read_json_safe(paths.topic_index_json)
    if data is None:
        return {"error": f"topic_index.json not found or corrupt for {date}", "date": date}

    return {"date": date, "topic_index": data}


@mcp.tool()
async def search_evidence(
    date: str,
    keyword: str,
    root: str = ".",
) -> dict[str, Any]:
    """Search evidence_index facts by keyword.

    Args:
        date: YYYY-MM-DD format date string.
        keyword: Search keyword (case-insensitive, matched against fact text,
                 source name, and excerpt).
        root: Project root directory.

    Returns matching facts or an error dict.
    """
    paths = _resolve_paths(date, root)
    if paths is None:
        return {"error": f"No output directory for date: {date}", "date": date}

    evidence = _read_json_safe(paths.evidence_index_json)
    if evidence is None or not isinstance(evidence, dict):
        return {"error": f"evidence_index.json not found or corrupt for {date}", "date": date}

    keyword_lower = keyword.casefold()
    facts = evidence.get("facts")
    if not isinstance(facts, list):
        return {"error": f"evidence_index.json not found or corrupt for {date}", "date": date}
    matches = []
    for fact in facts:
        if not isinstance(fact, dict):
            continue
        fact_text = str(fact.get("fact", ""))
        source_name = str(fact.get("source_name", ""))
        excerpt = str(fact.get("excerpt", ""))
        if (
            keyword_lower in fact_text.casefold()
            or keyword_lower in source_name.casefold()
            or keyword_lower in excerpt.casefold()
        ):
            matches.append({
                "fact_id": fact.get("fact_id"),
                "fact": fact_text,
                "source_name": source_name,
                "source_url": fact.get("source_url", ""),
                "confidence": fact.get("confidence", "medium"),
                "excerpt": excerpt[:200] if excerpt else "",
            })

    return {"date": date, "keyword": keyword, "matches": matches, "total": len(matches)}


@mcp.tool()
async def get_bundle(
    date: str,
    revision: int | None = None,
    root: str = ".",
) -> dict[str, Any]:
    """Get the validated materials bundle for a date.

    Reuses the existing materials_bundle validator to ensure
    bundle integrity before returning data.

    Args:
        date: YYYY-MM-DD format date string.
        revision: Bundle revision number (auto-detect if omitted).
        root: Project root directory.

    Returns validated bundle data or an error dict.
    """
    paths = _resolve_paths(date, root)
    if paths is None:
        return {"error": f"No output directory for date: {date}", "date": date}

    # Validate the bundle using the existing read-only validator
    result = validate_materials_bundle(paths, revision=revision)
    if not result.is_valid:
        return {
            "error": "Bundle validation failed",
            "date": date,
            "revision": result.revision,
            "errors": result.errors,
            "warnings": result.warnings,
        }

    # Read the actual bundle file
    bundle_revision = result.revision
    bundle_path = paths.materials_bundle_revision_json(bundle_revision) if bundle_revision else None
    if bundle_path and bundle_path.exists():
        bundle_data = _read_json_safe(bundle_path)
    else:
        bundle_data = {"note": "Bundle valid but JSON file inaccessible"}

    return {
        "date": date,
        "revision": bundle_revision,
        "is_valid": True,
        "errors": result.errors,
        "warnings": result.warnings,
        "summary": result.summary,
        "readiness": result.readiness,
        "entrypoints": result.entrypoints,
        "bundle": bundle_data,
    }


@mcp.tool()
async def get_handoff(
    date: str,
    revision: int | None = None,
    root: str = ".",
) -> dict[str, Any]:
    """Get the validated presentation handoff for a date.

    Reuses the existing handoff validator to ensure
    handoff integrity before returning data.

    Args:
        date: YYYY-MM-DD format date string.
        revision: Handoff revision number (auto-detect if omitted).
        root: Project root directory.

    Returns validated handoff data or an error dict.
    """
    paths = _resolve_paths(date, root)
    if paths is None:
        return {"error": f"No output directory for date: {date}", "date": date}

    # Validate via the existing read-only handoff validator
    result = validate_handoff_bundle(paths, revision=revision)
    if not result.is_valid:
        return {
            "error": "Handoff validation failed",
            "date": date,
            "errors": result.errors,
            "warnings": result.warnings,
        }

    handoff_revision: int | None = result.summary.get("revision")
    if not isinstance(handoff_revision, int) or handoff_revision <= 0:
        handoff_revision = revision

    if handoff_revision:
        handoff_data = _read_json_safe(
            paths.presentation_handoff_revision_json(handoff_revision)
        )
    else:
        handoff_data = _read_json_safe(paths.presentation_handoff_json)

    if handoff_data is None:
        return {
            "error": "Handoff JSON not found or corrupt",
            "date": date,
        }

    return {
        "date": date,
        "revision": handoff_revision,
        "is_valid": True,
        "handoff": handoff_data,
    }


def run_mcp_server(root: str = ".") -> None:
    """Run the MCP server via stdio transport.

    This is the entry point for 'news-ai mcp'. The server
    communicates over stdin/stdout so it can be launched
    by any MCP-compatible client (Claude Desktop, etc.).
    """
    os.environ.setdefault("NEWS_AI_ROOT", str(Path(root).resolve()))
    mcp.run(transport="stdio")
