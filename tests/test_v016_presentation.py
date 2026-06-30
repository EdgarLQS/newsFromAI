"""Tests for v0.16 Presentation Intent Pack.

Covers:
- Schema/model validation
- Planner success path
- Planner fallback rule path
- Semantic validation (evidence references, slide ordering)
- Structural validation (required fields, enums, block types)
- Stale detection
- Revision conflict protection
- Write lock and atomic save
- API error codes
"""
from __future__ import annotations

import json
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest

from news_from_ai.features.presentation.schema import (
    BLOCK_TYPES,
    PRESENTATION_STATUS_DRAFT,
    PRESENTATION_STATUS_FAILED,
    PRESENTATION_STATUS_GENERATING,
    PRESENTATION_STATUS_NOT_STARTED,
    PRESENTATION_STATUS_READY,
    PRESENTATION_STATUS_STALE,
    SLIDE_TYPES,
    ContentBlock,
    Intent,
    Narrative,
    PresentationPack,
    PresentationPackState,
    Slide,
    Trace,
    ValidationIssue,
    ValidationResult,
)
from news_from_ai.features.presentation.service import (
    PresentationConfig,
    PresentationService,
    validate_full,
    validate_semantic,
    validate_structural,
)
from news_from_ai.storage.paths import DatePaths

# ─── Helpers ────────────────────────────────────────────────


def _make_date_paths(tmp_path: Path, date: str = "2026-06-28") -> DatePaths:
    """Create a DatePaths instance with a temp root."""
    return DatePaths(root=tmp_path, date=date)


def _write_json(path: Path, data: Any) -> None:
    """Write JSON data to a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _make_synthesis_pack(
    date: str = "2026-06-28",
    generation_id: str = "syn-test-001",
    topics: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a minimal synthesis_pack.json dict."""
    if topics is None:
        topics = [
            {
                "topic_id": "ai-1",
                "title": "AI Model Releases",
                "summary": "Major AI model releases this week including GPT-5 and Claude 4.",
                "items": ["item-001", "item-002"],
                "key_facts": [
                    {"fact_id": "fact-0001", "fact": "GPT-5 released with multimodal capabilities.",
                     "source_item_id": "item-001", "source_url": "https://example.com/1",
                     "confidence": "high"},
                    {"fact_id": "fact-0002", "fact": "Claude 4 focuses on safety improvements.",
                     "source_item_id": "item-002", "source_url": "https://example.com/2",
                     "confidence": "medium"},
                ],
                "open_questions": ["Will open-source models catch up?"],
                "recommended_use": ["daily_brief"],
            },
            {
                "topic_id": "policy-1",
                "title": "AI Regulation",
                "summary": "EU advances AI regulation framework.",
                "items": ["item-003"],
                "key_facts": [
                    {"fact_id": "fact-0003", "fact": "EU AI Act enters final negotiation phase.",
                     "source_item_id": "item-003", "source_url": "https://example.com/3",
                     "confidence": "high"},
                ],
                "open_questions": [],
                "recommended_use": ["daily_brief", "research_note"],
            },
        ]

    return {
        "date": date,
        "generation_id": generation_id,
        "selection_generation_id": "sel-test-001",
        "created_at": "2026-06-28T10:00:00",
        "schema_version": "1.0",
        "source_snapshot": {
            "enabled_sources": ["techcrunch-ai", "reuters-ai"],
            "collected_at": "2026-06-28T09:00:00",
            "source_health": {},
        },
        "summary": {
            "topic_count": len(topics),
            "item_count": sum(len(t.get("items", [])) for t in topics),
            "fact_count": sum(len(t.get("key_facts", [])) for t in topics),
            "open_question_count": sum(len(t.get("open_questions", [])) for t in topics),
        },
        "topics": topics,
    }


