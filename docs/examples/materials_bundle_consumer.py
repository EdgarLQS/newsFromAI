"""Minimal downstream consumer fixture for materials_bundle.v1.

This example intentionally reads only the exported Bundle/Handoff files and relative
entrypoint paths. It does not import server or service internals.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

REQUIRED_ENTRYPOINTS = {
    "materials_manifest",
    "handoff_json",
    "handoff_markdown",
    "markdown_deck",
    "asset_manifest",
}


def read_bundle(root: Path, bundle_path: Path) -> dict[str, Any]:
    bundle = json.loads(bundle_path.read_text(encoding="utf-8"))
    if bundle.get("version") != "materials_bundle.v1":
        raise ValueError("unsupported materials bundle version")
    entrypoints = bundle.get("entrypoints")
    if not isinstance(entrypoints, dict):
        raise ValueError("entrypoints must be an object")
    for key in REQUIRED_ENTRYPOINTS:
        value = entrypoints.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError(f"missing entrypoint: {key}")
        if (
            value.startswith("/")
            or value.startswith("file://")
            or re.match(r"^[A-Za-z]:[\\/]", value)
        ):
            raise ValueError(f"absolute path is not allowed: {key}")
        if not (root / value).exists():
            raise ValueError(f"entrypoint does not exist: {key}")

    handoff = json.loads((root / entrypoints["handoff_json"]).read_text(encoding="utf-8"))
    asset_manifest = json.loads((root / entrypoints["asset_manifest"]).read_text(encoding="utf-8"))
    markdown_deck = (root / entrypoints["markdown_deck"]).read_text(encoding="utf-8")
    readiness = bundle.get("readiness") if isinstance(bundle.get("readiness"), dict) else {}
    return {
        "bundle_revision": bundle.get("revision"),
        "handoff_version": handoff.get("version") if isinstance(handoff, dict) else None,
        "asset_count": len(asset_manifest.get("assets", [])) if isinstance(asset_manifest, dict) else 0,
        "deck_size": len(markdown_deck),
        "can_continue": readiness.get("bundle") == "ready" and readiness.get("handoff") == "ready",
    }
