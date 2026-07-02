"""PresentationService - manages Presentation Intent Pack lifecycle (v0.16~v0.17).

Service responsibilities:
1. Plan: generate a draft pack from synthesis_pack.json (rule + LLM)
2. State: manage presentation_pack_state.json as the single source of truth
3. Validate: structural + semantic validation
4. Edit: save drafts with revision protection, finalize only validated packs
5. Stale detection: bind state to synthesis_generation_id
6. Export: generate Markdown Deck from ready packs (v0.17)
"""

from __future__ import annotations

import json
import logging
import os
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import requests

from news_from_ai.features.editorial_quality import (
    plan_density_presentation_pack,
    validate_editorial_quality,
)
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
from news_from_ai.storage.json_io import (
    read_json,
    write_json_atomic,
    write_text_atomic,
)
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
        issues.append(
            ValidationIssue(severity="error", path="pack_id", message="pack_id is required")
        )

    if pack.version != "presentation_pack.v1":
        issues.append(
            ValidationIssue(
                severity="error", path="version", message=f"invalid version: {pack.version}"
            )
        )

    if not pack.synthesis_generation_id:
        issues.append(
            ValidationIssue(
                severity="error",
                path="synthesis_generation_id",
                message="synthesis_generation_id is required",
            )
        )

    if not isinstance(pack.intent, Intent):
        issues.append(
            ValidationIssue(severity="error", path="intent", message="intent is required")
        )

    if not isinstance(pack.slides, list):
        issues.append(
            ValidationIssue(severity="error", path="slides", message="slides must be a list")
        )
    else:
        seen_ids: set[str] = set()
        for i, slide in enumerate(pack.slides):
            if not slide.slide_id:
                issues.append(
                    ValidationIssue(
                        severity="error", path=f"slides[{i}]", message="slide_id is required"
                    )
                )
            elif slide.slide_id in seen_ids:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        path=f"slides[{i}].slide_id",
                        message=f"duplicate slide_id: {slide.slide_id}",
                    )
                )
            seen_ids.add(slide.slide_id)

            if slide.slide_type not in SLIDE_TYPES:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        path=f"slides[{i}].slide_type",
                        message=f"unknown slide_type: {slide.slide_type}",
                    )
                )

            if not isinstance(slide.blocks, list):
                issues.append(
                    ValidationIssue(
                        severity="error",
                        path=f"slides[{i}].blocks",
                        message="blocks must be a list",
                    )
                )
            else:
                for j, block in enumerate(slide.blocks):
                    if not block.block_id:
                        issues.append(
                            ValidationIssue(
                                severity="error",
                                path=f"slides[{i}].blocks[{j}]",
                                message="block_id is required",
                            )
                        )
                    if block.block_type not in BLOCK_TYPES:
                        issues.append(
                            ValidationIssue(
                                severity="warning",
                                path=f"slides[{i}].blocks[{j}].block_type",
                                message=f"unknown block_type: {block.block_type}",
                            )
                        )

    is_structural_ok = not any(issue.severity == "error" for issue in issues)
    return ValidationResult(
        is_valid=is_structural_ok,
        is_structural_ok=is_structural_ok,
        issues=issues,
    )


