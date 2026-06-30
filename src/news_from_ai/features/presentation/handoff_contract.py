"""Read-only consumer validation for presentation handoff bundles (v0.20)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.paths import DatePaths

HANDOFF_CONTRACT_VERSION = "presentation_handoff.v1"
_REQUIRED_TOP_LEVEL_FIELDS = {
    "version",
    "pack_id",
    "revision",
    "synthesis_generation_id",
    "files",
    "presentation",
    "assets",
    "evidence",
    "quality",
}
_REVISIONED_HANDOFF_RE = re.compile(r"presentation_handoff\.r(\d+)\.json$")


@dataclass(frozen=True)
class HandoffValidationResult:
    """Structured validation result for downstream consumers and CI."""

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    files: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return the stable JSON-serializable result shape."""
        return {
            "is_valid": self.is_valid,
            "errors": self.errors,
            "warnings": self.warnings,
            "summary": self.summary,
            "files": self.files,
        }


def validate_handoff_bundle(
    paths: DatePaths,
    revision: int | None = None,
) -> HandoffValidationResult:
    """Validate an existing handoff bundle without creating or modifying files.

    Validation is intentionally file-contract based rather than schema-object based so that
    downstream consumers can use it as a read-only preflight before importing the bundle.
    """
    errors: list[str] = []
    warnings: list[str] = []

    resolved_revision = _resolve_revision(paths, revision, errors)
    file_names = _build_file_names(resolved_revision)
    if resolved_revision is None:
        return HandoffValidationResult(
            is_valid=False,
            errors=errors,
            warnings=warnings,
            summary=_empty_summary(),
            files=file_names,
        )

    handoff_path = paths.presentation_handoff_revision_json(resolved_revision)
    handoff_md_path = paths.presentation_handoff_revision_md(resolved_revision)
    deck_path = paths.presentation_deck_revision_md(resolved_revision)
    manifest_path = paths.presentation_asset_manifest_revision_json(resolved_revision)
    file_names = {
        "handoff": handoff_path.name,
        "handoff_markdown": handoff_md_path.name,
        "markdown_deck": deck_path.name,
        "asset_manifest": manifest_path.name,
    }

    _require_file(handoff_path, "handoff", errors)
    _require_file(handoff_md_path, "handoff markdown", errors)
    _require_file(deck_path, "markdown deck", errors)
    _require_file(manifest_path, "asset manifest", errors)

    handoff = _read_dict(handoff_path, "handoff", errors)
    if handoff is None:
        return HandoffValidationResult(
            is_valid=False,
            errors=errors,
            warnings=warnings,
            summary=_empty_summary(),
            files=file_names,
        )

    _validate_required_fields(handoff, errors)
    _validate_version(handoff, errors)
    _validate_revision(handoff, resolved_revision, errors)
    _validate_no_absolute_paths(handoff, errors)
    _validate_companion_file_contract(handoff, paths, resolved_revision, errors)
    _validate_basic_structures(handoff, errors)
    _validate_evidence_refs(handoff, warnings)

    return HandoffValidationResult(
        is_valid=not errors,
        errors=errors,
        warnings=warnings,
        summary=_build_summary(handoff),
        files=file_names,
    )


def result_to_human_text(result: HandoffValidationResult) -> str:
    """Render a concise human-readable validation report."""
    lines = ["Handoff validation: " + ("valid" if result.is_valid else "invalid")]
    summary = result.summary
    if summary:
        lines.append(f"  version: {summary.get('version', '')}")
        lines.append(f"  pack_id: {summary.get('pack_id', '')}")
        lines.append(f"  revision: {summary.get('revision', '')}")
        lines.append(f"  slides: {summary.get('slide_count', 0)}")
        lines.append(f"  accepted assets: {summary.get('accepted_asset_count', 0)}")
        lines.append(f"  source refs: {summary.get('source_ref_count', 0)}")
    if result.files:
        lines.append("  files:")
        for label, name in result.files.items():
            lines.append(f"    {label}: {name}")
    if result.errors:
        lines.append("  errors:")
        lines.extend(f"    - {error}" for error in result.errors)
    if result.warnings:
        lines.append("  warnings:")
        lines.extend(f"    - {warning}" for warning in result.warnings)
    return "\n".join(lines)


