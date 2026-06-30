from __future__ import annotations

import json
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from news_from_ai.features.presentation.assets import (
    ASSET_STATUS_ACCEPTED,
    ASSET_STATUS_REJECTED,
    ASSET_STATUS_STALE,
    ASSET_STATUS_SUGGESTED,
)
from news_from_ai.features.presentation.handoff import PresentationHandoffService
from news_from_ai.serve.api.handoff import _expected_revision_from_body, _handle_export_handoff
from news_from_ai.storage.paths import DatePaths


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _paths(tmp_path: Path) -> DatePaths:
    return DatePaths(root=tmp_path, date="2026-07-01")


def _pack() -> dict[str, Any]:
    return {
        "pack_id": "pp-v019-test",
        "version": "presentation_pack.v1",
        "synthesis_generation_id": "syn-v019-test",
        "intent": {"audience": "builders", "goal": "handoff"},
        "narrative": {"core_message": "Handoff contract is ready."},
        "slides": [
            {
                "slide_id": "slide-0001",
                "slide_type": "cover",
                "title": "AI Handoff",
                "subtitle": "v0.19",
                "blocks": [
                    {
                        "block_id": "slide-0001-block-0001",
                        "block_type": "paragraph",
                        "content": "Cover",
                        "evidence_refs": ["item-001"],
                    }
                ],
                "visual_brief": "cover visual",
                "has_evidence": True,
            },
            {
                "slide_id": "slide-0002",
                "slide_type": "insight",
                "title": "Insight",
                "blocks": [
                    {
                        "block_id": "slide-0002-block-0001",
                        "block_type": "metric",
                        "metric_name": "count",
                        "metric_value": "42",
                        "evidence_refs": ["item-002"],
                    }
                ],
                "visual_brief": "metric chart",
                "has_evidence": True,
            },
        ],
        "validation": {
            "is_valid": True,
            "is_structural_ok": True,
            "is_semantic_ok": True,
            "issues": [],
        },
        "trace": {"method": "rule"},
    }


def _synthesis() -> dict[str, Any]:
    return {
        "date": "2026-07-01",
        "generation_id": "syn-v019-test",
        "selection_generation_id": "sel-v019-test",
        "created_at": "2026-07-01T00:00:00",
        "schema_version": "1.0",
        "source_snapshot": {
            "enabled_sources": ["fixture"],
            "collected_at": "",
            "source_health": {},
        },
        "summary": {"topic_count": 1, "item_count": 2, "fact_count": 2},
        "topics": [
            {
                "topic_id": "topic-001",
                "title": "Handoff",
                "summary": "Contract summary",
                "items": ["item-001", "item-002"],
                "key_facts": [
                    {"fact_id": "fact-001", "fact": "First", "source_item_id": "item-001"},
                    {"fact_id": "fact-002", "fact": "Second", "source_item_id": "item-002"},
                ],
            }
        ],
    }


def _topic_index() -> dict[str, Any]:
    return {
        "date": "2026-07-01",
        "generation_id": "syn-v019-test",
        "selection_generation_id": "sel-v019-test",
        "topics": [
            {"topic_id": "topic-001", "title": "Handoff", "item_ids": ["item-001", "item-002"]}
        ],
    }


def _evidence_index() -> dict[str, Any]:
    return {
        "date": "2026-07-01",
        "generation_id": "syn-v019-test",
        "selection_generation_id": "sel-v019-test",
        "facts": [
            {
                "fact_id": "fact-001",
                "fact": "First",
                "item_id": "item-001",
                "source_name": "Fixture",
                "source_url": "https://example.com/1",
            },
            {
                "fact_id": "fact-002",
                "fact": "Second",
                "item_id": "item-002",
                "source_name": "Fixture",
                "source_url": "https://example.com/2",
            },
        ],
    }


