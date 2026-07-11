from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from news_from_ai.models.candidate import CandidateFile, CandidateItem
from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.news_store.dedup import make_dedup_key, normalize_url
from news_from_ai.storage.news_store.models import NewsItem
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import DatePaths

_SCHEMA_VERSION = "1.0"
_MAX_CONTENT_CHARS = 6000
_MAX_SUMMARY_CHARS = 2000
_MAX_EVIDENCE = 20
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_LANGUAGE_RE = re.compile(r"^[A-Za-z]{2,8}([_-][A-Za-z0-9]{1,8})*$")


class CandidateExportError(ValueError):
    """Raised when deterministic candidate export validation fails."""

    def __init__(self, issues: list[dict[str, Any]]) -> None:
        super().__init__("候选导出失败")
        self.issues = issues


@dataclass(frozen=True)
class CandidateExportResult:
    payload: dict[str, Any]
    warnings: tuple[str, ...] = ()


def build_candidate_export(paths: DatePaths) -> CandidateExportResult:
    """Build a stable ChatGPT candidate batch without changing runtime state.

    ``candidate.json`` defines membership in the daily candidate pool. When an
    existing ``news_store.db`` is available, matching ``NewsItem`` facts enrich
    the export. Missing databases or unmatched rows degrade to candidate-file
    facts and are reported as warnings; no database is ever created.
    """
    issues: list[dict[str, Any]] = []
    warnings: list[str] = []

    if not _DATE_RE.match(paths.date):
        raise CandidateExportError([{"field": "date", "message": "日期必须为 YYYY-MM-DD"}])
    if not paths.candidate_json.is_file():
        raise CandidateExportError([
            {"field": "candidateFile", "message": "指定日期没有 candidate.json"}
        ])

    try:
        candidate_file = CandidateFile.from_dict(read_json(paths.candidate_json))
    except (KeyError, TypeError, ValueError) as exc:
        raise CandidateExportError([
            {"field": "candidateFile", "message": f"候选文件格式无效: {type(exc).__name__}"}
        ]) from exc

    if candidate_file.date != paths.date:
        raise CandidateExportError([
            {"field": "date", "message": "候选文件日期与请求日期不一致"}
        ])

    repo: SQLiteNewsRepository | None = None
    if paths.news_store_db.is_file():
        repo = SQLiteNewsRepository(paths.news_store_db, read_only=True)
        repo.initialize()
    else:
        warnings.append("news_store.db 不存在，导出仅使用 candidate.json 中的兼容事实")

    try:
        candidates: list[dict[str, Any]] = []
        seen_urls: dict[str, int] = {}
        source_cache: dict[str, list[NewsItem]] = {}
        for index, candidate in enumerate(_flatten_candidates(candidate_file)):
            news = _find_news_item(repo, candidate, source_cache) if repo else None
            if repo is not None and news is None:
                warnings.append(f"候选 {candidate.id} 未匹配主库，使用候选文件兼容字段")

            exported, normalized = _build_item(candidate, news, index, issues, warnings)
            if normalized:
                previous = seen_urls.get(normalized)
                if previous is not None:
                    issues.append({
                        "index": index,
                        "field": "url",
                        "message": f"规范化 URL 与第 {previous + 1} 条重复",
                    })
                else:
                    seen_urls[normalized] = index
            candidates.append(exported)
    finally:
        if repo is not None:
            repo.close()

    if issues:
        raise CandidateExportError(issues)

    generated_at = _normalize_datetime(candidate_file.generated_at)
    if not generated_at:
        generated_at = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        warnings.append("候选文件 generated_at 无效，已使用当前 UTC 时间")

    return CandidateExportResult(
        payload={
            "schemaVersion": _SCHEMA_VERSION,
            "date": paths.date,
            "generatedAt": generated_at,
            "candidates": candidates,
        },
        warnings=tuple(warnings),
    )


def _flatten_candidates(candidate_file: CandidateFile) -> list[CandidateItem]:
    ordered = sorted(candidate_file.categories.values(), key=lambda category: category.order)
    return [item for category in ordered for item in category.items]


def _find_news_item(
    repo: SQLiteNewsRepository,
    candidate: CandidateItem,
    source_cache: dict[str, list[NewsItem]],
) -> NewsItem | None:
    dedup_key = make_dedup_key(
        source_id=candidate.source_id,
        title=candidate.title,
        publish_date=candidate.published_at,
        url=candidate.url or None,
    )
    matched = repo.find_news_item_by_dedup_key(dedup_key)
    if matched is not None:
        return matched

    if candidate.source_id not in source_cache:
        source_cache[candidate.source_id] = repo.list_news_items_by_source(candidate.source_id)

    try:
        candidate_url = normalize_url(candidate.url)
    except ValueError:
        return None

    for item in source_cache[candidate.source_id]:
        try:
            if normalize_url(item.url) == candidate_url:
                return item
        except ValueError:
            continue
    return None