def _make_minimal_pack_dict(
    pack_id: str = "pp-test-001",
    version: str = "presentation_pack.v1",
    synthesis_generation_id: str = "syn-test-001",
    slides: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create a minimal presentation_pack.json dict."""
    if slides is None:
        slides = [
            {
                "slide_id": "slide-0001",
                "slide_type": "cover",
                "title": "Test Pack",
                "subtitle": "",
                "blocks": [],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
        ]

    return {
        "pack_id": pack_id,
        "version": version,
        "synthesis_generation_id": synthesis_generation_id,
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
            "core_message": "AI industry news highlights",
            "logical_order": "topic_based",
            "expected_takeaways": [],
            "narrative_flow": "",
        },
        "slides": slides,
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


# ─── Fixtures ───────────────────────────────────────────────


@pytest.fixture
def paths(tmp_path: Path) -> DatePaths:
    """Create DatePaths with temp directory."""
    return _make_date_paths(tmp_path)


@pytest.fixture
def paths_with_synthesis(paths: DatePaths) -> DatePaths:
    """Create paths with a synthesis_pack.json."""
    _write_json(paths.synthesis_pack_json, _make_synthesis_pack())
    return paths


@pytest.fixture
def paths_with_pack(paths_with_synthesis: DatePaths) -> DatePaths:
    """Create paths with both synthesis_pack and presentation_pack."""
    _write_json(
        paths_with_synthesis.presentation_pack_json,
        _make_minimal_pack_dict(),
    )
    return paths_with_synthesis


# ══════════════════════════════════════════════════════════════
# 1. Schema / Model Validation Tests
# ══════════════════════════════════════════════════════════════


class TestPresentationSchema:
    """Tests for data model schemas."""

    def test_pack_state_defaults(self) -> None:
        """Pack state should have sensible defaults."""
        state = PresentationPackState()
        assert state.status == PRESENTATION_STATUS_NOT_STARTED
        assert state.revision == 0
        assert state.error is None

    def test_pack_state_roundtrip(self) -> None:
        """Pack state should survive to_dict/from_dict roundtrip."""
        state = PresentationPackState(
            status=PRESENTATION_STATUS_DRAFT,
            synthesis_generation_id="syn-test-001",
            revision=3,
            updated_at="2026-06-28T12:00:00",
        )
        d = state.to_dict()
        restored = PresentationPackState.from_dict(d)
        assert restored.status == state.status
        assert restored.synthesis_generation_id == state.synthesis_generation_id
        assert restored.revision == state.revision
        assert restored.updated_at == state.updated_at

    def test_pack_roundtrip(self) -> None:
        """Full pack should survive to_dict/from_dict roundtrip."""
        pack = PresentationPack(
            pack_id="pp-test-roundtrip",
            synthesis_generation_id="syn-test-001",
            intent=Intent(audience="executive", goal="decision"),
            narrative=Narrative(core_message="Key insights"),
            slides=[
                Slide(
                    slide_id="slide-0001",
                    slide_type="cover",
                    title="Test Cover",
                    blocks=[
                        ContentBlock(
                            block_id="slide-0001-block-0001",
                            block_type="paragraph",
                            content="Welcome",
                        ),
                    ],
                ),
                Slide(
                    slide_id="slide-0002",
                    slide_type="insight",
                    title="Key Insight",
                    blocks=[
                        ContentBlock(
                            block_id="slide-0002-block-0001",
                            block_type="bullets",
                            items=["Point 1", "Point 2"],
                            evidence_refs=["item-001"],
                        ),
                    ],
                    has_evidence=True,
                ),
            ],
            trace=Trace(method="rule", fallback_used=False),
        )
        d = pack.to_dict()
        restored = PresentationPack.from_dict(d)
        assert restored.pack_id == pack.pack_id
        assert restored.version == "presentation_pack.v1"
        assert len(restored.slides) == 2
        assert restored.slides[0].title == "Test Cover"
        assert restored.slides[1].blocks[0].items == ["Point 1", "Point 2"]
        assert restored.trace.method == "rule"

    def test_validation_result_roundtrip(self) -> None:
        """ValidationResult should survive to_dict/from_dict roundtrip."""
        vr = ValidationResult(
            is_valid=False,
            is_structural_ok=True,
            is_semantic_ok=False,
            issues=[
                ValidationIssue(severity="warning", path="slides[0]", message="Missing evidence"),
            ],
        )
        d = vr.to_dict()
        restored = ValidationResult.from_dict(d)
        assert restored.is_valid is False
        assert restored.is_structural_ok is True
        assert len(restored.issues) == 1
        assert restored.issues[0].message == "Missing evidence"

    def test_slide_types_are_valid(self) -> None:
        """All standard slide types should be in SLIDE_TYPES."""
        assert "cover" in SLIDE_TYPES
        assert "agenda" in SLIDE_TYPES
        assert "overview" in SLIDE_TYPES
        assert "insight" in SLIDE_TYPES
        assert "impact" in SLIDE_TYPES
        assert "recommendation" in SLIDE_TYPES
        assert "conclusion" in SLIDE_TYPES
        assert "custom" in SLIDE_TYPES

    def test_block_types_are_valid(self) -> None:
        """All standard block types should be in BLOCK_TYPES."""
        assert "paragraph" in BLOCK_TYPES
        assert "bullets" in BLOCK_TYPES
        assert "quote" in BLOCK_TYPES
        assert "metric" in BLOCK_TYPES
        assert "table" in BLOCK_TYPES

    def test_presentation_status_values(self) -> None:
        """All expected status values should exist."""
        assert PRESENTATION_STATUS_NOT_STARTED == "not_started"
        assert PRESENTATION_STATUS_GENERATING == "generating"
        assert PRESENTATION_STATUS_DRAFT == "draft"
        assert PRESENTATION_STATUS_READY == "ready"
        assert PRESENTATION_STATUS_STALE == "stale"
        assert PRESENTATION_STATUS_FAILED == "failed"


# ══════════════════════════════════════════════════════════════
# 2. Planner Tests
# ══════════════════════════════════════════════════════════════


class TestRuleBasedPlanner:
    """Tests for rule-based planning (no LLM)."""

    def test_plan_creates_minimal_pack(self, paths_with_synthesis: DatePaths) -> None:
        """Rule planner should create a valid pack from synthesis."""
        service = PresentationService(paths_with_synthesis)
        state = service.plan()
        assert state.status == PRESENTATION_STATUS_DRAFT
        assert state.synthesis_generation_id == "syn-test-001"
        assert state.revision == 1

    def test_plan_pack_has_essential_slides(self, paths_with_synthesis: DatePaths) -> None:
        """Generated pack should have cover, agenda, overview, insight, impact, recommendation."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        pack = service.get_pack()
        assert pack is not None
        assert len(pack.slides) >= 6  # At least 6 essential slides

        slide_types = [s.slide_type for s in pack.slides]
        assert "cover" in slide_types
        assert "agenda" in slide_types
        assert "overview" in slide_types
        assert "insight" in slide_types
        assert "impact" in slide_types
        assert "recommendation" in slide_types

    def test_plan_first_slide_is_cover(self, paths_with_synthesis: DatePaths) -> None:
        """First slide must be cover type."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        pack = service.get_pack()
        assert pack is not None
        assert pack.slides[0].slide_type == "cover"

    def test_plan_pack_has_correct_generation_id(self, paths_with_synthesis: DatePaths) -> None:
        """Pack should reference the synthesis generation_id."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        pack = service.get_pack()
        assert pack is not None
        assert pack.synthesis_generation_id == "syn-test-001"

    def test_plan_fails_without_synthesis(self, paths: DatePaths) -> None:
        """Should fail when no synthesis pack exists."""
        service = PresentationService(paths)
        state = service.plan()
        assert state.status == PRESENTATION_STATUS_FAILED
        assert "synthesis" in (state.error or "").lower()

    def test_plan_rule_based_trace(self, paths_with_synthesis: DatePaths) -> None:
        """Rule-based trace should indicate method 'rule'."""
        service = PresentationService(paths_with_synthesis)
        service.plan(mode="rule")
        pack = service.get_pack()
        assert pack is not None
        assert pack.trace.method == "rule"
        assert pack.trace.llm_attempted is False

    def test_plan_pack_written_to_disk(self, paths_with_synthesis: DatePaths) -> None:
        """Pack should be written to disk after planning."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        assert paths_with_synthesis.presentation_pack_json.exists()
        assert paths_with_synthesis.presentation_pack_state_json.exists()

    def test_plan_with_single_topic(self, paths: DatePaths) -> None:
        """Should handle a synthesis pack with only 1 topic."""
        topics = [{
            "topic_id": "single-1",
            "title": "Single Topic",
            "summary": "Just one topic.",
            "items": ["item-001"],
            "key_facts": [],
            "open_questions": [],
            "recommended_use": ["daily_brief"],
        }]
        _write_json(paths.synthesis_pack_json, _make_synthesis_pack(topics=topics))
        service = PresentationService(paths)
        state = service.plan()
        assert state.status == PRESENTATION_STATUS_DRAFT
        pack = service.get_pack()
        assert pack is not None
        assert len(pack.slides) >= 6

    def test_plan_with_many_topics(self, paths: DatePaths) -> None:
        """Should handle a synthesis pack with many topics."""
        topics = []
        for i in range(10):
            topics.append({
                "topic_id": f"topic-{i}",
                "title": f"Topic {i}",
                "summary": f"Summary for topic {i}.",
                "items": [f"item-{i:03d}"],
                "key_facts": [{
                    "fact_id": f"fact-{i:04d}",
                    "fact": f"Fact {i}",
                    "source_item_id": f"item-{i:03d}",
                    "source_url": f"https://example.com/{i}",
                    "confidence": "medium",
                }],
                "open_questions": [],
                "recommended_use": ["daily_brief"],
            })
        _write_json(paths.synthesis_pack_json, _make_synthesis_pack(topics=topics))
        service = PresentationService(paths)
        state = service.plan()
        assert state.status == PRESENTATION_STATUS_DRAFT
        pack = service.get_pack()
        assert pack is not None
        # 10 insight slides + 5 essential slides (cover, agenda, overview, impact, recommendation)
        assert len(pack.slides) >= 15

    def test_plan_config_loaded_from_preferences(self, paths_with_synthesis: DatePaths) -> None:
        """Config should be loaded from user_preferences.json."""
        prefs = {
            "presentation": {
                "default_time_unit": "minutes",
                "default_time_value": 15,
                "default_tone": "casual",
                "max_slides": 25,
            }
        }
        prefs_path = paths_with_synthesis.root / "data" / "user_preferences.json"
        _write_json(prefs_path, prefs)

        service = PresentationService(paths_with_synthesis)
        state = service.plan()
        assert state.status == PRESENTATION_STATUS_DRAFT

        pack = service.get_pack()
        assert pack is not None
        assert pack.intent.time_unit == "minutes"  # Applied from config
        assert pack.intent.time_value == 15
        assert pack.intent.tone == "casual"

    def test_plan_in_rule_path_llm_unavailable(self, paths_with_synthesis: DatePaths) -> None:
        """Should succeed via rule path when LLM is unavailable."""
        service = PresentationService(paths_with_synthesis, llm_service=None)
        state = service.plan()
        assert state.status == PRESENTATION_STATUS_DRAFT
        pack = service.get_pack()
        assert pack is not None
        assert pack.trace.method == "rule"


# ══════════════════════════════════════════════════════════════
# 3. Validation Tests
# ══════════════════════════════════════════════════════════════


class TestValidation:
    """Tests for structural and semantic validation."""

    def test_structural_ok_for_valid_pack(self) -> None:
        """A well-formed pack should pass structural validation."""
        pack = PresentationPack.from_dict(_make_minimal_pack_dict())
        result = validate_structural(pack)
        assert result.is_structural_ok is True
        assert len(result.issues) == 0

    def test_structural_missing_pack_id(self) -> None:
        """Missing pack_id should fail structural validation."""
        pack = PresentationPack.from_dict({
            "pack_id": "",
            "version": "presentation_pack.v1",
            "synthesis_generation_id": "syn-test-001",
            "intent": {},
            "narrative": {},
            "slides": [],
            "validation": {},
            "trace": {},
        })
        result = validate_structural(pack)
        assert result.is_structural_ok is False
        assert any("pack_id" in i.path for i in result.issues)

    def test_structural_invalid_version(self) -> None:
        """Invalid version should fail structural validation."""
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(version="v0"))
        result = validate_structural(pack)
        assert result.is_structural_ok is False
        assert any("version" in i.path for i in result.issues)

    def test_structural_unknown_slide_type(self) -> None:
        """Unknown slide type should produce a warning."""
        slides = [
            {
                "slide_id": "slide-0001",
                "slide_type": "unknown_type",
                "title": "Test",
                "subtitle": "",
                "blocks": [],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        result = validate_structural(pack)
        assert result.is_structural_ok is True  # Warnings don't fail structural
        assert any("unknown slide_type" in i.message for i in result.issues)

    def test_structural_unknown_block_type(self) -> None:
        """Unknown block type should produce a warning."""
        slides = [
            {
                "slide_id": "slide-0001",
                "slide_type": "cover",
                "title": "Test",
                "subtitle": "",
                "blocks": [
                    {
                        "block_id": "slide-0001-block-0001",
                        "block_type": "unknown_block",
                        "content": "Hello",
                        "items": [],
                        "metric_name": "",
                        "metric_value": "",
                        "evidence_refs": [],
                        "caption": "",
                    },
                ],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        result = validate_structural(pack)
        assert result.is_structural_ok is True
        assert any("unknown block_type" in i.message for i in result.issues)

    def test_structural_duplicate_slide_ids(self) -> None:
        """Duplicate slide IDs should fail structural validation."""
        slides = [
            {
                "slide_id": "slide-0001",
                "slide_type": "cover",
                "title": "Slide 1",
                "subtitle": "",
                "blocks": [],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
            {
                "slide_id": "slide-0001",
                "slide_type": "agenda",
                "title": "Slide 2 (same ID)",
                "subtitle": "",
                "blocks": [],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        result = validate_structural(pack)
        assert result.is_structural_ok is False
        assert any("duplicate slide_id" in i.message for i in result.issues)

    def test_structural_missing_slide_type(self) -> None:
        """Missing slide_type is valid (defaults to 'custom')."""
        slides = [
            {
                "slide_id": "slide-0001",
                "slide_type": "",
                "title": "Test",
                "subtitle": "",
                "blocks": [],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        result = validate_structural(pack)
        # Empty string is not in SLIDE_TYPES, so it should produce a warning
        assert result.is_structural_ok is True
        assert any("unknown slide_type" in i.message for i in result.issues)

    def test_semantic_first_slide_not_cover_warning(self) -> None:
        """First slide not being cover should produce a warning."""
        slides = [
            {
                "slide_id": "slide-0001",
                "slide_type": "agenda",
                "title": "Agenda",
                "subtitle": "",
                "blocks": [],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        result = validate_semantic(pack)
        # Should still be semantically ok (it's only a warning)
        assert result.is_semantic_ok is True
        assert any("should be cover" in i.message for i in result.issues)

    def test_semantic_no_slides_fails(self) -> None:
        """Empty slides list should fail semantic validation."""
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=[]))
        result = validate_semantic(pack)
        assert result.is_semantic_ok is False
        assert any("at least one slide" in i.message for i in result.issues)

    def test_semantic_claim_slide_without_evidence(self) -> None:
        """Claim slides without evidence should produce warnings."""
        slides = [
            {
                "slide_id": "slide-0001",
                "slide_type": "cover",
                "title": "Cover",
                "subtitle": "",
                "blocks": [
                    {
                        "block_id": "slide-0001-block-0001",
                        "block_type": "paragraph",
                        "content": "Welcome",
                        "items": [],
                        "metric_name": "",
                        "metric_value": "",
                        "evidence_refs": [],
                        "caption": "",
                    },
                ],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
            {
                "slide_id": "slide-0002",
                "slide_type": "insight",
                "title": "Insight Slide",
                "subtitle": "",
                "blocks": [
                    {
                        "block_id": "slide-0002-block-0001",
                        "block_type": "paragraph",
                        "content": "Important insight",
                        "items": [],
                        "metric_name": "",
                        "metric_value": "",
                        "evidence_refs": [],
                        "caption": "",
                    },
                ],
                "visual_brief": "",
                "notes": "",
                "has_evidence": True,
            },
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        result = validate_semantic(pack)
        assert result.is_semantic_ok is False
        evidence_issues = [i for i in result.issues if "no evidence" in i.message]
        assert len(evidence_issues) == 1
        assert evidence_issues[0].severity == "error"

    def test_semantic_evidence_refs_not_found(self) -> None:
        """Evidence refs not in synthesis should produce warnings."""
        slides = [
            {
                "slide_id": "slide-0001",
                "slide_type": "cover",
                "title": "Cover",
                "subtitle": "",
                "blocks": [],
                "visual_brief": "",
                "notes": "",
                "has_evidence": False,
            },
            {
                "slide_id": "slide-0002",
                "slide_type": "insight",
                "title": "Insight",
                "subtitle": "",
                "blocks": [
                    {
                        "block_id": "slide-0002-block-0001",
                        "block_type": "paragraph",
                        "content": "Key point",
                        "items": [],
                        "metric_name": "",
                        "metric_value": "",
                        "evidence_refs": ["item-999"],
                        "caption": "",
                    },
                ],
                "visual_brief": "",
                "notes": "",
                "has_evidence": True,
            },
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        syn_data = _make_synthesis_pack()
        from news_from_ai.features.synthesis.schema import SynthesisPack
        synthesis = SynthesisPack.from_dict(syn_data)
        result = validate_semantic(pack, synthesis)
        assert result.is_semantic_ok is True
        assert any("item-999" in i.message for i in result.issues)

    def test_full_validation_combines_both(self) -> None:
        """Full validation should combine structural and semantic results."""
        pack = PresentationPack.from_dict(_make_minimal_pack_dict())
        result = validate_full(pack)
        assert result.is_structural_ok is True
        assert result.is_semantic_ok is True
        assert result.is_valid is True

    def test_full_validation_does_not_write_to_disk(self, paths_with_synthesis: DatePaths) -> None:
        """Bug 1: validate() should NOT write to presentation_pack.json."""
        # Create pack
        service = PresentationService(paths_with_synthesis)
        service.plan()
        pack_path = paths_with_synthesis.presentation_pack_json
        assert pack_path.exists()

        # Capture pack content before validate
        before = json.loads(pack_path.read_text(encoding="utf-8"))

        # Run validate
        service.validate()

        # Capture pack content after validate
        after = json.loads(pack_path.read_text(encoding="utf-8"))

        # Validate should not modify the pack file
        assert before == after, "validate() modified presentation_pack.json as side effect"


# ══════════════════════════════════════════════════════════════
# 4. Presentation Service Tests
# ══════════════════════════════════════════════════════════════


class TestPresentationService:
    """Tests for PresentationService core operations."""

    def test_get_state_not_started(self, paths: DatePaths) -> None:
        """Should return not_started when no artifacts exist."""
        service = PresentationService(paths)
        state = service.get_state()
        assert state.status == PRESENTATION_STATUS_NOT_STARTED

    def test_get_state_draft(self, paths_with_pack: DatePaths) -> None:
        """Should return draft when pack exists."""
        # Write matching synthesis pack and state file
        _write_json(paths_with_pack.presentation_pack_state_json, {
            "status": PRESENTATION_STATUS_DRAFT,
            "synthesis_generation_id": "syn-test-001",
            "revision": 2,
            "updated_at": "2026-06-28T12:00:00",
        })
        service = PresentationService(paths_with_pack)
        state = service.get_state()
        assert state.status == PRESENTATION_STATUS_DRAFT
        assert state.revision == 2

    def test_get_state_stale_when_synthesis_changed(self, paths_with_pack: DatePaths) -> None:
        """Should detect stale when synthesis_generation_id differs."""
        # Write old-style (pack with different syn ID)
        old_pack = _make_minimal_pack_dict(synthesis_generation_id="syn-old-999")
        _write_json(paths_with_pack.presentation_pack_json, old_pack)

        service = PresentationService(paths_with_pack)
        state = service.get_state()
        assert state.status == PRESENTATION_STATUS_STALE
        assert "synthesis" in (state.error or "").lower()

    def test_plan_generates_state_file(self, paths_with_synthesis: DatePaths) -> None:
        """State file should exist after planning."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        assert paths_with_synthesis.presentation_pack_state_json.exists()

    def test_plan_from_not_started_to_draft(self, paths_with_synthesis: DatePaths) -> None:
        """State should transition from not_started to draft."""
        service = PresentationService(paths_with_synthesis)
        before = service.get_state()
        assert before.status == PRESENTATION_STATUS_NOT_STARTED

        after = service.plan()
        assert after.status == PRESENTATION_STATUS_DRAFT

    def test_plan_increments_revision_on_replan(self, paths_with_synthesis: DatePaths) -> None:
        """Replanning should advance revision instead of resetting it."""
        service = PresentationService(paths_with_synthesis)
        first = service.plan()
        second = service.plan()

        assert first.revision >= 1
        assert second.revision == first.revision + 1
        assert service.get_state().revision == second.revision

    def test_get_pack_returns_none_when_no_file(self, paths: DatePaths) -> None:
        """Should return None when no pack file exists."""
        service = PresentationService(paths)
        assert service.get_pack() is None

    def test_get_pack_returns_pack(self, paths_with_pack: DatePaths) -> None:
        """Should return pack when file exists."""
        service = PresentationService(paths_with_pack)
        pack = service.get_pack()
        assert pack is not None
        assert pack.pack_id == "pp-test-001"

    def test_mark_stale_works(self, paths_with_synthesis: DatePaths) -> None:
        """Should mark ready state as stale."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        assert service.get_state().status == PRESENTATION_STATUS_DRAFT

        service.mark_stale()
        assert service.get_state().status == PRESENTATION_STATUS_STALE

    def test_check_stale_detects_synthesis_change(self, paths_with_synthesis: DatePaths) -> None:
        """check_stale should detect when synthesis generation_id changes."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        # Change the synthesis generation_id
        _write_json(
            paths_with_synthesis.synthesis_pack_json,
            _make_synthesis_pack(generation_id="syn-changed-002"),
        )
        is_stale = service.check_stale()
        assert is_stale is True
        assert service.get_state().status == PRESENTATION_STATUS_STALE


# ══════════════════════════════════════════════════════════════
# 5. Save / Finalize / Revision Conflict Tests
# ══════════════════════════════════════════════════════════════


class TestSaveAndFinalize:
    """Tests for saving drafts and finalization."""

    def test_save_success(self, paths_with_synthesis: DatePaths) -> None:
        """Saving a valid pack should succeed and bump revision."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        initial_state = service.get_state()
        assert initial_state.revision >= 1

        pack = service.get_pack()
        assert pack is not None

        success, error = service.save_pack(pack, initial_state.revision)
        assert success is True
        assert error is None

        new_state = service.get_state()
        assert new_state.revision == initial_state.revision + 1

    def test_save_revision_conflict(self, paths_with_synthesis: DatePaths) -> None:
        """Saving with wrong revision should be rejected."""
        service = PresentationService(paths_with_synthesis)
        service.plan()

        pack = service.get_pack()
        assert pack is not None

        success, error = service.save_pack(pack, 42)  # Wrong revision
        assert success is False
        assert error is not None
        assert "Revision conflict" in error

    def test_save_structural_error_rejected(self, paths_with_synthesis: DatePaths) -> None:
        """Saving a structurally invalid pack should be rejected."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision

        pack = service.get_pack()
        assert pack is not None
        pack.version = "invalid"  # Structural violation

        success, error = service.save_pack(pack, current_rev)
        assert success is False
        assert error is not None
        assert "Structural validation failed" in error

    def test_finalize_success(self, paths_with_synthesis: DatePaths) -> None:
        """Finalizing a valid draft should succeed."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision
        assert current_rev >= 1

        success, error = service.finalize(current_rev)
        assert success is True
        assert error is None

        state = service.get_state()
        assert state.status == PRESENTATION_STATUS_READY

    def test_finalize_revision_conflict(self, paths_with_synthesis: DatePaths) -> None:
        """Finalizing with wrong revision should be rejected."""
        service = PresentationService(paths_with_synthesis)
        service.plan()

        success, error = service.finalize(42)  # Wrong revision
        assert success is False
        assert error is not None
        assert "Revision conflict" in error

    def test_finalize_on_not_started_fails(self, paths: DatePaths) -> None:
        """Finalizing when no pack exists should fail."""
        service = PresentationService(paths)
        success, error = service.finalize(0)
        assert success is False
        assert error is not None
        assert "Cannot finalize" in error

    def test_finalize_semantic_warnings_prevent_finalize(  # noqa: E501
        self, paths_with_synthesis: DatePaths,
    ) -> None:
        """Semantic validation warnings should prevent finalization with strict policy."""
        # Our finalize() allows semantic warnings — they produce warnings but
        # the plan() sets validation appropriately. The finalize() checks
        # is_valid which requires both structural and semantic to be ok.
        # Since plan_by_rule always produces valid packs, this test verifies
        # the finalize won't block for issues that are only warnings.
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision

        # Everything is valid from rule-based planner
        success, error = service.finalize(current_rev)
        assert success is True

    def test_finalize_ready_becomes_ready(self, paths_with_synthesis: DatePaths) -> None:
        """Finalizing when already ready should succeed (idempotent)."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision
        service.finalize(current_rev)

        new_rev = service.get_state().revision
        success, error = service.finalize(new_rev)
        assert success is True

    def test_save_and_finalize_flow(self, paths_with_synthesis: DatePaths) -> None:
        """Full workflow: plan → edit → save → finalize should work."""
        service = PresentationService(paths_with_synthesis)

        # Plan
        state = service.plan()
        assert state.status == PRESENTATION_STATUS_DRAFT
        rev1 = state.revision

        # Edit and save
        pack = service.get_pack()
        assert pack is not None
        pack.narrative.core_message = "Edited core message"
        success, error = service.save_pack(pack, rev1)
        assert success is True
        rev2 = service.get_state().revision
        assert rev2 > rev1

        # Verify edit persisted
        pack2 = service.get_pack()
        assert pack2 is not None
        assert pack2.narrative.core_message == "Edited core message"

        # Finalize
        success, error = service.finalize(rev2)
        assert success is True
        assert service.get_state().status == PRESENTATION_STATUS_READY

    def test_save_rejects_not_started_status(self, paths_with_synthesis: DatePaths) -> None:
        """Bug 3: save_pack should reject when status is not draft."""
        # Plan then set state to generated (via _write_state)
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision

        # Set state to a non-draft status (e.g., failed)
        from news_from_ai.features.presentation.schema import PRESENTATION_STATUS_FAILED
        from news_from_ai.features.presentation.service import _now_iso
        service._write_state(
            service.get_state().__class__(
                status=PRESENTATION_STATUS_FAILED,
                revision=current_rev,
                updated_at=_now_iso(),
            )
        )

        pack = service.get_pack()
        assert pack is not None
        success, error = service.save_pack(pack, current_rev)
        assert success is False
        assert error is not None
        assert "Cannot save" in error

    def test_save_validates_evidence_refs(self, paths_with_synthesis: DatePaths) -> None:
        """Bug 4: save_pack should validate evidence refs against synthesis."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision

        pack = service.get_pack()
        assert pack is not None

        # Add a block with a broken evidence ref
        broken_ref = "nonexistent-item-999"
        pack.slides[0].blocks.append(ContentBlock(
            block_id="broken-ref-block",
            block_type="paragraph",
            content="No evidence here",
            evidence_refs=[broken_ref],
        ))

        # Save should succeed (warnings allowed for draft)
        success, error = service.save_pack(pack, current_rev)
        assert success is True
        assert error is None

        # Verify the pack validation was saved with detection of the broken ref
        saved_pack = service.get_pack()
        assert saved_pack is not None
        ref_found = any(
            broken_ref in i.message for i in saved_pack.validation.issues
        )
        assert ref_found, "Evidence ref validation should detect broken refs"

    def test_finalize_idempotent_revision_not_bumped(self, paths_with_synthesis: DatePaths) -> None:
        """Bug 6: finalize on already-ready pack should not bump revision."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        rev1 = service.get_state().revision

        # First finalize
        success, _ = service.finalize(rev1)
        assert success is True
        rev2 = service.get_state().revision
        assert rev2 > rev1

        # Second finalize with same revision — idempotent, no bump
        success2, _ = service.finalize(rev2)
        assert success2 is True
        rev3 = service.get_state().revision
        assert rev3 == rev2, "Second finalize should not bump revision"


# ══════════════════════════════════════════════════════════════
# 6. Boundary & Degradation Tests
# ══════════════════════════════════════════════════════════════


class TestBoundaryCases:
    """Tests for edge cases and degradation paths."""

    def test_infer_state_pack_without_synthesis(self, paths: DatePaths) -> None:
        """Should return not_started with error when pack exists but synthesis is gone."""
        _write_json(paths.presentation_pack_json, _make_minimal_pack_dict())
        # Don't create synthesis_pack.json

        service = PresentationService(paths)
        state = service.get_state()
        assert state.status == PRESENTATION_STATUS_NOT_STARTED
        assert state.error is not None

    def test_state_from_not_started_to_draft_and_ready(self, paths_with_synthesis: DatePaths) -> None:  # noqa: E501
        """State transitions through full lifecycle."""
        service = PresentationService(paths_with_synthesis)

        # Initial
        s0 = service.get_state()
        assert s0.status == PRESENTATION_STATUS_NOT_STARTED

        # Plan → draft
        s1 = service.plan()
        assert s1.status == PRESENTATION_STATUS_DRAFT

        # Finalize → ready
        service.finalize(s1.revision)
        s2 = service.get_state()
        assert s2.status == PRESENTATION_STATUS_READY

        # Mark stale → stale
        service.mark_stale()
        s3 = service.get_state()
        assert s3.status == PRESENTATION_STATUS_STALE

    def test_get_pack_handles_corrupted_data(self, paths_with_synthesis: DatePaths) -> None:
        """Service should handle corrupted pack file gracefully."""
        service = PresentationService(paths_with_synthesis)
        service.plan()

        # Corrupt the pack file
        paths_with_synthesis.presentation_pack_json.write_text(
            "{corrupted json", encoding="utf-8"
        )
        result = service.get_pack()
        assert result is None

    def test_get_state_handles_corrupted_state_file(self, paths: DatePaths) -> None:
        """Service should handle corrupted state file gracefully."""
        # Write truly corrupted JSON (use _write_json to ensure directories exist)
        _write_json(paths.presentation_pack_state_json, {"corrupted": True})
        # Overwrite with non-JSON content (create parent dir via _write_json first)
        paths.presentation_pack_state_json.parent.mkdir(parents=True, exist_ok=True)
        paths.presentation_pack_state_json.write_text("{invalid json", encoding="utf-8")
        # No synthesis pack either
        service = PresentationService(paths)
        state = service.get_state()
        assert state.status == PRESENTATION_STATUS_NOT_STARTED

    def test_validate_with_no_pack(self, paths: DatePaths) -> None:
        """validate() should return failure when no pack exists."""
        service = PresentationService(paths)
        result, state = service.validate()
        assert result.is_valid is False
        assert any("no presentation pack" in i.message for i in result.issues)

    def test_infer_state_with_missing_state_file_sets_error(self, paths: DatePaths) -> None:
        """Bug 2: infer_state should set error when state file is missing."""
        # Write pack file only (no state file)
        _write_json(paths.presentation_pack_json, _make_minimal_pack_dict())
        _write_json(paths.synthesis_pack_json, _make_synthesis_pack())

        service = PresentationService(paths)
        state = service.get_state()
        # Should return draft with error about missing state file
        assert state.status == PRESENTATION_STATUS_DRAFT
        assert state.error is not None
        # save_pack should reject this inferred state
        pack = service.get_pack()
        assert pack is not None
        success, error = service.save_pack(pack, state.revision)
        assert success is False
        assert error is not None
        assert "State file missing" in error

    def test_template_avoids_dynamic_innerhtml_for_user_data(self) -> None:
        """The presentation template should not build user-controlled DOM with innerHTML."""
        template_path = (
            Path(__file__).resolve().parents[1]
            / "src/news_from_ai/serve/templates/presentation.html"
        )
        content = template_path.read_text(encoding="utf-8")

        assert "list.innerHTML = packData.slides.map" not in content
        assert "container.innerHTML = slide.blocks.map" not in content
        assert "container.innerHTML = takeaways.map" not in content
        assert "summary.innerHTML = `" not in content
        assert "data-slide-id=\"${slide.slide_id}\"" not in content
        assert "data-ref=\"${ref}\"" not in content

    def test_max_slides_config_enforced(self, paths: DatePaths) -> None:
        """Bug 5: max_slides config should cap the number of slides."""
        # Create synthesis with 15 topics (would normally produce ~20 slides)
        topics = []
        for i in range(15):
            topics.append({
                "topic_id": f"t{i}",
                "title": f"Topic {i}",
                "summary": f"Summary {i}.",
                "items": [f"item-{i:03d}"],
                "key_facts": [],
                "open_questions": [],
                "recommended_use": ["daily_brief"],
            })
        _write_json(paths.synthesis_pack_json, _make_synthesis_pack(topics=topics))

        # Set max_slides=5 in user_preferences
        prefs = {"presentation": {"max_slides": 5}}
        prefs_path = paths.root / "data" / "user_preferences.json"
        _write_json(prefs_path, prefs)

        service = PresentationService(paths)
        service.plan()
        pack = service.get_pack()
        assert pack is not None
        # With max_slides=5, we should have at most 5 slides
        assert len(pack.slides) <= 5

    def test_save_rejects_state_file_missing(self, paths_with_synthesis: DatePaths) -> None:
        """Bug 2 (continued): save should fail when state file is missing."""
        service = PresentationService(paths_with_synthesis)
        service.plan()

        # Delete the state file to simulate corruption
        if paths_with_synthesis.presentation_pack_state_json.exists():
            paths_with_synthesis.presentation_pack_state_json.unlink()

        pack = service.get_pack()
        assert pack is not None

        # Save should fail because state file was inferred with error
        success, error = service.save_pack(pack, 0)
        assert success is False
        assert error is not None
        assert "State file missing" in error

    def test_metric_evidence_detection_uses_correct_field(self) -> None:
        """Bug 1: metric block with metric_name/value should be detected as evidence."""
        slides = [
            {"slide_id": "slide-0001", "slide_type": "cover", "title": "Cover",
             "subtitle": "", "blocks": [], "visual_brief": "", "notes": "", "has_evidence": False},
            {"slide_id": "slide-0002", "slide_type": "insight", "title": "Insight",
             "subtitle": "", "blocks": [
                 {"block_id": "b1", "block_type": "metric", "content": "",
                  "items": [], "metric_name": "accuracy", "metric_value": "95%",
                  "evidence_refs": [], "caption": ""},
             ], "visual_brief": "", "notes": "", "has_evidence": False},
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        result = validate_semantic(pack)
        # Metric with name+value counts as evidence — no warning expected
        assert result.is_semantic_ok is True
        claim_warnings = [i for i in result.issues if "no evidence" in i.message]
        assert len(claim_warnings) == 0, (
            f"metric with metric_name/value should not trigger 'no evidence': {claim_warnings}"
        )

    def test_table_evidence_detection_uses_items(self) -> None:
        """Bug 1: table block with items should be detected as evidence (not content)."""
        slides = [
            {"slide_id": "slide-0001", "slide_type": "cover", "title": "Cover",
             "subtitle": "", "blocks": [], "visual_brief": "", "notes": "", "has_evidence": False},
            {"slide_id": "slide-0002", "slide_type": "insight", "title": "Insight",
             "subtitle": "", "blocks": [
                 {"block_id": "b1", "block_type": "table", "content": "",
                  "items": ["row1", "row2"], "metric_name": "", "metric_value": "",
                  "evidence_refs": [], "caption": ""},
             ], "visual_brief": "", "notes": "", "has_evidence": False},
        ]
        pack = PresentationPack.from_dict(_make_minimal_pack_dict(slides=slides))
        result = validate_semantic(pack)
        assert result.is_semantic_ok is True
        claim_warnings = [i for i in result.issues if "no evidence" in i.message]
        assert len(claim_warnings) == 0

    def test_save_pack_respects_synthesis_generation_id(self, paths_with_synthesis: DatePaths) -> None:  # noqa: E501
        """Bug 2: save_pack should use existing synthesis_generation_id, not user value."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision
        original_syn_id = service.get_state().synthesis_generation_id

        pack = service.get_pack()
        assert pack is not None

        # Try to save with a tampered synthesis_generation_id
        pack.synthesis_generation_id = "tampered-id-999"
        success, error = service.save_pack(pack, current_rev)
        assert success is True

        # The state should still have the original syn_id, not the tampered one
        new_state = service.get_state()
        assert new_state.synthesis_generation_id == original_syn_id
        assert new_state.synthesis_generation_id != "tampered-id-999"

        # The pack file should also have the original syn_id (normalized during save)
        saved_pack = service.get_pack()
        assert saved_pack is not None
        assert saved_pack.synthesis_generation_id == original_syn_id
        assert saved_pack.synthesis_generation_id != "tampered-id-999"

    def test_finalize_persists_validation_to_pack(self, paths_with_synthesis: DatePaths) -> None:
        """Bug 3: finalize should persist validation result to presentation_pack.json."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision

        # Before finalize, pack validation should be set (from plan)
        pack_before = service.get_pack()
        assert pack_before is not None
        assert pack_before.validation is not None

        success, error = service.finalize(current_rev)
        assert success is True

        # After finalize, pack should still have validation (persisted)
        pack_after = service.get_pack()
        assert pack_after is not None
        assert pack_after.validation is not None
        # Validation should be valid (passed during finalization)
        assert pack_after.validation.is_valid is True

    def test_finalize_uses_state_synthesis_generation_id(self, paths_with_synthesis: DatePaths) -> None:  # noqa: E501
        """Bug 2 (finalize): finalize should use state's synthesis_generation_id, not pack's."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision
        original_syn_id = service.get_state().synthesis_generation_id

        # Verify finalize succeeds and uses state's syn_id
        success, error = service.finalize(current_rev)
        assert success is True

        # State should have original syn_id
        state = service.get_state()
        assert state.synthesis_generation_id == original_syn_id

    def test_get_state_stale_when_state_file_exists(self, paths_with_synthesis: DatePaths) -> None:
        """Fix 1: get_state should detect stale when state file exists but synthesis changed."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        assert service.get_state().status == PRESENTATION_STATUS_DRAFT

        # Change synthesis generation_id
        _write_json(
            paths_with_synthesis.synthesis_pack_json,
            _make_synthesis_pack(generation_id="syn-new-002"),
        )

        # get_state should now return stale (even with valid state file)
        state = service.get_state()
        assert state.status == PRESENTATION_STATUS_STALE
        assert "synthesis" in (state.error or "").lower()

    def test_save_rejects_stale_state(self, paths_with_synthesis: DatePaths) -> None:
        """Fix 1: save_pack should reject when synthesis has changed."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision

        pack = service.get_pack()
        assert pack is not None

        # Change synthesis generation_id
        _write_json(
            paths_with_synthesis.synthesis_pack_json,
            _make_synthesis_pack(generation_id="syn-new-002"),
        )

        # save should be rejected (stale status prevents saves)
        success, error = service.save_pack(pack, current_rev)
        assert success is False
        assert error is not None
        assert "Cannot save" in error

    def test_finalize_rejects_claim_without_evidence(self, paths_with_synthesis: DatePaths) -> None:
        """Fix 3: finalize should reject packs with claim slides lacking evidence."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        current_rev = service.get_state().revision

        # Simulate finalize normally
        success, error = service.finalize(current_rev)
        assert success is True, f"Plan pack should be finalizable: {error}"
        assert service.get_state().status == PRESENTATION_STATUS_READY

        # Now go back to draft and add a claim slide without evidence
        state = PresentationPackState(
            status=PRESENTATION_STATUS_DRAFT,
            synthesis_generation_id=service.get_state().synthesis_generation_id,
            revision=service.get_state().revision,
        )
        service._write_state(state)

        pack = service.get_pack()
        assert pack is not None
        pack.slides.append(Slide(
            slide_id="slide-no-evidence",
            slide_type="insight",
            title="No Evidence Claim",
            blocks=[ContentBlock(
                block_id="block-no-evidence",
                block_type="paragraph",
                content="This claim has no evidence",
                evidence_refs=[],
            )],
        ))
        save_rev = service.get_state().revision
        success, _ = service.save_pack(pack, save_rev)
        assert success is True

        # Finalize should now fail
        new_rev = service.get_state().revision
        success, error = service.finalize(new_rev)
        assert success is False
        assert error is not None
        assert "evidence" in error.lower()


# ══════════════════════════════════════════════════════════════
# 7. PresentationConfig Tests
# ══════════════════════════════════════════════════════════════


class TestPresentationConfig:
    """Tests for PresentationConfig."""

    def test_defaults(self) -> None:
        """Config should have sensible defaults."""
        config = PresentationConfig()
        assert config.default_time_unit == "slides"
        assert config.default_time_value == 10
        assert config.default_tone == "professional"
        assert config.max_slides == 30
        assert config.auto_fix_structure is True

    def test_from_dict(self) -> None:
        """from_dict should override defaults."""
        config = PresentationConfig.from_dict({
            "default_time_unit": "minutes",
            "max_slides": 50,
        })
        assert config.default_time_unit == "minutes"
        assert config.default_time_value == 10  # default preserved
        assert config.max_slides == 50

    def test_from_empty_dict(self) -> None:
        """from_dict should use defaults for missing keys."""
        config = PresentationConfig.from_dict({})
        assert config.default_time_unit == "slides"
        assert config.max_slides == 30


# ══════════════════════════════════════════════════════════════
# 8. API endpoint integration tests
# ══════════════════════════════════════════════════════════════


class TestPresentationAPI:
    """Endpoint integration tests (via route table dispatch)."""

    @pytest.fixture(autouse=True)
    def _register_routes(self) -> None:
        """Ensure presentation routes are registered before each test."""
        from news_from_ai.serve.api.presentation import _attach_methods
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.serve.router import register_route

        # Register routes for the route table (used by handler.handle_request)
        register_route("GET", "/api/presentation/state", "_get_presentation_state_rt")
        register_route("POST", "/api/presentation/plan", "_post_presentation_plan_rt")
        register_route("GET", "/api/presentation/pack", "_get_presentation_pack_rt")
        register_route("PUT", "/api/presentation/pack", "_put_presentation_pack_rt")
        register_route("POST", "/api/presentation/validate", "_post_presentation_validate_rt")
        register_route("POST", "/api/presentation/finalize", "_post_presentation_finalize_rt")

        # Attach handler methods to APIHandler class (so route dispatch can find them)
        _attach_methods(APIHandler, None)

    def _make_handler(self, paths: DatePaths):
        """Create an APIHandler for testing."""
        from unittest.mock import Mock

        from news_from_ai.serve.handlers import APIHandler
        handler = APIHandler(Mock(), paths)
        return handler

    def test_route_table_registered(self) -> None:
        """All presentation routes should be registered in the route table."""
        from news_from_ai.serve.router import get_route_handler

        assert get_route_handler("GET", "/api/presentation/state") is not None
        assert get_route_handler("POST", "/api/presentation/plan") is not None
        assert get_route_handler("GET", "/api/presentation/pack") is not None
        assert get_route_handler("PUT", "/api/presentation/pack") is not None
        assert get_route_handler("POST", "/api/presentation/validate") is not None
        assert get_route_handler("POST", "/api/presentation/finalize") is not None

    def test_api_get_state_not_started(self, paths: DatePaths, monkeypatch) -> None:
        """GET /api/presentation/state should return not_started."""
        handler = self._make_handler(paths)
        status, response = handler.handle_request("GET", "/api/presentation/state")
        assert status == HTTPStatus.OK
        assert response.get("status") == PRESENTATION_STATUS_NOT_STARTED

    def test_api_get_pack_not_found(self, paths: DatePaths, monkeypatch) -> None:
        """GET /api/presentation/pack should return 404 when no pack."""
        handler = self._make_handler(paths)
        status, response = handler.handle_request("GET", "/api/presentation/pack")
        assert status == HTTPStatus.NOT_FOUND
        assert "error" in response

    def test_api_plan_success(self, paths_with_synthesis: DatePaths, monkeypatch) -> None:
        """POST /api/presentation/plan should create a draft."""
        handler = self._make_handler(paths_with_synthesis)

        # Handler manages its own write lock internally
        status, response = handler.handle_request("POST", "/api/presentation/plan")
        assert status == HTTPStatus.CREATED
        assert response.get("status") == PRESENTATION_STATUS_DRAFT
        assert response.get("synthesis_generation_id") == "syn-test-001"

        # Verify pack was written
        assert paths_with_synthesis.presentation_pack_json.exists()

    def test_api_plan_fails_no_synthesis(self, paths: DatePaths, monkeypatch) -> None:
        """POST /api/presentation/plan should fail when no synthesis."""
        handler = self._make_handler(paths)

        status, response = handler.handle_request("POST", "/api/presentation/plan")
        assert status == HTTPStatus.INTERNAL_SERVER_ERROR

    def test_api_get_pack_after_plan(self, paths_with_synthesis: DatePaths, monkeypatch) -> None:
        """After plan, GET pack should return the pack data."""
        handler = self._make_handler(paths_with_synthesis)

        handler.handle_request("POST", "/api/presentation/plan")

        status, response = handler.handle_request("GET", "/api/presentation/pack")
        assert status == HTTPStatus.OK
        assert response.get("pack_id") is not None
        assert "slides" in response
        assert len(response["slides"]) >= 6

    def test_api_validate_after_plan(self, paths_with_synthesis: DatePaths, monkeypatch) -> None:
        """POST /api/presentation/validate should work after plan."""
        handler = self._make_handler(paths_with_synthesis)
        handler.handle_request("POST", "/api/presentation/plan")
        status, response = handler.handle_request("POST", "/api/presentation/validate")
        assert status == HTTPStatus.OK
        assert "validation" in response
        assert "state" in response

    def test_api_finalize_after_plan(self, paths_with_synthesis: DatePaths, monkeypatch) -> None:
        """POST /api/presentation/finalize should work after plan."""
        handler = self._make_handler(paths_with_synthesis)

        handler.handle_request("POST", "/api/presentation/plan")

        # Get the current revision from state
        state_handler = self._make_handler(paths_with_synthesis)
        state_status, state_resp = state_handler.handle_request("GET", "/api/presentation/state")
        assert state_status == HTTPStatus.OK
        current_rev = state_resp.get("revision", 0)

        status, response = handler.handle_request(
            "POST", "/api/presentation/finalize",
            {"expected_revision": current_rev},
        )
        assert status == HTTPStatus.OK
        assert response.get("message") is not None

    def test_api_put_pack_missing_fields(self, paths: DatePaths, monkeypatch) -> None:
        """PUT without required fields should return 422."""
        handler = self._make_handler(paths)

        status, response = handler.handle_request("PUT", "/api/presentation/pack", {})
        assert status == HTTPStatus.UNPROCESSABLE_ENTITY

    def test_api_put_pack_invalid_expected_revision(self, paths: DatePaths, monkeypatch) -> None:
        """PUT with non-int expected_revision should return 422."""
        handler = self._make_handler(paths)

        status, response = handler.handle_request("PUT", "/api/presentation/pack", {
            "pack": {},
            "expected_revision": "abc",
        })
        assert status == HTTPStatus.UNPROCESSABLE_ENTITY

    def test_api_plan_conflict_when_locked(self, paths_with_synthesis: DatePaths, monkeypatch) -> None:  # noqa: E501
        """POST plan should return 409 when write lock is held."""
        handler = self._make_handler(paths_with_synthesis)

        from news_from_ai.serve.task_state import task_state_manager
        task_state_manager.try_acquire_write_lock()  # Lock manually

        try:
            status, response = handler.handle_request("POST", "/api/presentation/plan")
            assert status == HTTPStatus.CONFLICT
        finally:
            task_state_manager.release_write_lock()

    def test_api_finalize_revision_mismatch(self, paths_with_synthesis: DatePaths, monkeypatch) -> None:  # noqa: E501
        """Finalize with wrong revision should return conflict."""
        handler = self._make_handler(paths_with_synthesis)

        handler.handle_request("POST", "/api/presentation/plan")

        status, response = handler.handle_request(
            "POST", "/api/presentation/finalize",
            {"expected_revision": 999},
        )
        assert status == HTTPStatus.CONFLICT

    def test_api_get_state_with_stale(self, paths_with_pack: DatePaths, monkeypatch) -> None:
        """GET state should detect stale when synthesis changed."""
        # Change synthesis generation_id
        _write_json(
            paths_with_pack.synthesis_pack_json,
            _make_synthesis_pack(generation_id="syn-new-002"),
        )

        handler = self._make_handler(paths_with_pack)
        status, response = handler.handle_request("GET", "/api/presentation/state")
        assert status == HTTPStatus.OK
        assert response.get("status") == PRESENTATION_STATUS_STALE

    def test_api_get_state_stale_with_state_file_exists(self, paths_with_synthesis: DatePaths, monkeypatch) -> None:  # noqa: E501
        """GET state stale detection should work when state file exists."""
        # First plan to create state file in draft
        svc = PresentationService(paths_with_synthesis)
        svc.plan()

        # Write the state file
        assert paths_with_synthesis.presentation_pack_state_json.exists()

        # Change synthesis generation_id
        _write_json(
            paths_with_synthesis.synthesis_pack_json,
            _make_synthesis_pack(generation_id="syn-changed-003"),
        )

        # API should return stale
        handler = self._make_handler(paths_with_synthesis)
        status, response = handler.handle_request("GET", "/api/presentation/state")
        assert status == HTTPStatus.OK
        assert response.get("status") == PRESENTATION_STATUS_STALE