def _assets(status: str = ASSET_STATUS_SUGGESTED, revision: int = 3) -> dict[str, Any]:
    return {
        "version": "presentation_assets.v1",
        "pack_id": "pp-v019-test",
        "revision": revision,
        "synthesis_generation_id": "syn-v019-test",
        "status": status,
        "assets": [
            {
                "asset_id": "asset-accepted-image",
                "slide_id": "slide-0001",
                "asset_type": "image_prompt",
                "status": ASSET_STATUS_ACCEPTED,
                "title": "Accepted image",
                "prompt": "Create a clean cover visual.",
                "evidence_refs": ["item-001"],
            },
            {
                "asset_id": "asset-suggested-chart",
                "slide_id": "slide-0002",
                "asset_type": "chart_spec",
                "status": ASSET_STATUS_SUGGESTED,
                "title": "Suggested chart",
                "chart_spec": {"title": "Chart"},
                "evidence_refs": ["item-002"],
            },
            {
                "asset_id": "asset-rejected-quote",
                "slide_id": "slide-0001",
                "asset_type": "source_quote",
                "status": ASSET_STATUS_REJECTED,
                "title": "Rejected quote",
                "source_quote": "Rejected",
                "evidence_refs": ["item-001"],
            },
        ],
    }


def _manifest(revision: int = 3) -> dict[str, Any]:
    return {
        "version": "presentation_asset_manifest.v1",
        "pack_id": "pp-v019-test",
        "revision": revision,
        "synthesis_generation_id": "syn-v019-test",
        "exported_at": "2026-07-01T00:00:00",
        "assets": _assets(revision=revision)["assets"],
    }


def _prepare_ready_bundle(paths: DatePaths, revision: int = 3) -> None:
    _write_json(paths.synthesis_pack_json, _synthesis())
    _write_json(paths.topic_index_json, _topic_index())
    _write_json(paths.evidence_index_json, _evidence_index())
    _write_json(paths.presentation_pack_json, _pack())
    _write_json(
        paths.presentation_pack_state_json,
        {
            "status": "ready",
            "synthesis_generation_id": "syn-v019-test",
            "revision": revision,
            "updated_at": "2026-07-01T00:00:00",
        },
    )
    _write_text(paths.presentation_deck_revision_md(revision), "# Deck\n")
    _write_json(paths.presentation_assets_json, _assets(revision=revision))
    _write_json(paths.presentation_asset_manifest_revision_json(revision), _manifest(revision))


