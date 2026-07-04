"""Tests for v0.14.7 feature models (ReviewDecision, ReviewDecisionsFile)."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from news_from_ai.features.selection.models import ReviewDecision, ReviewDecisionsFile


class TestReviewDecision:
    def test_basic_creation(self) -> None:
        d = ReviewDecision(
            item_id="test-001",
            cluster_id="cluster-abc",
            source_hash="sha256:abc123",
            decision="added",
            origin="selection_workbench",
        )
        assert d.item_id == "test-001"
        assert d.decision == "added"
        assert d.origin == "selection_workbench"

    def test_to_dict_roundtrip(self) -> None:
        d = ReviewDecision(
            item_id="test-001",
            cluster_id="cluster-abc",
            source_hash="sha256:abc123",
            decision="added",
            origin="selection_workbench",
            reason="适合做文章",
            tags_feedback=["AI", "Agent"],
            decided_at="2026-06-28T12:00:00+00:00",
        )
        data = d.to_dict()
        restored = ReviewDecision.from_dict(data)
        assert restored.item_id == d.item_id
        assert restored.decision == d.decision
        assert restored.source_hash == d.source_hash
        assert restored.tags_feedback == ["AI", "Agent"]
        assert restored.reason == "适合做文章"

    def test_invalid_decision(self) -> None:
        with pytest.raises(ValueError, match="Invalid decision"):
            ReviewDecision.from_dict({
                "item_id": "test-001",
                "cluster_id": "cluster-abc",
                "source_hash": "sha256:abc",
                "decision": "invalid_decision",
            })

    def test_invalid_origin(self) -> None:
        with pytest.raises(ValueError, match="Invalid origin"):
            ReviewDecision.from_dict({
                "item_id": "test-001",
                "cluster_id": "cluster-abc",
                "source_hash": "sha256:abc",
                "decision": "added",
                "origin": "unknown_origin",
            })

    def test_empty_item_id_raises(self) -> None:
        with pytest.raises(ValueError, match="item_id"):
            ReviewDecision.from_dict({
                "item_id": "",
                "cluster_id": "cluster-abc",
                "source_hash": "sha256:abc",
                "decision": "added",
            })

    def test_not_interested_decision(self) -> None:
        d = ReviewDecision.from_dict({
            "item_id": "test-002",
            "cluster_id": "cluster-xyz",
            "source_hash": "sha256:def456",
            "decision": "not_interested",
            "origin": "selection_workbench",
            "reason": "融资类新闻不关注",
        })
        assert d.decision == "not_interested"
        assert d.reason == "融资类新闻不关注"

    def test_later_decision(self) -> None:
        d = ReviewDecision(
            item_id="test-003",
            cluster_id="cluster-later",
            source_hash="sha256:789",
            decision="later",
        )
        assert d.decision == "later"


class TestReviewDecisionsFile:
    def test_empty_file(self) -> None:
        f = ReviewDecisionsFile()
        assert f.schema_version == 1
        assert f.items == []
        assert f.date == ""

    def test_with_items(self) -> None:
        items = [
            ReviewDecision("item-1", "cluster-1", "hash-1", "added"),
            ReviewDecision("item-2", "cluster-2", "hash-2", "not_interested"),
        ]
        f = ReviewDecisionsFile(
            date="2026-06-28",
            candidate_revision="sha256:abc",
            items=items,
        )
        assert len(f.items) == 2
        assert f.date == "2026-06-28"

    def test_to_dict_roundtrip(self) -> None:
        original = ReviewDecisionsFile(
            date="2026-06-28",
            candidate_revision="sha256:revision123",
            selection_generation_id="selection-20260628-123456",
            items=[
                ReviewDecision("item-1", "cluster-1", "hash-1", "added"),
                ReviewDecision("item-2", "cluster-2", "hash-2", "not_interested"),
            ],
        )
        data = original.to_dict()
        restored = ReviewDecisionsFile.from_dict(data)
        assert restored.date == original.date
        assert restored.candidate_revision == original.candidate_revision
        assert restored.selection_generation_id == original.selection_generation_id
        assert len(restored.items) == 2
        assert restored.items[0].item_id == "item-1"
        assert restored.items[1].item_id == "item-2"

    def test_invalid_items_type(self) -> None:
        with pytest.raises(TypeError):
            ReviewDecisionsFile.from_dict({"items": "not_a_list"})

    def test_legacy_compatibility(self) -> None:
        """Test that legacy data (missing new fields) loads correctly."""
        data = {
            "schema_version": 1,
            "date": "2026-06-28",
            "items": [
                {
                    "item_id": "legacy-1",
                    "cluster_id": "cluster-legacy-1",
                    "source_hash": "hash-legacy-1",
                    "decision": "added",
                    "origin": "legacy_selected",
                },
            ],
        }
        restored = ReviewDecisionsFile.from_dict(data)
        assert restored.date == "2026-06-28"
        assert restored.candidate_revision == ""
        assert restored.selection_generation_id == ""
        assert len(restored.items) == 1
        assert restored.items[0].origin == "legacy_selected"

    def test_tags_feedback_validation(self) -> None:
        with pytest.raises(TypeError, match="tags_feedback"):
            ReviewDecision.from_dict({
                "item_id": "test-001",
                "cluster_id": "cluster-abc",
                "source_hash": "sha256:abc",
                "decision": "added",
                "tags_feedback": "not_a_list",
            })

    def test_serialization_with_all_fields(self) -> None:
        now = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        d = ReviewDecision(
            item_id="full-test",
            cluster_id="cluster-full",
            source_hash="sha256:fullhash",
            decision="added",
            origin="production",
            reason="生产页添加",
            tags_feedback=["Claude", "MCP"],
            decided_at=now,
        )
        data = d.to_dict()
        assert data["origin"] == "production"
        assert data["reason"] == "生产页添加"
        assert data["tags_feedback"] == ["Claude", "MCP"]
        assert data["decided_at"] == now
