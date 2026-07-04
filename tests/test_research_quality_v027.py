"""Tests for v0.27 research quality enhancement."""
from __future__ import annotations

from typing import Any

from news_from_ai.features.editorial_quality import (
    build_evidence_quality_summary,
    compute_evidence_coverage,
    compute_independent_source_count,
    detect_conflicting_claims,
    enhance_topic_evidence,
)
from news_from_ai.features.synthesis.schema import (
    KeyFact,
    SynthesisTopic,
)


def _make_topic(
    topic_id: str,
    facts: list[dict[str, Any]],
    items: list[str],
) -> SynthesisTopic:
    key_facts = [
        KeyFact(
            fact_id=f.get("fact_id", f"f-{i}"),
            fact=f.get("fact", "A fact"),
            source_item_id=f.get("source_item_id", "item-1"),
            source_url=f.get("source_url", ""),
            confidence=f.get("confidence", "medium"),
            verification_status=f.get("verification_status", "unverified"),
            source_names=f.get("source_names", []),
            evidence_urls=f.get("evidence_urls", []),
        )
        for i, f in enumerate(facts)
    ]
    return SynthesisTopic(
        topic_id=topic_id,
        title="Test Topic",
        items=items,
        key_facts=key_facts,
    )


# ─── KeyFact new fields ──────────────────────────────────────


def test_keyfact_new_fields_defaults() -> None:
    """New KeyFact fields default correctly for backward compatibility."""
    kf = KeyFact(fact_id="f1", fact="test", source_item_id="i1")
    assert kf.verification_status == "unverified"
    assert kf.source_names == []
    assert kf.evidence_excerpts == []
    assert kf.evidence_urls == []


def test_keyfact_new_fields_roundtrip() -> None:
    """KeyFact new fields survive to_dict/from_dict roundtrip."""
    kf = KeyFact(
        fact_id="f1", fact="test", source_item_id="i1",
        verification_status="verified",
        source_names=["Source A", "Source B"],
        evidence_urls=["https://a.com", "https://b.com"],
    )
    data = kf.to_dict()
    restored = KeyFact.from_dict(data)
    assert restored.verification_status == "verified"
    assert restored.source_names == ["Source A", "Source B"]
    assert restored.evidence_urls == ["https://a.com", "https://b.com"]


def test_keyfact_from_dict_old_data() -> None:
    """Old data without new fields loads with defaults."""
    old = {"fact_id": "f1", "fact": "test", "source_item_id": "i1"}
    kf = KeyFact.from_dict(old)
    assert kf.verification_status == "unverified"
    assert kf.source_names == []


# ─── SynthesisTopic new fields ────────────────────────────────


def test_synthesis_topic_new_fields_defaults() -> None:
    """New SynthesisTopic fields default correctly."""
    t = SynthesisTopic(topic_id="t1", title="Test")
    assert t.evidence_coverage == 0.0
    assert t.independent_source_count == 0
    assert t.conflicting_claims == []


def test_synthesis_topic_new_fields_roundtrip() -> None:
    """SynthesisTopic new fields survive roundtrip."""
    t = SynthesisTopic(
        topic_id="t1", title="Test",
        evidence_coverage=0.75,
        independent_source_count=3,
        conflicting_claims=["disagreement found"],
    )
    data = t.to_dict()
    restored = SynthesisTopic.from_dict(data)
    assert restored.evidence_coverage == 0.75
    assert restored.independent_source_count == 3
    assert restored.conflicting_claims == ["disagreement found"]


# ─── Evidence Coverage ────────────────────────────────────────


def test_evidence_coverage_full() -> None:
    """All facts have multiple sources => full coverage."""
    topic = _make_topic("t1", [
        {"source_names": ["A", "B"], "evidence_urls": ["https://a.com"]},
        {"source_names": ["C", "D"], "evidence_urls": ["https://c.com"]},
    ], ["i1", "i2"])
    cov = compute_evidence_coverage(topic, {"i1": "A"})
    assert cov == 1.0


def test_evidence_coverage_partial() -> None:
    """Half facts have multiple sources => 0.5."""
    topic = _make_topic("t1", [
        {"source_names": ["A", "B"]},
        {"source_names": ["A"]},
    ], ["i1", "i2"])
    cov = compute_evidence_coverage(topic, {"i1": "A", "i2": "A"})
    assert cov == 0.5


def test_evidence_coverage_zero() -> None:
    """No facts with multiple sources => 0.0."""
    topic = _make_topic("t1", [
        {"source_names": ["A"]},
        {"source_names": ["A"]},
    ], ["i1", "i2"])
    cov = compute_evidence_coverage(topic, {"i1": "A", "i2": "A"})
    assert cov == 0.0