def validate_semantic(
    pack: PresentationPack, synthesis: SynthesisPack | None = None
) -> ValidationResult:  # noqa: E501
    """Second-layer validation: slide ordering, evidence links, content limits.

    Semantic issues allow saving as draft but prevent finalization.
    """
    issues: list[ValidationIssue] = []

    if not pack.slides:
        issues.append(
            ValidationIssue(severity="error", path="slides", message="must have at least one slide")
        )
        is_semantic_ok = False
        return ValidationResult(is_valid=False, is_semantic_ok=False, issues=issues)

    # First slide must be cover
    if pack.slides[0].slide_type != "cover":
        issues.append(
            ValidationIssue(
                severity="warning",
                path="slides[0].slide_type",
                message="first slide should be cover",
            )
        )

    # Slide IDs must be unique
    slide_ids = [s.slide_id for s in pack.slides]
    if len(slide_ids) != len(set(slide_ids)):
        issues.append(
            ValidationIssue(
                severity="error", path="slides", message="slide_id values must be unique"
            )
        )

    # Claim slides must have evidence
    claim_types = {"insight", "impact", "recommendation"}
    for i, slide in enumerate(pack.slides):
        if slide.slide_type in claim_types:
            if not slide.blocks:
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        path=f"slides[{i}]",
                        message=(
                            f"slide '{slide.slide_id}' ({slide.slide_type}) "
                            "has no content blocks"
                        ),
                    )
                )
            else:
                has_evidence = any(
                    b.evidence_refs
                    or (b.block_type == "metric" and b.metric_name and b.metric_value)
                    or (b.block_type == "table" and b.items)
                    for b in slide.blocks
                )
                if not has_evidence:
                    issues.append(
                        ValidationIssue(
                            severity="error",
                            path=f"slides[{i}]",
                            message=f"claim slide '{slide.slide_id}' has no evidence references",
                        )
                    )

    # Evidence references must be resolvable if synthesis is provided
    if synthesis is not None:
        all_item_ids = set()
        for topic in synthesis.topics:
            all_item_ids.update(topic.items)
        for i, slide in enumerate(pack.slides):
            for j, block in enumerate(slide.blocks):
                for ev in block.evidence_refs:
                    if ev not in all_item_ids:
                        issues.append(
                            ValidationIssue(
                                severity="warning",
                                path=f"slides[{i}].blocks[{j}].evidence_refs",
                                message=f"evidence ref '{ev}' not found in synthesis items",
                            )
                        )

    # Slide count limits
    if len(pack.slides) > 150:
        issues.append(
            ValidationIssue(
                severity="warning",
                path="slides",
                message="slide count exceeds 150 — may be too long",
            )
        )

    # Title length limits
    for i, slide in enumerate(pack.slides):
        if len(slide.title) > 200:
            issues.append(
                ValidationIssue(
                    severity="warning",
                    path=f"slides[{i}].title",
                    message=f"title too long ({len(slide.title)} chars, max 200)",
                )
            )

    is_semantic_ok = not any(issue.severity == "error" for issue in issues)
    return ValidationResult(
        is_valid=is_semantic_ok,
        is_semantic_ok=is_semantic_ok,
        issues=issues,
    )


