from __future__ import annotations

from pathlib import Path

from news_from_ai.features.editorial_quality import (
    candidate_items_to_storyline_topics,
    compute_quality_metrics,
    count_duplicate_sentences,
    diagnose_raw_items,
    normalize_entity_tag,
    normalize_url,
    plan_density_presentation_pack,
    validate_editorial_quality,
)
from news_from_ai.features.presentation.schema import ContentBlock, PresentationPack, Slide
from news_from_ai.features.presentation.service import (
    PresentationService,
    _restore_authoritative_pack_fields,
)
from news_from_ai.features.synthesis.schema import SynthesisPack
from news_from_ai.features.synthesis.service import SynthesisService
from news_from_ai.models.candidate import CandidateItem
from news_from_ai.storage.json_io import write_json_atomic
from news_from_ai.storage.paths import DatePaths

DATE = "2026-07-01"


def _candidate(
    item_id: str,
    title: str,
    summary: str,
    url: str,
    tags: list[str],
    source_name: str = "Example",
) -> CandidateItem:
    return CandidateItem(
        id=item_id,
        cluster_id=item_id,
        category="AI",
        title=title,
        summary=summary,
        source_id=source_name.lower().replace(" ", "-"),
        source_name=source_name,
        source_type="rss",
        source_tier="primary",
        url=url,
        published_at="2026-07-01T08:00:00Z",
        first_seen="2026-07-01T08:00:00Z",
        repeat_count=1,
        multi_sources=[source_name],
        event_status="new",
        freshness_status="fresh",
        score=80,
        score_breakdown={"content_quality": 80},
        priority_label="high",
        tags=tags,
    )


def _golden_items() -> list[CandidateItem]:
    return [
        _candidate(
            "gemini-ai",
            "Google brings personalized Gemini image generation to free users in the US",
            "US free users can generate images with Gemini using personal interests "
            "and Google app context.",
            "https://example.com/google-gemini-image?utm_source=rss&ref=feed",
            ["AI", "Apps", "Gemini", "Google", "Generative AI"],
            "Example AI",
        ),
        _candidate(
            "gemini-apps",
            "Gemini adds personalized image creation for American free accounts",
            "The feature uses user interests and connected Google apps to move image "
            "generation beyond one-off prompts.",
            "https://example.com/google-gemini-image?utm_campaign=daily",
            ["Google gemini", "Gemini Nano", "Apps"],
            "Product Wire",
        ),
        _candidate(
            "anthropic-policy",
            "Anthropic offers Claude to California government agencies at a discount",
            "California agencies can procure Claude under discounted terms, making "
            "government a larger AI adoption channel.",
            "https://example.com/anthropic-california?utm_source=rss",
            ["Anthropic", "Gavin Newsom", "California", "Government & Policy"],
            "Gov AI Daily",
        ),
        _candidate(
            "anthropic-claude",
            "Claude moves into California public sector procurement",
            "The deal supports Anthropic's safety, compliance and trusted-government positioning.",
            "https://example.com/anthropic-california?ref=twitter",
            ["Anthropic", "Claude", "California", "Government and Policy"],
            "Policy Tech",
        ),
    ]


def _pack(items: list[CandidateItem]) -> SynthesisPack:
    topics = candidate_items_to_storyline_topics(items)
    return SynthesisPack(
        date=DATE,
        generation_id="syn-test",
        selection_generation_id="sel-test",
        created_at="2026-07-01T00:00:00",
        topics=topics,
        summary={
            "topic_count": len(topics),
            "storyline_count": len(topics),
            "item_count": len(items),
            "fact_count": sum(len(topic.key_facts) for topic in topics),
            "open_question_count": sum(len(topic.open_questions) for topic in topics),
        },
    )


def test_url_normalization_removes_tracking_and_detects_duplicates() -> None:
    first = normalize_url("https://www.example.com/a/b/?utm_source=rss&ref=feed&id=42")
    second = normalize_url("https://example.com/a/b?id=42&utm_campaign=daily")

    assert first == "https://example.com/a/b?id=42"
    assert second == "https://example.com/a/b?id=42"

    diagnostics = diagnose_raw_items([item.to_dict() for item in _golden_items()])
    assert diagnostics["raw_item_count"] == 4
    assert diagnostics["duplicate_group_count"] == 2
    assert diagnostics["missing_title_count"] == 0
    assert diagnostics["missing_summary_count"] == 0


def test_entity_aliases_get_normalized_with_types() -> None:
    assert normalize_entity_tag("Ai").name == "AI"
    assert normalize_entity_tag("Google gemini").name == "Google Gemini"
    assert normalize_entity_tag("Google gemini").entity_type == "product"
    assert normalize_entity_tag("Government and Policy").entity_type == "policy"


def test_golden_sample_merges_overlapping_tags_into_two_schema_topics() -> None:
    pack = _pack(_golden_items())

    assert [topic.title for topic in pack.topics] == [
        "Google Gemini个性化图像生成",
        "Anthropic进入政府采购场景",
    ]
    round_trip = SynthesisPack.from_dict(pack.to_dict())
    assert round_trip.selection_generation_id == "sel-test"
    assert round_trip.created_at == "2026-07-01T00:00:00"
    assert all(fact.fact_id for topic in round_trip.topics for fact in topic.key_facts)


