"""Tests for v0.17 Presentation Quality Loop and Markdown Deck.

Covers:
- LLM planner enhancement with fallback
- Markdown Deck export
- Export API routes
- Frontend elements
"""
from __future__ import annotations

import json
import os
from http import HTTPStatus
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import pytest

from news_from_ai.features.presentation.schema import (
    PRESENTATION_STATUS_DRAFT,
    ContentBlock,
    Intent,
    Narrative,
    PresentationPack,
    Slide,
    Trace,
    ValidationResult,
)
from news_from_ai.features.presentation.service import (
    PresentationConfig,
    PresentationService,
    _build_pack_optimization_prompt,
    _llm_enhance_pack,
    _llm_is_available,
    _read_llm_config,
    export_markdown_deck,
    plan_by_rule,
)
from news_from_ai.features.synthesis.schema import (
    KeyFact,
    SourceSnapshot,
    SynthesisPack,
    SynthesisTopic,
)
from news_from_ai.storage.paths import DatePaths

# ─── Helpers ────────────────────────────────────────────────


def _make_date_paths(tmp_path: Path, date: str = "2026-06-29") -> DatePaths:
    """Create a DatePaths instance with a temp root."""
    return DatePaths(root=tmp_path, date=date)


def _write_json(path: Path, data: Any) -> None:
    """Write JSON data to a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _make_synthesis_pack(
    date: str = "2026-06-29",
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
        "created_at": "2026-06-29T10:00:00",
        "schema_version": "1.0",
        "source_snapshot": {
            "enabled_sources": ["techcrunch-ai", "reuters-ai"],
            "collected_at": "2026-06-29T09:00:00",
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


# ─── Test data for LLM mocking ──────────────────────────────

_MOCK_LLM_VALID_RESPONSE = {
    "choices": [{
        "message": {
            "content": json.dumps({
                "pack_id": "pp-mock-001",
                "version": "presentation_pack.v1",
                "synthesis_generation_id": "syn-test-001",
                "intent": {
                    "audience": "general", "goal": "inform",
                    "scene": "daily_briefing", "time_unit": "slides",
                    "time_value": 10, "tone": "professional",
                    "output_preference": "slides",
                },
                "narrative": {
                    "core_message": "Key AI developments this week",
                    "logical_order": "topic_based",
                    "expected_takeaways": ["GPT-5 capabilities", "EU regulation"],
                    "narrative_flow": "Start with model releases, then regulation",
                },
                "slides": [
                    {"slide_id": "slide-0001", "slide_type": "cover",
                     "title": "AI 资讯日报", "subtitle": "2026-06-29 · AI 资讯整合",
                     "blocks": [{"block_id": "slide-0001-block-0001",
                                 "block_type": "paragraph",
                                 "content": "2 个主题，3 个关键事实",
                                 "items": [], "metric_name": "", "metric_value": "",
                                 "evidence_refs": [], "caption": ""}],
                     "visual_brief": "Title slide with date and topic count",
                     "notes": "", "has_evidence": False},
                    {"slide_id": "slide-0002", "slide_type": "agenda",
                     "title": "今日议程", "subtitle": "",
                     "blocks": [{"block_id": "slide-0002-block-0001",
                                 "block_type": "bullets", "content": "",
                                 "items": ["AI Model Releases", "AI Regulation"],
                                 "metric_name": "", "metric_value": "",
                                 "evidence_refs": ["item-001", "item-002", "item-003"],
                                 "caption": ""}],
                     "visual_brief": "Table of contents / agenda",
                     "notes": "", "has_evidence": False},
                    {"slide_id": "slide-0003", "slide_type": "overview",
                     "title": "主题概览", "subtitle": "共 2 个主题",
                     "blocks": [{"block_id": "slide-0003-block-0001",
                                 "block_type": "bullets", "content": "",
                                 "items": ["AI Model Releases", "AI Regulation"],
                                 "metric_name": "", "metric_value": "",
                                 "evidence_refs": [], "caption": ""}],
                     "visual_brief": "Overview of all topics",
                     "notes": "", "has_evidence": False},
                    {"slide_id": "slide-0004", "slide_type": "insight",
                     "title": "AI Model Releases", "subtitle": "",
                     "blocks": [{"block_id": "slide-0004-block-0001",
                                 "block_type": "paragraph",
                                 "content": "Major AI model releases this week.",
                                 "items": [], "metric_name": "", "metric_value": "",
                                 "evidence_refs": ["item-001", "item-002"], "caption": ""},
                                {"block_id": "slide-0004-block-0002",
                                 "block_type": "bullets",
                                 "content": "GPT-5 released with multimodal capabilities.",
                                 "items": ["GPT-5 released with multimodal capabilities."],
                                 "metric_name": "", "metric_value": "",
                                 "evidence_refs": ["item-001"], "caption": ""},
                                {"block_id": "slide-0004-block-0003",
                                 "block_type": "bullets",
                                 "content": "Claude 4 focuses on safety improvements.",
                                 "items": ["Claude 4 focuses on safety improvements."],
                                 "metric_name": "", "metric_value": "",
                                 "evidence_refs": ["item-002"], "caption": ""},
                                {"block_id": "slide-0004-block-0004",
                                 "block_type": "quote",
                                 "content": "Will open-source models catch up?",
                                 "items": [], "metric_name": "", "metric_value": "",
                                 "evidence_refs": [], "caption": ""}],
                     "visual_brief": "Data visualization or key metrics for AI Model Releases",
                     "notes": "", "has_evidence": True},
                    {"slide_id": "slide-0005", "slide_type": "insight",
                     "title": "AI Regulation", "subtitle": "",
                     "blocks": [{"block_id": "slide-0005-block-0001",
                                 "block_type": "paragraph",
                                 "content": "EU advances AI regulation framework.",
                                 "items": [], "metric_name": "", "metric_value": "",
                                 "evidence_refs": ["item-003"], "caption": ""},
                                {"block_id": "slide-0005-block-0002",
                                 "block_type": "bullets",
                                 "content": "EU AI Act enters final phase.",
                                 "items": ["EU AI Act enters final phase."],
                                 "metric_name": "", "metric_value": "",
                                 "evidence_refs": ["item-003"], "caption": ""}],
                     "visual_brief": "Data visualization or key metrics for AI Regulation",
                     "notes": "", "has_evidence": True},
                    {"slide_id": "slide-0006", "slide_type": "impact",
                     "title": "影响与机会", "subtitle": "",
                     "blocks": [{"block_id": "slide-0006-block-0001",
                                 "block_type": "paragraph",
                                 "content": "AI 产业加速发展，影响深远。",
                                 "items": [], "metric_name": "", "metric_value": "",
                                 "evidence_refs": ["item-001", "item-002", "item-003"],
                                 "caption": ""}],
                     "visual_brief": "Trend arrows or impact matrix",
                     "notes": "", "has_evidence": False},
                    {"slide_id": "slide-0007", "slide_type": "recommendation",
                     "title": "建议与结论", "subtitle": "",
                     "blocks": [{"block_id": "slide-0007-block-0001",
                                 "block_type": "paragraph",
                                 "content": "建议重点关注上述话题，深入讨论。",
                                 "items": [], "metric_name": "", "metric_value": "",
                                 "evidence_refs": ["item-001", "item-002", "item-003"],
                                 "caption": ""}],
                     "visual_brief": "Action items or next steps",
                     "notes": "", "has_evidence": False},
                ],
            })
        }
    }]
}

_MOCK_LLM_INVALID_JSON_RESPONSE = {
    "choices": [{
        "message": {
            "content": "This is not JSON at all"
        }
    }]
}

_MOCK_LLM_MISSING_REQUIRED_RESPONSE = {
    "choices": [{
        "message": {
            "content": json.dumps({"pack_id": "", "slides": []})
        }
    }]
}


# ══════════════════════════════════════════════════════════════
# 1. PresentationConfig Tests (v0.17 additions)
# ══════════════════════════════════════════════════════════════


class TestPresentationConfigV017:
    """Tests for v0.17 PresentationConfig additions."""

    def test_planner_mode_defaults_to_auto(self) -> None:
        """planner_mode should default to 'auto'."""
        config = PresentationConfig()
        assert config.planner_mode == "auto"

    def test_planner_mode_from_dict(self) -> None:
        """from_dict should accept planner_mode."""
        config = PresentationConfig.from_dict({"planner_mode": "rule"})
        assert config.planner_mode == "rule"

    def test_planner_mode_invalid_fallback_to_auto(self) -> None:
        """Invalid planner_mode values should fall back to 'auto'."""
        config = PresentationConfig.from_dict({"planner_mode": "invalid_value"})
        assert config.planner_mode == "auto"

    def test_planner_mode_roundtrip(self) -> None:
        """planner_mode should survive from_dict roundtrip with other keys."""
        config = PresentationConfig.from_dict({
            "planner_mode": "rule",
            "default_tone": "casual",
            "max_slides": 15,
        })
        assert config.planner_mode == "rule"
        assert config.default_tone == "casual"
        assert config.max_slides == 15


# ══════════════════════════════════════════════════════════════
# 2. LLM Enhancement Tests
# ══════════════════════════════════════════════════════════════


class TestLLMConfig:
    """Tests for LLM config reading."""

    def test_read_llm_config_no_config_yaml(self, tmp_path: Path) -> None:
        """_read_llm_config should return empty dict when no config.yaml."""
        orig_cwd = Path.cwd()
        try:
            os.chdir(tmp_path)
            config = _read_llm_config()
            assert isinstance(config, dict)
            # May be empty if no config.yaml exists
        finally:
            os.chdir(orig_cwd)

    @patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test-key"}, clear=False)
    def test_llm_is_available_with_key(self) -> None:
        """_llm_is_available should return True when key and base_url present."""
        config = {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "NEWS_FROM_AI_LLM_API_KEY",
        }
        assert _llm_is_available(config) is True

    def test_llm_is_available_no_key(self) -> None:
        """_llm_is_available should return False without API key."""
        config = {
            "base_url": "https://api.example.com/v1",
            "model": "test-model",
            "api_key_env": "NONEXISTENT_KEY",
        }
        assert _llm_is_available(config) is False

    def test_llm_is_available_no_base_url(self) -> None:
        """_llm_is_available should return False without base_url."""
        config = {
            "base_url": "",
            "model": "test-model",
            "api_key_env": "NEWS_FROM_AI_LLM_API_KEY",
        }
        assert _llm_is_available(config) is False

    def test_build_pack_optimization_prompt(self, paths_with_synthesis: DatePaths) -> None:
        """_build_pack_optimization_prompt should produce a valid prompt."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        pack = service.get_pack()
        assert pack is not None

        synthesis = SynthesisPack.from_dict(_make_synthesis_pack())
        prompt = _build_pack_optimization_prompt(pack, synthesis)
        assert "presentation design expert" in prompt.lower()
        # The prompt should contain the pack's actual data
        assert pack.pack_id in prompt
        assert "AI Model Releases" in prompt