def _has_absolute_path(value: object) -> bool:
    if isinstance(value, dict):
        return any(_has_absolute_path(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_absolute_path(v) for v in value)
    if isinstance(value, str):
        parsed = urlparse(value)
        if parsed.scheme and parsed.netloc:
            return False
        return value.startswith("/") or ":\\" in value
    return False


def test_handoff_exports_revisioned_json_and_markdown(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    success, result = PresentationHandoffService(paths).export_handoff(3)
    assert success is True
    assert isinstance(result, dict)
    assert result["file_name"] == "presentation_handoff.r3.json"
    assert result["markdown_file_name"] == "presentation_handoff.r3.md"
    assert paths.presentation_handoff_revision_json(3).exists()
    assert paths.presentation_handoff_revision_md(3).exists()


def test_handoff_filters_asset_statuses(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    success, result = PresentationHandoffService(paths).export_handoff(3)
    assert success is True
    assert isinstance(result, dict)
    handoff = result["handoff"]
    assert [a["asset_id"] for a in handoff["assets"]] == ["asset-accepted-image"]
    assert handoff["quality"]["review_pending_count"] == 1
    assert handoff["quality"]["rejected_asset_count"] == 1


def test_handoff_rejects_missing_markdown(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    paths.presentation_deck_revision_md(3).unlink()
    success, error = PresentationHandoffService(paths).export_handoff(3)
    assert success is False
    assert "missing Markdown Deck" in str(error)


def test_handoff_rejects_missing_asset_manifest(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    paths.presentation_asset_manifest_revision_json(3).unlink()
    success, error = PresentationHandoffService(paths).export_handoff(3)
    assert success is False
    assert "missing asset manifest" in str(error)


def test_handoff_rejects_stale_assets(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    _write_json(paths.presentation_assets_json, _assets(status=ASSET_STATUS_STALE))
    success, error = PresentationHandoffService(paths).export_handoff(3)
    assert success is False
    assert "assets are stale" in str(error)


def test_handoff_rejects_revision_mismatch(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    _write_json(paths.presentation_assets_json, _assets(revision=2))
    success, error = PresentationHandoffService(paths).export_handoff(3)
    assert success is False
    assert "Asset revision" in str(error)


def test_handoff_has_no_absolute_paths(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    success, result = PresentationHandoffService(paths).export_handoff(3)
    assert success is True
    assert isinstance(result, dict)
    assert _has_absolute_path(result["handoff"]) is False


class _FailingWriteText:
    def __call__(self, path: Path, content: str) -> None:
        raise OSError("Simulated markdown publish failure")


def test_handoff_restores_existing_files_on_publish_failure(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    _write_json(paths.presentation_handoff_revision_json(3), {"existing": "json"})
    _write_text(paths.presentation_handoff_revision_md(3), "existing md\n")

    monkeypatch.setattr(
        "news_from_ai.features.presentation.handoff.write_text_atomic",
        _FailingWriteText(),
    )

    status, result = _handle_export_handoff(_Handler(paths), {"expected_revision": 3})
    assert status == HTTPStatus.INTERNAL_SERVER_ERROR
    assert isinstance(result, dict)
    assert "Simulated markdown publish failure" in str(result["error"])
    assert json.loads(
        paths.presentation_handoff_revision_json(3).read_text(encoding="utf-8")
    ) == {"existing": "json"}
    assert paths.presentation_handoff_revision_md(3).read_text(encoding="utf-8") == "existing md\n"


def test_handoff_rejects_invalid_manifest_revision(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    manifest = _manifest(revision=3)
    manifest["revision"] = "bad"
    _write_json(paths.presentation_asset_manifest_revision_json(3), manifest)

    success, error = PresentationHandoffService(paths).export_handoff(3)
    assert success is False
    assert "revision is invalid" in str(error)


def test_handoff_rejects_corrupt_manifest_json(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    paths.presentation_asset_manifest_revision_json(3).write_text("not json", encoding="utf-8")

    success, error = PresentationHandoffService(paths).export_handoff(3)
    assert success is False
    assert "invalid asset manifest" in str(error)


def test_expected_revision_validation() -> None:
    assert _expected_revision_from_body({}) == "必填字段缺失: expected_revision"
    assert _expected_revision_from_body({"expected_revision": "3"}) == (
        "expected_revision 必须是整数"
    )
    assert _expected_revision_from_body({"expected_revision": 3}) == 3


class _Handler:
    def __init__(self, paths: DatePaths) -> None:
        self.paths = paths


def test_handoff_api_success(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    status, result = _handle_export_handoff(_Handler(paths), {"expected_revision": 3})
    assert status == HTTPStatus.OK
    assert isinstance(result, dict)
    assert result["file_name"] == "presentation_handoff.r3.json"


def test_handoff_api_conflict(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    status, result = _handle_export_handoff(_Handler(paths), {"expected_revision": 2})
    assert status == HTTPStatus.CONFLICT
    assert isinstance(result, dict)
    assert "Revision conflict" in result["error"]


def test_handoff_api_draft_is_422(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _prepare_ready_bundle(paths)
    state = json.loads(paths.presentation_pack_state_json.read_text(encoding="utf-8"))
    state["status"] = "draft"
    _write_json(paths.presentation_pack_state_json, state)
    status, result = _handle_export_handoff(_Handler(paths), {"expected_revision": 3})
    assert status == HTTPStatus.UNPROCESSABLE_ENTITY
    assert isinstance(result, dict)
    assert "must be 'ready'" in result["error"]
