from __future__ import annotations

# ruff: noqa: E501
import json
from pathlib import Path
from typing import Any

from news_from_ai.features.presentation.assets import (
    ASSET_STATUS_ACCEPTED,
    ASSET_STATUS_STALE,
    ASSET_TYPE_CHART_SPEC,
    ASSET_TYPE_IMAGE_PROMPT,
    ASSET_TYPE_SOURCE_QUOTE,
    PresentationAssetFile,
    PresentationAssetService,
)
from news_from_ai.storage.paths import DatePaths, date_paths


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _synthesis_pack(generation_id: str = "syn-1") -> dict[str, Any]:
    return {
        "date": "2026-06-30",
        "generation_id": generation_id,
        "selection_generation_id": "sel-1",
        "created_at": "2026-06-30T00:00:00",
        "summary": {"topic_count": 1, "item_count": 1, "fact_count": 1},
        "topics": [
            {
                "topic_id": "topic-1",
                "title": "模型发布",
                "summary": "新模型发布并带来能力提升。",
                "items": ["item-1"],
                "key_facts": [
                    {
                        "fact_id": "fact-1",
                        "fact": "厂商发布了新模型。",
                        "source_item_id": "item-1",
                        "source_url": "https://example.com/news",
                    }
                ],
            }
        ],
    }


def _presentation_pack() -> dict[str, Any]:
    return {
        "pack_id": "pp-test",
        "version": "presentation_pack.v1",
        "synthesis_generation_id": "syn-1",
        "intent": {},
        "narrative": {},
        "slides": [
            {
                "slide_id": "slide-0001",
                "slide_type": "cover",
                "title": "AI 资讯日报",
                "visual_brief": "科技感封面，突出 AI 新闻主题",
                "blocks": [],
            },
            {
                "slide_id": "slide-0002",
                "slide_type": "insight",
                "title": "模型发布",
                "visual_brief": "模型能力对比图",
                "blocks": [
                    {
                        "block_id": "slide-0002-block-0001",
                        "block_type": "metric",
                        "metric_name": "发布数量",
                        "metric_value": "1",
                        "evidence_refs": ["item-1"],
                    }
                ],
                "has_evidence": True,
            },
        ],
        "validation": {},
        "trace": {},
    }


def _ready_state(revision: int = 2) -> dict[str, Any]:
    return {
        "status": "ready",
        "synthesis_generation_id": "syn-1",
        "revision": revision,
        "updated_at": "2026-06-30T00:00:00",
    }


def _prepare_ready_pack(tmp_path: Path) -> DatePaths:
    paths = date_paths("2026-06-30", tmp_path)
    _write_json(paths.synthesis_pack_json, _synthesis_pack())
    _write_json(paths.presentation_pack_json, _presentation_pack())
    _write_json(paths.presentation_pack_state_json, _ready_state())
    return paths


def test_plan_assets_generates_supported_asset_types(tmp_path: Path) -> None:
    paths = _prepare_ready_pack(tmp_path)
    service = PresentationAssetService(paths)

    ok, result = service.plan_assets(expected_revision=2)

    assert ok is True
    assert isinstance(result, PresentationAssetFile)
    assert result.pack_id == "pp-test"
    assert result.revision == 2
    asset_types = {asset.asset_type for asset in result.assets}
    assert ASSET_TYPE_IMAGE_PROMPT in asset_types
    assert ASSET_TYPE_CHART_SPEC in asset_types
    assert ASSET_TYPE_SOURCE_QUOTE in asset_types
    assert paths.presentation_assets_json.exists()


def test_save_assets_rejects_unknown_slide_id(tmp_path: Path) -> None:
    paths = _prepare_ready_pack(tmp_path)
    service = PresentationAssetService(paths)
    ok, result = service.plan_assets(expected_revision=2)
    assert ok is True
    assert isinstance(result, PresentationAssetFile)
    result.assets[0].slide_id = "missing-slide"

    saved, error = service.save_assets(result, expected_revision=2)

    assert saved is False
    assert isinstance(error, str)
    assert "unknown slide_id" in error


def test_save_assets_rejects_unknown_evidence_ref(tmp_path: Path) -> None:
    paths = _prepare_ready_pack(tmp_path)
    service = PresentationAssetService(paths)
    ok, result = service.plan_assets(expected_revision=2)
    assert ok is True
    assert isinstance(result, PresentationAssetFile)
    result.assets[0].evidence_refs = ["missing-item"]

    saved, error = service.save_assets(result, expected_revision=2)

    assert saved is False
    assert isinstance(error, str)
    assert "unknown evidence item id" in error


def test_assets_become_stale_when_revision_changes(tmp_path: Path) -> None:
    paths = _prepare_ready_pack(tmp_path)
    service = PresentationAssetService(paths)
    ok, result = service.plan_assets(expected_revision=2)
    assert ok is True
    assert isinstance(result, PresentationAssetFile)
    _write_json(paths.presentation_pack_state_json, _ready_state(revision=3))

    current = service.get_assets()

    assert current is not None
    assert current.status == ASSET_STATUS_STALE
    assert {asset.status for asset in current.assets} == {ASSET_STATUS_STALE}


def test_export_manifest_writes_revisioned_file_without_absolute_path(tmp_path: Path) -> None:
    paths = _prepare_ready_pack(tmp_path)
    service = PresentationAssetService(paths)
    ok, result = service.plan_assets(expected_revision=2)
    assert ok is True
    assert isinstance(result, PresentationAssetFile)
    result.assets[0].status = ASSET_STATUS_ACCEPTED
    saved, saved_result = service.save_assets(result, expected_revision=2)
    assert saved is True
    assert isinstance(saved_result, PresentationAssetFile)

    exported, payload = service.export_asset_manifest(expected_revision=2)

    assert exported is True
    assert isinstance(payload, dict)
    assert payload["file_name"] == "presentation_asset_manifest.r2.json"
    assert "output/" not in json.dumps(payload, ensure_ascii=False)
    assert paths.presentation_asset_manifest_revision_json(2).exists()