def test_non_golden_sample_does_not_emit_google_anthropic_conclusion() -> None:
    pack = _pack(
        [
            _candidate(
                "openai-agent",
                "OpenAI launches a browser agent for enterprise workflows",
                "The agent automates browser tasks for business users.",
                "https://example.com/openai-agent",
                ["OpenAI", "AI", "Agent"],
            ),
            _candidate(
                "ms-copilot",
                "Microsoft upgrades Copilot voice features for Office users",
                "The update improves voice commands and meeting workflows.",
                "https://example.com/microsoft-copilot-voice",
                ["Microsoft", "Copilot", "AI"],
            ),
        ]
    )
    presentation = plan_density_presentation_pack(pack)
    joined = "\n".join(
        item for slide in presentation.slides for block in slide.blocks for item in block.items
    )

    assert "Google" not in joined
    assert "Anthropic" not in joined
    assert "OpenAI" in joined
    assert "Microsoft" in joined


def test_same_entity_different_events_are_not_merged() -> None:
    pack = _pack(
        [
            _candidate(
                "google-image",
                "Google launches Gemini image editing for consumer users",
                "The image feature targets creative workflows.",
                "https://example.com/google-image",
                ["Google", "Gemini", "Image"],
            ),
            _candidate(
                "google-search",
                "Google upgrades AI search summaries for publishers",
                "The search update changes how publisher pages are summarized.",
                "https://example.com/google-search",
                ["Google", "Search", "AI"],
            ),
        ]
    )

    assert len(pack.topics) == 2
    assert {topic.items[0] for topic in pack.topics} == {"google-image", "google-search"}


def test_chinese_paraphrases_merge_but_distinct_image_actions_do_not() -> None:
    chinese_event = [
        _candidate(
            "collaboration-a",
            "某公司推出全新企业协作功能",
            "新功能帮助团队自动整理会议内容。",
            "https://example.com/collaboration-a",
            ["某公司", "协作工具"],
        ),
        _candidate(
            "collaboration-b",
            "某公司发布面向团队的协作新能力",
            "该能力可以自动汇总会议记录。",
            "https://example.com/collaboration-b",
            ["某公司", "协作工具"],
        ),
    ]
    image_events = [
        _candidate(
            "image-editing",
            "Google launches Gemini image editing",
            "Editing lets users revise an uploaded photo.",
            "https://example.com/image-editing",
            ["Google", "Gemini"],
        ),
        _candidate(
            "image-generation",
            "Google announces Gemini image generation",
            "Generation creates new pictures from prompts.",
            "https://example.com/image-generation",
            ["Google", "Gemini"],
        ),
    ]

    assert len(candidate_items_to_storyline_topics(chinese_event)) == 1
    assert len(candidate_items_to_storyline_topics(image_events)) == 2


def test_quality_gate_allows_structural_subtitles_but_blocks_repeated_body() -> None:
    pack = _pack(_golden_items())
    presentation = plan_density_presentation_pack(pack)
    assert validate_editorial_quality(presentation, pack).is_valid is True

    presentation.slides[1].blocks.append(
        ContentBlock(
            block_id="dup-body",
            block_type="bullets",
            items=["同一句重复。", "同一句重复。"],
            evidence_refs=["gemini-ai"],
        )
    )
    validation = validate_editorial_quality(presentation, pack)
    assert validation.is_valid is False
    assert any("duplicate_sentence" in issue.message for issue in validation.issues)


def test_quality_gate_checks_titles_subtitles_and_broad_storyline_titles() -> None:
    presentation = PresentationPack(
        pack_id="presentation-test",
        slides=[
            Slide("slide-1", "cover", "AI 资讯日报", "TODO"),
            Slide("slide-2", "insight", "AI", "事件主线"),
        ],
    )

    validation = validate_editorial_quality(presentation)

    assert validation.is_valid is False
    assert any("placeholder_text: TODO" in issue.message for issue in validation.issues)
    assert any("broad_storyline_title: AI" in issue.message for issue in validation.issues)


def test_llm_restore_keeps_evidence_backed_claims_authoritative() -> None:
    original = PresentationPack(
        pack_id="presentation-test",
        slides=[
            Slide(
                "slide-1",
                "insight",
                "可信标题",
                blocks=[
                    ContentBlock(
                        "block-1",
                        "bullets",
                        items=["有证据支持的事实。"],
                        evidence_refs=["item-1"],
                    )
                ],
            )
        ],
    )
    rewritten = original.to_dict()
    rewritten["slides"][0]["slide_id"] = "invented-slide"
    rewritten["slides"][0]["blocks"][0]["items"] = ["没有证据支持的新事实。"]
    rewritten["slides"][0]["blocks"][0]["evidence_refs"] = ["invented-item"]

    _restore_authoritative_pack_fields(rewritten, original)

    block = rewritten["slides"][0]["blocks"][0]
    assert rewritten["slides"][0]["slide_id"] == "slide-1"
    assert block["items"] == ["有证据支持的事实。"]
    assert block["evidence_refs"] == ["item-1"]


