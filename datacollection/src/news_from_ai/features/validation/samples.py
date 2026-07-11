from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.features.candidates import CandidateExportError, build_candidate_export
from news_from_ai.models.candidate import CandidateFile, CandidateItem
from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.paths import date_paths

_DATE_DIR_RE = re.compile(r"^data_(\d{4}-\d{2}-\d{2})$")
_SOURCE_SLUG_RE = re.compile(r"[^a-z0-9]+")
_SCENARIO_ORDER = ("normal", "high_hn", "duplicate", "sparse", "incomplete")
_SCENARIO_LABELS = {
    "normal": "正常完整日",
    "high_hn": "高热度 Hacker News 日",
    "duplicate": "多来源重复日",
    "sparse": "稀疏日",
    "incomplete": "抓取不完整日",
}
_SOURCE_FAMILY_ALIASES = {
    "hn": "hacker-news",
    "hackernews": "hacker-news",
    "hacker-news-api": "hacker-news",
    "hacker-news": "hacker-news",
    "news-ycombinator-com": "hacker-news",
    "techcrunch-ai": "techcrunch",
    "techcrunch": "techcrunch",
}
_NORMAL_MIN_DATABASE_MATCH_RATE = 0.8
_NORMAL_MIN_SUMMARY_COVERAGE = 0.8
_NORMAL_MIN_CONTENT_COVERAGE = 0.8
_NORMAL_MAX_INCOMPLETE_RATIO = 0.2


@dataclass(frozen=True)
class DateMetrics:
    date: str
    candidate_count: int
    database_available: bool
    database_match_rate: float
    summary_coverage: float
    content_coverage: float
    external_evidence_coverage: float
    hn_count: int
    max_hn_heat: float
    duplicate_count: int
    duplicate_ratio: float
    incomplete_count: int
    incomplete_ratio: float
    warning_count: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "candidateCount": self.candidate_count,
            "databaseAvailable": self.database_available,
            "databaseMatchRate": round(self.database_match_rate, 4),
            "summaryCoverage": round(self.summary_coverage, 4),
            "contentCoverage": round(self.content_coverage, 4),
            "externalEvidenceCoverage": round(self.external_evidence_coverage, 4),
            "hnCount": self.hn_count,
            "maxHnHeat": self.max_hn_heat,
            "duplicateCount": self.duplicate_count,
            "duplicateRatio": round(self.duplicate_ratio, 4),
            "incompleteCount": self.incomplete_count,
            "incompleteRatio": round(self.incomplete_ratio, 4),
            "warningCount": self.warning_count,
        }


@dataclass(frozen=True)
class SampleRecommendation:
    scenario: str
    status: str
    reason: str
    metrics: DateMetrics | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "scenario": self.scenario,
            "label": _SCENARIO_LABELS[self.scenario],
            "status": self.status,
            "reason": self.reason,
        }
        if self.metrics is not None:
            data["date"] = self.metrics.date
            data["metrics"] = self.metrics.to_dict()
        return data


@dataclass(frozen=True)
class SampleMatrix:
    generated_at: str
    dates_scanned: int
    usable_dates: int
    recommendations: tuple[SampleRecommendation, ...]
    skipped: tuple[dict[str, str], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "schemaVersion": "1.0",
            "generatedAt": self.generated_at,
            "datesScanned": self.dates_scanned,
            "usableDates": self.usable_dates,
            "recommendations": [item.to_dict() for item in self.recommendations],
            "skipped": list(self.skipped),
        }


def build_sample_matrix(root: str | Path) -> SampleMatrix:
    """Recommend five representative historical dates without changing data."""
    root_path = Path(root).resolve()
    data_root = root_path / "output" / "datacollection"
    discovered = _discover_candidate_dates(data_root)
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
                "detail": _issue_summary(exc.issues),
            })
        except (OSError, KeyError, TypeError, ValueError):
            skipped.append({
                "date": business_date,
                "reason": "candidate_file_invalid",
                "detail": "候选文件无法安全解析",
            })

    recommendation_map = _recommend(metrics)
    recommendations = tuple(recommendation_map[name] for name in _SCENARIO_ORDER)
    return SampleMatrix(
        generated_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        dates_scanned=len(discovered),
        usable_dates=len(metrics),
        recommendations=recommendations,
        skipped=tuple(skipped),
    )