class TestLLMEnhancement:
    """Tests for LLM enhancement with mocked HTTP calls."""

    def _create_synthesis(self) -> SynthesisPack:
        """Create a SynthesisPack for testing."""
        return SynthesisPack(
            date="2026-06-29",
            generation_id="syn-test-001",
            selection_generation_id="sel-test-001",
            created_at="2026-06-29T10:00:00",
            source_snapshot=SourceSnapshot(
                enabled_sources=["techcrunch-ai", "reuters-ai"],
                collected_at="2026-06-29T09:00:00",
            ),
            summary={"topic_count": 2, "item_count": 3, "fact_count": 3,
                     "open_question_count": 1},
            topics=[
                SynthesisTopic(
                    topic_id="ai-1", title="AI Model Releases",
                    summary="Major AI model releases this week.",
                    items=["item-001", "item-002"],
                    key_facts=[
                        KeyFact(fact_id="fact-0001", fact="GPT-5 released.",
                                source_item_id="item-001",
                                source_url="https://example.com/1"),
                        KeyFact(fact_id="fact-0002", fact="Claude 4 focuses on safety.",
                                source_item_id="item-002",
                                source_url="https://example.com/2"),
                    ],
                    open_questions=["Will open-source catch up?"],
                ),
                SynthesisTopic(
                    topic_id="policy-1", title="AI Regulation",
                    summary="EU advances AI regulation.",
                    items=["item-003"],
                    key_facts=[
                        KeyFact(fact_id="fact-0003", fact="EU AI Act enters final phase.",
                                source_item_id="item-003",
                                source_url="https://example.com/3"),
                    ],
                ),
            ],
        )

    def _create_rule_pack(self) -> PresentationPack:
        """Create a rule-based pack for LLM enhancement tests."""
        synthesis = self._create_synthesis()
        return plan_by_rule(synthesis)

    @patch("requests.post")
    @patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test-key"}, clear=False)
    def test_llm_enhance_success(self, mock_post: Mock) -> None:
        """LLM enhancement should succeed and return enhanced pack."""
        mock_post.return_value = Mock(
            status_code=200,
            json=lambda: _MOCK_LLM_VALID_RESPONSE,
            raise_for_status=lambda: None,
        )

        pack = self._create_rule_pack()
        synthesis = self._create_synthesis()
        enhanced, errors = _llm_enhance_pack(pack, synthesis)

        assert enhanced is not None
        assert len(errors) == 0
        assert enhanced.narrative.core_message == "Key AI developments this week"
        assert len(enhanced.narrative.expected_takeaways) == 2
        assert enhanced.pack_id == pack.pack_id  # Authoritative field preserved
        assert enhanced.synthesis_generation_id == pack.synthesis_generation_id
        assert len(enhanced.slides) == len(pack.slides)

    @patch("requests.post")
    @patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test-key"}, clear=False)
    def test_llm_enhance_fallback_on_invalid_json(self, mock_post: Mock) -> None:
        """LLM enhancement should fall back when response is not valid JSON."""
        mock_post.return_value = Mock(
            status_code=200,
            json=lambda: _MOCK_LLM_INVALID_JSON_RESPONSE,
            raise_for_status=lambda: None,
        )

        pack = self._create_rule_pack()
        synthesis = self._create_synthesis()
        enhanced, errors = _llm_enhance_pack(pack, synthesis)

        assert enhanced is None
        assert len(errors) > 0
        assert any("JSON" in e for e in errors)

    @patch("requests.post")
    @patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test-key"}, clear=False)
    def test_llm_enhance_fallback_on_missing_fields(self, mock_post: Mock) -> None:
        """LLM enhancement should fall back when response has missing required fields."""
        mock_post.return_value = Mock(
            status_code=200,
            json=lambda: _MOCK_LLM_MISSING_REQUIRED_RESPONSE,
            raise_for_status=lambda: None,
        )

        pack = self._create_rule_pack()
        synthesis = self._create_synthesis()
        enhanced, errors = _llm_enhance_pack(pack, synthesis)

        assert enhanced is None
        assert len(errors) > 0

    @patch("requests.post")
    @patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test-key"}, clear=False)
    def test_llm_cannot_modify_authoritative_fields(self, mock_post: Mock) -> None:
        """LLM enhancement cannot modify pack_id, version, synthesis_generation_id."""
        # LLM returns different values for authoritative fields
        tampered_response = json.loads(json.dumps(_MOCK_LLM_VALID_RESPONSE))
        llm_content = json.loads(tampered_response["choices"][0]["message"]["content"])
        llm_content["pack_id"] = "pp-tampered-999"
        llm_content["version"] = "hacked-v2"
        llm_content["synthesis_generation_id"] = "syn-tampered-999"
        tampered_response["choices"][0]["message"]["content"] = json.dumps(llm_content)

        mock_post.return_value = Mock(
            status_code=200,
            json=lambda: tampered_response,
            raise_for_status=lambda: None,
        )

        pack = self._create_rule_pack()
        original_pack_id = pack.pack_id
        original_syn_id = pack.synthesis_generation_id
        synthesis = self._create_synthesis()

        enhanced, errors = _llm_enhance_pack(pack, synthesis)
        assert enhanced is not None
        assert enhanced.pack_id == original_pack_id
        assert enhanced.version == "presentation_pack.v1"
        assert enhanced.synthesis_generation_id == original_syn_id

    @patch("requests.post")
    @patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test-key"}, clear=False)
    def test_llm_cannot_modify_evidence_refs(self, mock_post: Mock) -> None:
        """LLM enhancement cannot modify evidence_refs."""
        # LLM adds a fake evidence ref
        tampered_response = json.loads(json.dumps(_MOCK_LLM_VALID_RESPONSE))
        llm_content = json.loads(tampered_response["choices"][0]["message"]["content"])
        # The mock response has one block in slide-0001 with evidence_refs=[]
        # and slide-0002 block with evidence_refs
        llm_content["slides"][0]["blocks"][0]["evidence_refs"] = ["fake-evidence-999"]
        tampered_response["choices"][0]["message"]["content"] = json.dumps(llm_content)

        mock_post.return_value = Mock(
            status_code=200,
            json=lambda: tampered_response,
            raise_for_status=lambda: None,
        )

        pack = self._create_rule_pack()
        # Save original evidence refs
        original_refs = {}
        for s in pack.slides:
            for b in s.blocks:
                original_refs[b.block_id] = list(b.evidence_refs)

        synthesis = self._create_synthesis()
        enhanced, errors = _llm_enhance_pack(pack, synthesis)

        assert enhanced is not None
        # Evidence refs should be restored to original values
        for s_idx, slide in enumerate(enhanced.slides):
            for b_idx, block in enumerate(slide.blocks):
                if s_idx < len(pack.slides) and b_idx < len(pack.slides[s_idx].blocks):
                    expected = original_refs.get(block.block_id, [])
                    assert block.evidence_refs == expected, (
                        f"evidence_refs for {block.block_id} changed from {expected} "
                        f"to {block.evidence_refs}"
                    )

    @patch("requests.post")
    def test_llm_enhance_missing_key_fallback(self, mock_post: Mock) -> None:
        """LLM enhancement should fall back when no API key is set."""
        # Ensure no API key is available
        with patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": ""}, clear=False):
            pack = self._create_rule_pack()
            synthesis = self._create_synthesis()
            enhanced, errors = _llm_enhance_pack(pack, synthesis)

        assert enhanced is None
        assert len(errors) > 0
        assert any("not configured" in e.lower() or "key" in e.lower()
                   for e in errors)

    @patch("requests.post")
    @patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test-key"}, clear=False)
    def test_llm_enhance_timeout_fallback(self, mock_post: Mock) -> None:
        """LLM enhancement should fall back on timeout."""
        from requests.exceptions import Timeout

        mock_post.side_effect = Timeout("Connection timed out")

        pack = self._create_rule_pack()
        synthesis = self._create_synthesis()
        enhanced, errors = _llm_enhance_pack(pack, synthesis)

        assert enhanced is None
        assert len(errors) > 0
        assert any("timed out" in e.lower() for e in errors)

    @patch("requests.post")
    @patch.dict(os.environ, {"NEWS_FROM_AI_LLM_API_KEY": "test-key"}, clear=False)
    def test_llm_enhance_http_error_fallback(self, mock_post: Mock) -> None:
        """LLM enhancement should fall back on HTTP error."""
        from requests.exceptions import HTTPError

        mock_response = Mock(status_code=500)
        mock_response.raise_for_status.side_effect = HTTPError("500 Server Error")
        mock_post.return_value = mock_response

        pack = self._create_rule_pack()
        synthesis = self._create_synthesis()
        enhanced, errors = _llm_enhance_pack(pack, synthesis)

        assert enhanced is None
        assert len(errors) > 0