def _build_item(
    candidate: CandidateItem,
    news: NewsItem | None,
    index: int,
    issues: list[dict[str, Any]],
    warnings: list[str],
) -> tuple[dict[str, Any], str]:
    raw_url = _first_text(news.url if news else "", candidate.url)
    normalized_url = _validated_url(raw_url, index, issues)

    item: dict[str, Any] = {
        "id": _first_text(news.id if news else "", candidate.id),
        "title": _first_text(news.title if news else "", candidate.title),
        "url": raw_url,
        "source": _first_text(
            news.source_name if news else "",
            candidate.source_name,
            candidate.source_id,
        ),
        "firstSeenAt": _first_datetime(
            news.observed_at if news else "",
            news.created_at if news else "",
            candidate.first_seen,
            news.crawled_at if news else "",
            news.published_at if news else "",
            candidate.published_at,
        ),
    }

    for field in ("id", "title", "url", "source", "firstSeenAt"):
        if not item[field]:
            issues.append({
                "index": index,
                "field": field,
                "message": f"{field} 为必填字段",
            })

    published_at = _first_datetime(
        news.published_at if news else "",
        candidate.published_at,
    )
    if published_at:
        item["publishedAt"] = published_at

    authors = _unique_texts(
        news.authors if news and news.authors else candidate.authors,
        limit=20,
    )
    if authors:
        item["authors"] = authors

    source_heat = _non_negative_number(news.source_heat if news else None)
    if source_heat is not None:
        item["sourceHeat"] = source_heat

    comments = _comments_from_metadata(news.metadata if news else {})
    if comments is not None:
        item["comments"] = comments

    language = _first_text(news.lang if news else "", candidate.lang)
    if language and _LANGUAGE_RE.match(language):
        item["language"] = language
    elif language:
        warnings.append(f"候选 {candidate.id} 的 language 无效，已省略")

    summary = _first_text(news.summary if news else "", candidate.summary)
    if summary:
        item["summaryOriginal"] = summary[:_MAX_SUMMARY_CHARS]

    content = _first_text(
        news.content_text if news else "",
        candidate.content_excerpt or "",
    )
    if content:
        item["contentExcerpt"] = content[:_MAX_CONTENT_CHARS]

    tags = _unique_texts(news.tags if news and news.tags else candidate.tags, limit=30)
    if tags:
        item["tags"] = tags

    duplicate_group = _first_text(candidate.cluster_id)
    if duplicate_group:
        item["duplicateGroupId"] = duplicate_group

    multi_sources = _unique_texts(candidate.multi_sources, limit=20)
    if multi_sources:
        item["multiSources"] = multi_sources

    evidence = _build_evidence(raw_url, news.external_links if news else candidate.external_links)
    if evidence:
        item["evidence"] = evidence

    return item, normalized_url


def _validated_url(
    value: str,
    index: int,
    issues: list[dict[str, Any]],
) -> str:
    if not value:
        return ""
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
        issues.append({
            "index": index,
            "field": "url",
            "message": "URL 仅支持带主机名的 http/https 地址",
        })
        return ""
    try:
        return normalize_url(value)
    except ValueError:
        issues.append({
            "index": index,
            "field": "url",
            "message": "URL 格式无效",
        })
        return ""


def _build_evidence(primary_url: str, external_links: list[str]) -> list[dict[str, str]]:
    evidence: list[dict[str, str]] = []
    seen: set[str] = set()
    for position, raw in enumerate([primary_url, *external_links]):
        parsed = urlparse(str(raw))
        if parsed.scheme not in {"http", "https"} or parsed.hostname is None:
            continue
        try:
            normalized = normalize_url(str(raw))
        except ValueError:
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        evidence.append({
            "type": "source" if position == 0 else _evidence_type(parsed.hostname),
            "url": str(raw),
        })
        if len(evidence) >= _MAX_EVIDENCE:
            break
    return evidence


def _evidence_type(hostname: str | None) -> str:
    host = (hostname or "").lower()
    if host == "github.com" or host.endswith(".github.com"):
        return "repository"
    if "arxiv.org" in host:
        return "paper"
    return "secondary"


def _comments_from_metadata(metadata: dict[str, Any]) -> int | None:
    for key in ("comments", "comment_count"):
        value = metadata.get(key)
        if value in (None, "") or isinstance(value, bool):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number >= 0:
            return number
    return None


def _non_negative_number(value: Any) -> int | float | None:
    if value in (None, "") or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return int(number) if number.is_integer() else number


def _normalize_datetime(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    if _DATE_RE.match(text):
        return f"{text}T00:00:00Z"
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return ""
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _first_datetime(*values: Any) -> str:
    for value in values:
        normalized = _normalize_datetime(value)
        if normalized:
            return normalized
    return ""


def _first_text(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""


def _unique_texts(values: list[Any], *, limit: int) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw in values:
        text = str(raw or "").strip()
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
        if len(result) >= limit:
            break
    return result
