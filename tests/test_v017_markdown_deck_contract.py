from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from news_from_ai.features.presentation.service import PresentationService
from news_from_ai.storage.paths import DatePaths


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _paths(tmp_path: Path) -> DatePaths:
    return DatePaths(root=tmp_path, date="2026-06-29")


def _synthesis_pack(generation_id: str = "syn-v017") -> dict[str, Any]:
    return {
        "date": "2026-06-29",
        "generation_id": generation_id,
        "selection_generation_id": "sel-v017",
        "created_at": "2026-06-29T10:00:00",
        "schema_version": "1.0",
        "source_snapshot": {
            "enabled_sources": ["test-source"],
            "collected_at": "2026-06-29T09:00:00",
            "source_health": {},
        },
        "summary": {
            "topic_count": 1,
            "item_count": 1,
            "fact_count": 1,
            "open_question_count": 0,
        },
        "topics": [
            {
                "topic_id": "topic-1",
                "title": "AI 稳定化",
                "summary": "v0.17 收口测试主题。",
                "items": ["item-1"],
                "key_facts": [
                    {
                        "fact_id": "fact-1",
                        "fact": "Markdown Deck 导出文件名需要与 API 返回一致。",
                        "source_item_id": "item-1",
                        "source_url": "https://example.com/item-1",
                        "confidence": "high",
                    }
                ],
                "open_questions": [],
                "recommended_use": ["daily_brief"],
            }
        ],
    }


def _presentation_pack(generation_id: str = "syn-v017") -> dict[str, Any]:
    return {
        "pack_id": "pp-v017-contract",
        "version": "presentation_pack.v1",
        "synthesis_generation_id": generation_id,
        "intent": {
            "audience": "general",
            "goal": "inform",
            "scene": "daily_briefing",
            "time_unit": "slides",
            "time_value": 10,
            "tone": "professional",
            "output_preference": "slides",
        },
        "narrative": {
            "core_message": "v0.17 contract freeze",
            "logical_order": "topic_based",
            "expected_takeaways": ["file name contract"],
            "narrative_flow": "cover only",
        },
        "slides": [
            {
                "slide_id": "slide-0001",
                "slide_type": "cover",
                "title": "v0.17 稳定化",
                "subtitle": "Markdown Deck contract",
                "blocks": [
                    {
                        "block_id": "slide-0001-block-0001",
                        "block_type": "paragraph",
                        "content": "导出文件名必须与 API 返回一致。",
                        "items": [],
                        "metric_name": "",
                        "metric_value": "",
                        "evidence_refs": [],
                        "caption": "",
                    }
                ],
                "visual_brief": "Contract freeze slide",
                "notes": "",
                "has_evidence": False,
            }
        ],
        "validation": {
            "is_valid": True,
            "is_structural_ok": True,
            "is_semantic_ok": True,
            "issues": [],
        },
        "trace": {
            "method": "rule",
            "llm_attempted": False,
            "llm_succeeded": False,
            "fallback_used": False,
            "fixed_after_llm": False,
            "generation_errors": [],
        },
    }


def _ready_state(generation_id: str = "syn-v017", revision: int = 7) -> dict[str, Any]:
    return {
        "status": "ready",
        "synthesis_generation_id": generation_id,
        "revision": revision,
        "updated_at": "2026-06-29T11:00:00",
        "error": None,
    }


def test_export_writes_revisioned_file_matching_api_file_name(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_json(paths.synthesis_pack_json, _synthesis_pack())
    _write_json(paths.presentation_pack_json, _presentation_pack())
    _write_json(paths.presentation_pack_state_json, _ready_state(revision=7))

    success, result = PresentationService(paths).export_markdown(expected_revision=7)

    assert success is True
    assert isinstance(result, dict)
    assert result["file_name"] == "presentation_deck.r7.md"

    expected_path = paths.output_dir / result["file_name"]
    legacy_path = paths.output_dir / "presentation_deck.md"
    assert paths.presentation_deck_md == expected_path
    assert expected_path.exists()
    assert expected_path.read_text(encoding="utf-8") == result["markdown"]
    assert not legacy_path.exists()


def test_export_response_contract_does_not_expose_paths(tmp_path: Path) -> None:
    paths = _paths(tmp_path)
    _write_json(paths.synthesis_pack_json, _synthesis_pack())
    _write_json(paths.presentation_pack_json, _presentation_pack())
    _write_json(paths.presentation_pack_state_json, _ready_state(revision=3))

    success, result = PresentationService(paths).export_markdown(expected_revision=3)

    assert success is True
    assert isinstance(result, dict)
    assert set(result) == {"file_name", "pack_id", "revision", "markdown"}
    assert result["file_name"] == "presentation_deck.r3.md"
    assert str(tmp_path) not in json.dumps(result, ensure_ascii=False)


def test_legacy_deck_path_is_only_used_without_revision_state(tmp_path: Path) -> None:
    paths = _paths(tmp_path)

    assert paths.presentation_deck_md == paths.output_dir / "presentation_deck.md"