def validate_full(
    pack: PresentationPack, synthesis: SynthesisPack | None = None
) -> ValidationResult:  # noqa: E501
    """Run structural, semantic, and editorial validation."""
    struct = validate_structural(pack)
    sem = validate_semantic(pack, synthesis)
    editorial = validate_editorial_quality(pack, synthesis)
    combined_issues = struct.issues + sem.issues + editorial.issues
    return ValidationResult(
        is_valid=(struct.is_structural_ok and sem.is_semantic_ok and editorial.is_valid),
        is_structural_ok=struct.is_structural_ok,
        is_semantic_ok=sem.is_semantic_ok and editorial.is_semantic_ok,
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
            blocks.append(
                ContentBlock(
                    block_id=_make_block_id(slide_id, 1),
                    block_type="paragraph",
                    content=topic.summary,
                    evidence_refs=topic.items[:3],
                )
            )

        # Key facts as bullets
        for fact_idx, fact in enumerate(topic.key_facts, start=2):
            blocks.append(
                ContentBlock(
                    block_id=_make_block_id(slide_id, fact_idx),
                    block_type="bullets",
                    content=fact.fact,
                    items=[fact.fact],
                    evidence_refs=[fact.source_item_id] if fact.source_item_id else [],
                )
            )

        # Open questions as quote if present
        if topic.open_questions:
            q_idx = len(blocks) + 1
            for q in topic.open_questions:
                blocks.append(
                    ContentBlock(
                        block_id=_make_block_id(slide_id, q_idx),
                        block_type="quote",
                        content=q,
                    )
                )
                q_idx += 1

        slides.append(
            Slide(
                slide_id=slide_id,
                slide_type="insight",
                title=topic.title,
                subtitle="",
                blocks=blocks,
                visual_brief=f"Data visualization or key metrics for {topic.title}",
                notes="",
                has_evidence=bool(topic.key_facts),
            )
        )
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
    slides.append(
        Slide(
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
        )
    )

    # 2. Agenda slide
    agenda_id = _make_slide_id(2)
    agenda_items = [f"{t.title}" for t in synthesis_pack.topics]
    slides.append(
        Slide(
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
        )
    )

    # 3. Overview slide
    overview_id = _make_slide_id(3)
    overview_items = [
        f"{t.title}: {t.summary[:80]}..." if t.summary else t.title for t in synthesis_pack.topics
    ]
    slides.append(
        Slide(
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
        )
    )

    # 4. Topic insight slides
    insight_start = len(slides) + 1  # next slide index after cover, agenda, overview
    insight_slides = _build_topics_slides(synthesis_pack.topics, start_index=insight_start)
    slides.extend(insight_slides)

    # 5. Impact slide
    impact_id = _make_slide_id(len(slides) + 1)
    slides.append(
        Slide(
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
        )
    )

    # 6. Recommendation slide
    rec_id = _make_slide_id(len(slides) + 1)
    slides.append(
        Slide(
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
        )
    )

    return PresentationPack(
        pack_id=pack_id,
        synthesis_generation_id=synthesis_pack.generation_id,
        intent=_plan_default_intent(),
        narrative=_plan_default_narrative(),
        slides=slides,
        validation=ValidationResult(),
        trace=Trace(method="rule", fallback_used=False),
    )


# ─── LLM Enhancement ──────────────────────────────────────────


def _read_llm_config() -> dict[str, Any]:
    """Read LLM config from config.yaml.

    Returns dict with keys: base_url, model, api_key_env, timeout, max_retries.
    If config.yaml is unreadable, returns empty dict so callers can fall back.
    """
    try:
        from news_from_ai.config.loader import load_config

        config = load_config()
        llm_cfg = config.get("llm", {})
        if not isinstance(llm_cfg, dict):
            return {}
        return {
            "base_url": str(llm_cfg.get("base_url", "")).rstrip("/"),
            "model": str(llm_cfg.get("model", "")),
            "api_key_env": str(llm_cfg.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")),
            "timeout": int(llm_cfg.get("timeout", 30)),
            "max_retries": int(llm_cfg.get("max_retries", 2)),
        }
    except Exception:
        logger.warning("Failed to read LLM config, falling back to rule-only")
        return {}


def _llm_is_available(llm_config: dict[str, Any]) -> bool:
    """Check if LLM is available (has base_url and API key)."""
    if not llm_config.get("base_url"):
        return False
    api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    api_key = os.environ.get(api_key_env, "")
    if not api_key:
        return False
    return True


def _build_pack_optimization_prompt(pack: PresentationPack, synthesis: SynthesisPack) -> str:
    """Build prompt for LLM to enhance a presentation pack.

    The LLM is asked to improve narrative flow, slide titles, content ordering,
    and visual briefs — but must not change authoritative fields.
    """
    pack_dict = pack.to_dict()
    # Strip validation and trace to keep prompt concise
    pack_dict.pop("validation", None)
    pack_dict.pop("trace", None)

    # Build synthesis context summary
    topic_summaries = []
    for topic in synthesis.topics:
        topic_summaries.append(
            {
                "topic_id": topic.topic_id,
                "title": topic.title,
                "summary": topic.summary,
                "fact_count": len(topic.key_facts),
                "item_count": len(topic.items),
                "key_facts": [fact.to_dict() for fact in topic.key_facts],
                "why_it_matters": topic.why_it_matters,
                "affected_parties": topic.affected_parties,
                "risks": topic.risks,
                "opportunities": topic.opportunities,
                "watch_items": topic.watch_items,
            }
        )

    prompt = f"""You are a presentation design expert. Your task is to improve \
the following presentation pack.

## Input: Synthesis Context
{synthesis.summary.get("topic_count", 0)} topics, {synthesis.summary.get("fact_count", 0)} facts

Topics:
{json.dumps(topic_summaries, ensure_ascii=False, indent=2)}

## Input: Current Presentation Pack (JSON)
{json.dumps(pack_dict, ensure_ascii=False, indent=2)}

## Instructions
Improve the presentation pack JSON. You MUST follow these rules:
1. Do NOT change pack_id, version, synthesis_generation_id, or any slide/block IDs.
2. Do NOT remove or add slides (keep the exact same number of slides).
3. Do NOT add or remove content blocks within slides (keep the exact same blocks).
4. Improve: titles, subtitles, paragraph content, visual briefs (make them more engaging \
and professional).
5. Improve: narrative core_message, expected_takeaways, narrative_flow.
6. Do NOT rewrite content, bullets, metrics, or captions in blocks that have evidence_refs.
   Those fields contain authoritative claims. Blocks without evidence_refs may be rephrased,
   but must keep the same item count.
7. For evidence_refs: do NOT change them (they link to source items).
8. For notes: you may add helpful speaker notes.
9. Write ALL content in Chinese (the pack language).

## Output Format
Return ONLY valid JSON matching the PresentationPack schema. No markdown fences, no explanation."""
    return prompt


def _llm_enhance_pack(
    pack: PresentationPack,
    synthesis: SynthesisPack,
) -> tuple[PresentationPack | None, list[str]]:
    """Attempt to enhance the pack via LLM.

    Args:
        pack: The rule-based pack to enhance.
        synthesis: The synthesis pack for context.

    Returns:
        (enhanced_pack_or_None, errors)
        - On success: (enhanced PresentationPack, [])
        - On failure: (None, [error_messages])
    """
    llm_config = _read_llm_config()
    errors: list[str] = []

    if not _llm_is_available(llm_config):
        errors.append("LLM not configured (no API key or base_url)")
        return None, errors

    base_url = llm_config["base_url"]
    model = llm_config["model"]
    api_key_env = llm_config["api_key_env"]
    timeout = llm_config["timeout"]
    max_retries = llm_config["max_retries"]
    api_key = os.environ.get(api_key_env, "")

    prompt = _build_pack_optimization_prompt(pack, synthesis)

    for attempt in range(max_retries + 1):
        try:
            response = requests.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.3,
                },
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()

            try:
                content = data["choices"][0]["message"]["content"].strip()
            except (KeyError, IndexError, TypeError, AttributeError) as e:
                errors.append(f"LLM response parse failed (attempt {attempt + 1}): {e}")
                continue

            # Parse response as JSON
            try:
                response_data = json.loads(content)
            except (json.JSONDecodeError, TypeError) as e:
                errors.append(f"LLM JSON parse failed (attempt {attempt + 1}): {e}")
                continue

            # Validate structural integrity: must be a dict with required top keys
            if not isinstance(response_data, dict):
                errors.append(f"LLM response is not a dict (attempt {attempt + 1})")
                continue

            # Check minimal required fields
            if not response_data.get("pack_id"):
                errors.append("LLM response missing pack_id")
                continue
            if "slides" not in response_data or not isinstance(response_data["slides"], list):
                errors.append("LLM response missing slides")
                continue

            # Enforce same number of slides
            if len(response_data["slides"]) != len(pack.slides):
                errors.append(
                    f"LLM returned {len(response_data['slides'])} slides, "
                    f"expected {len(pack.slides)}"
                )
                if attempt < max_retries:
                    continue
                return None, errors

            # Security check: enforce authoritative fields
            response_data["pack_id"] = pack.pack_id
            response_data["version"] = pack.version
            response_data["synthesis_generation_id"] = pack.synthesis_generation_id

            _restore_authoritative_pack_fields(response_data, pack)

            # Structural validation
            try:
                enhanced = PresentationPack.from_dict(response_data)
                struct = validate_structural(enhanced)
                if not struct.is_structural_ok:
                    errors.append(
                        f"LLM output failed structural validation (attempt {attempt + 1})"
                    )
                    # One auto-fix attempt
                    if attempt < max_retries:
                        continue
                    return None, errors
                return enhanced, []
            except (KeyError, ValueError, TypeError) as e:
                errors.append(f"LLM pack deserialization failed (attempt {attempt + 1}): {e}")
                if attempt < max_retries:
                    continue

        except requests.exceptions.Timeout:
            errors.append(f"LLM request timed out after {timeout}s (attempt {attempt + 1})")
            if attempt < max_retries:
                continue
        except requests.exceptions.RequestException as e:
            errors.append(f"LLM request failed (attempt {attempt + 1}): {e}")
            if attempt < max_retries:
                continue
        except Exception as e:
            errors.append(f"LLM unexpected error (attempt {attempt + 1}): {e}")
            if attempt < max_retries:
                continue

    return None, errors


def _restore_authoritative_pack_fields(
    response_data: dict[str, Any], original: PresentationPack
) -> None:
    """Restore IDs, evidence refs, and evidence-backed claims after LLM rewriting."""
    slides = response_data.get("slides", [])
    if not isinstance(slides, list):
        return
    for slide_index, slide_data in enumerate(slides):
        if slide_index >= len(original.slides) or not isinstance(slide_data, dict):
            continue
        original_slide = original.slides[slide_index]
        slide_data["slide_id"] = original_slide.slide_id
        blocks = slide_data.get("blocks", [])
        if not isinstance(blocks, list):
            continue
        for block_index, block_data in enumerate(blocks):
            if block_index >= len(original_slide.blocks) or not isinstance(block_data, dict):
                continue
            original_block = original_slide.blocks[block_index]
            block_data["block_id"] = original_block.block_id
            block_data["evidence_refs"] = list(original_block.evidence_refs)
            if original_block.evidence_refs:
                block_data["block_type"] = original_block.block_type
                block_data["content"] = original_block.content
                block_data["items"] = list(original_block.items)
                block_data["metric_name"] = original_block.metric_name
                block_data["metric_value"] = original_block.metric_value
                block_data["caption"] = original_block.caption


# ─── Markdown Deck Export (v0.17) ────────────────────────────


def _block_type_to_md(block: ContentBlock, indent: str = "") -> str:
    """Render a single ContentBlock as Markdown."""
    lines: list[str] = []
    if block.block_type == "paragraph":
        text = block.content.strip()
        if text:
            lines.append(f"{indent}{text}\n")
    elif block.block_type == "bullets":
        for item in block.items:
            item_text = item.strip()
            if item_text:
                lines.append(f"{indent}- {item_text}")
        if block.content.strip():
            lines.append(f"{indent}{block.content.strip()}")
    elif block.block_type == "quote":
        text = block.content.strip()
        if text:
            lines.append(f"{indent}> {text}")
    elif block.block_type == "metric":
        name = block.metric_name.strip()
        value = block.metric_value.strip()
        if name and value:
            lines.append(f"{indent}| {name} | {value} |")
        elif value:
            lines.append(f"{indent}**{value}**")
        if block.content.strip():
            lines.append(f"{indent}{block.content.strip()}")
    elif block.block_type == "table":
        if block.items:
            header = f"{indent}| {' | '.join(block.items)} |"
            lines.append(header)
            lines.append(f"{indent}| {' | '.join('---' for _ in block.items)} |")
        if block.content.strip():
            lines.append(f"{indent}{block.content.strip()}")
    # Add evidence references as footnotes
    if block.evidence_refs:
        refs = ", ".join(f"`{r}`" for r in block.evidence_refs)
        lines.append(f"{indent}<!-- evidence: {refs} -->")
    return "\n".join(lines)


def _slide_type_label(slide_type: str) -> str:
    """Return a human-readable label for a slide type."""
    labels = {
        "cover": "封面",
        "agenda": "议程",
        "overview": "概览",
        "insight": "洞察",
        "impact": "影响",
        "recommendation": "建议",
        "conclusion": "结论",
        "custom": "自定义",
    }
    return labels.get(slide_type, slide_type)


def export_markdown_deck(pack: PresentationPack) -> str:
    """Generate a Marp-compatible Markdown deck from a presentation pack.

    Args:
        pack: The finalized presentation pack.

    Returns:
        Complete Markdown string with Marp frontmatter and --- page breaks.
    """
    lines: list[str] = []

    # Marp frontmatter
    lines.append("---")
    lines.append("marp: true")
    lines.append("theme: uncover")
    lines.append("class:")
    lines.append("  - lead")
    lines.append("  - invert")
    lines.append("---\n")

    for i, slide in enumerate(pack.slides):
        if i > 0:
            lines.append("")
            lines.append("---")
            lines.append("")

        # Slide title
        if slide.title:
            lines.append(f"# {slide.title}")
        if slide.subtitle:
            lines.append(f"## {slide.subtitle}")

        lines.append("")

        # Visual brief as comment
        if slide.visual_brief:
            lines.append(f"<!-- visual_brief: {slide.visual_brief} -->")

        # Content blocks
        for block in slide.blocks:
            md = _block_type_to_md(block)
            if md.strip():
                lines.append(md)
                lines.append("")

        # Speaker notes
        if slide.notes:
            lines.append("")
            lines.append("<!--")
            lines.append(f" presenter-notes: {slide.notes}")
            lines.append(" -->")

        # Slide type as hidden comment
        lines.append(f"<!-- slide_type: {slide.slide_type} -->")

        # Evidence indicator
        if slide.has_evidence:
            lines.append("<!-- has_evidence: true -->")

    return "\n".join(lines)


@dataclass
class PresentationConfig:
    """User-configurable presentation parameters (from user_preferences.json)."""

    default_time_unit: str = "slides"
    default_time_value: int = 10
    default_tone: str = "professional"
    max_slides: int = 30
    auto_fix_structure: bool = True
    planner_mode: str = "auto"  # "auto" (LLM+rule) or "rule" (rule-only)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PresentationConfig:
        raw_mode = str(data.get("planner_mode", "auto"))
        if raw_mode not in ("auto", "rule"):
            raw_mode = "auto"
        return cls(
            default_time_unit=str(data.get("default_time_unit", "slides")),
            default_time_value=int(data.get("default_time_value", 10)),
            default_tone=str(data.get("default_tone", "professional")),
            max_slides=int(data.get("max_slides", 30)),
            auto_fix_structure=bool(data.get("auto_fix_structure", True)),
            planner_mode=raw_mode,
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
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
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
                        if (
                            state.synthesis_generation_id
                            and current_syn_id
                            and state.synthesis_generation_id != current_syn_id
                        ):
                            state.status = PRESENTATION_STATUS_STALE
                            state.error = "synthesis has changed since pack was generated"
                            # Persist stale state
                            self._write_state(state)
                    return state
            except (
                FileNotFoundError,
                PermissionError,
                OSError,
                ValueError,
                TypeError,
                KeyError,
                json.JSONDecodeError,
            ) as e:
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
            except (
                FileNotFoundError,
                PermissionError,
                OSError,
                ValueError,
                TypeError,
                KeyError,
                json.JSONDecodeError,
            ):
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
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ):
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
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
            logger.warning("Failed to read synthesis pack: %s", e)
        return None

    # ─── Plan ──────────────────────────────────────────────

    def plan(self, mode: str | None = None) -> PresentationPackState:
        """Generate the presentation pack from current synthesis.

        Uses rule-based planning by default. If LLM service is available
        and planner_mode is 'auto', attempts LLM enrichment with rule fallback.

        Args:
            mode: Optional override for planner mode ("auto" or "rule").
                  If None, uses PresentationConfig.planner_mode.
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

        # Determine planner mode: explicit override > config > default "auto"
        effective_mode = mode or self._config.planner_mode
        if effective_mode not in ("auto", "rule"):
            effective_mode = "auto"

        # Mark generating
        generating_state = PresentationPackState(
            status=PRESENTATION_STATUS_GENERATING,
            synthesis_generation_id=syn_id,
            updated_at=_now_iso(),
        )
        self._write_state(generating_state)

        try:
            # The density planner is the authoritative rule path for v0.24.
            pack = plan_density_presentation_pack(synthesis_pack)

            # Apply user config to pack
            pack.intent.time_unit = self._config.default_time_unit
            pack.intent.time_value = self._config.default_time_value
            pack.intent.tone = self._config.default_tone

            # Enforce max_slides cap
            if len(pack.slides) > self._config.max_slides:
                pack.slides = pack.slides[: self._config.max_slides]

            # LLM enhancement if available and mode allows
            llm_succeeded = False
            fallback_used = False
            fixed_after_llm = False
            generation_errors: list[str] = []

            if self._llm is not None or effective_mode == "auto":
                enhanced, errors = _llm_enhance_pack(pack, synthesis_pack)
                if enhanced is not None:
                    pack = enhanced
                    llm_succeeded = True
                elif errors:
                    generation_errors = errors
                    fallback_used = True
                    logger.info(
                        "LLM enhancement failed, falling back to rule pack. Errors: %s",
                        errors,
                    )

            # Set trace
            if llm_succeeded:
                pack.trace = Trace(
                    method="llm",
                    llm_attempted=True,
                    llm_succeeded=True,
                    fallback_used=False,
                    fixed_after_llm=fixed_after_llm,
                    generation_errors=generation_errors,
                )
            elif fallback_used:
                pack.trace = Trace(
                    method="rule",
                    llm_attempted=True,
                    llm_succeeded=False,
                    fallback_used=True,
                    fixed_after_llm=fixed_after_llm,
                    generation_errors=generation_errors,
                )
            # else: rule-only path — trace already set by plan_by_rule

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
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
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
                f"Revision conflict: expected {expected_revision}, current {current_state.revision}"
            )

        # Check state is saveable (must be draft)
        if current_state.status not in (PRESENTATION_STATUS_DRAFT, PRESENTATION_STATUS_READY):
            return False, f"Cannot save: current status is '{current_state.status}'"

        # Check stale: reject save if synthesis has changed upstream
        current_syn_id = self._read_synthesis_generation_id()
        if (
            current_state.synthesis_generation_id
            and current_syn_id
            and current_state.synthesis_generation_id != current_syn_id
        ):
            return False, (
                "Synthesis has changed since pack was generated — please replan before editing"
            )

        # Reject save when state was inferred (no state file)
        if (
            current_state.revision == 0
            and current_state.error
            and "revision unknown" in current_state.error
        ):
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
                issues=[
                    ValidationIssue(severity="error", message="no presentation pack available")
                ],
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
                f"Revision conflict: expected {expected_revision}, current {state.revision}"
            )

        # If already READY with matching revision, it's idempotent
        if state.status == PRESENTATION_STATUS_READY:
            return True, None

        # Check stale
        current_syn_id = self._read_synthesis_generation_id()
        if (
            state.synthesis_generation_id
            and current_syn_id
            and state.synthesis_generation_id != current_syn_id
        ):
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

    # ─── Markdown Deck Export (v0.17) ─────────────────────

    def export_markdown(self, expected_revision: int) -> tuple[bool, str | dict[str, Any]]:
        """Export the current pack as a Marp-compatible Markdown deck.

        Only allows export when:
        - Pack exists and is in ready status
        - Revision matches
        - Synthesis is not stale

        Args:
            expected_revision: The revision the client believes is current.
                If it doesn't match the server's revision, export is rejected.

        Returns:
            (success, result)
            On success: result is dict with keys: file_name, pack_id, revision, markdown
            On failure: result is error string
        """
        state = self.get_state()
        if state.status != PRESENTATION_STATUS_READY:
            return False, f"Cannot export: status is '{state.status}', must be 'ready'"

        if state.revision != expected_revision:
            return False, (
                f"Revision conflict: expected {expected_revision}, current {state.revision}"
            )

        # Check stale
        current_syn_id = self._read_synthesis_generation_id()
        if (
            state.synthesis_generation_id
            and current_syn_id
            and state.synthesis_generation_id != current_syn_id
        ):
            return False, "Synthesis has changed — please replan before exporting"

        pack = self.get_pack()
        if pack is None:
            return False, "No presentation pack to export"

        synthesis = self._read_synthesis_pack()
        validation = validate_full(pack, synthesis)
        if not validation.is_valid:
            errors = [issue.message for issue in validation.issues if issue.severity == "error"]
            return False, f"Validation failed: {'; '.join(errors)}"

        try:
            markdown = export_markdown_deck(pack)
            file_name = f"presentation_deck.r{state.revision}.md"

            # Publish the rendered deck atomically so callers never observe
            # a truncated revisioned artifact.
            self.paths.ensure_output_dir()
            deck_path = self.paths.presentation_deck_md
            write_text_atomic(deck_path, markdown)

            return True, {
                "file_name": file_name,
                "pack_id": pack.pack_id,
                "revision": state.revision,
                "markdown": markdown,
            }
        except Exception as e:
            logger.exception("Failed to export markdown deck: %s", e)
            return False, str(e)