# ══════════════════════════════════════════════════════════════
# 3. Plan Method Tests (mode parameter)
# ══════════════════════════════════════════════════════════════


class TestPlanWithMode:
    """Tests for plan() with mode parameter."""

    def test_plan_rule_mode_trace(self, paths_with_synthesis: DatePaths) -> None:
        """plan(mode='rule') should produce rule trace."""
        service = PresentationService(paths_with_synthesis)
        service.plan(mode="rule")
        pack = service.get_pack()
        assert pack is not None
        assert pack.trace.method == "rule"
        assert pack.trace.llm_attempted is False

    @patch("news_from_ai.features.presentation.service._read_llm_config",
           return_value={})
    def test_plan_auto_mode_no_llm_trace(self, mock_read_llm: Mock,
                                          paths_with_synthesis: DatePaths) -> None:
        """plan(mode='auto') without LLM should produce rule trace."""
        service = PresentationService(paths_with_synthesis)
        service.plan(mode="auto")
        pack = service.get_pack()
        assert pack is not None
        assert pack.trace.method == "rule"

    def test_plan_revision_increments(self, paths_with_synthesis: DatePaths) -> None:
        """plan with mode should still increment revision."""
        service = PresentationService(paths_with_synthesis)
        s1 = service.plan(mode="rule")
        assert s1.revision >= 1

        s2 = service.plan(mode="rule")
        assert s2.revision == s1.revision + 1


