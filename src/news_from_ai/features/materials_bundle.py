"""Materials Bundle export and downstream validation (v0.22)."""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from news_from_ai.features.materials_manifest import (
    validate_materials_bundle as validate_materials_manifest,
)
from news_from_ai.features.presentation.handoff_contract import validate_handoff_bundle
from news_from_ai.storage.json_io import read_json, write_json_atomic, write_text_atomic
from news_from_ai.storage.paths import DatePaths

MATERIALS_BUNDLE_VERSION = "materials_bundle.v1"
_REQUIRED_ENTRYPOINTS = {
    "materials_manifest",
    "handoff_json",
    "handoff_markdown",
    "markdown_deck",
    "asset_manifest",
}
_REQUIRED_TOP_LEVEL_FIELDS = {
    "version",
    "date",
    "revision",
    "generated_at",
    "entrypoints",
    "files",
    "resources",
    "summary",
    "readiness",
    "validation",
}


@dataclass(frozen=True)
class BundleFileSpec:
    kind: str
    path: Path
    required: bool
    json_file: bool


@dataclass(frozen=True)
class MaterialsBundleResult:
    """Stable result shape for bundle validation, export preflight, and CLI/API output."""

    is_valid: bool
    date: str
    revision: int | None
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    files: list[dict[str, Any]] = field(default_factory=list)
    resources: list[dict[str, Any]] = field(default_factory=list)
    entrypoints: dict[str, str] = field(default_factory=dict)
    summary: dict[str, Any] = field(default_factory=dict)
    readiness: dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable result shape."""
        return {
            "is_valid": self.is_valid,
            "date": self.date,
            "revision": self.revision,
            "errors": self.errors,
            "warnings": self.warnings,
            "entrypoints": self.entrypoints,
            "files": self.files,
            "resources": self.resources,
            "summary": self.summary,
            "readiness": self.readiness,
        }


def validate_materials_bundle(
    paths: DatePaths,
    revision: int | None = None,
) -> MaterialsBundleResult:
    """Validate an existing materials bundle without creating or modifying files."""
    return _validate_bundle(paths, revision=revision, require_existing_bundle=True)


def export_materials_bundle(
    paths: DatePaths,
    revision: int | None = None,
) -> MaterialsBundleResult:
    """Validate dependencies and write revisioned Materials Bundle JSON/Markdown files."""
    result = _validate_bundle(paths, revision=revision, require_existing_bundle=False)
    if not result.is_valid or result.revision is None:
        return result

    bundle = _build_bundle(paths, result)
    json_path = paths.materials_bundle_revision_json(result.revision)
    markdown_path = paths.materials_bundle_revision_md(result.revision)
    previous_json = _read_optional_bytes(json_path)
    previous_markdown = _read_optional_bytes(markdown_path)

    try:
        write_json_atomic(json_path, bundle)
        write_text_atomic(markdown_path, render_materials_bundle_markdown(bundle))
    except OSError as exc:
        _restore_or_remove(json_path, previous_json)
        _restore_or_remove(markdown_path, previous_markdown)
        return _with_error(result, f"failed to write materials bundle: {exc}")

    return result


def result_to_human_text(result: MaterialsBundleResult) -> str:
    """Render concise human-readable CLI output without absolute paths or secrets."""
    lines = ["Materials Bundle validation: " + ("valid" if result.is_valid else "invalid")]
    lines.append(f"  date: {result.date}")
    lines.append(f"  revision: {result.revision if result.revision is not None else ''}")
    if result.readiness:
        lines.append("  readiness:")
        for key, value in result.readiness.items():
            lines.append(f"    {key}: {value}")
    if result.entrypoints:
        lines.append("  entrypoints:")
        for key, value in result.entrypoints.items():
            lines.append(f"    {key}: {value}")
    if result.errors:
        lines.append("  errors:")
        lines.extend(f"    - {error}" for error in result.errors)
    if result.warnings:
        lines.append("  warnings:")
        lines.extend(f"    - {warning}" for warning in result.warnings)
    return "\n".join(lines)


def render_materials_bundle_markdown(bundle: dict[str, Any]) -> str:
    """Render the human-readable companion summary for Materials Bundle."""
    validation = bundle.get("validation", {})
    summary = bundle.get("summary", {})
    readiness = bundle.get("readiness", {})
    lines = [
        f"# Materials Bundle {bundle.get('date', '')} r{bundle.get('revision', '')}",
        "",
        f"- version: `{bundle.get('version', '')}`",
        f"- generated_at: `{bundle.get('generated_at', '')}`",
        f"- valid: `{validation.get('is_valid', False)}`"
        if isinstance(validation, dict)
        else "- valid: `False`",
        "",
        "## Entrypoints",
        "",
    ]
    entrypoints = bundle.get("entrypoints", {})
    if isinstance(entrypoints, dict):
        for key, value in entrypoints.items():
            lines.append(f"- {key}: `{value}`")
    lines.extend(["", "## Summary", ""])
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
            "| kind | path | required | exists | size | sha256 |",
            "| --- | --- | --- | --- | ---: | --- |",
        ]
    )
    files = bundle.get("files", [])
    if isinstance(files, list):
        for entry in files:
            if isinstance(entry, dict):
                lines.append(
                    "| {kind} | `{path}` | {required} | {exists} | {size} | `{sha}` |".format(
                        kind=entry.get("kind", ""),
                        path=entry.get("path", ""),
                        required=entry.get("required", ""),
                        exists=entry.get("exists", ""),
                        size=entry.get("size_bytes", 0),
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


def _validate_bundle(
    paths: DatePaths,
    revision: int | None,
    require_existing_bundle: bool,
) -> MaterialsBundleResult:
    errors: list[str] = []
    warnings: list[str] = []
    loaded_json: dict[str, Any] = {}

    manifest_result = validate_materials_manifest(paths, revision=revision)
    resolved_revision = manifest_result.revision
    errors.extend(f"materials manifest invalid: {error}" for error in manifest_result.errors)
    warnings.extend(
        f"materials manifest warning: {warning}" for warning in manifest_result.warnings
    )

    if resolved_revision is None:
        return MaterialsBundleResult(
            is_valid=False,
            date=paths.date,
            revision=None,
            errors=errors,
            warnings=warnings,
            readiness={"bundle": "invalid"},
        )

    files: list[dict[str, Any]] = []
    for spec in _file_specs(paths, resolved_revision, include_bundle=require_existing_bundle):
        entry = _build_file_entry(paths, spec.path, spec)
        files.append(entry)
        _validate_file_entry(spec.path, spec, entry, errors, warnings, loaded_json)

    _validate_manifest_contract(
        loaded_json.get("materials_manifest_json"),
        resolved_revision,
        errors,
    )
    _merge_handoff_validation(paths, resolved_revision, errors, warnings)
    _validate_revision_companions(loaded_json, resolved_revision, errors)
    _validate_no_absolute_paths(loaded_json, errors)
    _warn_optional_resource_indexes(paths, resolved_revision, warnings)

    resources = _build_resources(paths, loaded_json, warnings)
    entrypoints = _build_entrypoints(files)
    summary = _build_summary(manifest_result.summary, resources)
    readiness = _build_readiness(manifest_result.readiness, errors, require_existing_bundle)

    if require_existing_bundle:
        bundle = loaded_json.get("materials_bundle_json")
        _validate_existing_bundle_contract(paths, bundle, files, resolved_revision, errors)
        _validate_downstream_fixture(paths, bundle, errors)

    return MaterialsBundleResult(
        is_valid=not errors,
        date=paths.date,
        revision=resolved_revision,
        errors=errors,
        warnings=warnings,
        files=files,
        resources=resources,
        entrypoints=entrypoints,
        summary=summary,
        readiness=readiness,
    )


def _file_specs(paths: DatePaths, revision: int, include_bundle: bool) -> list[BundleFileSpec]:
    specs = [
        BundleFileSpec(
            "materials_manifest_json",
            paths.materials_manifest_revision_json(revision),
            True,
            True,
        ),
        BundleFileSpec(
            "materials_manifest_markdown",
            paths.materials_manifest_revision_md(revision),
            True,
            False,
        ),
        BundleFileSpec(
            "handoff_json",
            paths.presentation_handoff_revision_json(revision),
            True,
            True,
        ),
        BundleFileSpec(
            "handoff_markdown",
            paths.presentation_handoff_revision_md(revision),
            True,
            False,
        ),
        BundleFileSpec("markdown_deck", paths.presentation_deck_revision_md(revision), True, False),
        BundleFileSpec(
            "asset_manifest",
            paths.presentation_asset_manifest_revision_json(revision),
            True,
            True,
        ),
        BundleFileSpec("presentation_assets", paths.presentation_assets_json, True, True),
        BundleFileSpec("synthesis_pack", paths.synthesis_pack_json, True, True),
        BundleFileSpec("topic_index", paths.topic_index_json, True, True),
        BundleFileSpec("evidence_index", paths.evidence_index_json, True, True),
        BundleFileSpec("selected", paths.selected_json, True, True),
        BundleFileSpec("review_decisions", paths.review_decisions_json, True, True),
        BundleFileSpec("raw", paths.raw_json, True, True),
        BundleFileSpec("candidate", paths.candidate_json, True, True),
        BundleFileSpec("localized_candidate", paths.localized_candidate_json, True, True),
        BundleFileSpec(
            "resource_snapshots",
            paths.resource_snapshots_revision_json(revision),
            False,
            True,
        ),
        BundleFileSpec(
            "remote_resources",
            paths.remote_resources_revision_json(revision),
            False,
            True,
        ),
    ]
    if include_bundle:
        specs.extend(
            [
                BundleFileSpec(
                    "materials_bundle_json",
                    paths.materials_bundle_revision_json(revision),
                    True,
                    True,
                ),
                BundleFileSpec(
                    "materials_bundle_markdown",
                    paths.materials_bundle_revision_md(revision),
                    True,
                    False,
                ),
            ]
        )
    return specs


def _build_file_entry(paths: DatePaths, path: Path, spec: BundleFileSpec) -> dict[str, Any]:
    exists = path.exists()
    return {
        "path": _workflow_relative_path(paths, path),
        "kind": spec.kind,
        "required": spec.required,
        "exists": exists,
        "size_bytes": path.stat().st_size if exists else 0,
        "sha256": _sha256(path) if exists else "",
    }


def _validate_file_entry(
    path: Path,
    spec: BundleFileSpec,
    entry: dict[str, Any],
    errors: list[str],
    warnings: list[str],
    loaded_json: dict[str, Any],
) -> None:
    if not entry["exists"]:
        message = f"missing {'required' if spec.required else 'optional'} file: {entry['path']}"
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


def _validate_manifest_contract(manifest: object, revision: int, errors: list[str]) -> None:
    if not isinstance(manifest, dict):
        return
    if manifest.get("version") != "materials_manifest.v1":
        errors.append("materials_manifest version must be 'materials_manifest.v1'")
    if manifest.get("revision") != revision:
        errors.append(
            "materials_manifest revision mismatch: "
            f"expected {revision}, got {manifest.get('revision')}"
        )
    validation = manifest.get("validation")
    if isinstance(validation, dict):
        for error in validation.get("errors", []):
            if isinstance(error, str):
                errors.append(f"materials_manifest validation error: {error}")
        if validation.get("is_valid") is False:
            errors.append("materials_manifest validation is not valid")


def _merge_handoff_validation(
    paths: DatePaths,
    revision: int,
    errors: list[str],
    warnings: list[str],
) -> None:
    result = validate_handoff_bundle(paths, revision=revision)
    errors.extend(f"handoff invalid: {error}" for error in result.errors)
    warnings.extend(f"handoff warning: {warning}" for warning in result.warnings)


def _validate_revision_companions(
    loaded_json: dict[str, Any],
    revision: int,
    errors: list[str],
) -> None:
    for kind, name in [
        ("asset_manifest", "presentation_asset_manifest"),
        ("handoff_json", "presentation_handoff"),
    ]:
        data = loaded_json.get(kind)
        if isinstance(data, dict) and "revision" in data:
            value = data.get("revision")
            if not isinstance(value, int):
                errors.append(f"{name} revision must be an integer")
            elif value != revision:
                errors.append(f"{name} revision mismatch: expected {revision}, got {value}")


def _validate_no_absolute_paths(loaded_json: dict[str, Any], errors: list[str]) -> None:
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
    parsed = urlparse(value)
    if parsed.scheme == "file":
        return True
    if parsed.scheme and parsed.netloc:
        return False
    return value.startswith("/") or bool(re.match(r"^[A-Za-z]:[\\/]", value))


def _warn_optional_resource_indexes(paths: DatePaths, revision: int, warnings: list[str]) -> None:
    if not paths.resource_snapshots_revision_json(revision).exists():
        warnings.append("optional resource snapshot index is missing")
    if not paths.remote_resources_revision_json(revision).exists():
        warnings.append("optional remote resource index is missing")


def _build_resources(
    paths: DatePaths,
    loaded_json: dict[str, Any],
    warnings: list[str],
) -> list[dict[str, Any]]:
    resources: list[dict[str, Any]] = []
    for asset in _iter_assets(loaded_json.get("asset_manifest")):
        resource_id = _string_or_empty(asset.get("asset_id") or asset.get("id"))
        if not resource_id:
            continue
        source_url = _string_or_empty(asset.get("source_url") or asset.get("url"))
        local_path = _string_or_empty(asset.get("local_path") or asset.get("path"))
        if not source_url:
            warnings.append(f"source URL is empty for resource: {resource_id}")
        sha256 = ""
        size_bytes = 0
        if local_path and not _is_absolute_path_like(local_path):
            full_path = paths.root / local_path
            if full_path.exists() and full_path.is_file():
                sha256 = _sha256(full_path)
                size_bytes = full_path.stat().st_size
        resources.append(
            {
                "resource_id": resource_id,
                "kind": _string_or_empty(asset.get("asset_type") or asset.get("kind") or "asset"),
                "source_url": source_url,
                "local_path": local_path,
                "status": _string_or_empty(asset.get("status") or "accepted"),
                "sha256": sha256,
                "size_bytes": size_bytes,
            }
        )
    return resources


def _iter_assets(asset_manifest: object) -> list[dict[str, Any]]:
    if isinstance(asset_manifest, dict) and isinstance(asset_manifest.get("assets"), list):
        return [asset for asset in asset_manifest["assets"] if isinstance(asset, dict)]
    return []


def _string_or_empty(value: object) -> str:
    return value if isinstance(value, str) else ""


def _build_entrypoints(files: list[dict[str, Any]]) -> dict[str, str]:
    by_kind = {
        entry["kind"]: entry["path"]
        for entry in files
        if isinstance(entry.get("path"), str)
    }
    return {
        "materials_manifest": by_kind.get("materials_manifest_json", ""),
        "handoff_json": by_kind.get("handoff_json", ""),
        "handoff_markdown": by_kind.get("handoff_markdown", ""),
        "markdown_deck": by_kind.get("markdown_deck", ""),
        "asset_manifest": by_kind.get("asset_manifest", ""),
    }


def _build_summary(
    manifest_summary: dict[str, int],
    resources: list[dict[str, Any]],
) -> dict[str, Any]:
    summary: dict[str, Any] = dict(manifest_summary)
    summary["resource_count"] = len(resources)
    summary["local_resource_count"] = len([r for r in resources if r.get("local_path")])
    return summary


def _build_readiness(
    manifest_readiness: dict[str, str],
    errors: list[str],
    require_existing_bundle: bool,
) -> dict[str, str]:
    readiness = dict(manifest_readiness)
    if require_existing_bundle:
        readiness["bundle"] = "invalid" if errors else "ready"
    else:
        readiness["bundle"] = "blocked" if errors else "ready"
    return readiness


def _validate_existing_bundle_contract(
    paths: DatePaths,
    bundle: object,
    current_files: list[dict[str, Any]],
    revision: int,
    errors: list[str],
) -> None:
    if not isinstance(bundle, dict):
        return
    missing_fields = sorted(field for field in _REQUIRED_TOP_LEVEL_FIELDS if field not in bundle)
    for field_name in missing_fields:
        errors.append(f"materials bundle missing required field: {field_name}")
    if bundle.get("version") != MATERIALS_BUNDLE_VERSION:
        errors.append(f"materials bundle version must be {MATERIALS_BUNDLE_VERSION!r}")
    if bundle.get("date") != paths.date:
        errors.append(
            f"materials bundle date mismatch: expected {paths.date}, got {bundle.get('date')}"
        )
    if bundle.get("revision") != revision:
        errors.append(
            "materials bundle revision mismatch: "
            f"expected {revision}, got {bundle.get('revision')}"
        )
    _validate_entrypoints(bundle.get("entrypoints"), errors)
    _validate_snapshot_matches(bundle.get("files"), current_files, errors)
    validation = bundle.get("validation")
    if isinstance(validation, dict):
        for error in validation.get("errors", []):
            if isinstance(error, str):
                errors.append(f"materials bundle embedded validation error: {error}")


def _validate_entrypoints(entrypoints: object, errors: list[str]) -> None:
    if not isinstance(entrypoints, dict):
        errors.append("materials bundle entrypoints must be an object")
        return
    missing = sorted(
        key for key in _REQUIRED_ENTRYPOINTS if not isinstance(entrypoints.get(key), str)
    )
    for key in missing:
        errors.append(f"materials bundle entrypoint missing: {key}")
    for key, value in entrypoints.items():
        if isinstance(value, str) and _is_absolute_path_like(value):
            errors.append(f"absolute path leaked at entrypoints.{key}")


def _validate_snapshot_matches(
    bundle_files: object,
    current_files: list[dict[str, Any]],
    errors: list[str],
) -> None:
    if not isinstance(bundle_files, list):
        errors.append("materials bundle files must be a list")
        return
    snapshot = {
        entry.get("path"): entry
        for entry in bundle_files
        if isinstance(entry, dict) and isinstance(entry.get("path"), str)
    }
    for current in current_files:
        if current.get("kind") in {"materials_bundle_json", "materials_bundle_markdown"}:
            continue
        path = current.get("path")
        if not isinstance(path, str):
            continue
        recorded = snapshot.get(path)
        if not isinstance(recorded, dict):
            if current.get("required"):
                errors.append(f"materials bundle missing required file entry: {path}")
            continue
        if (
            recorded.get("sha256") != current.get("sha256")
            or recorded.get("size_bytes") != current.get("size_bytes")
        ):
            errors.append(f"materials bundle file changed since export: {path}")


def _validate_downstream_fixture(paths: DatePaths, bundle: object, errors: list[str]) -> None:
    if not isinstance(bundle, dict):
        return
    try:
        summary = consume_materials_bundle_fixture(paths.root, bundle)
    except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
        errors.append(f"downstream fixture failed: {exc}")
        return
    if not summary.get("can_continue"):
        errors.append("downstream fixture readiness blocked")


def consume_materials_bundle_fixture(root: Path, bundle: dict[str, Any]) -> dict[str, Any]:
    """Minimal independent downstream reader for contract tests and examples."""
    entrypoints = bundle.get("entrypoints")
    if not isinstance(entrypoints, dict):
        raise ValueError("entrypoints must be an object")
    for key in _REQUIRED_ENTRYPOINTS:
        value = entrypoints.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError(f"missing entrypoint: {key}")
        if _is_absolute_path_like(value):
            raise ValueError(f"absolute entrypoint path: {key}")
        if not (root / value).exists():
            raise ValueError(f"entrypoint does not exist: {key}")

    handoff = read_json(root / entrypoints["handoff_json"])
    asset_manifest = read_json(root / entrypoints["asset_manifest"])
    markdown_deck = (root / entrypoints["markdown_deck"]).read_text(encoding="utf-8")
    topic_path = _path_for_kind(bundle, "topic_index")
    evidence_path = _path_for_kind(bundle, "evidence_index")
    topics = read_json(root / topic_path) if topic_path else {}
    evidence = read_json(root / evidence_path) if evidence_path else {}
    bundle_readiness = bundle.get("readiness")
    readiness = bundle_readiness if isinstance(bundle_readiness, dict) else {}
    return {
        "handoff_version": handoff.get("version") if isinstance(handoff, dict) else None,
        "asset_count": (
            len(asset_manifest.get("assets", [])) if isinstance(asset_manifest, dict) else 0
        ),
        "deck_size": len(markdown_deck),
        "topic_count": _count_items(topics, "topics"),
        "evidence_count": _count_items(evidence, "source_refs"),
        "can_continue": readiness.get("bundle") == "ready" and readiness.get("handoff") == "ready",
    }


def _path_for_kind(bundle: dict[str, Any], kind: str) -> str:
    files = bundle.get("files")
    if not isinstance(files, list):
        return ""
    for entry in files:
        if (
            isinstance(entry, dict)
            and entry.get("kind") == kind
            and isinstance(entry.get("path"), str)
        ):
            return entry["path"]
    return ""


def _count_items(value: object, preferred_key: str) -> int:
    if isinstance(value, list):
        return len(value)
    if isinstance(value, dict) and isinstance(value.get(preferred_key), list):
        return len(value[preferred_key])
    return 0


def _build_bundle(paths: DatePaths, result: MaterialsBundleResult) -> dict[str, Any]:
    return {
        "version": MATERIALS_BUNDLE_VERSION,
        "date": paths.date,
        "revision": result.revision,
        "generated_at": datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "entrypoints": result.entrypoints,
        "files": result.files,
        "resources": result.resources,
        "summary": result.summary,
        "readiness": result.readiness,
        "validation": {
            "is_valid": result.is_valid,
            "errors": result.errors,
            "warnings": result.warnings,
        },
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


def _read_optional_bytes(path: Path) -> bytes | None:
    if not path.exists():
        return None
    return path.read_bytes()


def _restore_or_remove(path: Path, previous: bytes | None) -> None:
    try:
        if previous is None:
            path.unlink(missing_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = path.with_name(f".{path.name}.restore.tmp")
            tmp_path.write_bytes(previous)
            os.replace(tmp_path, path)
    except OSError:
        pass


def _with_error(result: MaterialsBundleResult, error: str) -> MaterialsBundleResult:
    return MaterialsBundleResult(
        is_valid=False,
        date=result.date,
        revision=result.revision,
        errors=[*result.errors, error],
        warnings=result.warnings,
        files=result.files,
        resources=result.resources,
        entrypoints=result.entrypoints,
        summary=result.summary,
        readiness={**result.readiness, "bundle": "invalid"},
    )