def test_quality_metrics_report_valid_storyline_deck() -> None:
    pack = _pack(_golden_items())
    presentation = plan_density_presentation_pack(pack)
    validation = validate_editorial_quality(presentation, pack)
    metrics = compute_quality_metrics(presentation, pack)

    assert validation.is_valid is True
    assert 7 <= metrics.slide_count <= 10
    assert metrics.storyline_count == 2
    assert metrics.duplicate_sentence_count == 0
    assert metrics.placeholder_count == 0
    assert metrics.unsupported_claim_count == 0
    assert count_duplicate_sentences("意义、影响对象与观察项\n意义、影响对象与观察项") == 0


def test_synthesis_service_publishes_consistent_storyline_artifacts(tmp_path: Path) -> None:
    paths = DatePaths(root=tmp_path, date=DATE)
    items = _golden_items()
    write_json_atomic(
        paths.selected_json,
        {
            "date": DATE,
            "selected_at": "2026-07-01T09:00:00",
            "selection_generation_id": "sel-v024",
            "items": [item.to_dict() for item in items],
        },
    )
    write_json_atomic(
        paths.raw_json,
        {
            "date": DATE,
            "items": [
                {
                    "id": "raw-1",
                    "title": "First",
                    "summary": "Summary",
                    "url": "https://example.com/duplicate?utm_source=one",
                    "source_name": "Source A",
                },
                {
                    "id": "raw-2",
                    "title": "Second",
                    "summary": "Summary",
                    "url": "https://example.com/duplicate?utm_source=two",
                    "source_name": "Source B",
                },
            ],
        },
    )

    state = SynthesisService(paths).build()
    pack = SynthesisService(paths).get_pack()
    topic_index = SynthesisService(paths).get_topic_index()
    evidence_index = SynthesisService(paths).get_evidence_index()

    assert state.status == "ready"
    assert pack is not None
    assert topic_index is not None
    assert evidence_index is not None
    assert [(topic.topic_id, topic.title) for topic in pack.topics] == [
        (topic.topic_id, topic.title) for topic in topic_index.topics
    ]
    pack_facts = {
        (fact.fact_id, fact.source_item_id) for topic in pack.topics for fact in topic.key_facts
    }
    evidence_facts = {(fact.fact_id, fact.item_id) for fact in evidence_index.facts}
    assert pack_facts == evidence_facts
    assert pack.cross_topic_insights
    assert all(topic.why_it_matters for topic in pack.topics)
    assert pack.quality["raw_item_count"] == 2
    assert pack.quality["duplicate_group_count"] == 1


def test_presentation_service_uses_combined_read_only_quality_gate(tmp_path: Path) -> None:
    paths = DatePaths(root=tmp_path, date=DATE)
    synthesis = _pack(_golden_items())
    write_json_atomic(paths.synthesis_pack_json, synthesis.to_dict())

    service = PresentationService(paths)
    state = service.plan(mode="rule")
    planned = service.get_pack()

    assert state.status == "draft"
    assert planned is not None
    assert planned.trace.method == "rule"
    assert all("Google Google" not in slide.title for slide in planned.slides)
    before_validate = paths.presentation_pack_json.read_bytes()
    validation, current_state = service.validate()
    assert validation.is_valid is True
    assert current_state.revision == state.revision
    assert paths.presentation_pack_json.read_bytes() == before_validate

    planned.slides[1].slide_id = planned.slides[0].slide_id
    write_json_atomic(paths.presentation_pack_json, planned.to_dict())
    invalid, _ = service.validate()
    assert invalid.is_valid is False
    assert any("duplicate slide_id" in issue.message for issue in invalid.issues)


def test_editorial_warning_does_not_block_quality_gate() -> None:
    items = [
        _candidate(
            f"item-{index}",
            f"Company {index} launches product {index}",
            f"Product {index} enters a distinct workflow.",
            f"https://example.com/event-{index}",
            [f"Company {index}", f"Product {index}"],
        )
        for index in range(4)
    ]
    synthesis = _pack(items)
    presentation = plan_density_presentation_pack(synthesis)
    validation = validate_editorial_quality(presentation, synthesis)

    assert any(issue.severity == "warning" for issue in validation.issues)
    assert validation.is_valid is True


def test_editorial_quality_gate_blocks_low_evidence_summary() -> None:
    synthesis = _pack(_golden_items())
    synthesis.quality = {
        "evidence_coverage": 0.25,
        "topics_with_conflicts": 0,
        "total_conflicts": 0,
    }
    presentation = plan_density_presentation_pack(synthesis)

    validation = validate_editorial_quality(presentation, synthesis)

    assert validation.is_valid is False
    assert any("low_evidence_coverage" in issue.message for issue in validation.issues)
