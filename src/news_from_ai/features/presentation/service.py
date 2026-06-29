"""PresentationService - manages Presentation Intent Pack lifecycle (v0.16).

Service responsibilities:
1. Plan: generate a draft pack from synthesis_pack.json (rule + LLM)
2. State: manage presentation_pack_state.json as the single source of truth
3. Validate: structural + semantic validation
4. Edit: save drafts with revision protection, finalize only validated packs
5. Stale detection: bind state to synthesis_generation_id
"""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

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
from news_from_ai.features.synthesis.schema import (
    SynthesisPack,
    SynthesisTopic,
)
from news_from_ai.storage.json_io import read_json, write_json_atomic
from news_from_ai.storage.paths import DatePaths

logger = logging.getLogger(__name__)


# ─── Constants ──────────────────────────────────────────────

PRESENTATION_PACK_ID_PREFIX = "pp"

# ─── Helpers ────────────────────────────────────────────────


def _now_iso() -> str:
    """Return current UTC timestamp in ISO format."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")


def _make_pack_id() -> str:
    """Generate a unique pack ID."""
    return f"{PRESENTATION_PACK_ID_PREFIX}-{uuid.uuid4().hex[:12]}"


def _make_slide_id(index: int) -> str:
    """Generate a slide ID from index."""
    return f"slide-{index:04d}"


def _make_block_id(slide_id: str, index: int) -> str:
    """Generate a block ID from slide_id and index."""
    return f"{slide_id}-block-{index:04d}"


# ─── Validation ─────────────────────────────────────────────


def validate_structural(pack: PresentationPack) -> ValidationResult:
    """First-layer validation: JSON schema, required fields, enums, block structure.

    Returns ValidationResult with issues. Structural errors prevent saving as draft.
    """
    issues: list[ValidationIssue] = []

    if not pack.pack_id:
        issues.append(ValidationIssue(
            severity="error", path="pack_id", message="pack_id is required"))

    if pack.version != "presentation_pack.v1":
        issues.append(ValidationIssue(
            severity="error", path="version",
            message=f"invalid version: {pack.version}"))

    if not pack.synthesis_generation_id:
        issues.append(ValidationIssue(
            severity="error", path="synthesis_generation_id",
            message="synthesis_generation_id is required"))

    if not isinstance(pack.intent, Intent):
        issues.append(ValidationIssue(
            severity="error", path="intent", message="intent is required"))

    if not isinstance(pack.slides, list):
        issues.append(ValidationIssue(
            severity="error", path="slides", message="slides must be a list"))
    else:
        seen_ids: set[str] = set()
        for i, slide in enumerate(pack.slides):
            if not slide.slide_id:
                issues.append(ValidationIssue(
                    severity="error", path=f"slides[{i}]",
                    message="slide_id is required"))
            elif slide.slide_id in seen_ids:
                issues.append(ValidationIssue(
                    severity="error", path=f"slides[{i}].slide_id",
                    message=f"duplicate slide_id: {slide.slide_id}"))
            seen_ids.add(slide.slide_id)

            if slide.slide_type not in SLIDE_TYPES:
                issues.append(ValidationIssue(
                    severity="warning", path=f"slides[{i}].slide_type",
                    message=f"unknown slide_type: {slide.slide_type}"))

            if not isinstance(slide.blocks, list):
                issues.append(ValidationIssue(
                    severity="error", path=f"slides[{i}].blocks",
                    message="blocks must be a list"))
            else:
                for j, block in enumerate(slide.blocks):
                    if not block.block_id:
                        issues.append(ValidationIssue(
                            severity="error",
                            path=f"slides[{i}].blocks[{j}]",
                            message="block_id is required"))
                    if block.block_type not in BLOCK_TYPES:
                        issues.append(ValidationIssue(
                            severity="warning",
                            path=f"slides[{i}].blocks[{j}].block_type",
                            message=f"unknown block_type: {block.block_type}"))

    is_structural_ok = not any(issue.severity == "error" for issue in issues)
    return ValidationResult(
        is_valid=is_structural_ok,
        is_structural_ok=is_structural_ok,
        issues=issues,
    )


def validate_semantic(pack: PresentationPack, synthesis: SynthesisPack | None = None) -> ValidationResult:  # noqa: E501
    """Second-layer validation: slide ordering, evidence links, content limits.

    Semantic issues allow saving as draft but prevent finalization.
    """
    issues: list[ValidationIssue] = []

    if not pack.slides:
        issues.append(ValidationIssue(
            severity="error", path="slides", message="must have at least one slide"))
        is_semantic_ok = False
        return ValidationResult(is_valid=False, is_semantic_ok=False, issues=issues)

    # First slide must be cover
    if pack.slides[0].slide_type != "cover":
        issues.append(ValidationIssue(
            severity="warning", path="slides[0].slide_type",
            message="first slide should be cover"))

    # Slide IDs must be unique
    slide_ids = [s.slide_id for s in pack.slides]
    if len(slide_ids) != len(set(slide_ids)):
        issues.append(ValidationIssue(
            severity="error", path="slides", message="slide_id values must be unique"))

    # Claim slides must have evidence
    claim_types = {"insight", "impact", "recommendation"}
    for i, slide in enumerate(pack.slides):
        if slide.slide_type in claim_types:
            if not slide.blocks:
                issues.append(ValidationIssue(
                    severity="warning",
                    path=f"slides[{i}]",
                    message=f"slide '{slide.slide_id}' ({slide.slide_type}) has no content blocks",
                ))
            else:
                has_evidence = any(
                    b.evidence_refs
                    or (b.block_type == "metric" and b.metric_name and b.metric_value)
                    or (b.block_type == "table" and b.items)
                    for b in slide.blocks
                )
                if not has_evidence:
                    issues.append(ValidationIssue(
                        severity="error",
                        path=f"slides[{i}]",
                        message=f"claim slide '{slide.slide_id}' has no evidence references",
                    ))

    # Evidence references must be resolvable if synthesis is provided
    if synthesis is not None:
        all_item_ids = set()
        for topic in synthesis.topics:
            all_item_ids.update(topic.items)
        for i, slide in enumerate(pack.slides):
            for j, block in enumerate(slide.blocks):
                for ev in block.evidence_refs:
                    if ev not in all_item_ids:
                        issues.append(ValidationIssue(
                            severity="warning",
                            path=f"slides[{i}].blocks[{j}].evidence_refs",
                            message=f"evidence ref '{ev}' not found in synthesis items",
                        ))

    # Slide count limits
    if len(pack.slides) > 150:
        issues.append(ValidationIssue(
            severity="warning", path="slides",
            message="slide count exceeds 150 — may be too long"))

    # Title length limits
    for i, slide in enumerate(pack.slides):
        if len(slide.title) > 200:
            issues.append(ValidationIssue(
                severity="warning", path=f"slides[{i}].title",
                message=f"title too long ({len(slide.title)} chars, max 200)"))

    is_semantic_ok = not any(issue.severity == "error" for issue in issues)
    return ValidationResult(
        is_valid=is_semantic_ok,
        is_semantic_ok=is_semantic_ok,
        issues=issues,
    )


def validate_full(pack: PresentationPack, synthesis: SynthesisPack | None = None) -> ValidationResult:  # noqa: E501
    """Run both structural and semantic validation, return combined result."""
    struct = validate_structural(pack)
    sem = validate_semantic(pack, synthesis)
    combined_issues = struct.issues + sem.issues
    return ValidationResult(
        is_valid=struct.is_structural_ok and sem.is_semantic_ok,
        is_structural_ok=struct.is_structural_ok,
        is_semantic_ok=sem.is_semantic_ok,
        issues=combined_issues,
    )


# ─── Rule-Based Planner ──────────────────────────────────────


def _plan_default_intent() -> Intent:
    """Create default intent for rule-based planning."""
    return Intent(
        audience="general",
        goal="inform",
        scene="daily_briefing",
        time_unit="slides",
        time_value=10,
        tone="professional",
        output_preference="slides",
    )


def _plan_default_narrative() -> Narrative:
    """Create default narrative for rule-based planning."""
    return Narrative(
        core_message="AI industry news highlights and analysis",
        logical_order="topic_based",
        expected_takeaways=[],
        narrative_flow="",
    )


def _build_topics_slides(topics: list[SynthesisTopic], start_index: int = 4) -> list[Slide]:
    """Build insight slides from synthesis topics using rule-based logic.

    Args:
        topics: List of synthesis topics to create insight slides for.
        start_index: The slide index to start from (1-based). Default 4 means
                     after cover(1), agenda(2), overview(3).
    """
    slides: list[Slide] = []
    for offset, topic in enumerate(topics):
        idx = start_index + offset
        slide_id = _make_slide_id(idx)
        blocks: list[ContentBlock] = []

        # Summary paragraph
        if topic.summary:
            blocks.append(ContentBlock(
                block_id=_make_block_id(slide_id, 1),
                block_type="paragraph",
                content=topic.summary,
                evidence_refs=topic.items[:3],
            ))

        # Key facts as bullets
        for fact_idx, fact in enumerate(topic.key_facts, start=2):
            blocks.append(ContentBlock(
                block_id=_make_block_id(slide_id, fact_idx),
                block_type="bullets",
                content=fact.fact,
                items=[fact.fact],
                evidence_refs=[fact.source_item_id] if fact.source_item_id else [],
            ))

        # Open questions as quote if present
        if topic.open_questions:
            q_idx = len(blocks) + 1
            for q in topic.open_questions:
                blocks.append(ContentBlock(
                    block_id=_make_block_id(slide_id, q_idx),
                    block_type="quote",
                    content=q,
                ))
                q_idx += 1

        slides.append(Slide(
            slide_id=slide_id,
            slide_type="insight",
            title=topic.title,
            subtitle="",
            blocks=blocks,
            visual_brief=f"Data visualization or key metrics for {topic.title}",
            notes="",
            has_evidence=bool(topic.key_facts),
        ))
    return slides


def plan_by_rule(synthesis_pack: SynthesisPack) -> PresentationPack:
    """Generate a minimum viable presentation pack from synthesis data.

    This is the rule-based fallback path. It creates a complete pack with
    default pages and topic insight slides.
    """
    pack_id = _make_pack_id()
    slides: list[Slide] = []

    # Collect all item IDs for evidence references
    all_item_ids: list[str] = []
    for topic in synthesis_pack.topics:
        all_item_ids.extend(topic.items)

    # 1. Cover slide
    cover_id = _make_slide_id(1)
    slides.append(Slide(
        slide_id=cover_id,
        slide_type="cover",
        title="AI 资讯日报",
        subtitle=f"{synthesis_pack.date} · AI 资讯整合",
        blocks=[
            ContentBlock(
                block_id=_make_block_id(cover_id, 1),
                block_type="paragraph",
                content=(
                    f"{synthesis_pack.summary.get('topic_count', 0)} 个主题，"
                    f"{synthesis_pack.summary.get('fact_count', 0)} 个关键事实"
                ),
            ),
        ],
        visual_brief="Title slide with date and topic count",
        notes="",
        has_evidence=False,
    ))

    # 2. Agenda slide
    agenda_id = _make_slide_id(2)
    agenda_items = [f"{t.title}" for t in synthesis_pack.topics]
    slides.append(Slide(
        slide_id=agenda_id,
        slide_type="agenda",
        title="今日议程",
        subtitle="",
        blocks=[
            ContentBlock(
                block_id=_make_block_id(agenda_id, 1),
                block_type="bullets",
                content="",
                items=agenda_items,
                evidence_refs=all_item_ids[:5],
            ),
        ],
        visual_brief="Table of contents / agenda",
        notes="",
        has_evidence=False,
    ))

    # 3. Overview slide
    overview_id = _make_slide_id(3)
    overview_items = [
        f"{t.title}: {t.summary[:80]}..." if t.summary else t.title
        for t in synthesis_pack.topics
    ]
    slides.append(Slide(
        slide_id=overview_id,
        slide_type="overview",
        title="主题概览",
        subtitle=f"共 {len(synthesis_pack.topics)} 个主题",
        blocks=[
            ContentBlock(
                block_id=_make_block_id(overview_id, 1),
                block_type="bullets",
                content="",
                items=overview_items,
            ),
        ],
        visual_brief="Overview of all topics",
        notes="",
        has_evidence=False,
    ))

    # 4. Topic insight slides
    insight_start = len(slides) + 1  # next slide index after cover, agenda, overview
    insight_slides = _build_topics_slides(synthesis_pack.topics, start_index=insight_start)
    slides.extend(insight_slides)

    # 5. Impact slide
    impact_id = _make_slide_id(len(slides) + 1)
    slides.append(Slide(
        slide_id=impact_id,
        slide_type="impact",
        title="影响与机会",
        subtitle="",
        blocks=[
            ContentBlock(
                block_id=_make_block_id(impact_id, 1),
                block_type="paragraph",
                content="本日资讯涵盖多个 AI 领域的重要进展，反映出行业加速发展的趋势。",
                evidence_refs=all_item_ids[:5],
            ),
        ],
        visual_brief="Trend arrows or impact matrix",
        notes="需要人工补充具体影响分析",
        has_evidence=False,
    ))

    # 6. Recommendation slide
    rec_id = _make_slide_id(len(slides) + 1)
    slides.append(Slide(
        slide_id=rec_id,
        slide_type="recommendation",
        title="建议与结论",
        subtitle="",
        blocks=[
            ContentBlock(
                block_id=_make_block_id(rec_id, 1),
                block_type="paragraph",
                content="建议重点关注上述话题，结合团队具体场景进行深入讨论。",
                evidence_refs=all_item_ids[:3],
            ),
        ],
        visual_brief="Action items or next steps",
        notes="需要人工补充具体行动建议",
        has_evidence=False,
    ))

    return PresentationPack(
        pack_id=pack_id,
        synthesis_generation_id=synthesis_pack.generation_id,
        intent=_plan_default_intent(),
        narrative=_plan_default_narrative(),
        slides=slides,
        validation=ValidationResult(),
        trace=Trace(method="rule", fallback_used=False),
    )


# ─── Service ────────────────────────────────────────────────


@dataclass
class PresentationConfig:
    """User-configurable presentation parameters (from user_preferences.json)."""

    default_time_unit: str = "slides"
    default_time_value: int = 10
    default_tone: str = "professional"
    max_slides: int = 30
    auto_fix_structure: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PresentationConfig:
        return cls(
            default_time_unit=str(data.get("default_time_unit", "slides")),
            default_time_value=int(data.get("default_time_value", 10)),
            default_tone=str(data.get("default_tone", "professional")),
            max_slides=int(data.get("max_slides", 30)),
            auto_fix_structure=bool(data.get("auto_fix_structure", True)),
        )


class PresentationService:
    """Service for managing presentation intent pack lifecycle."""

    def __init__(
        self,
        paths: DatePaths,
        llm_service: Any = None,
        config: PresentationConfig | None = None,
    ) -> None:
        self.paths = paths
        self._llm = llm_service
        self._config = config or self._load_config()

    def _load_config(self) -> PresentationConfig:
        """Load presentation config from user_preferences.json."""
        try:
            from news_from_ai.core.paths import user_preferences_json_path

            prefs_path = user_preferences_json_path(self.paths.root)
            if prefs_path.exists():
                data = read_json(str(prefs_path))
                if isinstance(data, dict):
                    prefs = data.get("presentation", {})
                    if isinstance(prefs, dict):
                        return PresentationConfig.from_dict(prefs)
        except (FileNotFoundError, PermissionError, OSError,
                ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
            logger.warning("Failed to load presentation config: %s", e)
        return PresentationConfig()

    # ─── State Management ──────────────────────────────────

    def get_state(self) -> PresentationPackState:
        """Get current presentation pack state."""
        state_path = self.paths.presentation_pack_state_json
        if state_path and state_path.exists():
            try:
                data = read_json(str(state_path))
                if isinstance(data, dict):
                    state = PresentationPackState.from_dict(data)
                    # Check stale: compare with current synthesis generation_id
                    if state.status in (PRESENTATION_STATUS_DRAFT, PRESENTATION_STATUS_READY):
                        current_syn_id = self._read_synthesis_generation_id()
                        if (state.synthesis_generation_id and current_syn_id
                                and state.synthesis_generation_id != current_syn_id):
                            state.status = PRESENTATION_STATUS_STALE
                            state.error = "synthesis has changed since pack was generated"
                            # Persist stale state
                            self._write_state(state)
                    return state
            except (FileNotFoundError, PermissionError, OSError,
                    ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
                logger.warning("Failed to read presentation state: %s", e)

        # Infer state from artifacts
        return self._infer_state()

    def _infer_state(self) -> PresentationPackState:
        """Infer presentation state from existing artifacts."""
        pack_path = self.paths.presentation_pack_json
        state_path = self.paths.presentation_pack_state_json

        if state_path and state_path.exists():
            # State file exists but was unreadable — treat as not_started
            pass

        if pack_path and pack_path.exists():
            if not self.paths.synthesis_pack_json.exists():
                return PresentationPackState(
                    status=PRESENTATION_STATUS_NOT_STARTED,
                    error="synthesis pack missing — cannot verify state",
                )

            # Read pack to compare synthesis_generation_id
            try:
                pack_data = read_json(str(pack_path))
                if isinstance(pack_data, dict):
                    stored_syn_id = pack_data.get("synthesis_generation_id", "")
                    current_syn_id = self._read_synthesis_generation_id()
                    if stored_syn_id and current_syn_id and stored_syn_id != current_syn_id:
                        return PresentationPackState(
                            status=PRESENTATION_STATUS_STALE,
                            synthesis_generation_id=stored_syn_id,
                            error="synthesis has changed since pack was generated",
                        )
                    return PresentationPackState(
                        status=PRESENTATION_STATUS_DRAFT,
                        synthesis_generation_id=stored_syn_id,
                        error="state file missing — revision unknown, save disabled",
                    )
            except (FileNotFoundError, PermissionError, OSError,
                    ValueError, TypeError, KeyError, json.JSONDecodeError):
                pass

        if self.paths.synthesis_pack_json.exists():
            return PresentationPackState(status=PRESENTATION_STATUS_NOT_STARTED)

        return PresentationPackState(status=PRESENTATION_STATUS_NOT_STARTED, error="无信息整合包")

    def _write_state(self, state: PresentationPackState) -> None:
        """Write presentation state to disk."""
        self.paths.ensure_output_dir()
        write_json_atomic(str(self.paths.presentation_pack_state_json), state.to_dict())

    def _read_synthesis_generation_id(self) -> str:
        """Read generation_id from synthesis pack."""
        try:
            data = read_json(str(self.paths.synthesis_pack_json))
            if isinstance(data, dict):
                return data.get("generation_id", "")
        except (FileNotFoundError, PermissionError, OSError,
                ValueError, TypeError, KeyError, json.JSONDecodeError):
            pass
        return ""

    def _read_synthesis_pack(self) -> SynthesisPack | None:
        """Read the full synthesis pack from disk."""
        try:
            if not self.paths.synthesis_pack_json.exists():
                return None
            data = read_json(str(self.paths.synthesis_pack_json))
            if isinstance(data, dict):
                return SynthesisPack.from_dict(data)
        except (FileNotFoundError, PermissionError, OSError,
                ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
            logger.warning("Failed to read synthesis pack: %s", e)
        return None

    # ─── Plan ──────────────────────────────────────────────

    def plan(self) -> PresentationPackState:
        """Generate the presentation pack from current synthesis.

        Uses rule-based planning by default. If LLM service is available,
        attempts LLM enrichment with rule fallback.
        """
        synthesis_pack = self._read_synthesis_pack()
        if synthesis_pack is None:
            state = PresentationPackState(
                status=PRESENTATION_STATUS_FAILED,
                error="No synthesis pack available. Please build synthesis first.",
            )
            self._write_state(state)
            return state

        syn_id = synthesis_pack.generation_id

        # Capture the current persisted revision before we write the transient
        # generating state; otherwise a replan would read back revision 0.
        prev = self.get_state()
        new_revision = prev.revision + 1 if prev.revision >= 0 else 1

        # Mark generating
        generating_state = PresentationPackState(
            status=PRESENTATION_STATUS_GENERATING,
            synthesis_generation_id=syn_id,
            updated_at=_now_iso(),
        )
        self._write_state(generating_state)

        try:
            # Rule-based plan (always works)
            pack = plan_by_rule(synthesis_pack)

            # Apply user config to pack
            pack.intent.time_unit = self._config.default_time_unit
            pack.intent.time_value = self._config.default_time_value
            pack.intent.tone = self._config.default_tone

            # Enforce max_slides cap
            if len(pack.slides) > self._config.max_slides:
                pack.slides = pack.slides[:self._config.max_slides]

            # LLM enhancement if available
            if self._llm:
                pass  # LLM enhancement placeholder — future implementation

            # Run validation
            validation = validate_full(pack, synthesis_pack)
            pack.validation = validation

            # Write pack
            self._write_pack(pack)

            final_state = PresentationPackState(
                status=PRESENTATION_STATUS_DRAFT,
                synthesis_generation_id=syn_id,
                revision=new_revision,
                updated_at=_now_iso(),
            )
            self._write_state(final_state)
            return final_state

        except Exception as e:
            logger.exception("Presentation planning failed")
            failed_state = PresentationPackState(
                status=PRESENTATION_STATUS_FAILED,
                synthesis_generation_id=syn_id,
                error=str(e),
                updated_at=_now_iso(),
            )
            self._write_state(failed_state)
            return failed_state

    # ─── Read / Write Pack ─────────────────────────────────

    def get_pack(self) -> PresentationPack | None:
        """Read the current presentation pack from disk."""
        if not self.paths.presentation_pack_json.exists():
            return None
        try:
            data = read_json(str(self.paths.presentation_pack_json))
            if isinstance(data, dict):
                return PresentationPack.from_dict(data)
        except (FileNotFoundError, PermissionError, OSError,
                ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
            logger.warning("Failed to read presentation pack: %s", e)
        return None

    def save_pack(self, pack: PresentationPack, expected_revision: int) -> tuple[bool, str | None]:
        """Save a draft pack with revision protection.

        Args:
            pack: The pack to save (whole pack submission).
            expected_revision: The revision the client believes is current.
                If it doesn't match the server's revision, the save is rejected.

        Returns:
            (success, error_message)
        """
        # Check revision conflict
        current_state = self.get_state()
        if current_state.revision != expected_revision:
            return False, (
                f"Revision conflict: expected {expected_revision}, "
                f"current {current_state.revision}"
            )

        # Check state is saveable (must be draft)
        if current_state.status not in (PRESENTATION_STATUS_DRAFT, PRESENTATION_STATUS_READY):
            return False, f"Cannot save: current status is '{current_state.status}'"

        # Check stale: reject save if synthesis has changed upstream
        current_syn_id = self._read_synthesis_generation_id()
        if (current_state.synthesis_generation_id and current_syn_id
                and current_state.synthesis_generation_id != current_syn_id):
            return False, (
                "Synthesis has changed since pack was generated — "
                "please replan before editing"
            )

        # Reject save when state was inferred (no state file)
        if (current_state.revision == 0 and current_state.error
                and "revision unknown" in current_state.error):
            return False, "State file missing — cannot save. Please replan first."

        # Structural validation (blocks saving if structural errors)
        struct = validate_structural(pack)
        if not struct.is_structural_ok:
            errors = [i.message for i in struct.issues if i.severity == "error"]
            return False, f"Structural validation failed: {'; '.join(errors)}"

        # Semantic validation with synthesis (checks evidence refs)
        synthesis = self._read_synthesis_pack()
        sem = validate_semantic(pack, synthesis)
        pack.validation = ValidationResult(
            is_valid=struct.is_structural_ok and sem.is_semantic_ok,
            is_structural_ok=struct.is_structural_ok,
            is_semantic_ok=sem.is_semantic_ok,
            issues=struct.issues + sem.issues,
        )

        # Normalize synthesis_generation_id to state's value (prevent client tampering)
        pack.synthesis_generation_id = current_state.synthesis_generation_id

        # Write atomically
        try:
            self._write_pack(pack)
            new_state = PresentationPackState(
                status=PRESENTATION_STATUS_DRAFT,
                synthesis_generation_id=current_state.synthesis_generation_id,
                revision=expected_revision + 1,
                updated_at=_now_iso(),
            )
            self._write_state(new_state)
            return True, None
        except Exception as e:
            logger.exception("Failed to save presentation pack: %s", e)
            return False, str(e)

    def _write_pack(self, pack: PresentationPack) -> None:
        """Write presentation pack to disk atomically."""
        self.paths.ensure_output_dir()
        write_json_atomic(str(self.paths.presentation_pack_json), pack.to_dict())

    # ─── Validate ──────────────────────────────────────────

    def validate(self) -> tuple[ValidationResult, PresentationPackState]:
        """Run full validation on the current pack.

        Returns (validation_result, current_state).
        Does NOT modify the stored pack (read-only operation).
        """
        pack = self.get_pack()
        if pack is None:
            vr = ValidationResult(
                is_valid=False,
                issues=[ValidationIssue(
                    severity="error", message="no presentation pack available")],
            )
            state = self.get_state()
            return vr, state

        synthesis = self._read_synthesis_pack()
        vr = validate_full(pack, synthesis)
        return vr, self.get_state()

    # ─── Finalize ──────────────────────────────────────────

    def finalize(self, expected_revision: int) -> tuple[bool, str | None]:
        """Finalize the current draft pack.

        Only allows finalization when:
        - Pack exists and is in draft status
        - Revision matches
        - Synthesis is not stale (generation_id matches)
        - Full validation passes (no errors)
        """
        state = self.get_state()
        if state.status not in (PRESENTATION_STATUS_DRAFT, PRESENTATION_STATUS_READY):
            return False, f"Cannot finalize: current status is '{state.status}'"

        if state.revision != expected_revision:
            return False, (
                f"Revision conflict: expected {expected_revision}, "
                f"current {state.revision}"
            )

        # If already READY with matching revision, it's idempotent
        if state.status == PRESENTATION_STATUS_READY:
            return True, None

        # Check stale
        current_syn_id = self._read_synthesis_generation_id()
        if (state.synthesis_generation_id and current_syn_id
                and state.synthesis_generation_id != current_syn_id):
            return False, "Synthesis has changed — please replan before finalizing"

        pack = self.get_pack()
        if pack is None:
            return False, "No presentation pack to finalize"

        synthesis = self._read_synthesis_pack()
        vr = validate_full(pack, synthesis)

        if not vr.is_valid:
            errors = [i.message for i in vr.issues if i.severity == "error"]
            return False, f"Validation failed: {'; '.join(errors)}"

        if not vr.is_semantic_ok:
            warnings = [i.message for i in vr.issues if i.severity == "warning"]
            return False, f"Semantic validation warnings: {'; '.join(warnings)}"

        # Persist validation result to pack before finalizing
        pack.validation = vr
        self._write_pack(pack)

        final_state = PresentationPackState(
            status=PRESENTATION_STATUS_READY,
            synthesis_generation_id=state.synthesis_generation_id,
            revision=expected_revision + 1,
            updated_at=_now_iso(),
        )
        self._write_state(final_state)
        return True, None

    # ─── Stale Detection ───────────────────────────────────

    def check_stale(self) -> bool:
        """Check if the current pack is stale relative to synthesis."""
        state = self.get_state()
        current_syn_id = self._read_synthesis_generation_id()
        if not state.synthesis_generation_id or not current_syn_id:
            return False

        is_stale = state.synthesis_generation_id != current_syn_id
        if is_stale:
            state.status = PRESENTATION_STATUS_STALE
            self._write_state(state)
            state.status = PRESENTATION_STATUS_STALE
            self._write_state(state)

        return is_stale

    def mark_stale(self) -> None:
        """Manually mark the presentation state as stale."""
        state = self.get_state()
        if state.status in (PRESENTATION_STATUS_DRAFT, PRESENTATION_STATUS_READY):
            state.status = PRESENTATION_STATUS_STALE
            self._write_state(state)
