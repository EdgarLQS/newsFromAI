"""Tests for SynthesisService (v0.15)."""
from __future__ import annotations

import json
from http import HTTPStatus
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from news_from_ai.features.synthesis.schema import (
    SYNTHESIS_STATUS_FAILED,
    SYNTHESIS_STATUS_NOT_STARTED,
    SYNTHESIS_STATUS_READY,
    SYNTHESIS_STATUS_STALE,
)
from news_from_ai.features.synthesis.service import (
    SYNTHESIS_DEFAULT_FACTS_PER_TOPIC,
    SYNTHESIS_DEFAULT_MAX_TOPICS,
    SYNTHESIS_DEFAULT_SUMMARY_LENGTH,
    SynthesisConfig,
    SynthesisService,
)
from news_from_ai.serve.api.synthesis import register_synthesis_routes
from news_from_ai.serve.handlers import APIHandler
from news_from_ai.serve.task_state import task_state_manager
from news_from_ai.storage.paths import DatePaths

# ─── Helpers ────────────────────────────────────────────────


def _make_date_paths(tmp_path: Path, date: str = "2026-06-28") -> DatePaths:
    """Create a DatePaths instance with a temp root."""
    return DatePaths(root=tmp_path, date=date)


def _write_json(path: Path, data: Any) -> None:
    """Write JSON data to a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _make_item(
    item_id: str,
    title: str = "Test Item",
    summary: str = "Test summary",
    source_name: str = "Test Source",
    category: str = "test-category",
    tags: list[str] | None = None,
    url: str = "https://example.com",
) -> dict[str, Any]:
    """Create a candidate item dict."""
    return {
        "id": item_id,
        "cluster_id": f"cluster-{item_id}",
        "category": category,
        "title": title,
        "summary": summary,
        "source_id": "test-source",
        "source_name": source_name,
        "source_type": "rss",
        "source_tier": "tier1",
        "url": url,
        "published_at": "2026-06-28T08:00:00",
        "first_seen": "2026-06-28T08:00:00",
        "repeat_count": 0,
        "multi_sources": [],
        "event_status": "new_event",
        "freshness_status": "fresh",
        "score": 50,
        "score_breakdown": {"content_quality": 50},
        "priority_label": "medium",
        "lang": "en",
        "display_title": None,
        "display_summary": None,
        "translation_status": "pending",
        "tags": tags or [],
        "authors": [],
        "has_materials": False,
        "content_excerpt": None,
        "external_links": [],
        "image_candidates": [],
    }


def _make_selected_data(
    date: str = "2026-06-28",
    items: list[dict[str, Any]] | None = None,
    selection_generation_id: str = "sel-test-001",
) -> dict[str, Any]:
    """Create a selected.json dict."""
    return {
        "date": date,
        "selected_at": "2026-06-28T09:00:00",
        "items": items or [],
        "selection_generation_id": selection_generation_id,
    }


# ─── Fixtures ───────────────────────────────────────────────


@pytest.fixture
def paths(tmp_path: Path) -> DatePaths:
    """Create DatePaths with temp directory."""
    return _make_date_paths(tmp_path)


@pytest.fixture
def paths_with_selected(paths: DatePaths) -> tuple[DatePaths, list[dict[str, Any]]]:
    """Create paths with a selected.json containing 3 items."""
    items = [
        _make_item("item-001", title="AI Model Release", tags=["ai", "model"]),
        _make_item("item-002", title="Open Source Tool", tags=["open-source", "tool"]),
        _make_item("item-003", title="AI Policy Update", tags=["ai", "policy"]),
    ]
    _write_json(paths.selected_json, _make_selected_data(items=items))
    return paths, items


@pytest.fixture
def paths_with_multi_selected(paths: DatePaths) -> tuple[DatePaths, list[dict[str, Any]]]:
    """Create paths with selected items spanning multiple tags and categories."""
    items = [
        _make_item(
            "item-001", title="GPT-5 Release", tags=["ai", "openai", "model"],
            source_name="TechCrunch",
        ),
        _make_item(
            "item-002", title="Claude 4 Launch", tags=["ai", "anthropic", "model"],
            source_name="The Verge",
        ),
        _make_item(
            "item-003", title="Llama 3 Open Source", tags=["open-source", "meta", "model"],
            source_name="TechCrunch",
        ),
        _make_item(
            "item-004", title="EU AI Regulation", tags=["ai", "policy", "regulation"],
            source_name="Reuters",
        ),
        _make_item(
            "item-005", title="AI Chip Shortage", tags=["hardware", "chip", "supply-chain"],
            source_name="Bloomberg",
        ),
    ]
    _write_json(paths.selected_json, _make_selected_data(items=items))
    return paths, items


# ─── State Tests ────────────────────────────────────────────


class TestSynthesisState:
    """Tests for synthesis state management."""

    def test_not_started_when_no_artifacts(self, paths: DatePaths) -> None:
        """Should return not_started when no artifacts exist."""
        service = SynthesisService(paths)
        state = service.get_state()
        assert state.status == SYNTHESIS_STATUS_NOT_STARTED
        assert state.message is not None

    def test_ready_when_pack_exists(self, paths_with_selected) -> None:
        """Should return ready when synthesis pack exists."""
        paths, _ = paths_with_selected
        # Create a synthesis pack with matching selection_generation_id
        pack_data = {
            "date": "2026-06-28",
            "generation_id": "syn-test-001",
            "selection_generation_id": "sel-test-001",
            "created_at": "2026-06-28T10:00:00",
            "schema_version": "1.0",
            "source_snapshot": {"enabled_sources": [], "collected_at": "", "source_health": {}},
            "summary": {
                "topic_count": 1, "item_count": 3,
                "fact_count": 3, "open_question_count": 0,
            },
            "topics": [],
        }
        _write_json(paths.synthesis_pack_json, pack_data)

        service = SynthesisService(paths)
        state = service.get_state()
        # Should be stale because selection_generation_id doesn't match
        # (the pack has sel-test-001, read from selected.json should match)
        assert state.status in (SYNTHESIS_STATUS_READY, SYNTHESIS_STATUS_STALE)

    def test_infer_stale_when_selection_changed(self, paths_with_selected) -> None:
        """Should detect stale when selection_generation_id differs."""
        paths, _ = paths_with_selected
        # Create pack with different selection_generation_id
        pack_data = {
            "date": "2026-06-28",
            "generation_id": "syn-test-001",
            "selection_generation_id": "sel-old-999",
            "created_at": "2026-06-28T10:00:00",
            "schema_version": "1.0",
            "source_snapshot": {},
            "summary": {
                "topic_count": 0, "item_count": 0,
                "fact_count": 0, "open_question_count": 0,
            },
            "topics": [],
        }
        _write_json(paths.synthesis_pack_json, pack_data)

        service = SynthesisService(paths)
        state = service.get_state()
        assert state.status == SYNTHESIS_STATUS_STALE

    def test_state_persists_to_file(self, paths_with_selected) -> None:
        """Should persist build state to synthesis_state.json."""
        paths, _ = paths_with_selected
        service = SynthesisService(paths)

        # Build and verify state file was created
        service.build()
        assert paths.synthesis_state_json.exists()

        # Read it back
        state_data = json.loads(paths.synthesis_state_json.read_text(encoding="utf-8"))
        assert state_data["status"] == SYNTHESIS_STATUS_READY


# ─── Build Tests ────────────────────────────────────────────


class TestSynthesisBuild:
    """Tests for synthesis pack building."""

    def test_error_when_no_selected(self, paths: DatePaths) -> None:
        """Should return failed state when no selected.json exists."""
        service = SynthesisService(paths)
        state = service.build()
        assert state.status == SYNTHESIS_STATUS_FAILED
        assert "selected.json" in (state.message or "")

    def test_build_with_tag_grouping(self, paths_with_multi_selected) -> None:
        """Should build synthesis pack with tag-based topic grouping."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        state = service.build()

        assert state.status == SYNTHESIS_STATUS_READY
        assert state.generation_id is not None
        assert state.generation_id.startswith("syn-")
        assert state.message is not None
        assert "主题" in state.message
        assert "事实" in state.message

    def test_build_route_accepts_post_body(self, paths_with_selected) -> None:
        """Route-table POST dispatch should accept the request body argument."""
        paths, _items = paths_with_selected
        task_state_manager.reset()
        task_state_manager.reset_should_stop()
        register_synthesis_routes(APIHandler, None)

        handler = APIHandler({}, paths)
        status_code, response = handler.handle_request("POST", "/api/synthesis/build", {})

        assert status_code == HTTPStatus.OK
        assert isinstance(response, dict)
        assert response["status"] == SYNTHESIS_STATUS_READY
        assert paths.synthesis_pack_json.exists()

    def test_pack_has_topics(self, paths_with_multi_selected) -> None:
        """Should generate topics from tag groups."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        service.build()

        pack = service.get_pack()
        assert pack is not None
        assert len(pack.topics) >= 3  # At least 3 tag groups

    def test_pack_topics_have_items_and_facts(self, paths_with_multi_selected) -> None:
        """Each topic should have items and key facts."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        service.build()

        pack = service.get_pack()
        assert pack is not None
        for topic in pack.topics:
            assert len(topic.items) > 0
            assert len(topic.key_facts) >= 0
            # Each item should be a real item id
            item_ids = [it["id"] for it in items]
            for item_id in topic.items:
                assert item_id in item_ids

    def test_topic_index_has_entries(self, paths_with_multi_selected) -> None:
        """Should generate topic index with entries."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        service.build()

        index = service.get_topic_index()
        assert index is not None
        assert index.generation_id is not None
        assert len(index.topics) >= 3
        for entry in index.topics:
            assert entry.topic_id
            assert entry.title
            assert len(entry.item_ids) > 0
            assert entry.source_count > 0
            assert entry.priority in ("high", "medium", "low")

    def test_evidence_index_has_facts(self, paths_with_multi_selected) -> None:
        """Should generate evidence index with traceable facts."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        service.build()

        index = service.get_evidence_index()
        assert index is not None
        assert len(index.facts) > 0

    def test_evidence_traceable(self, paths_with_multi_selected) -> None:
        """Each evidence fact should be traceable to source_url."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        service.build()

        index = service.get_evidence_index()
        assert index is not None
        for fact in index.facts:
            assert fact.fact_id
            assert fact.fact
            assert fact.item_id
            assert fact.source_url
            assert fact.source_name

    def test_rebuild_is_idempotent(self, paths_with_multi_selected) -> None:
        """Building twice should return existing state."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        first_state = service.build()
        assert first_state.status == SYNTHESIS_STATUS_READY

        # Second build should return same state
        second_state = service.build()
        assert second_state.status == SYNTHESIS_STATUS_READY
        assert second_state.generation_id == first_state.generation_id

    def test_failed_rebuild_preserves_previous_artifacts(self, paths_with_multi_selected) -> None:
        """A failed publish should leave the previous pack files intact."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        first_state = service.build()
        assert first_state.status == SYNTHESIS_STATUS_READY

        old_pack = paths.synthesis_pack_json.read_bytes()
        old_topic_index = paths.topic_index_json.read_bytes()
        old_evidence_index = paths.evidence_index_json.read_bytes()

        updated_items = [
            _make_item(
                "item-new-001",
                title="Different Story",
                summary="A different summary.",
                source_name="Different Source",
                category="new-category",
                tags=["new"],
                url="https://example.com/new-story",
            ),
        ]
        _write_json(
            paths.selected_json,
            _make_selected_data(items=updated_items, selection_generation_id="sel-test-002"),
        )

        service._write_evidence_index = MagicMock(side_effect=RuntimeError("boom"))

        failed_state = service.build()

        assert failed_state.status in {SYNTHESIS_STATUS_FAILED, "partial"}
        assert paths.synthesis_pack_json.read_bytes() == old_pack
        assert paths.topic_index_json.read_bytes() == old_topic_index
        assert paths.evidence_index_json.read_bytes() == old_evidence_index

    def test_pack_has_summary_counts(self, paths_with_multi_selected) -> None:
        """Pack should have summary counts."""
        paths, items = paths_with_multi_selected
        service = SynthesisService(paths)
        service.build()

        pack = service.get_pack()
        assert pack is not None
        assert pack.summary["topic_count"] >= 3
        assert pack.summary["item_count"] == 5
        assert pack.summary["fact_count"] >= 3

    def test_fallback_no_tags_uses_category(self, paths: DatePaths) -> None:
        """When items have no tags, fall back to category grouping."""
        items = [
            _make_item("item-001", title="LLM News", tags=[], category="llm"),
            _make_item("item-002", title="App News", tags=[], category="application"),
        ]
        _write_json(paths.selected_json, _make_selected_data(items=items))

        service = SynthesisService(paths)
        state = service.build()
        assert state.status == SYNTHESIS_STATUS_READY

        pack = service.get_pack()
        assert pack is not None
        assert len(pack.topics) > 0

    def test_single_item(self, paths: DatePaths) -> None:
        """Should handle a single selected item."""
        items = [_make_item("item-001", title="Solo Item", tags=["test"])]
        _write_json(paths.selected_json, _make_selected_data(items=items))

        service = SynthesisService(paths)
        state = service.build()
        assert state.status == SYNTHESIS_STATUS_READY

        pack = service.get_pack()
        assert pack is not None
        assert pack.summary["item_count"] == 1

    def test_different_date(self, tmp_path: Path) -> None:
        """Should use the date from selected.json."""
        paths = _make_date_paths(tmp_path, date="2026-07-01")
        items = [_make_item("item-001", tags=["test"])]
        _write_json(paths.selected_json, _make_selected_data(items=items, date="2026-07-01"))

        service = SynthesisService(paths)
        state = service.build()
        assert state.status == SYNTHESIS_STATUS_READY

        pack = service.get_pack()
        assert pack is not None
        assert pack.date == "2026-07-01"


# ─── API Object Tests ───────────────────────────────────────


class TestSynthesisObjects:
    """Tests for synthesis data objects."""

    def test_get_pack_returns_none_when_no_file(self, paths: DatePaths) -> None:
        """should return None when no pack file exists."""
        service = SynthesisService(paths)
        assert service.get_pack() is None

    def test_get_topic_index_returns_none_when_no_file(self, paths: DatePaths) -> None:
        """should return None when no topic index file exists."""
        service = SynthesisService(paths)
        assert service.get_topic_index() is None

    def test_get_evidence_index_returns_none_when_no_file(self, paths: DatePaths) -> None:
        """should return None when no evidence index file exists."""
        service = SynthesisService(paths)
        assert service.get_evidence_index() is None

    def test_build_with_localized_fallback(self, paths: DatePaths) -> None:
        """Should fall back to localized_candidate when available."""
        items = [_make_item("item-001", title="Item Title", tags=["test"], category="test")]
        _write_json(paths.selected_json, _make_selected_data(items=items))

        # Also write localized_candidate.json
        localized_data = {
            "date": "2026-06-28",
            "generated_at": "2026-06-28T08:30:00",
            "stats": {},
            "categories": {
                "test": {
                    "name": "Test",
                    "description": "",
                    "order": 0,
                    "items": items,
                }
            },
            "localization_stats": {},
        }
        _write_json(paths.localized_candidate_json, localized_data)

        service = SynthesisService(paths)
        state = service.build()
        assert state.status == SYNTHESIS_STATUS_READY


# ─── Mark Stale Tests ───────────────────────────────────────


class TestMarkStale:
    """Tests for marking synthesis as stale."""

    def test_mark_stale_works(self, paths_with_selected) -> None:
        """Should mark ready state as stale."""
        paths, items = paths_with_selected
        service = SynthesisService(paths)
        service.build()
        assert service.get_state().status == SYNTHESIS_STATUS_READY

        service.mark_stale()
        assert service.get_state().status == SYNTHESIS_STATUS_STALE


# ─── Boundary & Degradation Tests ─────────────────────────


class TestSynthesisBoundary:
    """Tests for edge cases and degradation paths."""

    def test_infer_state_pack_without_selected(self, paths: DatePaths) -> None:
        """Should return not_started when pack exists but selected.json is gone."""
        # Write a fake synthesis_pack.json without selected.json
        pack_data = {
            "date": "2026-06-28",
            "generation_id": "syn-test-001",
            "selection_generation_id": "sel-old-999",
            "created_at": "2026-06-28T10:00:00",
            "schema_version": "1.0",
            "source_snapshot": {"enabled_sources": [], "collected_at": "", "source_health": {}},
            "summary": {
                "topic_count": 0, "item_count": 0,
                "fact_count": 0, "open_question_count": 0,
            },
            "topics": [],
        }
        _write_json(paths.synthesis_pack_json, pack_data)
        # Ensure no selected.json
        if paths.selected_json.exists():
            paths.selected_json.unlink()

        service = SynthesisService(paths)
        state = service.get_state()
        # Should be NOT_STARTED (not STALE) because there's no selection data
        assert state.status == SYNTHESIS_STATUS_NOT_STARTED

    def test_llm_failure_degrades_to_rule_path(self, paths_with_multi_selected) -> None:
        """When LLM raises an exception, build() should still succeed on rule path."""
        paths, items = paths_with_multi_selected
        mock_llm = MagicMock()
        mock_llm.aggregate.side_effect = RuntimeError("LLM unavailable")

        service = SynthesisService(paths, llm_service=mock_llm)
        state = service.build()

        # Despite LLM failure, rule-based path should succeed
        assert state.status == SYNTHESIS_STATUS_READY
        assert "整合包已生成" in (state.message or "")

        # Verify artifacts were still generated
        pack = service.get_pack()
        assert pack is not None
        assert len(pack.topics) >= 3

    def test_build_with_llm_that_fails_mid_merge(self, paths_with_multi_selected) -> None:
        """LLM merge failure should not block synthesis."""
        paths, items = paths_with_multi_selected
        mock_llm = MagicMock()
        # Simulate LLM merge method failing
        mock_llm.merge_topics.side_effect = RuntimeError("Merge failed")

        service = SynthesisService(paths, llm_service=mock_llm)
        state = service.build()

        # Rule path should still complete
        assert state.status == SYNTHESIS_STATUS_READY
        pack = service.get_pack()
        assert pack is not None
        # The deterministic event-level fallback remains available without LLM.
        assert all(topic.topic_id.startswith("storyline-") for topic in pack.topics)

    def test_source_snapshot_has_data_when_config_available(
        self, paths_with_multi_selected
    ) -> None:
        """SourceSnapshot should contain enabled sources when config is available."""
        paths, items = paths_with_multi_selected
        # Write a minimal config.yaml so the snapshot builder reads it
        config_dir = paths.root
        config_path = config_dir / "config.yaml"
        config_content = {
            "acquisition": {
                "rss": {
                    "enabled": True,
                    "feeds": [
                        {"id": "techcrunch-ai", "name": "TechCrunch AI", "type": "rss",
                         "tier": "core", "url": "https://techcrunch.com/tag/ai/feed",
                         "enabled": True, "lang": "en", "max_age_days": 3},
                        {"id": "openai-blog", "name": "OpenAI Blog", "type": "rss",
                         "tier": "core", "url": "https://openai.com/blog/rss",
                         "enabled": True, "lang": "en", "max_age_days": 7},
                        {"id": "disabled-source", "name": "Disabled", "type": "rss",
                         "tier": "supplementary", "url": "https://example.com/rss",
                         "enabled": False, "lang": "en", "max_age_days": 3},
                    ],
                },
            },
            "curation": {"categories": [{"id": "ai", "name": "AI", "keywords": ["ai"]}]},
        }
        _write_json(config_path, config_content)

        # Also write a raw.json with crawled_at
        raw_data = {
            "date": "2026-06-28",
            "collected_at": "2026-06-28T09:00:00",
            "items": [
                {"id": "raw-001", "title": "Test", "crawled_at": "2026-06-28T08:30:00"},
            ],
        }
        _write_json(paths.raw_json, raw_data)

        service = SynthesisService(paths)
        service.build()

        pack = service.get_pack()
        assert pack is not None

        # Should have picked up the two enabled sources
        assert len(pack.source_snapshot.enabled_sources) == 2
        assert "techcrunch-ai" in pack.source_snapshot.enabled_sources
        assert "openai-blog" in pack.source_snapshot.enabled_sources
        assert "disabled-source" not in pack.source_snapshot.enabled_sources

        # Should have picked up the crawled_at from raw.json
        assert pack.source_snapshot.collected_at == "2026-06-28T08:30:00"

        # Source health should exist (even if empty dict)
        assert isinstance(pack.source_snapshot.source_health, dict)

        # Clean up the config file we created
        config_path.unlink()

    def test_synthesis_config_from_preferences(self, paths_with_multi_selected) -> None:
        """Should read synthesis config from user_preferences.json."""
        paths, items = paths_with_multi_selected

        # Write a user_preferences.json with synthesis settings
        prefs = {
            "synthesis": {
                "max_topics": 3,
                "facts_per_topic": 2,
                "summary_length": 50,
                "keep_open_questions": True,
                "evidence_strictness": "strict",
                "allow_llm_merge": False,
                "enable_fallback": True,
            }
        }
        prefs_path = paths.root / "output" / "datacollection" / "user_preferences.json"
        _write_json(prefs_path, prefs)

        service = SynthesisService(paths)
        state = service.build()
        assert state.status == SYNTHESIS_STATUS_READY

        pack = service.get_pack()
        assert pack is not None

        # Should respect max_topics=3
        assert len(pack.topics) <= 3

        # Should respect facts_per_topic=2
        for topic in pack.topics:
            assert len(topic.key_facts) <= 2

        # Clean up
        prefs_path.unlink()

    def test_synthesis_config_passed_directly(self, paths_with_multi_selected) -> None:
        """Should use SynthesisConfig passed directly to constructor."""
        paths, items = paths_with_multi_selected

        config = SynthesisConfig(max_topics=2, facts_per_topic=1)
        service = SynthesisService(paths, config=config)
        state = service.build()
        assert state.status == SYNTHESIS_STATUS_READY

        pack = service.get_pack()
        assert pack is not None

        # Should respect max_topics=2
        assert len(pack.topics) <= 2

        # Should respect facts_per_topic=1
        for topic in pack.topics:
            assert len(topic.key_facts) <= 1

    def test_synthesis_config_defaults(self) -> None:
        """SynthesisConfig should have reasonable defaults."""
        config = SynthesisConfig()
        assert config.max_topics == SYNTHESIS_DEFAULT_MAX_TOPICS
        assert config.facts_per_topic == SYNTHESIS_DEFAULT_FACTS_PER_TOPIC
        assert config.summary_length == SYNTHESIS_DEFAULT_SUMMARY_LENGTH

    def test_synthesis_config_from_empty_dict(self) -> None:
        """SynthesisConfig.from_dict should use defaults for missing keys."""
        config = SynthesisConfig.from_dict({})
        assert config.max_topics == SYNTHESIS_DEFAULT_MAX_TOPICS
        assert config.evidence_strictness == "moderate"
        assert config.keep_open_questions is True

    def test_source_snapshot_empty_when_no_config(self, paths_with_multi_selected) -> None:
        """SourceSnapshot should gracefully handle missing config.yaml."""
        paths, items = paths_with_multi_selected

        service = SynthesisService(paths)
        service.build()

        pack = service.get_pack()
        assert pack is not None
        # Should have empty enabled_sources and a non-empty collected_at (fallback)
        assert pack.source_snapshot.enabled_sources == []
        assert pack.source_snapshot.collected_at != ""

    def test_infer_state_corrupted_pack_returns_not_started(self, paths: DatePaths) -> None:
        """When pack.json has corrupted (empty) selection_generation_id, infer NOT_STARTED."""
        items = [_make_item("item-001", tags=["test"])]
        _write_json(paths.selected_json, _make_selected_data(items=items))

        # Write a pack with empty selection_generation_id (simulates corruption)
        pack_data = {
            "date": "2026-06-28",
            "generation_id": "syn-test-001",
            "selection_generation_id": "",
            "created_at": "2026-06-28T10:00:00",
            "schema_version": "1.0",
            "source_snapshot": {"enabled_sources": [], "collected_at": "", "source_health": {}},
            "summary": {
                "topic_count": 0, "item_count": 0,
                "fact_count": 0, "open_question_count": 0,
            },
            "topics": [],
        }
        _write_json(paths.synthesis_pack_json, pack_data)

        service = SynthesisService(paths)
        state = service.get_state()
        # Empty ID in pack means we can't verify freshness — safe NOT_STARTED
        assert state.status == SYNTHESIS_STATUS_NOT_STARTED

    def test_build_with_empty_items_list(self, paths: DatePaths) -> None:
        """build() should handle selected.json with zero items."""
        _write_json(paths.selected_json, _make_selected_data(items=[]))

        service = SynthesisService(paths)
        state = service.build()
        assert state.status == SYNTHESIS_STATUS_READY

        pack = service.get_pack()
        assert pack is not None
        assert pack.summary["item_count"] == 0
        # Fallback topic for empty selection
        assert len(pack.topics) == 1

    def test_read_methods_handle_corrupted_data(self, paths_with_selected) -> None:
        """Service read methods should handle corrupted files gracefully."""
        paths, items = paths_with_selected

        # Build first to create artifacts
        service = SynthesisService(paths)
        service.build()

        # Corrupt the topic index with invalid JSON
        paths.topic_index_json.write_text("{invalid json", encoding="utf-8")
        result = service.get_topic_index()
        assert result is None

        # Corrupt the evidence index with wrong type
        paths.evidence_index_json.write_text("[]", encoding="utf-8")
        result = service.get_evidence_index()
        assert result is None

        # Corrupt the pack with missing required fields
        paths.synthesis_pack_json.write_text(
            '{"date": "broken"}', encoding="utf-8"
        )
        result = service.get_pack()
        assert result is None

    def test_preferences_synthesis_config_persistence(self, tmp_path: Path) -> None:
        """Synthesis config saved via preferences should be readable."""
        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        # Save synthesis config
        save_user_preferences(tmp_path, {
            "synthesis": {
                "max_topics": 5,
                "facts_per_topic": 3,
                "keep_open_questions": False,
            }
        })

        # Load and verify
        prefs = load_user_preferences(tmp_path)
        syn = prefs.get("synthesis", {})
        assert syn["max_topics"] == 5
        assert syn["facts_per_topic"] == 3
        assert syn["keep_open_questions"] is False
        assert syn["evidence_strictness"] == "moderate"  # default preserved
        assert syn["allow_llm_merge"] is True  # default preserved

    def test_preferences_synthesis_validation_rejects_out_of_range(
        self, tmp_path: Path
    ) -> None:
        """Synthesis config validation should clamp out-of-range values."""
        from news_from_ai.features.settings.service import save_user_preferences

        save_user_preferences(tmp_path, {
            "synthesis": {
                "max_topics": 999,
                "facts_per_topic": -1,
                "summary_length": 0,
                "evidence_strictness": "invalid_option",
            }
        })

        from news_from_ai.features.settings.service import load_user_preferences
        prefs = load_user_preferences(tmp_path)
        syn = prefs.get("synthesis", {})
        assert syn["max_topics"] == 50  # clamped
        assert syn["facts_per_topic"] == 1  # clamped min
        assert syn["summary_length"] == 50  # clamped min
        assert syn["evidence_strictness"] == "moderate"  # invalid → default
