from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from news_from_ai.cli_v020 import main as cli_main
from news_from_ai.features import materials_bundle as bundle_module
from news_from_ai.features.materials_bundle import (
    consume_materials_bundle_fixture,
    export_materials_bundle,
    validate_materials_bundle,
)
from news_from_ai.features.materials_manifest import export_materials_manifest
from news_from_ai.storage.paths import DatePaths

DATE = "2026-06-30"
REVISION = 3


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _write_text(path: Path, content: str = "ok\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _paths(tmp_path: Path) -> DatePaths:
    return DatePaths(root=tmp_path, date=DATE)


def _valid_handoff() -> dict[str, Any]:
    return {
        "version": "presentation_handoff.v1",
        "pack_id": "pp-example",
        "revision": REVISION,
        "synthesis_generation_id": "syn-example",
        "exported_at": "2026-06-30T10:00:00",
        "files": {
            "presentation_pack": "presentation_pack.json",
            "markdown_deck": "presentation_deck.r3.md",
            "asset_manifest": "presentation_asset_manifest.r3.json",
        },
        "presentation": {
            "title": "AI Weekly",
            "audience": "general",
            "goal": "inform",
            "core_message": "AI is moving fast.",
            "slides": [
                {
                    "slide_id": "slide-1",
                    "slide_type": "cover",
                    "title": "AI Weekly",
                    "subtitle": "",
                    "block_count": 1,
                    "evidence_refs": ["item-1"],
                },
                {
                    "slide_id": "slide-2",
                    "slide_type": "insight",
                    "title": "Models",
                    "subtitle": "",
                    "block_count": 1,
                    "evidence_refs": ["item-2"],
                },
            ],
        },
        "assets": [
            {
                "asset_id": "asset-1",
                "slide_id": "slide-2",
                "asset_type": "chart",
                "title": "Model comparison",
                "prompt": "",
                "chart_spec": {},
                "source_quote": "",
                "evidence_refs": ["item-2"],
            }
        ],
        "evidence": {
            "slides": [
                {"slide_id": "slide-1", "blocks": [{"block_id": "block-1", "refs": ["item-1"]}]},
                {"slide_id": "slide-2", "blocks": [{"block_id": "block-2", "refs": ["item-2"]}]},
            ],
            "assets": [{"asset_id": "asset-1", "slide_id": "slide-2", "refs": ["item-2"]}],
            "source_refs": [
                {
                    "item_id": "item-1",
                    "source_name": "Example",
                    "source_url": "https://example.com/1",
                    "fact_id": "fact-1",
                },
                {
                    "item_id": "item-2",
                    "source_name": "Example",
                    "source_url": "https://example.com/2",
                    "fact_id": "fact-2",
                },
            ],
        },
        "quality": {
            "accepted_asset_count": 1,
            "review_pending_count": 0,
            "rejected_asset_count": 0,
            "missing_evidence_count": 0,
            "warnings": [],
        },
        "downstream_notes": ["JSON is authoritative."],
    }


def _write_required_materials(paths: DatePaths) -> None:
    _write_json(paths.raw_json, [{"id": "item-1"}, {"id": "item-2"}])
    _write_json(
        paths.candidate_json,
        {
            "date": DATE,
            "generated_at": "2026-06-30T10:00:00",
            "stats": {},
            "categories": {
                "models": {"name": "Models", "description": "", "order": 1, "items": [{"id": "1"}]},
                "tools": {"name": "Tools", "description": "", "order": 2, "items": [{"id": "2"}]},
            },
        },
    )
    _write_json(
        paths.localized_candidate_json,
        {
            "date": DATE,
            "generated_at": "2026-06-30T10:00:00",
            "stats": {},
            "categories": {
                "models": {"name": "Models", "description": "", "order": 1, "items": [{"id": "1"}]},
                "tools": {"name": "Tools", "description": "", "order": 2, "items": [{"id": "2"}]},
            },
        },
    )
    _write_json(paths.review_decisions_json, {"items": [{"id": "item-1"}, {"id": "item-2"}]})
    _write_json(paths.selected_json, {"items": [{"id": "item-1"}]})
    _write_json(paths.synthesis_pack_json, {"topics": [{"id": "topic-1"}]})
    _write_json(paths.topic_index_json, {"topics": [{"id": "topic-1"}]})
    _write_json(
        paths.evidence_index_json,
        {"source_refs": [{"item_id": "item-1"}, {"item_id": "item-2"}]},
    )
    _write_json(
        paths.presentation_pack_json,
        {
            "pack_id": "pp-example",
            "slides": [{"slide_id": "slide-1"}, {"slide_id": "slide-2"}],
        },
    )
    _write_json(paths.presentation_pack_state_json, {"revision": REVISION})
    _write_text(paths.presentation_deck_revision_md(REVISION), "# deck\n")
    _write_json(paths.presentation_assets_json, {"assets": [{"asset_id": "asset-1"}]})
    _write_json(
        paths.presentation_asset_manifest_revision_json(REVISION),
        {
            "revision": REVISION,
            "assets": [
                {
                    "asset_id": "asset-1",
                    "asset_type": "chart",
                    "status": "accepted",
                    "source_url": "https://example.com/asset",
                }
            ],
        },
    )
    _write_json(paths.presentation_handoff_revision_json(REVISION), _valid_handoff())
    _write_text(paths.presentation_handoff_revision_md(REVISION), "# handoff\n")


def _prepare_manifest(paths: DatePaths) -> None:
    result = export_materials_manifest(paths)
    assert result.is_valid is True
    assert paths.materials_manifest_revision_json(REVISION).exists()


def test_bundle_export_writes_revisioned_json_and_markdown(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)

    result = export_materials_bundle(paths)

    assert result.is_valid is True
    assert paths.materials_bundle_revision_json(REVISION).exists()
    assert paths.materials_bundle_revision_md(REVISION).exists()
    bundle = json.loads(paths.materials_bundle_revision_json(REVISION).read_text(encoding="utf-8"))
    assert bundle["version"] == "materials_bundle.v1"
    assert bundle["revision"] == REVISION
    assert bundle["entrypoints"]["handoff_json"] == f"output/{DATE}/presentation_handoff.r3.json"
    assert bundle["validation"]["is_valid"] is True


def test_bundle_validate_is_read_only_and_downstream_fixture_can_read(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    export_materials_bundle(paths)
    before = paths.materials_bundle_revision_json(REVISION).read_bytes()

    result = validate_materials_bundle(paths)
    after = paths.materials_bundle_revision_json(REVISION).read_bytes()
    bundle = json.loads(after)
    consumed = consume_materials_bundle_fixture(tmp_path, bundle)

    assert result.is_valid is True
    assert before == after
    assert consumed["handoff_version"] == "presentation_handoff.v1"
    assert consumed["can_continue"] is True


def test_missing_required_file_blocks_export_without_half_bundle(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    paths.raw_json.unlink()

    result = export_materials_bundle(paths)

    assert result.is_valid is False
    assert any("raw.json" in error for error in result.errors)
    assert not paths.materials_bundle_revision_json(REVISION).exists()
    assert not paths.materials_bundle_revision_md(REVISION).exists()


def test_bad_json_blocks_export(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    paths.selected_json.write_text("{bad json", encoding="utf-8")

    result = export_materials_bundle(paths)

    assert result.is_valid is False
    assert any("invalid JSON file" in error for error in result.errors)


def test_manifest_embedded_validation_error_blocks_export(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    manifest_path = paths.materials_manifest_revision_json(REVISION)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["validation"] = {"is_valid": False, "errors": ["boom"], "warnings": []}
    _write_json(manifest_path, manifest)

    result = export_materials_bundle(paths)

    assert result.is_valid is False
    assert "materials_manifest validation error: boom" in result.errors


def test_handoff_validation_error_blocks_export(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    handoff = _valid_handoff()
    handoff["version"] = "bad"
    _write_json(paths.presentation_handoff_revision_json(REVISION), handoff)

    result = export_materials_bundle(paths)

    assert result.is_valid is False
    assert any("handoff invalid" in error for error in result.errors)


def test_revision_mismatch_blocks_export(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)

    result = export_materials_bundle(paths, revision=2)

    assert result.is_valid is False
    assert result.revision is None
    assert any("revision mismatch" in error for error in result.errors)


def test_absolute_path_leak_blocks_export(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    _write_json(paths.selected_json, {"items": [{"local_path": "/Users/example/private.json"}]})

    result = export_materials_bundle(paths)

    assert result.is_valid is False
    assert any("absolute path leaked" in error for error in result.errors)


def test_file_uri_and_windows_path_leaks_block_export(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    _write_json(
        paths.selected_json,
        {
            "items": [
                {"local_path": "file:///Users/example/private.json"},
                {"local_path": "C:/Users/example/private.json"},
                {"source_url": "https://example.com/still-allowed"},
            ]
        },
    )

    result = export_materials_bundle(paths)

    assert result.is_valid is False
    leaked_errors = [error for error in result.errors if "absolute path leaked" in error]
    assert any("items[0].local_path" in error for error in leaked_errors)
    assert any("items[1].local_path" in error for error in leaked_errors)
    assert not any("source_url" in error for error in leaked_errors)


def test_sha256_and_size_change_is_detected_by_validate(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    export_materials_bundle(paths)
    paths.selected_json.write_text('{"items": [{"id": "changed"}]}\n', encoding="utf-8")

    result = validate_materials_bundle(paths)

    assert result.is_valid is False
    assert any("file changed since export" in error for error in result.errors)


def test_optional_snapshot_and_resource_indexes_only_warn(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)

    result = export_materials_bundle(paths)

    assert result.is_valid is True
    assert any("optional resource snapshot index" in warning for warning in result.warnings)
    assert any("optional remote resource index" in warning for warning in result.warnings)


def test_export_failure_restores_existing_bundle(monkeypatch: Any, tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)
    export_materials_bundle(paths)
    old_json = paths.materials_bundle_revision_json(REVISION).read_bytes()
    old_md = paths.materials_bundle_revision_md(REVISION).read_bytes()

    def fail_write_text(path: Path, content: str) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(bundle_module, "write_text_atomic", fail_write_text)
    result = export_materials_bundle(paths)

    assert result.is_valid is False
    assert paths.materials_bundle_revision_json(REVISION).read_bytes() == old_json
    assert paths.materials_bundle_revision_md(REVISION).read_bytes() == old_md


def test_cli_materials_bundle_export_and_validate_json(tmp_path: Path, capsys: Any) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)

    export_code = cli_main([
        "--root",
        str(tmp_path),
        "materials",
        "bundle",
        "--date",
        DATE,
        "--json",
    ])
    exported = json.loads(capsys.readouterr().out)
    validate_code = cli_main([
        "--root",
        str(tmp_path),
        "materials",
        "bundle",
        "validate",
        "--date",
        DATE,
        "--revision",
        str(REVISION),
        "--json",
    ])
    validated = json.loads(capsys.readouterr().out)

    assert export_code == 0
    assert validate_code == 0
    assert exported["is_valid"] is True
    assert validated["entrypoints"]["asset_manifest"].endswith(
        "presentation_asset_manifest.r3.json"
    )


def test_file_entries_include_hash_and_size(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _prepare_manifest(paths)

    result = export_materials_bundle(paths)

    raw_entry = next(entry for entry in result.files if entry["kind"] == "raw")
    raw_bytes = paths.raw_json.read_bytes()
    assert raw_entry["size_bytes"] == len(raw_bytes)
    assert raw_entry["sha256"] == hashlib.sha256(raw_bytes).hexdigest()