def _resolve_revision(paths: DatePaths, revision: int | None, errors: list[str]) -> int | None:
    if revision is not None:
        if revision <= 0:
            errors.append("revision must be a positive integer")
            return None
        return revision

    state_revision = _revision_from_state(paths.presentation_pack_state_json)
    if state_revision is not None:
        return state_revision

    revisions = _discover_handoff_revisions(paths.output_dir)
    if revisions:
        return max(revisions)

    errors.append("cannot resolve revision: missing presentation_pack_state.json and handoff files")
    return None


def _revision_from_state(path: Path) -> int | None:
    if not path.exists():
        return None
    try:
        state = read_json(path)
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return None
    if not isinstance(state, dict):
        return None
    try:
        revision = int(state.get("revision", 0))
    except (TypeError, ValueError):
        return None
    return revision if revision > 0 else None


def _discover_handoff_revisions(output_dir: Path) -> list[int]:
    if not output_dir.exists():
        return []
    revisions: list[int] = []
    for path in output_dir.glob("presentation_handoff.r*.json"):
        match = _REVISIONED_HANDOFF_RE.match(path.name)
        if match:
            revisions.append(int(match.group(1)))
    return revisions


def _build_file_names(revision: int | None) -> dict[str, str]:
    if revision is None:
        return {}
    return {
        "handoff": f"presentation_handoff.r{revision}.json",
        "handoff_markdown": f"presentation_handoff.r{revision}.md",
        "markdown_deck": f"presentation_deck.r{revision}.md",
        "asset_manifest": f"presentation_asset_manifest.r{revision}.json",
    }


def _require_file(path: Path, label: str, errors: list[str]) -> None:
    if not path.exists():
        errors.append(f"missing companion file: {label} ({path.name})")


def _read_dict(path: Path, label: str, errors: list[str]) -> dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        data = read_json(path)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        errors.append(f"invalid {label}: {exc}")
        return None
    if not isinstance(data, dict):
        errors.append(f"invalid {label}: expected JSON object")
        return None
    return data


def _validate_required_fields(handoff: dict[str, Any], errors: list[str]) -> None:
    missing = sorted(field for field in _REQUIRED_TOP_LEVEL_FIELDS if field not in handoff)
    for field_name in missing:
        errors.append(f"missing required field: {field_name}")


def _validate_version(handoff: dict[str, Any], errors: list[str]) -> None:
    if handoff.get("version") != HANDOFF_CONTRACT_VERSION:
        errors.append(
            "version must be "
            f"{HANDOFF_CONTRACT_VERSION!r}, got {handoff.get('version')!r}"
        )


def _validate_revision(
    handoff: dict[str, Any],
    expected_revision: int,
    errors: list[str],
) -> None:
    actual_revision = handoff.get("revision")
    if not isinstance(actual_revision, int):
        errors.append("revision must be an integer")
        return
    if actual_revision != expected_revision:
        errors.append(
            f"revision mismatch: expected {expected_revision}, got {actual_revision}"
        )


def _validate_companion_file_contract(
    handoff: dict[str, Any],
    paths: DatePaths,
    revision: int,
    errors: list[str],
) -> None:
    files = handoff.get("files")
    if not isinstance(files, dict):
        return

    expected_names = {
        "presentation_pack": "presentation_pack.json",
        "markdown_deck": paths.presentation_deck_revision_md(revision).name,
        "asset_manifest": paths.presentation_asset_manifest_revision_json(revision).name,
    }
    for key, expected_name in expected_names.items():
        value = files.get(key)
        if not isinstance(value, str):
            errors.append(f"files.{key} must be a relative file name")
            continue
        if value != expected_name:
            errors.append(f"files.{key} mismatch: expected {expected_name}, got {value}")
        if Path(value).name != value:
            errors.append(f"files.{key} must not include directories: {value}")
        if _is_absolute_path_like(value):
            errors.append(f"absolute path leaked at files.{key}")
        if not (paths.output_dir / value).exists():
            errors.append(f"files.{key} does not exist: {value}")


def _validate_basic_structures(handoff: dict[str, Any], errors: list[str]) -> None:
    presentation = handoff.get("presentation")
    if not isinstance(presentation, dict):
        errors.append("presentation must be an object")
    elif not isinstance(presentation.get("slides"), list):
        errors.append("presentation.slides must be a list")

    if not isinstance(handoff.get("assets"), list):
        errors.append("assets must be a list")

    evidence = handoff.get("evidence")
    if not isinstance(evidence, dict):
        errors.append("evidence must be an object")
    elif not isinstance(evidence.get("source_refs"), list):
        errors.append("evidence.source_refs must be a list")

    quality = handoff.get("quality")
    if not isinstance(quality, dict):
        errors.append("quality must be an object")