def render_sample_matrix_markdown(matrix: SampleMatrix) -> str:
    """Render a reviewable checklist without exposing the local root path."""
    lines = [
        "# ChatGPT 历史样本验证矩阵",
        "",
        f"生成时间：`{matrix.generated_at}`",
        "",
        f"扫描日期：{matrix.dates_scanned}；可用日期：{matrix.usable_dates}。",
        "",
        "| 场景 | 推荐日期 | 状态 | 推荐理由 |",
        "|---|---|---|---|",
    ]
    for recommendation in matrix.recommendations:
        date_value = recommendation.metrics.date if recommendation.metrics else "—"
        lines.append(
            f"| {_SCENARIO_LABELS[recommendation.scenario]} | {date_value} | "
            f"{recommendation.status} | {recommendation.reason} |"
        )

    lines.extend(["", "## 验收记录", ""])
    for recommendation in matrix.recommendations:
        label = _SCENARIO_LABELS[recommendation.scenario]
        if recommendation.metrics is None:
            lines.extend([
                f"### {label} — 未推荐",
                "",
                f"> 阻断：{recommendation.reason}",
                "",
                "该场景未生成候选文件，也不进入日报或 PPT 验收。",
                "",
            ])
            continue

        date_value = recommendation.metrics.date
        lines.extend([
            f"### {label} — {date_value}",
            "",
            "- [ ] 导出候选 JSON 并记录警告；",
            "- [ ] 检查候选 ID、原始 URL、摘要、正文和证据完整性；",
            "- [ ] 使用统一 ChatGPT 工作流完成筛选和补充研究；",
            "- [ ] 产出 5～10 条最终新闻、中文日报和 PPT；",
            "- [ ] 记录人工修订量、事实问题、证据问题和失败原因；",
            "- [ ] 与当前本地链路进行质量对比。",
            "",
        ])

    if matrix.skipped:
        lines.extend(["## 跳过的日期", ""])
        for item in matrix.skipped:
            lines.append(f"- `{item['date']}`：{item['reason']}（{item['detail']}）")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _discover_candidate_dates(data_root: Path) -> list[str]:
    if not data_root.is_dir():
        return []
    dates: list[str] = []
    for entry in data_root.iterdir():
        if not entry.is_dir() or not (entry / "candidate.json").is_file():
            continue
        match = _DATE_DIR_RE.match(entry.name)
        if match:
            dates.append(match.group(1))
    return sorted(dates)


def _measure_date(
    candidate_file: CandidateFile,
    payload: dict[str, Any],
    warnings: tuple[str, ...],
) -> DateMetrics:
    candidates = _flatten_candidates(candidate_file)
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
    duplicate_count = 0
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

        if _is_hn_candidate(candidate):
            hn_count += 1
            max_hn_heat = max(max_hn_heat, _finite_number(item.get("sourceHeat")))

        if _has_independent_multi_source_signal(item, candidate.multi_sources):
            duplicate_count += 1

    return DateMetrics(
        date=candidate_file.date,
        candidate_count=count,
        database_available=database_available,
        database_match_rate=_ratio(matched_count, count),
        summary_coverage=_ratio(summary_count, count),
        content_coverage=_ratio(content_count, count),
        external_evidence_coverage=_ratio(external_evidence_count, count),
        hn_count=hn_count,
        max_hn_heat=max_hn_heat,
        duplicate_count=duplicate_count,
        duplicate_ratio=_ratio(duplicate_count, count),
        incomplete_count=incomplete_count,
        incomplete_ratio=_ratio(incomplete_count, count),
        warning_count=len(warnings),
    )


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


def _has_independent_multi_source_signal(
    item: dict[str, Any],
    fallback_sources: list[str] | None = None,
) -> bool:
    raw_sources = item.get("multiSources")
    if not isinstance(raw_sources, list) or not raw_sources:
        raw_sources = fallback_sources or []
    families = {
        family
        for family in (_source_family(value) for value in raw_sources)
        if family
    }
    return len(families) > 1


def _source_family(value: Any) -> str:
    text = _SOURCE_SLUG_RE.sub("-", str(value or "").strip().lower()).strip("-")
    return _SOURCE_FAMILY_ALIASES.get(text, text)


def _flatten_candidates(candidate_file: CandidateFile) -> list[CandidateItem]:
    categories = sorted(
        candidate_file.categories.values(), key=lambda category: category.order
    )
    return [item for category in categories for item in category.items]


