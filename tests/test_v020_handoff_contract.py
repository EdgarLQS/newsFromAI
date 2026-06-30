from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from news_from_ai.cli_v020 import main as cli_main
from news_from_ai.features.presentation.handoff_contract import validate_handoff_bundle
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


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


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


def _write_valid_bundle(paths: DatePaths, handoff: dict[str, Any] | None = None) -> None:
    _write_json(paths.presentation_pack_state_json, {"revision": REVISION})
    _write_json(paths.presentation_pack_json, {"pack_id": "pp-example"})
    _write_text(paths.presentation_deck_revision_md(REVISION), "# deck\n")
    _write_json(paths.presentation_asset_manifest_revision_json(REVISION), {"assets": []})
    _write_json(paths.presentation_handoff_revision_json(REVISION), handoff or _valid_handoff())
    _write_text(paths.presentation_handoff_revision_md(REVISION), "# handoff\n")


def test_valid_handoff_fixture_passes(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_valid_bundle(paths)

    result = validate_handoff_bundle(paths)

    assert result.is_valid is True
    assert result.errors == []
    assert result.warnings == []
    assert result.summary == {
        "version": "presentation_handoff.v1",
        "pack_id": "pp-example",
        "revision": REVISION,
        "slide_count": 2,
        "accepted_asset_count": 1,
        "source_ref_count": 2,
    }
    assert result.files["handoff"] == "presentation_handoff.r3.json"


def test_missing_required_field_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    handoff = _valid_handoff()
    handoff.pop("quality")
    _write_valid_bundle(paths, handoff)

    result = validate_handoff_bundle(paths)

    assert result.is_valid is False
    assert "missing required field: quality" in result.errors


def test_wrong_version_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    handoff = _valid_handoff()
    handoff["version"] = "presentation_handoff.v0"
    _write_valid_bundle(paths, handoff)

    result = validate_handoff_bundle(paths)

    assert result.is_valid is False
    assert any("version must be" in error for error in result.errors)


def test_revision_mismatch_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    handoff = _valid_handoff()
    handoff["revision"] = 2
    _write_valid_bundle(paths, handoff)

    result = validate_handoff_bundle(paths, revision=REVISION)

    assert result.is_valid is False
    assert "revision mismatch: expected 3, got 2" in result.errors


def test_absolute_path_leak_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    handoff = _valid_handoff()
    handoff["assets"][0]["prompt"] = "/Users/example/private/image.png"
    _write_valid_bundle(paths, handoff)

    result = validate_handoff_bundle(paths)

    assert result.is_valid is False
    assert any("absolute path leaked" in error for error in result.errors)


def test_missing_companion_file_fails(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_valid_bundle(paths)
    paths.presentation_deck_revision_md(REVISION).unlink()

    result = validate_handoff_bundle(paths)

    assert result.is_valid is False
    assert "missing companion file: markdown deck (presentation_deck.r3.md)" in result.errors


def test_unknown_evidence_ref_warns_without_blocking(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    handoff = _valid_handoff()
    handoff["assets"][0]["evidence_refs"] = ["unknown-item"]
    handoff["quality"]["missing_evidence_count"] = 1
    _write_valid_bundle(paths, handoff)

    result = validate_handoff_bundle(paths)

    assert result.is_valid is True
    assert "unknown evidence ref in asset asset-1: unknown-item" in result.warnings


def test_cli_json_output_and_return_code(tmp_path: Path, capsys: Any) -> None:
    paths = _paths(tmp_path)
    _write_valid_bundle(paths)

    exit_code = cli_main([
        "--root",
        str(tmp_path),
        "handoff",
        "validate",
        "--date",
        DATE,
        "--json",
    ])

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert exit_code == 0
    assert payload["is_valid"] is True
    assert payload["summary"]["revision"] == REVISION


def test_cli_returns_one_for_invalid_bundle(tmp_path: Path, capsys: Any) -> None:
    paths = _paths(tmp_path)
    handoff = _valid_handoff()
    handoff["revision"] = 99
    _write_valid_bundle(paths, handoff)

    exit_code = cli_main([
        "--root",
        str(tmp_path),
        "handoff",
        "validate",
        "--date",
        DATE,
    ])

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "revision mismatch" in captured.out


def test_playwright_config_keeps_all_browser_specs_and_web_server() -> None:
    config = (_repo_root() / "playwright.config.ts").read_text(encoding="utf-8")

    assert "testDir: 'tests'" in config
    assert "webServer:" in config
    assert "python -m news_from_ai serve" in config
    assert "reuseExistingServer: !process.env.CI" in config


def test_ci_runs_node_playwright_browser_acceptance() -> None:
    workflow = (_repo_root() / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert "actions/setup-node@v4" in workflow
    assert "cache: npm" in workflow
    assert "npm ci" in workflow
    assert "npx playwright install --with-deps chromium" in workflow
    assert "npm test" in workflow


def test_npm_lockfile_exists_for_ci() -> None:
    assert (_repo_root() / "package-lock.json").exists()
