"""Data schemas for Presentation Intent Pack (v0.16).

Defines data contracts for:
- presentation_pack.json - editable presentation intent deliverable
- presentation_pack_state.json - edit/build state tracking

Data flow:
  synthesis_pack.json -> Planner -> presentation_pack.json (+ state)
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

# ─── Presentation State ────────────────────────────────────

PRESENTATION_STATUS_NOT_STARTED = "not_started"
PRESENTATION_STATUS_GENERATING = "generating"
PRESENTATION_STATUS_DRAFT = "draft"
PRESENTATION_STATUS_READY = "ready"
PRESENTATION_STATUS_STALE = "stale"
PRESENTATION_STATUS_FAILED = "failed"

PRESENTATION_PACK_VERSION = "presentation_pack.v1"


@dataclass
class PresentationPackState:
    """Build and edit state for the presentation intent pack.

    This is the SINGLE source of truth for pack state (not production_state.json).
    """

    status: str = PRESENTATION_STATUS_NOT_STARTED
    synthesis_generation_id: str = ""
    revision: int = 0
    updated_at: str = ""
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PresentationPackState:
        return cls(
            status=data.get("status", PRESENTATION_STATUS_NOT_STARTED),
            synthesis_generation_id=data.get("synthesis_generation_id", ""),
            revision=int(data.get("revision", 0)),
            updated_at=data.get("updated_at", ""),
            error=data.get("error"),
        )


# ─── Content Block Types ───────────────────────────────────

BLOCK_TYPES = frozenset({"paragraph", "bullets", "quote", "metric", "table"})


@dataclass
class ContentBlock:
    """A single content block within a slide."""

    block_id: str
    block_type: str  # one of BLOCK_TYPES
    content: str = ""
    items: list[str] = field(default_factory=list)  # for bullets/table rows
    metric_name: str = ""
    metric_value: str = ""
    evidence_refs: list[str] = field(default_factory=list)  # item_id references
    caption: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "block_id": self.block_id,
            "block_type": self.block_type,
            "content": self.content,
            "items": self.items,
            "metric_name": self.metric_name,
            "metric_value": self.metric_value,
            "evidence_refs": self.evidence_refs,
            "caption": self.caption,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ContentBlock:
        return cls(
            block_id=data["block_id"],
            block_type=data.get("block_type", "paragraph"),
            content=data.get("content", ""),
            items=data.get("items", []),
            metric_name=data.get("metric_name", ""),
            metric_value=data.get("metric_value", ""),
            evidence_refs=data.get("evidence_refs", []),
            caption=data.get("caption", ""),
        )


# ─── Slide ─────────────────────────────────────────────────

SLIDE_TYPES = frozenset({
    "cover", "agenda", "overview", "insight",
    "impact", "recommendation", "conclusion", "custom",
})


@dataclass
class Slide:
    """A single slide in the presentation."""

    slide_id: str
    slide_type: str  # one of SLIDE_TYPES
    title: str = ""
    subtitle: str = ""
    blocks: list[ContentBlock] = field(default_factory=list)
    visual_brief: str = ""
    notes: str = ""
    has_evidence: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "slide_id": self.slide_id,
            "slide_type": self.slide_type,
            "title": self.title,
            "subtitle": self.subtitle,
            "blocks": [b.to_dict() for b in self.blocks],
            "visual_brief": self.visual_brief,
            "notes": self.notes,
            "has_evidence": self.has_evidence,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Slide:
        return cls(
            slide_id=data["slide_id"],
            slide_type=data.get("slide_type", "custom"),
            title=data.get("title", ""),
            subtitle=data.get("subtitle", ""),
            blocks=[ContentBlock.from_dict(b) for b in data.get("blocks", [])],
            visual_brief=data.get("visual_brief", ""),
            notes=data.get("notes", ""),
            has_evidence=bool(data.get("has_evidence", False)),
        )


# ─── Intent ────────────────────────────────────────────────

TIME_UNITS = frozenset({"pages", "slides", "minutes", "custom"})


@dataclass
class Intent:
    """Audience and presentation intent metadata."""

    audience: str = "general"
    goal: str = "inform"
    scene: str = "daily_briefing"
    time_unit: str = "slides"
    time_value: int = 10
    tone: str = "professional"
    output_preference: str = "slides"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Intent:
        return cls(
            audience=data.get("audience", "general"),
            goal=data.get("goal", "inform"),
            scene=data.get("scene", "daily_briefing"),
            time_unit=data.get("time_unit", "slides"),
            time_value=int(data.get("time_value", 10)),
            tone=data.get("tone", "professional"),
            output_preference=data.get("output_preference", "slides"),
        )


# ─── Narrative ─────────────────────────────────────────────

@dataclass
class Narrative:
    """Narrative arc and overall structure."""

    core_message: str = ""
    logical_order: str = "topic_based"
    expected_takeaways: list[str] = field(default_factory=list)
    narrative_flow: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Narrative:
        return cls(
            core_message=data.get("core_message", ""),
            logical_order=data.get("logical_order", "topic_based"),
            expected_takeaways=data.get("expected_takeaways", []),
            narrative_flow=data.get("narrative_flow", ""),
        )


# ─── Validation Result ────────────────────────────────────

@dataclass
class ValidationIssue:
    """A single validation issue found in a pack."""

    severity: str  # "error" or "warning"
    message: str
    path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ValidationIssue:
        return cls(
            severity=data.get("severity", "error"),
            message=data.get("message", ""),
            path=data.get("path", ""),
        )


@dataclass
class ValidationResult:
    """Overall validation result."""

    is_valid: bool = False
    is_structural_ok: bool = False
    is_semantic_ok: bool = False
    issues: list[ValidationIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_valid": self.is_valid,
            "is_structural_ok": self.is_structural_ok,
            "is_semantic_ok": self.is_semantic_ok,
            "issues": [i.to_dict() for i in self.issues],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ValidationResult:
        return cls(
            is_valid=bool(data.get("is_valid", False)),
            is_structural_ok=bool(data.get("is_structural_ok", False)),
            is_semantic_ok=bool(data.get("is_semantic_ok", False)),
            issues=[ValidationIssue.from_dict(i) for i in data.get("issues", [])],
        )


# ─── Trace ─────────────────────────────────────────────────

TRACE_METHODS = frozenset({"rule", "llm", "fallback_fix"})


@dataclass
class Trace:
    """Generation trace — how this pack was planned."""

    method: str = "rule"
    llm_attempted: bool = False
    llm_succeeded: bool = False
    fallback_used: bool = False
    fixed_after_llm: bool = False
    generation_errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Trace:
        return cls(
            method=data.get("method", "rule"),
            llm_attempted=bool(data.get("llm_attempted", False)),
            llm_succeeded=bool(data.get("llm_succeeded", False)),
            fallback_used=bool(data.get("fallback_used", False)),
            fixed_after_llm=bool(data.get("fixed_after_llm", False)),
            generation_errors=data.get("generation_errors", []),
        )


# ─── Presentation Pack (Top Level) ────────────────────────


@dataclass
class PresentationPack:
    """Main presentation intent deliverable (v0.16).

    This is the editable plan for a presentation derived from synthesis.
    It is NOT a PPTX — it's a content plan that can be reviewed, edited,
    and finalized before any output-specific builder processes it.
    """

    pack_id: str
    version: str = PRESENTATION_PACK_VERSION
    synthesis_generation_id: str = ""
    intent: Intent = field(default_factory=Intent)
    narrative: Narrative = field(default_factory=Narrative)
    slides: list[Slide] = field(default_factory=list)
    validation: ValidationResult = field(default_factory=ValidationResult)
    trace: Trace = field(default_factory=Trace)

    def to_dict(self) -> dict[str, Any]:
        return {
            "pack_id": self.pack_id,
            "version": self.version,
            "synthesis_generation_id": self.synthesis_generation_id,
            "intent": self.intent.to_dict(),
            "narrative": self.narrative.to_dict(),
            "slides": [s.to_dict() for s in self.slides],
            "validation": self.validation.to_dict(),
            "trace": self.trace.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PresentationPack:
        return cls(
            pack_id=data["pack_id"],
            version=data.get("version", PRESENTATION_PACK_VERSION),
            synthesis_generation_id=data.get("synthesis_generation_id", ""),
            intent=Intent.from_dict(data.get("intent", {})),
            narrative=Narrative.from_dict(data.get("narrative", {})),
            slides=[Slide.from_dict(s) for s in data.get("slides", [])],
            validation=ValidationResult.from_dict(data.get("validation", {})),
            trace=Trace.from_dict(data.get("trace", {})),
        )
