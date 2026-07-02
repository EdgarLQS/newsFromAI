"""Editorial quality loop primitives for v0.24.

The implementation is deterministic and offline: no network calls and no LLM calls.
It builds on the existing synthesis and presentation schemas rather than creating a
parallel artifact contract.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from hashlib import sha1
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from news_from_ai.features.presentation.schema import (
    ContentBlock,
    Intent,
    Narrative,
    PresentationPack,
    Slide,
    Trace,
    ValidationIssue,
    ValidationResult,
)
from news_from_ai.features.synthesis.schema import KeyFact, SynthesisPack, SynthesisTopic
from news_from_ai.models.candidate import CandidateItem

TRACKING_QUERY_KEYS = {"fbclid", "gclid", "igshid", "mc_cid", "mc_eid", "ref", "ref_src"}
PLACEHOLDER_PATTERNS = (
    "...",
    "TODO",
    "需要人工补充",
    "人工补充",
    "待补充",
    "本日资讯涵盖多个 AI 领域的重要进展",
    "建议重点关注上述话题，结合团队具体场景进行深入讨论",
    "Data visualization or key metrics",
)
STRUCTURAL_TEXT = {
    "发生了什么",
    "意义、影响对象与观察项",
    "建议与观察清单",
    "今日三句话结论",
    "跨主线判断",
}
ENTITY_ALIASES = {
    "ai": ("AI", "domain"),
    "artificial intelligence": ("AI", "domain"),
    "generative ai": ("Generative AI", "domain"),
    "apps": ("Apps", "domain"),
    "government & policy": ("Government & Policy", "policy"),
    "government and policy": ("Government & Policy", "policy"),
    "policy": ("Government & Policy", "policy"),
    "google": ("Google", "company"),
    "alphabet": ("Google", "company"),
    "google gemini": ("Google Gemini", "product"),
    "gemini": ("Google Gemini", "product"),
    "gemini nano": ("Gemini Nano", "product"),
    "anthropic": ("Anthropic", "company"),
    "claude": ("Claude", "product"),
    "openai": ("OpenAI", "company"),
    "chatgpt": ("ChatGPT", "product"),
    "microsoft": ("Microsoft", "company"),
    "copilot": ("Microsoft Copilot", "product"),
    "california": ("California", "place"),
    "gavin newsom": ("Gavin Newsom", "person"),
}
BROAD_ENTITY_TYPES = {"domain", "policy"}
BROAD_STORYLINE_TITLES = {
    "ai",
    "apps",
    "artificialintelligence",
    "generativeai",
    "government&policy",
    "人工智能",
    "生成式ai",
    "大模型",
}
ACTION_WORDS = {
    "launch",
    "launches",
    "launched",
    "release",
    "releases",
    "released",
    "rollout",
    "rolls",
    "rolled",
    "announce",
    "announces",
    "announced",
    "introduce",
    "introduces",
    "introduced",
    "partner",
    "partners",
    "partnered",
    "adopt",
    "adopts",
    "adopted",
    "buy",
    "buys",
    "bought",
    "procure",
    "procures",
    "procured",
    "deploy",
    "deploys",
    "deployed",
    "integrate",
    "integrates",
    "integrated",
    "upgrade",
    "upgrades",
    "upgraded",
    "image",
    "personalize",
    "personalized",
    "government",
    "contract",
    "procurement",
    "policy",
    "model",
    "search",
    "browser",
    "agent",
    "video",
    "voice",
}
WORD_RE = re.compile(r"[a-z0-9\u4e00-\u9fff]+", re.IGNORECASE)
SENTENCE_SPLIT_RE = re.compile(r"(?<=[。！？.!?])\s+|[\n\r]+")


@dataclass(frozen=True)
class EditorialEntity:
    """Normalized entity with a lightweight type."""

    name: str
    entity_type: str

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "entity_type": self.entity_type}


@dataclass
class EditorialItem:
    """Normalized candidate-like item used for deterministic clustering."""

    item_id: str
    title: str
    summary: str
    url: str
    source_name: str
    published_at: str = ""
    tags: list[str] = field(default_factory=list)
    entities: list[EditorialEntity] = field(default_factory=list)
    normalized_url: str = ""
    event_terms: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class QualityMetrics:
    raw_item_count: int
    candidate_item_count: int
    duplicate_group_count: int
    selected_item_count: int
    storyline_count: int
    slide_count: int
    duplicate_sentence_count: int
    placeholder_count: int
    unsupported_claim_count: int
    single_source_storyline_count: int

    def to_dict(self) -> dict[str, int]:
        return {
            "raw_item_count": self.raw_item_count,
            "candidate_item_count": self.candidate_item_count,
            "duplicate_group_count": self.duplicate_group_count,
            "selected_item_count": self.selected_item_count,
            "storyline_count": self.storyline_count,
            "slide_count": self.slide_count,
            "duplicate_sentence_count": self.duplicate_sentence_count,
            "placeholder_count": self.placeholder_count,
            "unsupported_claim_count": self.unsupported_claim_count,
            "single_source_storyline_count": self.single_source_storyline_count,
        }


def normalize_url(url: str) -> str:
    """Normalize URL for tracking-only duplicate detection."""
    raw = url.strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    scheme = (parsed.scheme or "https").lower()
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/":
        path = path.rstrip("/")
    query_items: list[tuple[str, str]] = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=False):
        lower = key.lower()
        if lower in TRACKING_QUERY_KEYS or lower.startswith("utm_"):
            continue
        query_items.append((lower, value))
    return urlunparse((scheme, host, path, "", urlencode(sorted(query_items)), ""))


def normalize_entity_tag(tag: str) -> EditorialEntity:
    normalized = " ".join(tag.strip().replace("_", " ").split())
    alias = ENTITY_ALIASES.get(normalized.casefold())
    if alias is not None:
        return EditorialEntity(alias[0], alias[1])
    if normalized.isupper() and len(normalized) <= 5:
        return EditorialEntity(normalized, "domain")
    return EditorialEntity(normalized.title(), "entity")


def diagnose_raw_items(raw_items: list[dict[str, Any]]) -> dict[str, Any]:
    items = [normalize_editorial_item(item, idx) for idx, item in enumerate(raw_items)]
    groups = _groups_by_key(item.normalized_url or item.item_id for item in items)
    duplicate_count = sum(len(group) for group in groups.values() if len(group) > 1)
    source_counts: dict[str, int] = {}
    for item in items:
        source_counts[item.source_name] = source_counts.get(item.source_name, 0) + 1
    return {
        "raw_item_count": len(items),
        "missing_title_count": sum(1 for item in items if not item.title),
        "missing_summary_count": sum(1 for item in items if not item.summary),
        "missing_published_at_count": sum(1 for item in items if not item.published_at),
        "duplicate_group_count": sum(1 for group in groups.values() if len(group) > 1),
        "duplicate_rate": duplicate_count / len(items) if items else 0.0,
        "source_counts": source_counts,
    }


def normalize_editorial_item(raw_item: dict[str, Any], fallback_index: int = 0) -> EditorialItem:
    title = str(raw_item.get("display_title") or raw_item.get("title") or "").strip()
    summary = str(raw_item.get("display_summary") or raw_item.get("summary") or "").strip()
    url = str(raw_item.get("url") or raw_item.get("source_url") or "").strip()
    item_id = str(
        raw_item.get("id") or raw_item.get("item_id") or _stable_id(title, url, fallback_index)
    )
    tags = _string_list(raw_item.get("tags", []))
    text_entities = _entities_from_text(f"{title} {summary}")
    entities = _dedupe_entities([normalize_entity_tag(tag) for tag in tags] + text_entities)
    return EditorialItem(
        item_id=item_id,
        title=title,
        summary=summary,
        url=url,
        source_name=str(raw_item.get("source_name") or raw_item.get("source") or "unknown"),
        published_at=str(raw_item.get("published_at") or raw_item.get("published") or ""),
        tags=tags,
        entities=entities,
        normalized_url=normalize_url(url),
        event_terms=_event_terms(title, summary, tags),
    )


def candidate_items_to_storyline_topics(
    items: list[CandidateItem], facts_per_topic: int = 5
) -> list[SynthesisTopic]:
    """Cluster selected/candidate items into schema-compatible SynthesisTopic objects."""
    normalized = [normalize_editorial_item(item.to_dict(), idx) for idx, item in enumerate(items)]
    item_map = {item.id: item for item in items}
    buckets: list[list[EditorialItem]] = []
    for item in normalized:
        matching = next(
            (
                group
                for group in buckets
                if any(_same_storyline(item, existing) for existing in group)
            ),
            None,
        )
        if matching is None:
            buckets.append([item])
        else:
            matching.append(item)
    topics: list[SynthesisTopic] = []
    fact_index = 1
    for index, group in enumerate(buckets, start=1):
        topic, fact_index = _topic_from_group(group, item_map, index, fact_index, facts_per_topic)
        topics.append(topic)
    return topics


def enrich_synthesis_pack(pack: SynthesisPack) -> dict[str, Any]:
    """Return v0.24 pack-level derived fields without changing the stored schema object."""
    return {
        "cross_topic_insights": pack.cross_topic_insights or cross_topic_insights(pack.topics),
        "recommended_actions": pack.recommended_actions or recommended_actions(pack.topics),
        "quality": pack.quality
        or {"single_source_storyline_count": _single_source_topic_count(pack.topics)},
    }


def cross_topic_insights(topics: list[SynthesisTopic]) -> list[str]:
    if not topics:
        return ["今日未形成足够清晰的新闻主线，需要先补充可靠来源。"]
    names = [_main_entity_name(topic) for topic in topics]
    if len(topics) == 1:
        return [f"今日核心变量集中在{names[0]}相关事件，判断重点是后续落地速度与证据密度。"]
    joined = "、".join(names[:3])
    return [
        f"今日 AI 进展分布在{joined}等主线，竞争焦点从单点模型能力转向场景、分发和可信落地。",
        "跨主线比较时，应优先看真实用户/机构采用、数据授权边界和可持续商业价值。",
    ]


def recommended_actions(topics: list[SynthesisTopic]) -> list[str]:
    actions = []
    for topic in topics[:3]:
        entity = _main_entity_name(topic)
        actions.append(f"跟踪{entity}主线的后续产品、采购或监管节点。")
    actions.append("用场景分发、可信合规和证据密度三个维度复核 AI 新闻优先级。")
    return _unique(actions)


def plan_density_presentation_pack(synthesis: SynthesisPack) -> PresentationPack:
    """Plan a 7-10 slide PresentationPack from an existing SynthesisPack."""
    topics = synthesis.topics
    refs = _all_topic_refs(topics)
    slides: list[Slide] = [
        _slide(
            "slide-0001", "cover", "AI 资讯日报", f"{synthesis.date} · 新闻主线与判断", [], "标题页"
        ),
        _slide(
            "slide-0002",
            "insight",
            "今日三句话结论",
            "",
            [_bullets("slide-0002", 1, _takeaways_from_topics(topics), refs[:5])],
            "三项结论并列布局",
        ),
        _slide(
            "slide-0003",
            "overview",
            f"今日{len(topics)}条主线总览",
            "",
            [_bullets("slide-0003", 1, _overview_items(topics), refs[:5])],
            "双栏对比",
        ),
    ]
    next_index = 4
    for topic in topics[:3]:
        topic_refs = list(topic.items)
        slide_id = _slide_id(next_index)
        slides.append(
            _slide(
                slide_id,
                "insight",
                topic.title,
                "发生了什么",
                [_bullets(slide_id, 1, _fact_items(topic), topic_refs)],
                _visual_brief(topic, "facts"),
            )
        )
        next_index += 1
        if len(slides) >= 8:
            break
        slide_id = _slide_id(next_index)
        slides.append(
            _slide(
                slide_id,
                "impact",
                f"{topic.title}：影响判断",
                "意义、影响对象与观察项",
                [_bullets(slide_id, 1, _analysis_items(topic), topic_refs)],
                _visual_brief(topic, "analysis"),
            )
        )
        next_index += 1
        if len(slides) >= 8:
            break
    if len(topics) >= 2 and len(slides) < 9:
        slide_id = _slide_id(next_index)
        slides.append(
            _slide(
                slide_id,
                "insight",
                "跨主线判断",
                "从事件看趋势",
                [_bullets(slide_id, 1, cross_topic_insights(topics), refs[:5])],
                "主线关系图",
            )
        )
        next_index += 1
    slide_id = _slide_id(next_index)
    slides.append(
        _slide(
            slide_id,
            "recommendation",
            "建议与观察清单",
            "下一步关注什么",
            [_bullets(slide_id, 1, recommended_actions(topics), refs[:5])],
            "行动清单",
        )
    )
    if len(slides) < 7:
        slide_id = _slide_id(next_index + 1)
        slides.append(
            _slide(
                slide_id,
                "conclusion",
                "收束判断",
                "",
                [
                    _bullets(
                        slide_id, 1, ["当前信息密度有限，建议补充更多来源后再做强判断。"], refs[:5]
                    )
                ],
                "结论页",
            )
        )
    slides = slides[:10]
    pack = PresentationPack(
        pack_id=f"presentation-{synthesis.generation_id}",
        synthesis_generation_id=synthesis.generation_id,
        intent=Intent(time_value=len(slides)),
        narrative=Narrative(
            core_message="围绕事件级新闻主线给出事实、判断和行动建议。",
            logical_order="storyline_based",
            expected_takeaways=_takeaways_from_topics(topics),
            narrative_flow=(
                "cover -> takeaways -> overview -> storyline details -> "
                "implications -> actions"
            ),
        ),
        slides=slides,
        trace=Trace(method="rule", fallback_used=False),
    )
    pack.validation = validate_editorial_quality(pack, synthesis)
    return pack


def validate_editorial_quality(
    pack: PresentationPack, synthesis: SynthesisPack | None = None
) -> ValidationResult:
    issues: list[ValidationIssue] = []
    seen_titles: dict[str, str] = {}
    for slide in pack.slides:
        title_key = slide.title.strip().casefold()
        if title_key and title_key in seen_titles:
            issues.append(
                ValidationIssue(
                    "error", f"duplicate_title: {slide.title}", f"slides.{slide.slide_id}.title"
                )
            )
        seen_titles[title_key] = slide.slide_id
        if _is_broad_storyline_title(slide.title) and slide.slide_type in {"insight", "impact"}:
            issues.append(
                ValidationIssue(
                    "error",
                    f"broad_storyline_title: {slide.title}",
                    f"slides.{slide.slide_id}.title",
                )
            )
    markdown_body = _body_text_for_quality(pack)
    all_text = _all_visible_text(pack)
    for pattern in PLACEHOLDER_PATTERNS:
        if pattern in all_text:
            issues.append(ValidationIssue("error", f"placeholder_text: {pattern}", "slides"))
    dup_count = count_duplicate_sentences(markdown_body)
    if dup_count:
        issues.append(ValidationIssue("error", f"duplicate_sentence: {dup_count}", "slides"))
    unsupported = count_unsupported_claims(pack)
    if unsupported:
        issues.append(ValidationIssue("error", f"unsupported_claim: {unsupported}", "slides"))
    if synthesis is not None:
        topic_titles = {topic.title for topic in synthesis.topics}
        slide_titles = {slide.title for slide in pack.slides}
        missing = [
            title
            for title in topic_titles
            if title not in slide_titles and f"{title}：影响判断" not in slide_titles
        ]
        if missing and synthesis.topics:
            issues.append(
                ValidationIssue(
                    "warning",
                    f"storyline_missing_from_presentation: {', '.join(missing[:3])}",
                    "slides",
                )
            )
        quality = synthesis.quality if isinstance(synthesis.quality, dict) else {}
        evidence_coverage = quality.get("evidence_coverage")
        if isinstance(evidence_coverage, (int, float)) and synthesis.topics:
            if evidence_coverage < 0.5:
                issues.append(
                    ValidationIssue(
                        "error",
                        f"low_evidence_coverage: {evidence_coverage:.2f}",
                        "synthesis.quality",
                    )
                )
        topics_with_conflicts = quality.get("topics_with_conflicts")
        total_conflicts = quality.get("total_conflicts")
        if (
            isinstance(topics_with_conflicts, int)
            and topics_with_conflicts > 0
            and isinstance(total_conflicts, int)
            and total_conflicts > 0
        ):
            issues.append(
                ValidationIssue(
                    "error",
                    f"unresolved_conflicts: {total_conflicts}",
                    "synthesis.quality",
                )
            )
    has_errors = any(issue.severity == "error" for issue in issues)
    return ValidationResult(
        is_valid=not has_errors,
        is_structural_ok=not has_errors,
        is_semantic_ok=not has_errors,
        issues=issues,
    )


def count_duplicate_sentences(text: str) -> int:
    counts: dict[str, int] = {}
    for sentence in _sentences(text):
        if sentence in STRUCTURAL_TEXT:
            continue
        if len(sentence) < 6:
            continue
        counts[sentence] = counts.get(sentence, 0) + 1
    return sum(count - 1 for count in counts.values() if count > 1)


def count_placeholders(text: str) -> int:
    return sum(text.count(pattern) for pattern in PLACEHOLDER_PATTERNS)


def count_unsupported_claims(pack: PresentationPack) -> int:
    count = 0
    for slide in pack.slides:
        for block in slide.blocks:
            if block.block_type in {"paragraph", "bullets", "metric"} and not block.evidence_refs:
                body = " ".join([block.content, " ".join(block.items), block.metric_value]).strip()
                if _looks_like_claim(body):
                    count += 1
    return count


def compute_quality_metrics(pack: PresentationPack, synthesis: SynthesisPack) -> QualityMetrics:
    body = _body_text_for_quality(pack)
    quality = synthesis.quality
    item_count = int(synthesis.summary.get("item_count", 0))
    return QualityMetrics(
        raw_item_count=int(quality.get("raw_item_count", item_count)),
        candidate_item_count=int(quality.get("candidate_item_count", item_count)),
        duplicate_group_count=int(quality.get("duplicate_group_count", 0)),
        selected_item_count=int(quality.get("selected_item_count", item_count)),
        storyline_count=len(synthesis.topics),
        slide_count=len(pack.slides),
        duplicate_sentence_count=count_duplicate_sentences(body),
        placeholder_count=count_placeholders(body),
        unsupported_claim_count=count_unsupported_claims(pack),
        single_source_storyline_count=int(
            quality.get(
                "single_source_storyline_count",
                _single_source_topic_count(synthesis.topics),
            )
        ),
    )


# ─── v0.27 Research Quality Helpers ───────────────────────


def compute_evidence_coverage(
    topic: SynthesisTopic,
    source_by_item: dict[str, str],
) -> float:
    """Compute the fraction of key facts that have >=2 independent sources.

    A fact with multiple source_names or evidence_urls is considered
    cross-verified. Returns 0.0-1.0.
    """
    if not topic.key_facts:
        return 0.0
    well_sourced = 0
    for fact in topic.key_facts:
        source_count = len(set(fact.source_names)) if fact.source_names else 0
        url_count = len(set(fact.evidence_urls)) if fact.evidence_urls else 0
        if source_count >= 2 or url_count >= 2:
            well_sourced += 1
    return well_sourced / len(topic.key_facts) if topic.key_facts else 0.0


def compute_independent_source_count(
    topic: SynthesisTopic,
    source_by_item: dict[str, str],
) -> int:
    """Count distinct source names contributing items to a topic."""
    sources: set[str] = set()
    for item_id in topic.items:
        if item_id in source_by_item:
            sources.add(source_by_item[item_id])
    for fact in topic.key_facts:
        for name in fact.source_names:
            if name:
                sources.add(name)
    return len(sources)


def detect_conflicting_claims(
    topic: SynthesisTopic,
) -> list[str]:
    """Detect potentially conflicting claims within a topic.

    Looks for contradictory language patterns in fact text and
    open_questions. Returns a list of conflicting claim descriptions.
    """
    conflicts: list[str] = []
    all_texts = [fact.fact for fact in topic.key_facts] + topic.open_questions

    # Simple contradiction heuristics
    contradictory_pairs = [
        ("增长", "下降"), ("增加", "减少"), ("上升", "下降"),
        ("支持", "反对"), ("通过", "否决"), ("merge", "reject"),
        ("approve", "deny"), ("accept", "reject"),
    ]
    for a, b in contradictory_pairs:
        has_a = any(a in text for text in all_texts)
        has_b = any(b in text for text in all_texts)
        if has_a and has_b:
            conflicts.append(f"'{a}' vs '{b}' — 发现相反的主张")

    # Confidence diversity: mixed high/low facts may indicate uncertainty
    confidences = {fact.confidence for fact in topic.key_facts if fact.confidence}
    if len(confidences) > 1 and "high" in confidences and "low" in confidences:
        conflicts.append("事实置信度差异大（高/低并存）")

    # Verification diversity: both verified and contradicted facts
    statuses = {
        fact.verification_status
        for fact in topic.key_facts
        if fact.verification_status and fact.verification_status != "unverified"
    }
    if "contradicted" in statuses:
        conflicts.append("存在被证伪的事实")

    return conflicts


def build_evidence_quality_summary(
    topics: list[SynthesisTopic],
    source_by_item: dict[str, str],
) -> dict[str, Any]:
    """Build a research quality summary from synthesis topics.

    Returns a dict with coverage, source independence, and conflict metrics
    that can be merged into SynthesisPack.quality.
    """
    if not topics:
        return {"evidence_coverage": 0.0, "mean_independent_sources": 0,
                "topics_with_conflicts": 0, "total_conflicts": 0}

    coverages = [compute_evidence_coverage(t, source_by_item) for t in topics]
    source_counts = [compute_independent_source_count(t, source_by_item) for t in topics]
    conflict_lists = [detect_conflicting_claims(t) for t in topics]

    return {
        "evidence_coverage": sum(coverages) / len(coverages),
        "evidence_coverage_by_topic": {
            t.topic_id: c for t, c in zip(topics, coverages, strict=True)
        },
        "mean_independent_sources": sum(source_counts) / len(source_counts),
        "independent_sources_by_topic": {
            t.topic_id: s for t, s in zip(topics, source_counts, strict=True)
        },
        "topics_with_conflicts": sum(1 for cl in conflict_lists if cl),
        "total_conflicts": sum(len(cl) for cl in conflict_lists),
        "conflicts_by_topic": {
            t.topic_id: cl for t, cl in zip(topics, conflict_lists, strict=True) if cl
        },
    }


def enhance_topic_evidence(
    topic: SynthesisTopic,
    source_by_item: dict[str, str],
    item_metadata: dict[str, dict[str, Any]],
) -> SynthesisTopic:
    """Enrich a SynthesisTopic with evidence quality metrics and per-fact
    source tracking.

    Populates:
    - topic.evidence_coverage
    - topic.independent_source_count
    - topic.conflicting_claims
    - fact.source_names (from source items)
    """
    # Populate fact-level source_names from item metadata
    for fact in topic.key_facts:
        meta = item_metadata.get(fact.source_item_id)
        if meta and not fact.source_names:
            source_name = meta.get("source_name", "")
            if source_name:
                fact.source_names = [source_name]
        if meta and not fact.evidence_urls and fact.source_url:
            fact.evidence_urls = [fact.source_url]

    topic.evidence_coverage = compute_evidence_coverage(topic, source_by_item)
    topic.independent_source_count = compute_independent_source_count(
        topic, source_by_item
    )
    topic.conflicting_claims = detect_conflicting_claims(topic)
    return topic


def _topic_from_group(
    group: list[EditorialItem],
    item_map: dict[str, CandidateItem],
    index: int,
    fact_index: int,
    facts_per_topic: int,
) -> tuple[SynthesisTopic, int]:
    entities = _rank_entities(group)
    title = _title_for_group(group, entities)
    key_facts: list[KeyFact] = []
    for item in group[:facts_per_topic]:
        source = item_map.get(item.item_id)
        fact_text = _fact_text(item)
        key_facts.append(
            KeyFact(f"fact-{fact_index:04d}", fact_text[:200], item.item_id, item.url, "medium")
        )
        fact_index += 1
        if source is not None and source.repeat_count > 1:
            key_facts[-1].confidence = "high"
    summary = _summary_for_group(group, entities)
    topic = SynthesisTopic(
        topic_id=f"storyline-{index:04d}",
        title=title,
        summary=summary,
        items=[item.item_id for item in group],
        key_facts=key_facts,
        open_questions=_watch_items_for_group(group, entities),
        recommended_use=_recommended_use_for_group(group, entities),
        importance="high" if len({item.source_name for item in group}) > 1 else "medium",
        primary_entities=[
            entity.name for entity in entities if entity.entity_type not in BROAD_ENTITY_TYPES
        ][:4],
        event_type=_human_action(group[0].event_terms, _group_text(group)),
        why_it_matters=_why_it_matters(group, entities),
        affected_parties=_affected_parties(group, entities),
        risks=_risks_for_group(group, entities),
        opportunities=_opportunities_for_group(group, entities),
        watch_items=_watch_items_for_group(group, entities),
    )
    return topic, fact_index


def _event_fingerprint(item: EditorialItem) -> str:
    companies = [
        entity.name.casefold() for entity in item.entities if entity.entity_type == "company"
    ]
    products = [
        entity.name.casefold() for entity in item.entities if entity.entity_type == "product"
    ]
    other = [
        entity.name.casefold()
        for entity in item.entities
        if entity.entity_type not in BROAD_ENTITY_TYPES | {"company", "product"}
    ]
    primary = companies[:1] + products[:1] or other[:2] or ["unknown"]
    text = f"{item.title} {item.summary}"
    action = _human_action(item.event_terms, text).strip()
    if action == "事件进展":
        action = "|".join(item.event_terms[:3] or _tokens(item.title)[:4])
    subjects = _event_subjects(text)
    return "|".join(primary + [action] + subjects)


def _same_storyline(left: EditorialItem, right: EditorialItem) -> bool:
    if (
        left.normalized_url
        and left.normalized_url == right.normalized_url
        and _is_specific_article_url(left.normalized_url)
    ):
        return True
    return _event_fingerprint(left) == _event_fingerprint(right)


def _is_specific_article_url(url: str) -> bool:
    parsed = urlparse(url)
    return parsed.path not in {"", "/"} or bool(parsed.query)


def _group_sort_key(group: list[EditorialItem]) -> tuple[int, str]:
    sources = {item.source_name for item in group}
    return (-len(group) - len(sources), _title_for_group(group, _rank_entities(group)))


def _title_for_group(group: list[EditorialItem], entities: list[EditorialEntity]) -> str:
    first = group[0]
    company = next((entity.name for entity in entities if entity.entity_type == "company"), "")
    product = next((entity.name for entity in entities if entity.entity_type == "product"), "")
    terms = first.event_terms[:3]
    action = _human_action(terms, first.title + " " + first.summary)
    if action == "进入政府采购场景" and company:
        base = company
    elif company and product and not product.casefold().startswith(company.casefold()):
        base = f"{company} {product}"
    else:
        base = product or company or (entities[0].name if entities else "AI")
    return f"{base}{action}".strip()


def _summary_for_group(group: list[EditorialItem], entities: list[EditorialEntity]) -> str:
    main = _title_for_group(group, entities)
    count = len(group)
    sources = len({item.source_name for item in group})
    return (
        f"{main}形成一条新闻主线，包含{count}条信息、{sources}个来源，"
        "需要从事实、影响对象和后续观察项综合判断。"
    )


def _fact_text(item: EditorialItem) -> str:
    if item.summary:
        return f"{item.title}: {item.summary}"
    return item.title


def _watch_items_for_group(
    group: list[EditorialItem], entities: list[EditorialEntity]
) -> list[str]:
    name = entities[0].name if entities else "该主线"
    return [
        f"{name}后续是否出现更多独立来源确认。",
        f"{name}相关产品、采购或监管动作是否进入真实落地。",
    ]


def _why_it_matters(group: list[EditorialItem], entities: list[EditorialEntity]) -> list[str]:
    name = _primary_name(entities)
    action = _human_action(group[0].event_terms, _group_text(group))
    return [f"{name}{action}说明相关能力正在进入可验证的实际应用阶段。"]


def _affected_parties(group: list[EditorialItem], entities: list[EditorialEntity]) -> list[str]:
    name = _primary_name(entities)
    action = _human_action(group[0].event_terms, _group_text(group))
    if action == "进入政府采购场景":
        return [f"{name}、政府采购方、公共机构用户和合规团队"]
    if action == "个性化图像生成":
        return [f"{name}、内容创作者、终端用户和数据治理团队"]
    return [f"{name}、相关用户、开发者和竞争产品"]


def _risks_for_group(group: list[EditorialItem], entities: list[EditorialEntity]) -> list[str]:
    name = _primary_name(entities)
    return [f"{name}仍需证明数据边界、可靠性和规模化采用能够同时成立。"]


def _opportunities_for_group(
    group: list[EditorialItem], entities: list[EditorialEntity]
) -> list[str]:
    name = _primary_name(entities)
    return [f"{name}可借此扩大真实使用场景并形成新的分发或商业化入口。"]


def _primary_name(entities: list[EditorialEntity]) -> str:
    return next(
        (entity.name for entity in entities if entity.entity_type not in BROAD_ENTITY_TYPES),
        "该主线",
    )


def _group_text(group: list[EditorialItem]) -> str:
    return " ".join(f"{item.title} {item.summary}" for item in group)


def _recommended_use_for_group(
    group: list[EditorialItem], entities: list[EditorialEntity]
) -> list[str]:
    name = entities[0].name if entities else "该主线"
    return [f"用于跟踪{name}相关 AI 趋势", "daily_brief", "research_note"]


def _rank_entities(group: list[EditorialItem]) -> list[EditorialEntity]:
    scores: dict[tuple[str, str], int] = {}
    for item in group:
        for entity in item.entities:
            weight = 1 if entity.entity_type in BROAD_ENTITY_TYPES else 3
            scores[(entity.name, entity.entity_type)] = (
                scores.get((entity.name, entity.entity_type), 0) + weight
            )
    ranked = sorted(scores.items(), key=lambda row: (-row[1], row[0][0]))
    return [EditorialEntity(name, entity_type) for (name, entity_type), _ in ranked]


def _entities_from_text(text: str) -> list[EditorialEntity]:
    lower = text.casefold()
    entities = []
    for alias, (name, kind) in ENTITY_ALIASES.items():
        if alias in lower:
            entities.append(EditorialEntity(name, kind))
    return _dedupe_entities(entities)


def _event_terms(title: str, summary: str, tags: list[str]) -> list[str]:
    tokens = _tokens(" ".join([title, summary, " ".join(tags)]))
    terms = [token for token in tokens if token in ACTION_WORDS or len(token) > 6]
    return _unique(terms)[:8]


def _human_action(terms: list[str], text: str) -> str:
    lower = text.casefold()
    image_words = ("image", "photo", "picture", "图像", "图片", "照片")
    if any(word in lower for word in image_words) and any(
        word in lower for word in ("edit", "editing", "revise", "编辑", "修改")
    ):
        return "图像编辑"
    if any(word in lower for word in image_words) and any(
        word in lower
        for word in ("generate", "generation", "create", "personalized", "生成", "创建")
    ):
        return "个性化图像生成"
    if any(
        word in lower
        for word in ("government", "procurement", "contract", "california", "公共", "政府")
    ):
        return "进入政府采购场景"
    if any(word in lower for word in ("agent", "browser", "search")):
        return "智能入口更新"
    if any(word in lower for word in ("model", "benchmark", "reasoning")):
        return "模型能力更新"
    if any(
        word in lower
        for word in (
            "launch",
            "release",
            "announce",
            "introduce",
            "rollout",
            "发布",
            "推出",
            "上线",
        )
    ):
        return "发布更新"
    if terms:
        return " " + " ".join(terms[:2])
    return "事件进展"


def _takeaways_from_topics(topics: list[SynthesisTopic]) -> list[str]:
    if not topics:
        return ["今日信息密度不足，暂不形成强判断。"]
    names = [_main_entity_name(topic) for topic in topics[:3]]
    takeaways = [f"今日核心新闻主线集中在{'、'.join(names)}。"]
    if len(topics) >= 2:
        takeaways.append("不同主线需要按场景分发、可信合规和证据密度分别评估。")
    else:
        takeaways.append(f"{names[0]}主线仍需继续观察后续落地和独立信源。")
    takeaways.append("下一步应优先跟踪真实采用、数据授权边界和商业化路径。")
    return takeaways


def _overview_items(topics: list[SynthesisTopic]) -> list[str]:
    return [f"{topic.title}：{_short_text(topic.summary, 70)}" for topic in topics] or [
        "暂无主线。"
    ]


def _fact_items(topic: SynthesisTopic) -> list[str]:
    facts = [fact.fact for fact in topic.key_facts[:4]]
    return facts or [topic.summary]


def _analysis_items(topic: SynthesisTopic) -> list[str]:
    entity = _main_entity_name(topic)
    why = topic.why_it_matters or [f"{entity}主线体现 AI 能力从发布走向具体场景落地。"]
    affected = topic.affected_parties or [f"{entity}相关用户、开发者和竞争产品"]
    watch = topic.watch_items or topic.open_questions
    return [
        f"意义：{why[0]}",
        f"影响对象：{affected[0]}",
        f"观察项：{watch[0] if watch else f'继续跟踪{entity}的真实采用和约束条件。'}",
    ]


def _slide(
    slide_id: str,
    slide_type: str,
    title: str,
    subtitle: str,
    blocks: list[ContentBlock],
    visual: str,
) -> Slide:
    has_evidence = any(block.evidence_refs for block in blocks)
    return Slide(slide_id, slide_type, title, subtitle, blocks, visual, "", has_evidence)


def _bullets(slide_id: str, index: int, items: list[str], refs: list[str]) -> ContentBlock:
    return ContentBlock(f"{slide_id}-block-{index}", "bullets", items=items, evidence_refs=refs)


def _body_text_for_quality(pack: PresentationPack) -> str:
    parts: list[str] = []
    for slide in pack.slides:
        parts.extend([slide.notes, slide.visual_brief])
        for block in slide.blocks:
            parts.extend([block.content, block.metric_value, block.caption])
            parts.extend(block.items)
    return "\n".join(part for part in parts if part and part not in STRUCTURAL_TEXT)


def _all_visible_text(pack: PresentationPack) -> str:
    parts = [pack.narrative.core_message, *pack.narrative.expected_takeaways]
    for slide in pack.slides:
        parts.extend([slide.title, slide.subtitle, slide.notes, slide.visual_brief])
        for block in slide.blocks:
            parts.extend([block.content, block.metric_name, block.metric_value, block.caption])
            parts.extend(block.items)
    return "\n".join(part for part in parts if part)


def _is_broad_storyline_title(title: str) -> bool:
    normalized = re.sub(r"[^a-z0-9\u4e00-\u9fff&]+", "", title.casefold())
    return normalized in BROAD_STORYLINE_TITLES


def _event_subjects(text: str) -> list[str]:
    lower = text.casefold()
    subject_groups = (
        ("协作", ("collaboration", "team", "meeting", "协作", "团队", "会议")),
        ("搜索", ("search", "搜索")),
        ("语音", ("voice", "audio", "语音", "音频")),
        ("视频", ("video", "视频")),
        ("代码", ("code", "coding", "developer", "代码", "编程", "开发者")),
        ("企业", ("enterprise", "business", "企业", "商业")),
    )
    matches = [name for name, words in subject_groups if any(word in lower for word in words)]
    return matches[:1]


def _looks_like_claim(text: str) -> bool:
    if not text:
        return False
    claim_words = ("建议", "需要", "影响", "趋势", "反映", "机会", "风险", "should", "will", "must")
    return any(word in text for word in claim_words) and len(text) >= 12


def _sentences(text: str) -> list[str]:
    result: list[str] = []
    for chunk in SENTENCE_SPLIT_RE.split(text):
        value = chunk.strip().lstrip("-• ").strip()
        if value:
            result.append(value)
    return result


def _single_source_topic_count(topics: list[SynthesisTopic]) -> int:
    return sum(1 for topic in topics if len(topic.items) <= 1)


def _all_topic_refs(topics: list[SynthesisTopic]) -> list[str]:
    refs: list[str] = []
    for topic in topics:
        refs.extend(topic.items)
    return _unique(refs)


def _main_entity_name(topic: SynthesisTopic) -> str:
    if topic.primary_entities:
        return topic.primary_entities[0]
    words = topic.title.split()
    return (
        " ".join(words[:2])
        if len(words) > 1 and words[0] in {"Google", "Microsoft"}
        else words[0]
        if words
        else "该主线"
    )


def _visual_brief(topic: SynthesisTopic, mode: str) -> str:
    return f"以{topic.title}为中心的{'事实链' if mode == 'facts' else '影响对象'}示意图。"


def _short_text(text: str, limit: int) -> str:
    clean = " ".join(text.split())
    return clean if len(clean) <= limit else clean[:limit]


def _slide_id(index: int) -> str:
    return f"slide-{index:04d}"


def _tokens(text: str) -> list[str]:
    return [token.casefold() for token in WORD_RE.findall(text)]


def _unique(values: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value and value not in seen:
            seen.add(value)
            result.append(value)
    return result


def _dedupe_entities(entities: list[EditorialEntity]) -> list[EditorialEntity]:
    seen: set[tuple[str, str]] = set()
    result: list[EditorialEntity] = []
    for entity in entities:
        key = (entity.name, entity.entity_type)
        if key not in seen:
            seen.add(key)
            result.append(entity)
    return result


def _groups_by_key(keys: Iterable[str]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    for key in keys:
        groups.setdefault(key, []).append(key)
    return groups


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value if str(item).strip()]


def _stable_id(title: str, url: str, fallback_index: int) -> str:
    digest = sha1(f"{title}|{url}|{fallback_index}".encode()).hexdigest()[:12]
    return f"item-{digest}"