# ══════════════════════════════════════════════════════════════
# 4. Markdown Deck Export Tests
# ══════════════════════════════════════════════════════════════


class TestMarkdownExport:
    """Tests for export_markdown_deck function."""

    def _create_test_pack(self) -> PresentationPack:
        """Create a test pack with all block types."""
        cover = Slide(
            slide_id="slide-0001", slide_type="cover",
            title="AI 资讯日报", subtitle="2026-06-29",
            blocks=[
                ContentBlock(block_id="slide-0001-block-0001", block_type="paragraph",
                             content="2 个主题，3 个关键事实",
                             evidence_refs=[]),
            ],
            visual_brief="Title slide with date",
            notes="开场介绍", has_evidence=False,
        )

        agenda = Slide(
            slide_id="slide-0002", slide_type="agenda",
            title="今日议程", subtitle="",
            blocks=[
                ContentBlock(block_id="slide-0002-block-0001", block_type="bullets",
                             content="", items=["AI Model Releases", "AI Regulation"],
                             evidence_refs=["item-001", "item-002"]),
            ],
            visual_brief="Agenda", notes="", has_evidence=False,
        )

        insight = Slide(
            slide_id="slide-0003", slide_type="insight",
            title="AI Model Releases", subtitle="本周重大发布",
            blocks=[
                ContentBlock(block_id="slide-0003-block-0001", block_type="paragraph",
                             content="本周有多项重大 AI 模型发布。",
                             evidence_refs=["item-001"]),
                ContentBlock(block_id="slide-0003-block-0002", block_type="bullets",
                             content="", items=["GPT-5 发布", "Claude 4 发布"],
                             evidence_refs=[]),
                ContentBlock(block_id="slide-0003-block-0003", block_type="quote",
                             content="Will open-source catch up?",
                             evidence_refs=[]),
                ContentBlock(block_id="slide-0003-block-0004", block_type="metric",
                             content="", metric_name="准确率", metric_value="95%",
                             evidence_refs=[]),
                ContentBlock(block_id="slide-0003-block-0005", block_type="table",
                             content="", items=["模型", "发布商", "日期"],
                             evidence_refs=[]),
            ],
            visual_brief="Model comparison chart",
            notes="强调 GPT-5 的多模态能力", has_evidence=True,
        )

        impact = Slide(
            slide_id="slide-0004", slide_type="impact",
            title="影响与机会", subtitle="",
            blocks=[
                ContentBlock(block_id="slide-0004-block-0001", block_type="paragraph",
                             content="AI 产业加速发展。",
                             evidence_refs=["item-001", "item-002"]),
            ],
            visual_brief="Trend arrows", notes="需要补充具体影响分析",
            has_evidence=False,
        )

        return PresentationPack(
            pack_id="pp-test-export",
            synthesis_generation_id="syn-test-001",
            intent=Intent(),
            narrative=Narrative(core_message="Key insights"),
            slides=[cover, agenda, insight, impact],
            validation=ValidationResult(is_valid=True),
            trace=Trace(method="rule"),
        )

    def test_export_has_marp_frontmatter(self) -> None:
        """Exported markdown should start with Marp frontmatter."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert md.startswith("---")
        assert "marp: true" in md
        assert "theme: uncover" in md

    def test_export_has_slide_separators(self) -> None:
        """Exported markdown should use --- for slide separators."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert md.count("---") >= 4  # frontmatter + 3 separators for 4 slides

    def test_export_includes_slide_titles(self) -> None:
        """Exported markdown should include slide titles."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "# AI 资讯日报" in md
        assert "# 今日议程" in md
        assert "# AI Model Releases" in md
        assert "# 影响与机会" in md
        assert "## 2026-06-29" in md  # subtitle
        assert "## 本周重大发布" in md  # subtitle

    def test_export_includes_paragraph_blocks(self) -> None:
        """Paragraph blocks should be rendered as text."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "2 个主题，3 个关键事实" in md
        assert "本周有多项重大 AI 模型发布。" in md

    def test_export_includes_bullet_blocks(self) -> None:
        """Bullet blocks should be rendered as markdown lists."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "- AI Model Releases" in md
        assert "- AI Regulation" in md
        assert "- GPT-5 发布" in md
        assert "- Claude 4 发布" in md

    def test_export_includes_quote_blocks(self) -> None:
        """Quote blocks should be rendered as blockquotes."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "> Will open-source catch up?" in md

    def test_export_includes_metric_blocks(self) -> None:
        """Metric blocks should be rendered as table rows."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "| 准确率 | 95% |" in md

    def test_export_includes_table_blocks(self) -> None:
        """Table blocks should be rendered as markdown tables."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "| 模型 | 发布商 | 日期 |" in md

    def test_export_includes_visual_brief(self) -> None:
        """Visual brief should be rendered as HTML comments."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "<!-- visual_brief: Title slide with date" in md
        assert "<!-- visual_brief: Model comparison chart" in md

    def test_export_includes_speaker_notes(self) -> None:
        """Speaker notes should be rendered as presenter-notes."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "presenter-notes: 开场介绍" in md
        assert "presenter-notes: 强调 GPT-5 的多模态能力" in md

    def test_export_includes_evidence_refs(self) -> None:
        """Evidence references should be rendered as HTML comments."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "<!-- evidence: `item-001`, `item-002` -->" in md
        assert "<!-- evidence: `item-001` -->" in md

    def test_export_includes_slide_type_comment(self) -> None:
        """Slide type should be rendered as HTML comment."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "<!-- slide_type: cover -->" in md
        assert "<!-- slide_type: insight -->" in md

    def test_export_has_evidence_indicator_comment(self) -> None:
        """has_evidence=True slides should have evidence comment."""
        pack = self._create_test_pack()
        md = export_markdown_deck(pack)
        assert "<!-- has_evidence: true -->" in md

    def test_export_empty_fields(self) -> None:
        """Empty optional fields should not break export."""
        pack = self._create_test_pack()
        # Clear some fields to test edge cases
        pack.slides[0].blocks[0].content = ""
        pack.slides[0].notes = ""
        pack.slides[0].visual_brief = ""

        md = export_markdown_deck(pack)
        # Should still produce valid output without errors
        assert md
        assert "marp: true" in md

    def test_export_special_characters(self) -> None:
        """Special characters in content should be preserved."""
        pack = self._create_test_pack()
        # Add a block with special chars
        pack.slides[0].blocks[0].content = "测试 <test> & \"quote\" 'single'"
        md = export_markdown_deck(pack)
        assert "测试" in md
        assert "<test>" in md
        assert "&" in md
        assert "\"" in md


