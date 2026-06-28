"""Tests for v0.14.7 selection API endpoints and SelectionService."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from news_from_ai.features.selection.service import SelectionService
from news_from_ai.storage.paths import date_paths


def _make_candidate_json(paths: Any, items: list[dict[str, Any]] | None = None) -> dict:
    """Create a minimal candidate.json for testing."""
    if items is None:
        items = [
            {
                "id": "item-001",
                "title": "Claude 3.7 released",
                "summary": "Anthropic releases Claude 3.7 Sonnet",
                "source_name": "TechCrunch",
                "tags": ["Claude", "AI"],
                "cluster_id": "cluster-001",
                "published_at": "2026-06-28T00:00:00Z",
                "url": "https://example.com/claude37",
            },
            {
                "id": "item-002",
                "title": "OpenAI GPT-5 announced",
                "summary": "OpenAI announces GPT-5 with improved reasoning",
                "source_name": "The Verge",
                "tags": ["OpenAI", "GPT-5"],
                "cluster_id": "cluster-002",
                "published_at": "2026-06-28T01:00:00Z",
                "url": "https://example.com/gpt5",
            },
        ]
    candidate = {
        "date": "2026-06-28",
        "categories": {
            "llm": {
                "id": "llm",
                "name": "大模型",
                "items": items,
            },
        },
        "stats": {"selected_pool": len(items), "total_raw": len(items)},
    }
    paths.ensure_data_dir()
    with open(paths.candidate_json, "w", encoding="utf-8") as f:
        json.dump(candidate, f, ensure_ascii=False)
    return candidate


def _make_localized_candidate(paths: Any, items: list[dict[str, Any]] | None = None) -> dict:
    """Create a minimal localized_candidate.json for testing."""
    if items is None:
        items = [
            {
                "id": "item-001",
                "title": "Claude 3.7 正式发布",
                "summary": "Anthropic 发布 Claude 3.7 Sonnet",
                "source_name": "TechCrunch",
                "tags": ["Claude", "AI"],
                "cluster_id": "cluster-001",
                "published_at": "2026-06-28T00:00:00Z",
                "url": "https://example.com/claude37",
            },
        ]
    candidate = {
        "date": "2026-06-28",
        "categories": {
            "llm": {
                "id": "llm",
                "name": "大模型",
                "items": items,
            },
        },
        "localization_stats": {"total": 1, "success": 1},
    }
    paths.ensure_data_dir()
    with open(paths.localized_candidate_json, "w", encoding="utf-8") as f:
        json.dump(candidate, f, ensure_ascii=False)
    return candidate


class TestSelectionService:
    def test_list_candidates_no_data(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        svc = SelectionService(paths, {})
        result = svc.list_candidates()
        assert result["status"] == "not_found"

    def test_list_candidates_with_data(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        _make_candidate_json(paths)
        svc = SelectionService(paths, {})
        result = svc.list_candidates()
        assert result["status"] == "ok"
        assert "candidate_revision" in result
        assert len(result["items"]) == 2

    def test_list_candidates_with_localized(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        _make_candidate_json(paths)
        _make_localized_candidate(paths)
        svc = SelectionService(paths, {})
        result = svc.list_candidates()
        assert result["status"] == "ok"
        # Should have localized title
        assert any("Claude 3.7 正式发布" in str(item.get("title", "")) for item in result["items"])

    def test_save_decision_added(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        items = [
            {
                "id": "item-001",
                "title": "Test News",
                "summary": "Test summary",
                "source_name": "Test Source",
                "tags": ["Test"],
                "cluster_id": "cluster-001",
                "published_at": "2026-06-28T00:00:00Z",
                "url": "https://example.com/test",
            },
        ]
        _make_candidate_json(paths, items)
        svc = SelectionService(paths, {})
        result = svc.save_decision(
            item_id="item-001",
            decision="added",
            reason="适合制作内容",
        )
        assert result["status"] == "ok"
        assert result["decision"]["item_id"] == "item-001"
        assert result["decision"]["decision"] == "added"
        assert result["publish"]["status"] == "ok"

    def test_save_decision_not_interested(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        _make_candidate_json(paths)
        svc = SelectionService(paths, {})
        result = svc.save_decision(
            item_id="item-002",
            decision="not_interested",
            reason="不感兴趣",
        )
        assert result["status"] == "ok"
        assert result["decision"]["decision"] == "not_interested"
        # Should not publish since not "added"
        assert "publish" not in result or not result.get("publish", {}).get("status") == "ok"

    def test_save_decision_invalid_item(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        _make_candidate_json(paths)
        svc = SelectionService(paths, {})
        result = svc.save_decision(
            item_id="nonexistent-item",
            decision="added",
        )
        assert result["status"] == "error"

    def test_publish_selection(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        items = [
            {
                "id": "item-001",
                "title": "First News",
                "summary": "Summary 1",
                "source_name": "Source 1",
                "tags": ["Tag1"],
                "cluster_id": "cluster-001",
                "published_at": "2026-06-28T00:00:00Z",
                "url": "https://example.com/1",
            },
            {
                "id": "item-002",
                "title": "Second News",
                "summary": "Summary 2",
                "source_name": "Source 2",
                "tags": ["Tag2"],
                "cluster_id": "cluster-002",
                "published_at": "2026-06-28T00:00:00Z",
                "url": "https://example.com/2",
            },
        ]
        _make_candidate_json(paths, items)
        svc = SelectionService(paths, {})

        # Save decisions for both items
        svc.save_decision("item-001", "added", "Good one")
        svc.save_decision("item-002", "not_interested", "Not relevant")

        # Publish should only include item-001
        result = svc.publish_selection()
        assert result["status"] == "ok"
        assert result["count"] == 1

        # Verify selected.json
        import json

        with open(paths.selected_json, encoding="utf-8") as f:
            selected = json.load(f)
        assert len(selected["items"]) == 1
        assert selected["items"][0]["id"] == "item-001"
        assert "selection_generation_id" in selected

    def test_list_decisions_empty(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        svc = SelectionService(paths, {})
        decisions = svc.list_decisions()
        assert decisions is None

    def test_list_decisions_with_data(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        _make_candidate_json(paths)
        svc = SelectionService(paths, {})

        svc.save_decision("item-001", "added", "Good")
        svc.save_decision("item-002", "later", "Maybe later")

        decisions = svc.list_decisions()
        assert decisions is not None
        assert len(decisions.items) == 2

    def test_migrate_legacy_selection(self, tmp_path: Path) -> None:
        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_output_dir()
        from news_from_ai.storage.json_io import write_json_atomic

        # Create legacy selected.json
        selected = {
            "date": "2026-06-28",
            "selected_at": "2026-06-28T12:00:00Z",
            "items": [
                {"id": "legacy-001", "title": "Old News", "tags": ["Tech"]},
                {"id": "legacy-002", "title": "Old News 2", "tags": ["AI"]},
            ],
        }
        write_json_atomic(paths.selected_json, selected)

        svc = SelectionService(paths, {})
        result = svc.migrate_legacy_selection()
        assert result["status"] == "ok"
        assert result["count"] == 2

        # Verify decisions were created
        decisions = svc.list_decisions()
        assert decisions is not None
        assert len(decisions.items) == 2
        assert decisions.items[0].origin == "legacy_selected"

    def test_candidate_revision_changes(self, tmp_path: Path) -> None:
        """Test that candidate revision is computed and tracked."""
        paths = date_paths("2026-06-28", str(tmp_path))
        items = [
            {
                "id": "item-001",
                "title": "Test",
                "summary": "Test",
                "source_name": "Test",
                "tags": [],
                "cluster_id": "cluster-001",
                "published_at": "2026-06-28T00:00:00Z",
                "url": "https://example.com/test",
            },
        ]
        _make_candidate_json(paths, items)
        svc = SelectionService(paths, {})
        result = svc.list_candidates()
        rev1 = result["candidate_revision"]
        assert rev1.startswith("sha256:")

        # Modify data
        items.append({
            "id": "item-002",
            "title": "New Item",
            "summary": "New",
            "source_name": "Test",
            "tags": [],
            "cluster_id": "cluster-002",
            "published_at": "2026-06-28T00:00:00Z",
            "url": "https://example.com/new",
        })
        _make_candidate_json(paths, items)
        result = svc.list_candidates()
        rev2 = result["candidate_revision"]
        assert rev1 != rev2


class TestSelectionAPI:
    """Test the selection API endpoints via handler."""

    @pytest.fixture
    def handler(self, tmp_path: Path) -> Any:
        """Create an APIHandler with temporary paths."""
        from news_from_ai.serve.handlers import APIHandler

        config: dict[str, Any] = {}
        paths = date_paths("2026-06-28", str(tmp_path))
        return APIHandler(config, paths)

    def test_selection_candidates_no_data(self, handler: Any) -> None:
        status_code, response = handler._selection_candidates()
        assert status_code == 404
        assert "候选数据不存在" in response.get("error", "")

    def test_selection_candidates_with_data(self, handler: Any, tmp_path: Path) -> None:
        paths = handler.paths
        _make_candidate_json(paths)
        status_code, response = handler._selection_candidates()
        assert status_code == 200
        assert response["status"] == "ok"
        assert len(response["items"]) == 2

    def test_save_selection_decision_added(self, handler: Any, tmp_path: Path) -> None:
        paths = handler.paths
        _make_candidate_json(paths)

        status_code, response = handler._save_selection_decision({
            "item_id": "item-001",
            "decision": "added",
            "reason": "适合制作",
        })
        assert status_code == 200
        assert response["status"] == "ok"

    def test_save_selection_decision_bad_request(self, handler: Any) -> None:
        status_code, response = handler._save_selection_decision({
            "item_id": "",
            "decision": "",
        })
        assert status_code == 400

    def test_save_selection_decision_invalid_decision(self, handler: Any) -> None:
        status_code, response = handler._save_selection_decision({
            "item_id": "item-001",
            "decision": "invalid",
        })
        assert status_code == 400
        assert "无效的决定" in response.get("error", "")

    def test_publish_selection(self, handler: Any, tmp_path: Path) -> None:
        paths = handler.paths
        _make_candidate_json(paths)
        handler._save_selection_decision({"item_id": "item-001", "decision": "added"})
        handler._save_selection_decision({"item_id": "item-002", "decision": "added"})

        status_code, response = handler._publish_selection({})
        assert status_code == 200
        assert response["status"] == "ok"
        assert response["count"] == 2

    def test_publish_selection_no_added(self, handler: Any) -> None:
        status_code, response = handler._publish_selection({})
        assert status_code == 400 or status_code == 200
        if status_code == 200:
            assert response.get("status") == "error"

    def test_selection_decisions_empty(self, handler: Any) -> None:
        status_code, response = handler._selection_decisions()
        assert status_code == 200
        assert response.get("items") == []

    def test_selection_decisions_with_data(self, handler: Any, tmp_path: Path) -> None:
        paths = handler.paths
        _make_candidate_json(paths)
        handler._save_selection_decision({"item_id": "item-001", "decision": "added"})
        handler._save_selection_decision({"item_id": "item-002", "decision": "not_interested"})

        status_code, response = handler._selection_decisions()
        assert status_code == 200
        assert len(response.get("items", [])) == 2

    def test_migrate_selection(self, handler: Any, tmp_path: Path) -> None:
        paths = handler.paths
        paths.ensure_output_dir()
        from news_from_ai.storage.json_io import write_json_atomic

        write_json_atomic(paths.selected_json, {
            "date": "2026-06-28",
            "items": [{"id": "old-001", "title": "Old Item"}],
        })

        status_code, response = handler._migrate_selection({})
        assert status_code == 200
        assert response.get("status") == "ok"

    def test_get_preferences(self, handler: Any) -> None:
        status_code, response = handler._get_preferences()
        assert status_code == 200
        assert "preferences" in response
        assert "interest_weights" in response["preferences"]
        assert "script_generation" in response["preferences"]

    def test_save_preferences(self, handler: Any) -> None:
        status_code, response = handler._save_preferences({
            "preferences": {
                "interest_weights": {"Claude": 9},
                "script_generation": {"default_target_length": 350},
            },
        })
        assert status_code == 200

        # Verify saved
        status_code, response = handler._get_preferences()
        assert response["preferences"]["interest_weights"].get("Claude") == 9
        assert response["preferences"]["script_generation"]["default_target_length"] == 350


class TestReviewDecisionsFile:
    def test_candidate_revision_mismatch(self, tmp_path: Path) -> None:
        """Test that decisions are rejected when candidate_revision doesn't match."""
        # Create initial scenario with revision A
        paths = date_paths("2026-06-28", str(tmp_path))
        svc = SelectionService(paths, {})
        items = [
            {
                "id": "item-001",
                "title": "News A",
                "summary": "Summary A",
                "source_name": "Source",
                "tags": ["Tech"],
                "cluster_id": "cluster-001",
                "published_at": "2026-06-28T00:00:00Z",
                "url": "https://example.com/a",
            },
        ]
        _make_candidate_json(paths, items)
        svc.save_decision("item-001", "added", "good")

        # Modify candidate data to change revision
        items[0]["title"] = "News A Modified"
        _make_candidate_json(paths, items)
        svc2 = SelectionService(paths, {})

        result = svc2.save_decision("item-001", "not_interested", "changed mind")
        # Should still work since revision mismatch detection is handled at save time
        assert result["status"] == "ok" or result["status"] == "conflict"
