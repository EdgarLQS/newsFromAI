from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from news_from_ai.cli_v020 import main as cli_main
from news_from_ai.features.materials_manifest import (
    export_materials_manifest,
    validate_materials_bundle,
)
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
                {
                    "slide_id": "slide-1",
                    "blocks": [{"block_id": "block-1", "refs": ["item-1"]}],
                },
                {
                    "slide_id": "slide-2",
                    "blocks": [{"block_id": "block-2", "refs": ["item-2"]}],
                },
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


def _write_required_materials(
    paths: DatePaths,
    handoff: dict[str, Any] | None = None,
) -> None:
    _write_json(paths.raw_json, [{"id": "item-1"}, {"id": "item-2"}])
    _write_json(
        paths.candidate_json,
        {
            "date": DATE,
            "generated_at": "2026-06-30T10:00:00",
            "stats": {},
            "categories": {
                "models": {
                    "name": "Models",
                    "description": "",
                    "order": 1,
                    "items": [{"id": "1"}],
                },
                "tools": {
                    "name": "Tools",
                    "description": "",
                    "order": 2,
                    "items": [{"id": "2"}],
                },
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
                "models": {
                    "name": "Models",
                    "description": "",
                    "order": 1,
                    "items": [{"id": "1"}],
                },
                "tools": {
                    "name": "Tools",
                    "description": "",
                    "order": 2,
                    "items": [{"id": "2"}],
                },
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
        {"revision": REVISION, "assets": [{"asset_id": "asset-1", "status": "accepted"}]},
    )
    _write_json(paths.presentation_handoff_revision_json(REVISION), handoff or _valid_handoff())
    _write_text(paths.presentation_handoff_revision_md(REVISION), "# handoff\n")


def test_valid_materials_fixture_passes_with_optional_warnings(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)

    result = validate_materials_bundle(paths)

    assert result.is_valid is True
    assert result.errors == []
    assert result.revision == REVISION
    assert result.summary == {
        "raw_count": 2,
        "candidate_count": 2,
        "selected_count": 1,
        "topic_count": 1,
        "evidence_ref_count": 2,
        "slide_count": 2,
        "accepted_asset_count": 1,
    }
    assert result.readiness["handoff"] == "ready"
    assert any("missing optional file" in warning for warning in result.warnings)


def test_manifest_export_writes_revisioned_json_and_markdown(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)

    result = export_materials_manifest(paths)

    assert result.is_valid is True
    manifest_path = paths.materials_manifest_revision_json(REVISION)
    markdown_path = paths.materials_manifest_revision_md(REVISION)
    assert manifest_path.exists()
    assert markdown_path.exists()

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["version"] == "materials_manifest.v1"
    assert manifest["revision"] == REVISION
    assert manifest["validation"]["is_valid"] is True
    assert "Materials Manifest" in markdown_path.read_text(encoding="utf-8")


def test_file_entries_include_size_and_sha256(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)

    result = validate_materials_bundle(paths)

    raw_entry = next(entry for entry in result.files if entry["kind"] == "raw")
    raw_bytes = paths.raw_json.read_bytes()
    assert raw_entry["path"] == f"data/{DATE}/raw.json"
    assert raw_entry["size_bytes"] == len(raw_bytes)
    assert raw_entry["sha256"] == hashlib.sha256(raw_bytes).hexdigest()


def test_missing_required_file_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    paths.raw_json.unlink()

    result = validate_materials_bundle(paths)

    assert result.is_valid is False
    assert f"missing required file: data/{DATE}/raw.json" in result.errors
    assert result.readiness["collect"] == "invalid"


def test_invalid_required_json_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    paths.selected_json.write_text("{bad json", encoding="utf-8")

    result = validate_materials_bundle(paths)

    assert result.is_valid is False
    assert any("invalid JSON file" in error for error in result.errors)
    assert result.readiness["select"] == "invalid"


def test_explicit_revision_mismatch_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)

    result = validate_materials_bundle(paths, revision=2)

    assert result.is_valid is False
    assert result.revision is None
    assert "revision mismatch: expected presentation state revision 3, got 2" in result.errors


def test_companion_revision_mismatch_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _write_json(
        paths.presentation_asset_manifest_revision_json(REVISION),
        {"revision": 2, "assets": []},
    )

    result = validate_materials_bundle(paths)

    assert result.is_valid is False
    assert "presentation_asset_manifest revision mismatch: expected 3, got 2" in result.errors


def test_absolute_path_leak_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    _write_json(paths.selected_json, {"items": [{"local_path": "/Users/example/private.json"}]})

    result = validate_materials_bundle(paths)

    assert result.is_valid is False
    assert any("absolute path leaked at selected" in error for error in result.errors)


def test_export_does_not_write_when_validation_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    paths.synthesis_pack_json.unlink()

    result = export_materials_manifest(paths)

    assert result.is_valid is False
    assert not paths.materials_manifest_revision_json(REVISION).exists()
    assert not paths.materials_manifest_revision_md(REVISION).exists()


def test_cli_materials_validate_json_output_and_return_code(
    tmp_path: Path,
    capsys: Any,
) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)

    exit_code = cli_main(
        [
            "--root",
            str(tmp_path),
            "materials",
            "validate",
            "--date",
            DATE,
            "--json",
        ]
    )

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert exit_code == 0
    assert payload["is_valid"] is True
    assert payload["summary"]["raw_count"] == 2


def test_cli_materials_export_writes_files(tmp_path: Path, capsys: Any) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)

    exit_code = cli_main(
        [
            "--root",
            str(tmp_path),
            "materials",
            "export",
            "--date",
            DATE,
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert "Materials validation: valid" in captured.out
    assert paths.materials_manifest_revision_json(REVISION).exists()


def test_cli_materials_returns_one_for_invalid_bundle(tmp_path: Path, capsys: Any) -> None:
    paths = _paths(tmp_path)
    _write_required_materials(paths)
    paths.presentation_handoff_revision_json(REVISION).unlink()

    exit_code = cli_main(
        [
            "--root",
            str(tmp_path),
            "materials",
            "validate",
            "--date",
            DATE,
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "handoff" in captured.out
