"""Materials Manifest export and read-only validation (v0.21)."""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.features.presentation.handoff_contract import (
    HandoffValidationResult,
    validate_handoff_bundle,
)
from news_from_ai.storage.json_io import read_json, write_json_atomic, write_text_atomic
from news_from_ai.storage.paths import DatePaths

MATERIALS_MANIFEST_VERSION = "materials_manifest.v1"


@dataclass(frozen=True)
class MaterialFileSpec:
    kind: str
    resolver: Callable[[DatePaths, int], Path]
    required: bool
    json_file: bool


@dataclass(frozen=True)
class MaterialsValidationResult:
    """Structured result for materials validation, export preflight, and CLI output."""

    is_valid: bool
    date: str
    revision: int | None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    files: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, int] = field(default_factory=dict)
    readiness: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a stable JSON-serializable result shape."""
        return {
            "is_valid": self.is_valid,
            "date": self.date,
            "revision": self.revision,
            "errors": self.errors,
            "warnings": self.warnings,
            "files": self.files,
            "summary": self.summary,
            "readiness": self.readiness,
        }


def validate_materials_bundle(
    paths: DatePaths,
    revision: int | None = None,
) -> MaterialsValidationResult:
    """Validate the existing materials set without creating or modifying files."""
    errors: list[str] = []
    warnings: list[str] = []
    loaded_json: dict[str, Any] = {}

    resolved_revision = _resolve_revision(paths, revision, errors)
    files: list[dict[str, Any]] = []
    if resolved_revision is not None:
        for spec in _file_specs():
            path = spec.resolver(paths, resolved_revision)
            entry = _build_file_entry(paths, path, spec)
            files.append(entry)
            _validate_file_entry(path, spec, entry, errors, warnings, loaded_json)

        _validate_revision_companions(loaded_json, resolved_revision, errors)
        _validate_no_absolute_paths(loaded_json, errors)
        handoff_result = validate_handoff_bundle(paths, revision=resolved_revision)
        _merge_handoff_result(handoff_result, errors, warnings)

    summary = _build_summary(loaded_json)
    readiness = _build_readiness(files, loaded_json, errors)

    return MaterialsValidationResult(
        is_valid=not errors,
        date=paths.date,
        revision=resolved_revision,
        errors=errors,
        warnings=warnings,
        files=files,
        summary=summary,
        readiness=readiness,
    )


def export_materials_manifest(
    paths: DatePaths,
    revision: int | None = None,
) -> MaterialsValidationResult:
    """Validate and then write revisioned materials manifest JSON and Markdown files."""
    result = validate_materials_bundle(paths, revision=revision)
    if not result.is_valid or result.revision is None:
        return result

    manifest = {
        "version": MATERIALS_MANIFEST_VERSION,
        "date": paths.date,
        "revision": result.revision,
        "generated_at": datetime.now(UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
        "files": result.files,
        "summary": result.summary,
        "readiness": result.readiness,
        "validation": {
            "is_valid": result.is_valid,
            "errors": result.errors,
            "warnings": result.warnings,
        },
    }
    write_json_atomic(paths.materials_manifest_revision_json(result.revision), manifest)
    write_text_atomic(
        paths.materials_manifest_revision_md(result.revision),
        render_materials_manifest_markdown(manifest),
    )
    return result


def result_to_human_text(result: MaterialsValidationResult) -> str:
    """Render a concise human-readable validation report."""
    lines = ["Materials validation: " + ("valid" if result.is_valid else "invalid")]
    lines.append(f"  date: {result.date}")
    lines.append(f"  revision: {result.revision if result.revision is not None else ''}")
    if result.summary:
        lines.append("  summary:")
        for summary_key, summary_value in result.summary.items():
            lines.append(f"    {summary_key}: {summary_value}")
    if result.readiness:
        lines.append("  readiness:")
        for readiness_key, readiness_value in result.readiness.items():
            lines.append(f"    {readiness_key}: {readiness_value}")
    if result.files:
        lines.append("  files:")
        for file_entry in result.files:
            status = "ok" if file_entry.get("exists") else "missing"
            required = "required" if file_entry.get("required") else "optional"
            lines.append(
                f"    {file_entry.get('kind')}: {file_entry.get('path')} "
                f"({required}, {status})"
            )
    if result.errors:
        lines.append("  errors:")
        lines.extend(f"    - {error}" for error in result.errors)
    if result.warnings:
        lines.append("  warnings:")
        lines.extend(f"    - {warning}" for warning in result.warnings)
    return "\n".join(lines)


def render_materials_manifest_markdown(manifest: dict[str, Any]) -> str:
    """Render the human-readable companion summary for a manifest."""
    validation = manifest.get("validation", {})
    summary = manifest.get("summary", {})
    readiness = manifest.get("readiness", {})
    lines = [
        f"# Materials Manifest {manifest.get('date', '')} r{manifest.get('revision', '')}",
        "",
        f"- version: `{manifest.get('version', '')}`",
        f"- generated_at: `{manifest.get('generated_at', '')}`",
        f"- valid: `{validation.get('is_valid', False)}`"
        if isinstance(validation, dict)
        else "- valid: `False`",
        "",
        "## Summary",
        "",
    ]
    if isinstance(summary, dict):
        for key, value in summary.items():
            lines.append(f"- {key}: {value}")
    lines.extend(["", "## Readiness", ""])
    if isinstance(readiness, dict):
        for key, value in readiness.items():
            lines.append(f"- {key}: `{value}`")
    lines.extend(
        [
            "",
            "## Files",
            "",
            "| kind | path | required | exists | sha256 |",
            "| --- | --- | --- | --- | --- |",
        ]
    )
    files = manifest.get("files", [])
    if isinstance(files, list):
        for entry in files:
            if not isinstance(entry, dict):
                continue
            lines.append(
                "| {kind} | `{path}` | {required} | {exists} | `{sha}` |".format(
                    kind=entry.get("kind", ""),
                    path=entry.get("path", ""),
                    required=entry.get("required", ""),
                    exists=entry.get("exists", ""),
                    sha=entry.get("sha256", ""),
                )
            )

    errors = validation.get("errors", []) if isinstance(validation, dict) else []
    warnings = validation.get("warnings", []) if isinstance(validation, dict) else []
    if errors:
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in errors if isinstance(error, str))
    if warnings:
        lines.extend(["", "## Warnings", ""])
        lines.extend(f"- {warning}" for warning in warnings if isinstance(warning, str))
    lines.append("")
    return "\n".join(lines)


def _resolve_revision(
    paths: DatePaths,
    revision: int | None,
    errors: list[str],
) -> int | None:
    state_revision = _read_state_revision(paths.presentation_pack_state_json, errors)
    if revision is not None:
        if revision <= 0:
            errors.append("revision must be a positive integer")
            return None
        if state_revision is None:
            errors.append("cannot resolve revision: missing presentation_pack_state.json")
            return None
        if state_revision != revision:
            errors.append(
                f"revision mismatch: expected presentation state revision {state_revision}, "
                f"got {revision}"
            )
            return None
        return revision
    if state_revision is None:
        errors.append("cannot resolve revision: missing presentation_pack_state.json")
        return None
    return state_revision


def _read_state_revision(path: Path, errors: list[str]) -> int | None:
    if not path.exists():
        return None
    try:
        state = read_json(path)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        errors.append(f"invalid presentation state: {exc}")
        return None
    if not isinstance(state, dict):
        errors.append("invalid presentation state: expected JSON object")
        return None
    revision = state.get("revision")
    if not isinstance(revision, int):
        errors.append("presentation state revision must be an integer")
        return None
    if revision <= 0:
        errors.append("presentation state revision must be positive")
        return None
    return revision


def _file_specs() -> list[MaterialFileSpec]:
    return [
        MaterialFileSpec("raw", lambda paths, _: paths.raw_json, True, True),
        MaterialFileSpec("candidate", lambda paths, _: paths.candidate_json, True, True),
        MaterialFileSpec(
            "localized_candidate",
            lambda paths, _: paths.localized_candidate_json,
            True,
            True,
        ),
        MaterialFileSpec(
            "review_decisions",
            lambda paths, _: paths.review_decisions_json,
            True,
            True,
        ),
        MaterialFileSpec("selected", lambda paths, _: paths.selected_json, True, True),
        MaterialFileSpec(
            "synthesis_pack",
            lambda paths, _: paths.synthesis_pack_json,
            True,
            True,
        ),
        MaterialFileSpec("topic_index", lambda paths, _: paths.topic_index_json, True, True),
        MaterialFileSpec(
            "evidence_index",
            lambda paths, _: paths.evidence_index_json,
            True,
            True,
        ),
        MaterialFileSpec(
            "presentation_pack",
            lambda paths, _: paths.presentation_pack_json,
            True,
            True,
        ),
        MaterialFileSpec(
            "presentation_state",
            lambda paths, _: paths.presentation_pack_state_json,
            True,
            True,
        ),
        MaterialFileSpec(
            "markdown_deck",
            lambda paths, rev: paths.presentation_deck_revision_md(rev),
            True,
            False,
        ),
        MaterialFileSpec(
            "presentation_assets",
            lambda paths, _: paths.presentation_assets_json,
            True,
            True,
        ),
        MaterialFileSpec(
            "asset_manifest",
            lambda paths, rev: paths.presentation_asset_manifest_revision_json(rev),
            True,
            True,
        ),
        MaterialFileSpec(
            "handoff_json",
            lambda paths, rev: paths.presentation_handoff_revision_json(rev),
            True,
            True,
        ),
        MaterialFileSpec(
            "handoff_markdown",
            lambda paths, rev: paths.presentation_handoff_revision_md(rev),
            True,
            False,
        ),
        MaterialFileSpec(
            "production_state",
            lambda paths, _: paths.production_state_json,
            False,
            True,
        ),
        MaterialFileSpec(
            "event_translations",
            lambda paths, _: paths.event_translations_json,
            False,
            True,
        ),
        MaterialFileSpec(
            "event_scripts",
            lambda paths, _: paths.event_scripts_json,
            False,
            True,
        ),
        MaterialFileSpec("script", lambda paths, _: paths.script_md, False, False),
        MaterialFileSpec(
            "script_parts",
            lambda paths, _: paths.script_parts_json,
            False,
            True,
        ),
        MaterialFileSpec("audio", lambda paths, _: paths.audio_mp3, False, False),
        MaterialFileSpec("ppt_html", lambda paths, _: paths.ppt_html, False, False),
        MaterialFileSpec(
            "ppt_outline",
            lambda paths, _: paths.ppt_outline_json,
            False,
            True,
        ),
        MaterialFileSpec(
            "image_prompts",
            lambda paths, _: paths.image_prompts_json,
            False,
            True,
        ),
        MaterialFileSpec("ppt_style", lambda paths, _: paths.ppt_style_json, False, True),
    ]


def _build_file_entry(
    paths: DatePaths,
    path: Path,
    spec: MaterialFileSpec,
) -> dict[str, Any]:
    exists = path.exists()
    return {
        "path": _workflow_relative_path(paths, path),
        "kind": spec.kind,
        "required": spec.required,
        "exists": exists,
        "size_bytes": path.stat().st_size if exists else 0,
        "sha256": _sha256(path) if exists else "",
    }


def _workflow_relative_path(paths: DatePaths, path: Path) -> str:
    try:
        return path.relative_to(paths.root).as_posix()
    except ValueError:
        pass
    if path.parent == paths.data_dir:
        return f"data/{paths.date}/{path.name}"
    if path.parent == paths.output_dir:
        return f"output/{paths.date}/{path.name}"
    return path.name


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_file_entry(
    path: Path,
    spec: MaterialFileSpec,
    entry: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    loaded_json: dict[str, Any],
) -> None:
    if not entry["exists"]:
        message = (
            f"missing {'required' if spec.required else 'optional'} file: {entry['path']}"
        )
        if spec.required:
            errors.append(message)
        else:
            warnings.append(message)
        return

    if not spec.json_file:
        return

    try:
        loaded_json[spec.kind] = read_json(path)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        if spec.required:
            errors.append(f"invalid JSON file {entry['path']}: {exc}")
        else:
            warnings.append(f"invalid optional JSON file {entry['path']}: {exc}")


def _validate_revision_companions(
    loaded_json: dict[str, Any],
    revision: int,
    errors: list[str],
) -> None:
    state = loaded_json.get("presentation_state")
    if isinstance(state, dict):
        _expect_revision("presentation_pack_state.json", state.get("revision"), revision, errors)

    for kind, name in [
        ("asset_manifest", "presentation_asset_manifest"),
        ("handoff_json", "presentation_handoff"),
    ]:
        data = loaded_json.get(kind)
        if isinstance(data, dict) and "revision" in data:
            _expect_revision(name, data.get("revision"), revision, errors)


def _expect_revision(name: str, value: object, revision: int, errors: list[str]) -> None:
    if not isinstance(value, int):
        errors.append(f"{name} revision must be an integer")
    elif value != revision:
        errors.append(f"{name} revision mismatch: expected {revision}, got {value}")


def _merge_handoff_result(
    handoff_result: HandoffValidationResult,
    errors: list[str],
    warnings: list[str],
) -> None:
    errors.extend(f"handoff invalid: {error}" for error in handoff_result.errors)
    warnings.extend(f"handoff warning: {warning}" for warning in handoff_result.warnings)


def _validate_no_absolute_paths(
    loaded_json: dict[str, Any],
    errors: list[str],
) -> None:
    for kind, data in loaded_json.items():
        _validate_value_no_absolute_paths(data, errors, kind)


def _validate_value_no_absolute_paths(value: object, errors: list[str], path: str) -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            _validate_value_no_absolute_paths(nested, errors, f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _validate_value_no_absolute_paths(nested, errors, f"{path}[{index}]")
    elif _is_absolute_path_like(value):
        errors.append(f"absolute path leaked at {path}")


def _is_absolute_path_like(value: object) -> bool:
    if not isinstance(value, str):
        return False
    if value.startswith("file://"):
        return True
    if "://" in value:
        return False
    return value.startswith("/") or bool(re.match(r"^[A-Za-z]:[\\/]", value))


def _build_summary(loaded_json: dict[str, Any]) -> dict[str, int]:
    return {
        "raw_count": _count_collection(loaded_json.get("raw")),
        "candidate_count": _count_candidate_items(loaded_json.get("candidate")),
        "selected_count": _count_collection(loaded_json.get("selected")),
        "topic_count": _count_collection(
            loaded_json.get("topic_index"),
            preferred_key="topics",
        ),
        "evidence_ref_count": _count_evidence_refs(loaded_json),
        "slide_count": _count_slides(loaded_json),
        "accepted_asset_count": _count_accepted_assets(loaded_json),
    }


def _count_candidate_items(value: object) -> int:
    if isinstance(value, dict) and isinstance(value.get("categories"), dict):
        total = 0
        for category in value["categories"].values():
            if isinstance(category, dict) and isinstance(category.get("items"), list):
                total += len(category["items"])
        return total
    return _count_collection(value)


def _count_collection(value: object, preferred_key: str | None = None) -> int:
    if isinstance(value, list):
        return len(value)
    if isinstance(value, dict):
        if preferred_key and isinstance(value.get(preferred_key), list):
            return len(value[preferred_key])
        for key in ("items", "selected", "topics", "source_refs", "slides", "assets"):
            if isinstance(value.get(key), list):
                return len(value[key])
    return 0


def _count_evidence_refs(loaded_json: dict[str, Any]) -> int:
    evidence_index = loaded_json.get("evidence_index")
    if isinstance(evidence_index, dict):
        for key in ("source_refs", "evidence_refs", "items"):
            if isinstance(evidence_index.get(key), list):
                return len(evidence_index[key])

    handoff = loaded_json.get("handoff_json")
    if isinstance(handoff, dict):
        evidence = handoff.get("evidence")
        if isinstance(evidence, dict) and isinstance(evidence.get("source_refs"), list):
            return len(evidence["source_refs"])
    return 0


def _count_slides(loaded_json: dict[str, Any]) -> int:
    presentation_pack = loaded_json.get("presentation_pack")
    if isinstance(presentation_pack, dict) and isinstance(
        presentation_pack.get("slides"),
        list,
    ):
        return len(presentation_pack["slides"])

    handoff = loaded_json.get("handoff_json")
    if isinstance(handoff, dict):
        presentation = handoff.get("presentation")
        if isinstance(presentation, dict) and isinstance(presentation.get("slides"), list):
            return len(presentation["slides"])
    return 0


def _count_accepted_assets(loaded_json: dict[str, Any]) -> int:
    asset_manifest = loaded_json.get("asset_manifest")
    if isinstance(asset_manifest, dict) and isinstance(asset_manifest.get("assets"), list):
        accepted = [
            asset
            for asset in asset_manifest["assets"]
            if isinstance(asset, dict) and asset.get("status", "accepted") == "accepted"
        ]
        return len(accepted)

    handoff = loaded_json.get("handoff_json")
    if isinstance(handoff, dict) and isinstance(handoff.get("assets"), list):
        return len(handoff["assets"])
    return 0


def _build_readiness(
    files: list[dict[str, Any]],
    loaded_json: dict[str, Any],
    errors: list[str],
) -> dict[str, str]:
    existing = {entry["kind"]: bool(entry["exists"]) for entry in files}
    readiness = {
        "collect": _stage_status(existing, ["raw"]),
        "curate": _stage_status(existing, ["candidate"]),
        "localize": _stage_status(existing, ["localized_candidate"]),
        "select": _stage_status(existing, ["selected", "review_decisions"]),
        "synthesis": _stage_status(
            existing,
            ["synthesis_pack", "topic_index", "evidence_index"],
        ),
        "presentation": _stage_status(
            existing,
            ["presentation_pack", "presentation_state", "markdown_deck"],
        ),
        "assets": _stage_status(existing, ["presentation_assets", "asset_manifest"]),
        "handoff": _stage_status(existing, ["handoff_json", "handoff_markdown"]),
    }
    if errors:
        _mark_invalid_stages(readiness, errors)
    if "handoff_json" in loaded_json and any(
        error.startswith("handoff invalid") for error in errors
    ):
        readiness["handoff"] = "invalid"
    return readiness


def _stage_status(existing: dict[str, bool], kinds: list[str]) -> str:
    return "ready" if all(existing.get(kind, False) for kind in kinds) else "missing"


def _mark_invalid_stages(readiness: dict[str, str], errors: list[str]) -> None:
    stage_keywords = {
        "collect": ["raw"],
        "curate": ["candidate"],
        "localize": ["localized_candidate"],
        "select": ["selected", "review_decisions"],
        "synthesis": ["synthesis_pack", "topic_index", "evidence_index"],
        "presentation": ["presentation_pack", "presentation_state", "markdown_deck"],
        "assets": ["presentation_assets", "asset_manifest"],
        "handoff": ["handoff"],
    }
    for stage, keywords in stage_keywords.items():
        if any(any(keyword in error for keyword in keywords) for error in errors):
            readiness[stage] = "invalid"