def _validate_no_absolute_paths(value: object, errors: list[str], path: str = "handoff") -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            _validate_no_absolute_paths(nested, errors, f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_no_absolute_paths(nested, errors, f"{path}[{index}]")
    elif _is_absolute_path_like(value):
        errors.append(f"absolute path leaked at {path}")


def _is_absolute_path_like(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    if parsed.scheme == "file":
        return True
    if parsed.scheme and parsed.netloc:
        return False
    return value.startswith("/") or bool(re.match(r"^[A-Za-z]:[\\/]", value))


def _validate_evidence_refs(handoff: dict[str, Any], warnings: list[str]) -> None:
    source_refs = _source_ref_ids(handoff)
    for ref in _iter_slide_refs(handoff):
        if ref not in source_refs:
            warnings.append(f"unknown evidence ref in slide/block: {ref}")
    for asset_id, ref in _iter_asset_refs(handoff):
        if ref not in source_refs:
            warnings.append(f"unknown evidence ref in asset {asset_id}: {ref}")

    for source_ref in _source_refs(handoff):
        if not isinstance(source_ref, dict):
            continue
        if source_ref.get("item_id") and not source_ref.get("source_url"):
            warnings.append(
                f"source_url is empty for source ref: {source_ref.get('item_id')}"
            )

    quality = handoff.get("quality")
    if isinstance(quality, dict):
        declared = quality.get("missing_evidence_count")
        actual = len([warning for warning in warnings if "evidence ref" in warning])
        if isinstance(declared, int) and declared != actual:
            warnings.append(
                "quality.missing_evidence_count mismatch: "
                f"declared {declared}, actual {actual}"
            )


def _source_refs(handoff: dict[str, Any]) -> list[Any]:
    evidence = handoff.get("evidence")
    if not isinstance(evidence, dict):
        return []
    source_refs = evidence.get("source_refs")
    return source_refs if isinstance(source_refs, list) else []


def _source_ref_ids(handoff: dict[str, Any]) -> set[str]:
    ids: set[str] = set()
    for source_ref in _source_refs(handoff):
        if isinstance(source_ref, dict) and isinstance(source_ref.get("item_id"), str):
            ids.add(source_ref["item_id"])
    return ids


def _iter_slide_refs(handoff: dict[str, Any]) -> list[str]:
    refs: list[str] = []
    presentation = handoff.get("presentation")
    if isinstance(presentation, dict):
        slides = presentation.get("slides")
        if isinstance(slides, list):
            for slide in slides:
                if isinstance(slide, dict):
                    refs.extend(
                        ref for ref in slide.get("evidence_refs", []) if isinstance(ref, str)
                    )

    evidence = handoff.get("evidence")
    if isinstance(evidence, dict):
        evidence_slides = evidence.get("slides")
        if isinstance(evidence_slides, list):
            for slide in evidence_slides:
                if not isinstance(slide, dict):
                    continue
                blocks = slide.get("blocks")
                if not isinstance(blocks, list):
                    continue
                for block in blocks:
                    if isinstance(block, dict):
                        refs.extend(
                            ref for ref in block.get("refs", []) if isinstance(ref, str)
                        )
    return list(dict.fromkeys(refs))


def _iter_asset_refs(handoff: dict[str, Any]) -> list[tuple[str, str]]:
    refs: list[tuple[str, str]] = []
    assets = handoff.get("assets")
    if not isinstance(assets, list):
        return refs
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        asset_id = str(asset.get("asset_id", ""))
        for ref in asset.get("evidence_refs", []):
            if isinstance(ref, str):
                refs.append((asset_id, ref))
    return refs


def _build_summary(handoff: dict[str, Any]) -> dict[str, Any]:
    presentation = handoff.get("presentation")
    if not isinstance(presentation, dict):
        presentation = {}
    slides = presentation.get("slides", [])
    assets = handoff.get("assets") if isinstance(handoff.get("assets"), list) else []
    source_refs = _source_refs(handoff)
    return {
        "version": handoff.get("version", ""),
        "pack_id": handoff.get("pack_id", ""),
        "revision": handoff.get("revision", 0),
        "slide_count": len(slides) if isinstance(slides, list) else 0,
        "accepted_asset_count": len(assets) if isinstance(assets, list) else 0,
        "source_ref_count": len(source_refs),
    }


def _empty_summary() -> dict[str, Any]:
    return {
        "version": "",
        "pack_id": "",
        "revision": 0,
        "slide_count": 0,
        "accepted_asset_count": 0,
        "source_ref_count": 0,
    }
