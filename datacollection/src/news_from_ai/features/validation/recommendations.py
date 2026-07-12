from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.features.candidates import CandidateExportError, build_candidate_export
from news_from_ai.features.validation import samples as sample_rules
from news_from_ai.features.validation.samples import (
    DateMetrics,
    SampleMatrix,
    SampleRecommendation,
    render_sample_matrix_markdown,
)
from news_from_ai.models.candidate import CandidateFile
from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.paths import date_paths


def build_sample_matrix(root: str | Path) -> SampleMatrix:
    """Recommend validation scenarios with reusable dates and event-level duplicates."""
    root_path = Path(root).resolve()
    data_root = root_path / "output" / "datacollection"
    discovered = sample_rules._discover_candidate_dates(data_root)
    metrics: list[DateMetrics] = []
    skipped: list[dict[str, str]] = []

    for business_date in discovered:
        paths = date_paths(business_date, root_path)
        try:
            candidate_file = CandidateFile.from_dict(read_json(paths.candidate_json))
            export_result = build_candidate_export(paths)
            metrics.append(
                _measure_date(
                    candidate_file,
                    export_result.payload,
                    export_result.warnings,
                )
            )
        except CandidateExportError as exc:
            skipped.append({
                "date": business_date,
                "reason": "candidate_export_invalid",
                "detail": sample_rules._issue_summary(exc.issues),
            })
        except (OSError, KeyError, TypeError, ValueError):
            skipped.append({
                "date": business_date,
                "reason": "candidate_file_invalid",
                "detail": "候选文件无法安全解析",
            })

    recommendation_map = _recommend(metrics)
    recommendations = tuple(
        recommendation_map[name] for name in sample_rules._SCENARIO_ORDER
    )
    return SampleMatrix(
        generated_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        dates_scanned=len(discovered),
        usable_dates=len(metrics),
        recommendations=recommendations,
        skipped=tuple(skipped),
    )


def _measure_date(
    candidate_file: CandidateFile,
    payload: dict[str, Any],
    warnings: tuple[str, ...],
) -> DateMetrics:
    candidates = sample_rules._flatten_candidates(candidate_file)
    exported = payload.get("candidates", [])
    if not isinstance(exported, list) or len(exported) != len(candidates):
        raise ValueError("candidate/export count mismatch")

    stats = payload.get("stats", {})
    database_available = not any(
        "news_store.db 不存在" in warning for warning in warnings
    )
    count = len(candidates)
    matched_count = _matched_count(exported, stats, database_available)

    summary_count = 0
    content_count = 0
    external_evidence_count = 0
    hn_count = 0
    max_hn_heat = 0.0
    incomplete_count = 0

    for candidate, raw_exported in zip(candidates, exported, strict=True):
        item = raw_exported if isinstance(raw_exported, dict) else {}
        has_summary = bool(str(item.get("summaryOriginal", "")).strip())
        has_content = bool(str(item.get("contentExcerpt", "")).strip())
        evidence = item.get("evidence", [])
        has_external_evidence = isinstance(evidence, list) and len(evidence) > 1
        matched = _database_matched(item, database_available)

        summary_count += int(has_summary)
        content_count += int(has_content)
        external_evidence_count += int(has_external_evidence)
        incomplete_count += int(not has_summary or not has_content or not matched)

        if sample_rules._is_hn_candidate(candidate):
            hn_count += 1
            max_hn_heat = max(
                max_hn_heat,
                sample_rules._finite_number(item.get("sourceHeat")),
            )

    duplicate_indexes = _event_duplicate_indexes(exported)
    duplicate_count = len(duplicate_indexes)

    return DateMetrics(
        date=candidate_file.date,
        candidate_count=count,
        database_available=database_available,
        database_match_rate=sample_rules._ratio(matched_count, count),
        summary_coverage=sample_rules._ratio(summary_count, count),
        content_coverage=sample_rules._ratio(content_count, count),
        external_evidence_coverage=sample_rules._ratio(
            external_evidence_count,
            count,
        ),
        hn_count=hn_count,
        max_hn_heat=max_hn_heat,
        duplicate_count=duplicate_count,
        duplicate_ratio=sample_rules._ratio(duplicate_count, count),
        incomplete_count=incomplete_count,
        incomplete_ratio=sample_rules._ratio(incomplete_count, count),
        warning_count=len(warnings),
    )


def _event_duplicate_indexes(exported: list[Any]) -> set[int]:
    groups: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    for index, raw_item in enumerate(exported):
        if not isinstance(raw_item, dict):
            continue
        group_id = str(raw_item.get("duplicateGroupId") or "").strip()
        if not group_id.startswith("event-"):
            continue
        groups.setdefault(group_id, []).append((index, raw_item))

    duplicate_indexes: set[int] = set()
    for members in groups.values():
        if len(members) < 2:
            continue
        families = {
            family
            for _, item in members
            for family in _source_families(item.get("multiSources"))
            if family
        }
        if len(families) < 2:
            continue
        duplicate_indexes.update(index for index, _ in members)
    return duplicate_indexes