# ══════════════════════════════════════════════════════════════
# 5. Markdown Export Service Tests
# ══════════════════════════════════════════════════════════════


class TestPresentationServiceExport:
    """Tests for PresentationService.export_markdown()."""

    def test_export_not_ready_fails(self, paths_with_synthesis: DatePaths) -> None:
        """Export should fail when status is not 'ready'."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        success, result = service.export_markdown(1)
        assert success is False
        assert "Cannot export" in result

    def test_export_ready_succeeds(self, paths_with_synthesis: DatePaths) -> None:
        """Export should succeed when status is 'ready'."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        rev = service.get_state().revision
        service.finalize(rev)
        ready_rev = service.get_state().revision

        success, result = service.export_markdown(ready_rev)
        assert success is True
        assert isinstance(result, dict)
        assert "file_name" in result
        assert "pack_id" in result
        assert "revision" in result
        assert "markdown" in result
        assert "presentation_deck.r" in result["file_name"]
        assert result["revision"] == ready_rev
        assert "marp: true" in result["markdown"]

    def test_export_writes_file(self, paths_with_synthesis: DatePaths) -> None:
        """Export should write the markdown file to disk."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        rev = service.get_state().revision
        service.finalize(rev)
        ready_rev = service.get_state().revision

        success, result = service.export_markdown(ready_rev)
        assert success is True

        # File should exist
        assert paths_with_synthesis.presentation_deck_md.exists()
        content = paths_with_synthesis.presentation_deck_md.read_text(encoding="utf-8")
        assert "marp: true" in content

    def test_export_revision_conflict(self, paths_with_synthesis: DatePaths) -> None:
        """Export with wrong revision should be rejected."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        rev = service.get_state().revision
        service.finalize(rev)

        success, result = service.export_markdown(42)  # Wrong revision
        assert success is False
        assert "Revision conflict" in result

    def test_export_stale_synthesis(self, paths_with_synthesis: DatePaths) -> None:
        """Export should fail when synthesis is stale."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        rev = service.get_state().revision
        service.finalize(rev)
        ready_rev = service.get_state().revision

        # Change synthesis generation_id
        _write_json(
            paths_with_synthesis.synthesis_pack_json,
            _make_synthesis_pack(generation_id="syn-changed-999"),
        )

        success, result = service.export_markdown(ready_rev)
        assert success is False
        # get_state() detects stale automatically; export should reject stale status
        assert "Cannot export" in result
        assert "stale" in result.lower()

    def test_export_no_pack(self, paths: DatePaths) -> None:
        """Export should fail when no pack exists."""
        service = PresentationService(paths)
        success, result = service.export_markdown(0)
        assert success is False

    def test_export_does_not_return_absolute_path(self, paths_with_synthesis: DatePaths) -> None:
        """Export result should not contain absolute paths."""
        service = PresentationService(paths_with_synthesis)
        service.plan()
        rev = service.get_state().revision
        service.finalize(rev)
        ready_rev = service.get_state().revision

        success, result = service.export_markdown(ready_rev)
        assert success is True
        assert isinstance(result, dict)
        # Should not contain any absolute path
        result_str = json.dumps(result)
        assert "/tmp" not in result_str
        assert "/Users" not in result_str
        assert str(paths_with_synthesis.root) not in result_str


# ══════════════════════════════════════════════════════════════
# 6. Export API Tests
# ══════════════════════════════════════════════════════════════


class TestExportAPI:
    """Tests for the export Markdown API route."""

    @pytest.fixture(autouse=True)
    def _register_routes(self) -> None:
        """Ensure routes are registered before each test."""
        from news_from_ai.serve.api.presentation import _attach_methods
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.serve.router import register_route

        register_route("GET", "/api/presentation/state", "_get_presentation_state_rt")
        register_route("POST", "/api/presentation/plan", "_post_presentation_plan_rt")
        register_route("GET", "/api/presentation/pack", "_get_presentation_pack_rt")
        register_route("PUT", "/api/presentation/pack", "_put_presentation_pack_rt")
        register_route("POST", "/api/presentation/validate",
                       "_post_presentation_validate_rt")
        register_route("POST", "/api/presentation/finalize",
                       "_post_presentation_finalize_rt")
        register_route("POST", "/api/presentation/export/markdown",
                       "_post_presentation_export_markdown_rt")

        _attach_methods(APIHandler, None)

    def _make_handler(self, paths: DatePaths):
        """Create an APIHandler for testing."""
        from unittest.mock import Mock

        from news_from_ai.serve.handlers import APIHandler
        handler = APIHandler(Mock(), paths)
        return handler

    def test_route_table_registered(self) -> None:
        """Export route should be registered in the route table."""
        from news_from_ai.serve.router import get_route_handler

        handler = get_route_handler(
            "POST", "/api/presentation/export/markdown"
        )
        assert handler is not None
        assert handler == "_post_presentation_export_markdown_rt"

    def test_export_endpoint_not_ready(self, paths_with_synthesis: DatePaths) -> None:
        """Export should return 422 when status is not ready."""
        handler = self._make_handler(paths_with_synthesis)
        handler.handle_request("POST", "/api/presentation/plan")

        status, response = handler.handle_request(
            "POST", "/api/presentation/export/markdown",
            {"expected_revision": 1},
        )
        assert status == HTTPStatus.UNPROCESSABLE_ENTITY
        assert "Cannot export" in response.get("error", "")

    def test_export_endpoint_success(self, paths_with_synthesis: DatePaths) -> None:
        """Export should return 200 with markdown when ready."""
        handler = self._make_handler(paths_with_synthesis)
        handler.handle_request("POST", "/api/presentation/plan")

        # Get current revision and finalize
        state_handler = self._make_handler(paths_with_synthesis)
        state_status, state_resp = state_handler.handle_request(
            "GET", "/api/presentation/state"
        )
        assert state_status == HTTPStatus.OK
        current_rev = state_resp.get("revision", 0)

        handler.handle_request(
            "POST", "/api/presentation/finalize",
            {"expected_revision": current_rev},
        )

        # Now export should succeed
        ready_state_handler = self._make_handler(paths_with_synthesis)
        _, ready_state = ready_state_handler.handle_request(
            "GET", "/api/presentation/state"
        )
        ready_rev = ready_state.get("revision", 0)

        status, response = handler.handle_request(
            "POST", "/api/presentation/export/markdown",
            {"expected_revision": ready_rev},
        )
        assert status == HTTPStatus.OK
        assert "file_name" in response
        assert "markdown" in response
        assert "marp: true" in response["markdown"]

    def test_export_missing_revision(self, paths: DatePaths) -> None:
        """Export without expected_revision should return 422."""
        handler = self._make_handler(paths)

        status, response = handler.handle_request(
            "POST", "/api/presentation/export/markdown", {},
        )
        assert status == HTTPStatus.UNPROCESSABLE_ENTITY

    def test_export_non_int_revision(self, paths: DatePaths) -> None:
        """Export with non-int expected_revision should return 422."""
        handler = self._make_handler(paths)

        status, response = handler.handle_request(
            "POST", "/api/presentation/export/markdown",
            {"expected_revision": "abc"},
        )
        assert status == HTTPStatus.UNPROCESSABLE_ENTITY

    def test_export_revision_conflict(self, paths_with_synthesis: DatePaths) -> None:
        """Export with wrong revision should return 409."""
        handler = self._make_handler(paths_with_synthesis)
        handler.handle_request("POST", "/api/presentation/plan")
        rev = 1

        # Finalize
        handler.handle_request(
            "POST", "/api/presentation/finalize",
            {"expected_revision": rev},
        )

        # Try export with old revision
        status, response = handler.handle_request(
            "POST", "/api/presentation/export/markdown",
            {"expected_revision": 0},  # Wrong revision
        )
        assert status == HTTPStatus.CONFLICT


# ══════════════════════════════════════════════════════════════
# 7. Plan API with Mode Parameter
# ══════════════════════════════════════════════════════════════


class TestPlanAPIMode:
    """Tests for plan API with mode parameter."""

    @pytest.fixture(autouse=True)
    def _register_routes(self) -> None:
        """Ensure routes are registered."""
        from news_from_ai.serve.api.presentation import _attach_methods
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.serve.router import register_route

        register_route("POST", "/api/presentation/plan", "_post_presentation_plan_rt")
        register_route("GET", "/api/presentation/state", "_get_presentation_state_rt")
        register_route("GET", "/api/presentation/pack", "_get_presentation_pack_rt")

        _attach_methods(APIHandler, None)

    def _make_handler(self, paths: DatePaths):
        from unittest.mock import Mock

        from news_from_ai.serve.handlers import APIHandler
        return APIHandler(Mock(), paths)

    def test_plan_with_mode_rule(self, paths_with_synthesis: DatePaths) -> None:
        """POST plan with mode='rule' should use rule planner."""
        handler = self._make_handler(paths_with_synthesis)
        status, response = handler.handle_request(
            "POST", "/api/presentation/plan", {"mode": "rule"},
        )
        assert status == HTTPStatus.CREATED
        assert response.get("status") == PRESENTATION_STATUS_DRAFT

        # Verify trace shows rule
        pack_handler = self._make_handler(paths_with_synthesis)
        _, pack_resp = pack_handler.handle_request("GET", "/api/presentation/pack")
        assert pack_resp.get("trace", {}).get("method") == "rule"

    def test_plan_with_mode_auto(self, paths_with_synthesis: DatePaths) -> None:
        """POST plan with mode='auto' should succeed (rule fallback)."""
        handler = self._make_handler(paths_with_synthesis)
        status, response = handler.handle_request(
            "POST", "/api/presentation/plan", {"mode": "auto"},
        )
        assert status == HTTPStatus.CREATED
        assert response.get("status") == PRESENTATION_STATUS_DRAFT

    def test_plan_with_invalid_mode(self, paths_with_synthesis: DatePaths) -> None:
        """POST plan with invalid mode should return 422."""
        handler = self._make_handler(paths_with_synthesis)
        status, response = handler.handle_request(
            "POST", "/api/presentation/plan", {"mode": "invalid"},
        )
        assert status == HTTPStatus.UNPROCESSABLE_ENTITY


# ══════════════════════════════════════════════════════════════
# 8. Frontend Element Tests
# ══════════════════════════════════════════════════════════════


class TestFrontendV017:
    """Tests for v0.17 frontend additions."""

    def test_export_button_exists(self) -> None:
        """The presentation template should have an export button."""
        template_path = (
            Path(__file__).resolve().parents[1]
            / "src/news_from_ai/serve/templates/presentation.html"
        )
        content = template_path.read_text(encoding="utf-8")

        assert 'id="btnExportMd"' in content
        assert "导出 Markdown" in content

    def test_plan_mode_indicator_exists(self) -> None:
        """The presentation template should have a plan mode indicator."""
        template_path = (
            Path(__file__).resolve().parents[1]
            / "src/news_from_ai/serve/templates/presentation.html"
        )
        content = template_path.read_text(encoding="utf-8")

        assert 'id="planMode"' in content
        assert "规划模式" in content

    def test_export_function_exists(self) -> None:
        """The presentation template should have exportMarkdown function."""
        template_path = (
            Path(__file__).resolve().parents[1]
            / "src/news_from_ai/serve/templates/presentation.html"
        )
        content = template_path.read_text(encoding="utf-8")

        assert "exportMarkdown" in content

    def test_plan_mode_css_classes(self) -> None:
        """The presentation template should have CSS for plan mode classes."""
        template_path = (
            Path(__file__).resolve().parents[1]
            / "src/news_from_ai/serve/templates/presentation.html"
        )
        content = template_path.read_text(encoding="utf-8")

        assert "rule-mode" in content
        assert "llm-mode" in content
        assert "fallback-mode" in content