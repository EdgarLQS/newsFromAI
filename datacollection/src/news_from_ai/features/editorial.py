from __future__ import annotations

import csv
from dataclasses import dataclass
from io import StringIO
from pathlib import Path
from typing import Any

from news_from_ai.features.candidates import CandidateExportError, build_candidate_export
from news_from_ai.features.candidates.contract import (
    MAX_PUBLICATION_HISTORY,
    validate_candidate_payload,
)
from news_from_ai.features.editorial_pipeline import build_candidate_pool
from news_from_ai.storage.json_io import write_json_atomic, write_text_atomic
from news_from_ai.storage.paths import DatePaths


@dataclass(frozen=True)
class EditorialPackResult:
    output_dir: Path
    candidate_count: int


_SOURCE_ROLE_NOTES = {
    "primary": "回到官方公告、产品文档或原始发布核查",
    "discovery": "只能作为线索，必须回到一手来源后才能写成事实",
    "benchmark": "保留评测口径、样本、任务和局限，不能单独作为迁移依据",
    "research": "回到论文、模型卡或仓库核查；默认进入观察层",
    "incident": "回到官方状态页或事故报告；已恢复事故不作为推荐",
}


def prepare_editorial_pack(
    paths: DatePaths,
    config: dict[str, Any] | None = None,
    *,
    refresh: bool = False,
) -> EditorialPackResult:
    """Create the deterministic handoff files for an editorial session."""
    if refresh or not paths.candidate_json.is_file():
        if config is None:
            raise ValueError("候选数据不存在，并且没有提供采集配置")
        build_candidate_pool(config, paths)
    _initialize_editorial_records(paths)
    export = build_candidate_export(paths)
    _annotate_publication_history(export.payload, paths)
    issues = validate_candidate_payload(export.payload)
    if issues:
        raise CandidateExportError(issues)
    output_dir = paths.editorial_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(output_dir / "candidates.json", export.payload)
    write_text_atomic(
        output_dir / "candidates.md",
        _render_candidate_markdown(
            export.payload,
            export.warnings,
            _manual_watchlist(config),
        ),
    )
    return EditorialPackResult(
        output_dir=output_dir,
        candidate_count=len(export.payload["candidates"]),
    )


def _initialize_editorial_records(paths: DatePaths) -> None:
    root = paths.editorial_root
    root.mkdir(parents=True, exist_ok=True)
    ledger = root / "publication-ledger.csv"
    if not ledger.exists():
        buffer = StringIO()
        csv.writer(buffer).writerow(
            ["date", "event_id", "title", "platform", "url", "published_at"]
        )
        write_text_atomic(ledger, buffer.getvalue())
    feedback = root / "weekly-feedback.md"
    if not feedback.exists():
        write_text_atomic(
            feedback,
            "# 每周反馈\n\n记录周期、阅读、收藏、转发、新增关注和典型读者反馈。\n",
        )


def _annotate_publication_history(payload: dict[str, Any], paths: DatePaths) -> None:
    history = _read_publication_history(paths.editorial_root / "publication-ledger.csv")
    for candidate in payload["candidates"]:
        event_id = str(candidate.get("duplicateGroupId") or candidate["id"])
        if event_id in history:
            candidate["publicationHistory"] = history[event_id]


def _read_publication_history(path: Path) -> dict[str, list[dict[str, str]]]:
    publications: dict[str, list[dict[str, str]]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            event_id = str(row.get("event_id") or "").strip()
            publication = {
                "date": str(row.get("date") or "").strip(),
                "platform": str(row.get("platform") or "").strip(),
                "url": str(row.get("url") or "").strip(),
                "publishedAt": str(row.get("published_at") or "").strip(),
            }
            if event_id and all(publication.values()):
                event_history = publications.setdefault(event_id, [])
                event_history.append(publication)
                del event_history[:-MAX_PUBLICATION_HISTORY]
    return publications


def _render_candidate_markdown(
    payload: dict[str, Any],
    warnings: tuple[str, ...],
    manual_watchlist: list[dict[str, str]],
) -> str:
    lines = [
        f"# {payload['date']} AI 资讯候选",
        "",
        "请核查原始来源，并只选择会影响职场人或技术从业者近期工作方式的变化。",
        "没有足够重要的内容时可以少选或不选。",
        "",
    ]
    if manual_watchlist:
        lines.extend([
            "## 官方人工检查",
            "",
            "以下官方页面或官方 X 账号不作为自动采集来源，请在定稿前人工检查近期更新：",
            "",
        ])
        for source in manual_watchlist:
            platform = source.get("platform", "web")
            lines.append(
                f"- [{source['name']}]({source['url']})（{platform}，用途："
                f"{source.get('source_role', 'discovery')}）：{source['note']}"
            )
        lines.append("")
    for index, item in enumerate(payload["candidates"], start=1):
        lines.extend(_render_candidate(index, item))
    if warnings:
        lines.extend(["## 数据警告", ""])
        lines.extend(f"- {warning}" for warning in warnings)
        lines.append("")
    return "\n".join(lines)


def _manual_watchlist(config: dict[str, Any] | None) -> list[dict[str, str]]:
    if config is None:
        return []
    sources = config.get("acquisition", {}).get("manual_watchlist", [])
    return [
        {
            "name": str(source["name"]),
            "url": str(source["url"]),
            "platform": str(source.get("platform") or "web"),
            "source_role": str(source.get("source_role") or "discovery"),
            "note": str(source.get("note") or "检查近期官方更新"),
        }
        for source in sources
        if isinstance(source, dict)
    ]


def _render_candidate(index: int, item: dict[str, Any]) -> list[str]:
    source_role = str(item.get("sourceRole", "primary"))
    lines = [
        f"## {index}. {item['title']}",
        "",
        f"- 来源：{item['source']}",
        f"- 采集用途：{source_role}",
        f"- 核查要求：{_SOURCE_ROLE_NOTES.get(source_role, _SOURCE_ROLE_NOTES['primary'])}",
        f"- 发布时间：{item.get('publishedAt', '未知')}",
        f"- 原始链接：{item['url']}",
        f"- 事件标识：{item.get('duplicateGroupId') or item['id']}",
    ]
    for publication in item.get("publicationHistory", []):
        lines.append(
            "- 已发布："
            f"{publication['date']} · {publication['platform']} · "
            f"{publication['publishedAt']} · {publication['url']}"
        )
    if item.get("summaryOriginal"):
        lines.extend(["", str(item["summaryOriginal"])])
    lines.append("")
    return lines