def _source_families(value: Any) -> set[str]:
    if not isinstance(value, list):
        return set()
    return {
        family
        for family in (sample_rules._source_family(item) for item in value)
        if family
    }


def _matched_count(
    exported: list[Any],
    stats: Any,
    database_available: bool,
) -> int:
    if not database_available:
        return 0
    if isinstance(stats, dict):
        value = stats.get("databaseMatchedCount")
        if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
            return min(value, len(exported))
    return sum(
        int(_database_matched(item, True))
        for item in exported
        if isinstance(item, dict)
    )


def _database_matched(item: dict[str, Any], database_available: bool) -> bool:
    if not database_available:
        return False
    match = item.get("match")
    return isinstance(match, dict) and match.get("databaseMatched") is True


def _recommend(metrics: list[DateMetrics]) -> dict[str, SampleRecommendation]:
    selected: dict[str, SampleRecommendation] = {}

    selected["high_hn"] = _pick(
        "high_hn",
        metrics,
        predicate=lambda item: item.hn_count > 0,
        key=lambda item: (
            item.max_hn_heat,
            item.hn_count,
            item.database_match_rate,
            item.content_coverage,
            item.candidate_count,
            item.date,
        ),
        reason=lambda item: (
            f"HN 候选 {item.hn_count} 条，最高热度 {item.max_hn_heat:g}。"
        ),
    )
    selected["duplicate"] = _pick(
        "duplicate",
        metrics,
        predicate=lambda item: item.duplicate_count >= 2,
        key=lambda item: (
            item.duplicate_ratio,
            item.duplicate_count,
            item.database_match_rate,
            item.content_coverage,
            -item.incomplete_ratio,
            item.date,
        ),
        reason=lambda item: (
            f"同一跨来源事件组中的重复候选 {item.duplicate_count} 条，"
            f"占比 {item.duplicate_ratio:.0%}。"
        ),
    )
    selected["sparse"] = _pick_sparse(metrics)
    selected["incomplete"] = _pick(
        "incomplete",
        metrics,
        predicate=lambda item: item.incomplete_count > 0 or item.warning_count > 0,
        key=lambda item: (
            item.incomplete_ratio,
            1.0 - item.database_match_rate,
            item.warning_count,
            -item.candidate_count,
            item.date,
        ),
        reason=lambda item: (
            f"不完整占比 {item.incomplete_ratio:.0%}，数据库匹配率 "
            f"{item.database_match_rate:.0%}，警告 {item.warning_count} 条。"
        ),
    )
    selected["normal"] = _pick(
        "normal",
        metrics,
        predicate=sample_rules._is_normal_candidate,
        key=lambda item: (sample_rules._normal_score(item), item.date),
        reason=lambda item: (
            f"候选 {item.candidate_count} 条，数据库匹配率 "
            f"{item.database_match_rate:.0%}，正文覆盖率 "
            f"{item.content_coverage:.0%}，不完整率 {item.incomplete_ratio:.0%}。"
        ),
    )
    return selected


def _pick(
    scenario: str,
    metrics: list[DateMetrics],
    *,
    predicate: Callable[[DateMetrics], bool],
    key: Callable[[DateMetrics], Any],
    reason: Callable[[DateMetrics], str],
) -> SampleRecommendation:
    candidates = [item for item in metrics if predicate(item)]
    if not candidates:
        return SampleRecommendation(
            scenario=scenario,
            status="unavailable",
            reason="没有找到满足该场景的日期。",
        )
    chosen = max(candidates, key=key)
    return SampleRecommendation(
        scenario=scenario,
        status="recommended",
        reason=reason(chosen),
        metrics=chosen,
    )


def _pick_sparse(metrics: list[DateMetrics]) -> SampleRecommendation:
    candidates = [item for item in metrics if item.candidate_count > 0]
    if not candidates:
        return SampleRecommendation(
            scenario="sparse",
            status="unavailable",
            reason="没有找到包含候选的日期。",
        )
    chosen = min(candidates, key=lambda item: (item.candidate_count, item.date))
    return SampleRecommendation(
        scenario="sparse",
        status="recommended",
        reason=f"候选仅 {chosen.candidate_count} 条，为历史数据中最稀疏的一天。",
        metrics=chosen,
    )


__all__ = [
    "DateMetrics",
    "SampleMatrix",
    "SampleRecommendation",
    "build_sample_matrix",
    "render_sample_matrix_markdown",
]