def _is_hn_candidate(candidate: CandidateItem) -> bool:
    values = (
        _source_family(candidate.source_id),
        _source_family(candidate.source_name),
        _source_family(candidate.source_type),
    )
    return "hacker-news" in values


def _finite_number(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) and number >= 0 else 0.0


def _ratio(numerator: int, denominator: int) -> float:
    return numerator / denominator if denominator > 0 else 0.0


def _issue_summary(issues: list[dict[str, Any]]) -> str:
    fields = sorted({str(issue.get("field", "unknown")) for issue in issues})
    return "字段校验失败: " + ", ".join(fields[:8])


def _recommend(metrics: list[DateMetrics]) -> dict[str, SampleRecommendation]:
    used: set[str] = set()
    selected: dict[str, SampleRecommendation] = {}

    selected["high_hn"] = _pick(
        "high_hn",
        metrics,
        used,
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
        used,
        predicate=lambda item: item.duplicate_count > 0,
        key=lambda item: (
            item.duplicate_ratio,
            item.duplicate_count,
            item.database_match_rate,
            item.content_coverage,
            -item.incomplete_ratio,
            item.date,
        ),
        reason=lambda item: (
            f"独立来源重复信号 {item.duplicate_count} 条，"
            f"占比 {item.duplicate_ratio:.0%}。"
        ),
    )
    selected["sparse"] = _pick_sparse(metrics, used)
    selected["incomplete"] = _pick(
        "incomplete",
        metrics,
        used,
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
        used,
        predicate=_is_normal_candidate,
        key=lambda item: (_normal_score(item), item.date),
        reason=lambda item: (
            f"候选 {item.candidate_count} 条，数据库匹配率 "
            f"{item.database_match_rate:.0%}，正文覆盖率 "
            f"{item.content_coverage:.0%}，不完整率 {item.incomplete_ratio:.0%}。"
        ),
    )
    return selected


def _is_normal_candidate(item: DateMetrics) -> bool:
    return (
        item.candidate_count >= 5
        and item.database_available
        and item.database_match_rate >= _NORMAL_MIN_DATABASE_MATCH_RATE
        and item.summary_coverage >= _NORMAL_MIN_SUMMARY_COVERAGE
        and item.content_coverage >= _NORMAL_MIN_CONTENT_COVERAGE
        and item.incomplete_ratio <= _NORMAL_MAX_INCOMPLETE_RATIO
    )


def _pick(
    scenario: str,
    metrics: list[DateMetrics],
    used: set[str],
    *,
    predicate: Callable[[DateMetrics], bool],
    key: Callable[[DateMetrics], Any],
    reason: Callable[[DateMetrics], str],
) -> SampleRecommendation:
    candidates = [item for item in metrics if item.date not in used and predicate(item)]
    if not candidates:
        return SampleRecommendation(
            scenario=scenario,
            status="unavailable",
            reason="没有找到满足该场景且未被其他场景占用的日期。",
        )
    chosen = max(candidates, key=key)
    used.add(chosen.date)
    return SampleRecommendation(
        scenario=scenario,
        status="recommended",
        reason=reason(chosen),
        metrics=chosen,
    )


def _pick_sparse(
    metrics: list[DateMetrics],
    used: set[str],
) -> SampleRecommendation:
    candidates = [
        item
        for item in metrics
        if item.date not in used and item.candidate_count > 0
    ]
    if not candidates:
        return SampleRecommendation(
            scenario="sparse",
            status="unavailable",
            reason="没有找到包含候选且未被其他场景占用的日期。",
        )
    chosen = min(candidates, key=lambda item: (item.candidate_count, item.date))
    used.add(chosen.date)
    return SampleRecommendation(
        scenario="sparse",
        status="recommended",
        reason=f"候选仅 {chosen.candidate_count} 条，为剩余日期中最稀疏的一天。",
        metrics=chosen,
    )


def _normal_score(item: DateMetrics) -> float:
    volume_score = min(item.candidate_count, 20) / 20
    return (
        item.database_match_rate * 3
        + item.summary_coverage
        + item.content_coverage * 2
        + item.external_evidence_coverage
        + volume_score
        - item.incomplete_ratio * 2
        - item.duplicate_ratio
        - min(item.warning_count, 10) / 10
    )
