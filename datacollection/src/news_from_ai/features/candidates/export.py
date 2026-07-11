from __future__ import annotations

import html
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

from news_from_ai.features.candidates.contract import (
    CANDIDATE_SCHEMA_VERSION,
    MAX_CONTENT_CHARS,
    MAX_EVIDENCE,
    MAX_SUMMARY_CHARS,
)
from news_from_ai.models.candidate import CandidateFile, CandidateItem
from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.news_store.dedup import make_dedup_key, normalize_url
from news_from_ai.storage.news_store.models import NewsItem
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import DatePaths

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


@dataclass(frozen=True)
class CandidateMatch:
    news: NewsItem | None
    method: str

    @property
    def database_matched(self) -> bool:
        return self.news is not None


@dataclass(frozen=True)
class ObservationFacts:
    first_seen_at: str = ""
    latest_source_heat: int | float | None = None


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

    matched_count = 0
    try:
        candidates: list[dict[str, Any]] = []
        seen_urls: dict[str, int] = {}
        source_cache: dict[str, list[NewsItem]] = {}
        observation_cache: dict[str, ObservationFacts] = {}
        for index, candidate in enumerate(_flatten_candidates(candidate_file)):
            match = (
                _find_news_item(repo, candidate, source_cache, index, issues)
                if repo
                else CandidateMatch(None, "fallback")
            )
            if repo is not None and not match.database_matched:
                warnings.append(f"候选 {candidate.id} 未匹配主库，使用候选文件兼容字段")
            if match.database_matched:
                matched_count += 1

            observations = ObservationFacts()
            if repo is not None and match.news is not None:
                if match.news.id not in observation_cache:
                    observation_cache[match.news.id] = _observation_facts(repo, match.news.id)
                observations = observation_cache[match.news.id]

            exported, normalized = _build_item(
                candidate,
                match,
                observations,
                paths.date,
                index,
                issues,
                warnings,
            )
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
        generated_at = f"{paths.date}T00:00:00Z"
        warnings.append("候选文件 generated_at 无效，已使用业务日期零点保证可重放")

    candidate_count = len(candidates)
    fallback_count = candidate_count - matched_count
    match_rate = round(matched_count / candidate_count, 6) if candidate_count else 0.0

    return CandidateExportResult(
        payload={
            "schemaVersion": CANDIDATE_SCHEMA_VERSION,
            "date": paths.date,
            "generatedAt": generated_at,
            "stats": {
                "candidateCount": candidate_count,
                "databaseMatchedCount": matched_count,
                "fallbackCount": fallback_count,
                "matchRate": match_rate,
            },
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
    index: int,
    issues: list[dict[str, Any]],
) -> CandidateMatch:
    dedup_key = make_dedup_key(
        source_id=candidate.source_id,
        title=candidate.title,
        publish_date=candidate.published_at,
        url=candidate.url or None,
    )
    matched = repo.find_news_item_by_dedup_key(dedup_key)
    if matched is not None:
        return CandidateMatch(matched, "dedup_key")

    if candidate.source_id not in source_cache:
        source_cache[candidate.source_id] = repo.list_news_items_by_source(candidate.source_id)

    try:
        candidate_url = normalize_url(candidate.url)
    except ValueError:
        return CandidateMatch(None, "fallback")

    url_matches: list[NewsItem] = []
    for item in source_cache[candidate.source_id]:
        try:
            if normalize_url(item.url) == candidate_url:
                url_matches.append(item)
        except ValueError:
            continue

    if len(url_matches) > 1:
        issues.append({
            "index": index,
            "field": "match",
            "message": "同一来源存在多个规范化 URL 匹配项，无法确定唯一主库记录",
        })
        return CandidateMatch(None, "fallback")
    if url_matches:
        return CandidateMatch(url_matches[0], "normalized_url")
    return CandidateMatch(None, "fallback")


def _observation_facts(repo: SQLiteNewsRepository, news_item_id: str) -> ObservationFacts:
    """Resolve deterministic first-seen and latest-heat facts from observations.

    The earliest valid observation timestamp becomes ``firstSeenAt``. Source heat
    uses the most recent observation with a valid non-negative value; equal
    timestamps are ordered by ``run_id`` so replay stays deterministic.
    """
    rows = repo._fetchall(
        """SELECT run_id, observed_at, source_heat
           FROM news_observations
           WHERE news_item_id = ?""",
        (news_item_id,),
    )
    observed: list[tuple[str, str, int | float | None]] = []
    for row in rows:
        normalized = _normalize_datetime(row.get("observed_at"))
        if not normalized:
            continue
        observed.append((
            normalized,
            str(row.get("run_id") or ""),
            _non_negative_number(row.get("source_heat")),
        ))
    if not observed:
        return ObservationFacts()

    observed.sort(key=lambda item: (item[0], item[1]))
    latest_heat = next((item[2] for item in reversed(observed) if item[2] is not None), None)
    return ObservationFacts(first_seen_at=observed[0][0], latest_source_heat=latest_heat)


def _build_item(
    candidate: CandidateItem,
    match: CandidateMatch,
    observations: ObservationFacts,
    date: str,
    index: int,
    issues: list[dict[str, Any]],
    warnings: list[str],
) -> tuple[dict[str, Any], str]:
    news = match.news
    raw_url = _first_text(news.url if news else "", candidate.url)
    normalized_url = _validated_url(raw_url, index, issues)
    exported_id = _first_text(news.id if news else "", candidate.id)

    item: dict[str, Any] = {
        "id": exported_id,
        "candidateRef": f"{date}:{candidate.id}",
        "idScope": "global" if news else "batch",
        "match": {
            "method": match.method,
            "databaseMatched": match.database_matched,
        },
        "title": _clean_text(_first_text(news.title if news else "", candidate.title)),
        "url": raw_url,
        "source": _clean_text(_first_text(
            news.source_name if news else "",
            candidate.source_name,
            candidate.source_id,
        )),
        "firstSeenAt": _first_datetime(
            observations.first_seen_at,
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

    source_heat = _non_negative_number(
        observations.latest_source_heat
        if observations.latest_source_heat is not None
        else news.source_heat if news else None
    )
    if source_heat is not None:
        item["sourceHeat"] = source_heat

    comments, comments_key = _comments_from_metadata(news.metadata if news else {})
    if comments is not None:
        item["comments"] = comments
    if comments_key and comments_key != "comments":
        warnings.append(
            f"候选 {candidate.id} 使用旧 HN 评论键 {comments_key}，已规范化为 comments"
        )

    language = _first_text(news.lang if news else "", candidate.lang)
    if language and _LANGUAGE_RE.match(language):
        item["language"] = language
    elif language:
        warnings.append(f"候选 {candidate.id} 的 language 无效，已省略")

    summary = _clean_text(_first_text(news.summary if news else "", candidate.summary))
    if summary:
        item["summaryOriginal"] = summary[:MAX_SUMMARY_CHARS]

    content = _clean_text(_first_text(
        news.content_text if news else "",
        candidate.content_excerpt or "",
    ))
    if content:
        item["contentExcerpt"] = content[:MAX_CONTENT_CHARS]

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
        if len(evidence) >= MAX_EVIDENCE:
            break
    return evidence


def _evidence_type(hostname: str | None) -> str:
    host = (hostname or "").lower()
    if host == "github.com" or host.endswith(".github.com"):
        return "repository"
    if "arxiv.org" in host:
        return "paper"
    return "secondary"


def _comments_from_metadata(metadata: dict[str, Any]) -> tuple[int | None, str | None]:
    for key in ("comments", "comment_count", "num_comments"):
        value = metadata.get(key)
        if value in (None, "") or isinstance(value, bool):
            continue
        try:
            number = int(value)
        except (TypeError, ValueError):
            continue
        if number >= 0:
            return number, key
    return None, None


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


def _clean_text(value: str) -> str:
    return html.unescape(value).strip()


def _unique_texts(values: list[Any], *, limit: int) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for raw in values:
        text = _clean_text(str(raw or ""))
        if not text or text in seen:
            continue
        seen.add(text)
        result.append(text)
        if len(result) >= limit:
            break
    return result