def test_evidence_coverage_no_facts() -> None:
    """No key facts => coverage is 0.0."""
    topic = _make_topic("t1", [], [])
    cov = compute_evidence_coverage(topic, {})
    assert cov == 0.0


# ─── Independent Source Count ─────────────────────────────────


def test_independent_source_count() -> None:
    """Counts distinct sources across items and facts."""
    topic = _make_topic("t1", [
        {"source_names": ["Source A"]},
        {"source_names": ["Source B"]},
    ], ["i1", "i2"])
    count = compute_independent_source_count(
        topic, {"i1": "TechCrunch", "i2": "Source B"}
    )
    # "Source B" from fact + "TechCrunch" from item = 2 (Source A only in fact->sourcenames)
    # Actually: source_names from facts: "Source A", "Source B"
    # source_by_item: "TechCrunch", "Source B"
    # Unique: {"Source A", "Source B", "TechCrunch"} = 3
    assert count == 3


def test_independent_source_no_items() -> None:
    """No items => count from fact source_names."""
    topic = _make_topic("t1", [
        {"source_names": ["Source A"]},
    ], [])
    count = compute_independent_source_count(topic, {})
    assert count == 1


# ─── Conflicting Claims ───────────────────────────────────────


def test_conflicting_claims_detected() -> None:
    """Opposing terms are flagged as conflicting."""
    topic = _make_topic("t1", [
        {"fact": "收入增长 20%"},
        {"fact": "利润下降 5%"},
    ], ["i1", "i2"])
    conflicts = detect_conflicting_claims(topic)
    assert any("增长" in c and "下降" in c for c in conflicts)


def test_conflicting_claims_mixed_confidence() -> None:
    """Mixed confidence levels are flagged."""
    topic = _make_topic("t1", [
        {"fact": "Fact A", "confidence": "high"},
        {"fact": "Fact B", "confidence": "low"},
    ], ["i1", "i2"])
    conflicts = detect_conflicting_claims(topic)
    assert any("置信度" in c for c in conflicts)


def test_conflicting_claims_none() -> None:
    """No conflicts when all facts are consistent."""
    topic = _make_topic("t1", [
        {"fact": "收入增长 20%"},
        {"fact": "市场份额增加"},
    ], ["i1", "i2"])
    conflicts = detect_conflicting_claims(topic)
    assert len(conflicts) == 0


# ─── Build Evidence Quality Summary ──────────────────────────


def test_build_evidence_quality_summary() -> None:
    """build_evidence_quality_summary returns structured metrics."""
    topics = [
        _make_topic("t1", [
            {"source_names": ["A", "B"]},
            {"source_names": ["A"]},
        ], ["i1", "i2"]),
    ]
    source_by_item = {"i1": "TechCrunch", "i2": "The Verge"}
    summary = build_evidence_quality_summary(topics, source_by_item)
    assert "evidence_coverage" in summary
    assert "mean_independent_sources" in summary
    assert "topics_with_conflicts" in summary


def test_build_evidence_quality_empty() -> None:
    """Empty topics returns zero metrics."""
    summary = build_evidence_quality_summary([], {})
    assert summary["evidence_coverage"] == 0.0
    assert summary["mean_independent_sources"] == 0


# ─── Enhance Topic Evidence ──────────────────────────────────


def test_enhance_topic_evidence_populates_fields() -> None:
    """enhance_topic_evidence fills evidence fields from metadata."""
    topic = _make_topic("t1", [
        {"fact": "Test fact", "source_item_id": "i1"},
    ], ["i1"])
    source_by_item = {"i1": "TechCrunch"}
    item_metadata = {"i1": {"source_name": "TechCrunch"}}
    enhanced = enhance_topic_evidence(topic, source_by_item, item_metadata)
    assert enhanced.evidence_coverage >= 0.0
    assert enhanced.independent_source_count >= 1
    assert enhanced.conflicting_claims is not None


def test_enhance_topic_sets_fact_source_names() -> None:
    """enhance_topic_evidence populates fact.source_names from metadata."""
    topic = _make_topic("t1", [
        {"fact": "Fact", "source_item_id": "i1"},
    ], ["i1"])
    source_by_item = {"i1": "TechCrunch"}
    item_metadata = {"i1": {"source_name": "TechCrunch"}}
    enhanced = enhance_topic_evidence(topic, source_by_item, item_metadata)
    assert len(enhanced.key_facts) == 1
    assert "TechCrunch" in enhanced.key_facts[0].source_names