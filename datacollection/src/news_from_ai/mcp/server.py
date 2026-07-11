"""Read-only MCP server for safe external AI client queries.

The v1 tool surface returns structured dictionaries and never creates, migrates,
or modifies runtime databases. Legacy string tools remain available for one
compatibility cycle.
"""
from __future__ import annotations

import os
import re
import sqlite3
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from news_from_ai.features.candidates import CandidateExportError, build_candidate_export
from news_from_ai.features.settings.service import load_user_preferences
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths

mcp = FastMCP("news-ai-mcp")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ID_RE = re.compile(r"^[^\x00-\x1f\x7f]{1,420}$")
_MAX_LIMIT = 100
_MAX_DAYS = 365
_MAX_FILTER_LENGTH = 100


def _project_root(root: str = ".") -> Path:
    """Resolve the only project root an MCP call may read from."""
    configured_root = os.environ.get("NEWS_AI_ROOT")
    return Path(configured_root if configured_root else root).resolve()


def _news_store_path(root_path: Path) -> Path:
    """Resolve the current database layout with a legacy fallback."""
    current = root_path / "dbstore" / "news_store.db"
    if current.is_file():
        return current

    legacy = root_path / "news_store.db"
    if legacy.is_file():
        return legacy

    raise FileNotFoundError("news_store.db 不存在")


def _sanitize(value: Any, max_len: int = 200) -> str:
    """Sanitize a value for legacy text output."""
    text = str(value)[:max_len]
    return re.sub(r"[^\w\s\-.,;:!?()/@']", "", text)


def _open_repo(root: str = ".") -> SQLiteNewsRepository:
    """Open the existing news database in SQLite read-only mode."""
    root_path = _project_root(root)
    db_path = _news_store_path(root_path)
    repo = SQLiteNewsRepository(db_path, read_only=True)
    repo.initialize()
    return repo


def _error(code: str, message: str, **details: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": False, "error": {"code": code, "message": message}}
    if details:
        payload["error"].update(details)
    return payload


def _success(data: dict[str, Any], *, warnings: list[str] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"ok": True, "data": data}
    if warnings:
        payload["warnings"] = warnings
    return payload


def _validate_date(date: str) -> dict[str, Any] | None:
    if not _DATE_RE.fullmatch(date):
        return _error("invalid_argument", "date 必须为 YYYY-MM-DD")
    return None


def _validate_range(
    value: int,
    *,
    field: str,
    minimum: int,
    maximum: int,
) -> dict[str, Any] | None:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        return _error(
            "invalid_argument",
            f"{field} 必须是 {minimum} 到 {maximum} 之间的整数",
        )
    return None


def _validate_filter(value: str | None, *, field: str) -> dict[str, Any] | None:
    if value is None:
        return None
    if not value.strip() or len(value) > _MAX_FILTER_LENGTH:
        return _error(
            "invalid_argument",
            f"{field} 必须是 1 到 {_MAX_FILTER_LENGTH} 个字符",
        )
    return None


def _database_error(exc: BaseException) -> dict[str, Any]:
    if isinstance(exc, FileNotFoundError):
        return _error("not_found", "没有可用的新闻数据库")
    if isinstance(exc, sqlite3.OperationalError) and "locked" in str(exc).lower():
        return _error("database_locked", "新闻数据库当前被锁定，请稍后重试")
    if isinstance(exc, sqlite3.DatabaseError):
        return _error("database_error", "新闻数据库无法只读查询")
    return _error("internal_error", "只读查询失败")


def _load_candidate_batch(
    date: str,
    root: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    invalid = _validate_date(date)
    if invalid:
        return None, invalid
    try:
        result = build_candidate_export(date_paths(date, _project_root(root)))
    except CandidateExportError as exc:
        return None, _error(
            "invalid_candidate_batch",
            "候选批次不可用",
            issues=exc.issues,
        )
    except (FileNotFoundError, sqlite3.DatabaseError) as exc:
        return None, _database_error(exc)
    except Exception:
        return None, _error("internal_error", "候选批次查询失败")
    return {
        "payload": result.payload,
        "warnings": list(result.warnings),
    }, None


def _candidate_matches(item: dict[str, Any], *, source: str | None, topic: str | None) -> bool:
    if source and source.casefold() not in str(item.get("source", "")).casefold():
        return False
    if not topic:
        return True
    haystack = " ".join([
        str(item.get("title", "")),
        str(item.get("summaryOriginal", "")),
        str(item.get("duplicateGroupId", "")),
        " ".join(str(tag) for tag in item.get("tags", [])),
    ]).casefold()
    return topic.casefold() in haystack


@mcp.tool()
def list_candidates(
    date: str,
    limit: int = 20,
    source: str | None = None,
    topic: str | None = None,
    root: str = ".",
) -> dict[str, Any]:
    """List a bounded, filtered candidate batch for one business date."""
    invalid = _validate_range(limit, field="limit", minimum=1, maximum=_MAX_LIMIT)
    invalid = invalid or _validate_filter(source, field="source")
    invalid = invalid or _validate_filter(topic, field="topic")
    if invalid:
        return invalid

    batch, error = _load_candidate_batch(date, root)
    if error:
        return error
    assert batch is not None
    payload = batch["payload"]
    filtered = [
        item
        for item in payload["candidates"]
        if _candidate_matches(item, source=source, topic=topic)
    ]
    return _success(
        {
            "schemaVersion": payload["schemaVersion"],
            "date": payload["date"],
            "generatedAt": payload["generatedAt"],
            "stats": payload.get("stats", {}),
            "total": len(filtered),
            "returned": min(len(filtered), limit),
            "candidates": filtered[:limit],
        },
        warnings=batch["warnings"],
    )


@mcp.tool()
def get_candidate(date: str, candidate_id: str, root: str = ".") -> dict[str, Any]:
    """Get one date-scoped candidate by id or candidateRef."""
    if not _ID_RE.fullmatch(candidate_id):
        return _error("invalid_argument", "candidate_id 格式无效")
    batch, error = _load_candidate_batch(date, root)
    if error:
        return error
    assert batch is not None
    for item in batch["payload"]["candidates"]:
        if candidate_id in {item.get("id"), item.get("candidateRef")}:
            return _success({"date": date, "candidate": item}, warnings=batch["warnings"])
    return _error("not_found", "指定候选不存在")


@mcp.tool()
def get_candidate_evidence(date: str, candidate_id: str, root: str = ".") -> dict[str, Any]:
    """Get the original URL and evidence list for one date-scoped candidate."""
    result = get_candidate(date=date, candidate_id=candidate_id, root=root)
    if not result.get("ok"):
        return result
    candidate = result["data"]["candidate"]
    return _success(
        {
            "date": date,
            "candidateRef": candidate.get("candidateRef", f"{date}:{candidate['id']}"),
            "id": candidate["id"],
            "url": candidate["url"],
            "evidence": candidate.get("evidence", []),
        },
        warnings=result.get("warnings"),
    )


def _selected_records(repo: SQLiteNewsRepository, *, days: int) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for integration in repo.list_daily_integrations()[:days]:
        for detail in repo.list_integration_items_with_details(integration.id):
            item = detail["item"]
            if item.decision != "added":
                continue
            news = detail["news"]
            records.append({
                "date": integration.business_date,
                "id": news.get("id", ""),
                "title": news.get("title", ""),
                "url": news.get("url", ""),
                "source": news.get("source_name", ""),
                "publishedAt": news.get("published_at", ""),
                "tags": news.get("tags", []),
                "clusterId": news.get("cluster_id"),
                "clusterSubject": news.get("cluster_subject"),
                "decidedAt": item.decided_at,
            })
    return records


@mcp.tool()
def get_recent_selected(days: int = 7, limit: int = 50, root: str = ".") -> dict[str, Any]:
    """Return selected items from the most recent available business dates."""
    invalid = _validate_range(days, field="days", minimum=1, maximum=_MAX_DAYS)
    invalid = invalid or _validate_range(limit, field="limit", minimum=1, maximum=_MAX_LIMIT)
    if invalid:
        return invalid
    try:
        repo = _open_repo(root)
        try:
            records = _selected_records(repo, days=days)
        finally:
            repo.close()
    except Exception as exc:
        return _database_error(exc)
    return _success({
        "days": days,
        "total": len(records),
        "returned": min(len(records), limit),
        "items": records[:limit],
    })


@mcp.tool()
def get_topic_history(
    topic: str,
    days: int = 30,
    limit: int = 50,
    root: str = ".",
) -> dict[str, Any]:
    """Search selected history for a topic without exposing SQL."""
    invalid = _validate_filter(topic, field="topic")
    invalid = invalid or _validate_range(days, field="days", minimum=1, maximum=_MAX_DAYS)
    invalid = invalid or _validate_range(limit, field="limit", minimum=1, maximum=_MAX_LIMIT)
    if invalid:
        return invalid
    recent = get_recent_selected(days=days, limit=_MAX_LIMIT, root=root)
    if not recent.get("ok"):
        return recent
    needle = topic.casefold()
    matches = []
    for item in recent["data"]["items"]:
        haystack = " ".join([
            str(item.get("title", "")),
            str(item.get("source", "")),
            str(item.get("clusterId", "")),
            str(item.get("clusterSubject", "")),
            " ".join(str(tag) for tag in item.get("tags", [])),
        ]).casefold()
        if needle in haystack:
            matches.append(item)
    return _success({
        "topic": topic,
        "days": days,
        "total": len(matches),
        "returned": min(len(matches), limit),
        "items": matches[:limit],
    })


@mcp.tool()
def get_user_preferences(root: str = ".") -> dict[str, Any]:
    """Return the safe, read-only interest and output preferences."""
    try:
        preferences = load_user_preferences(_project_root(root))
    except Exception:
        return _error("internal_error", "用户偏好读取失败")
    script = preferences.get("script_generation", {})
    return _success({
        "schemaVersion": preferences.get("schema_version", 1),
        "interestWeights": preferences.get("interest_weights", {}),
        "blockedTags": preferences.get("blocked_tags", []),
        "scriptGeneration": {
            "defaultPurpose": script.get("default_purpose", "daily_briefing"),
            "defaultTargetLength": script.get("default_target_length", 200),
        },
    })


# Legacy text tools retained for one compatibility cycle.


@mcp.tool()
def list_dates(root: str = ".") -> str:
    """List available dates with integration status and current version."""
    try:
        repo = _open_repo(root)
        try:
            integrations = repo.list_daily_integrations()
            if not integrations:
                return "暂无已记录日期"
            lines = ["可用日期列表:"]
            for integration in integrations:
                status_cn = "开放" if integration.status == "open" else "已关闭"
                lines.append(
                    f"- {integration.business_date}: {status_cn}, v{integration.version}"
                )
            return "\n".join(lines)
        finally:
            repo.close()
    except FileNotFoundError:
        return "没有可用的新闻数据库"
    except Exception as exc:
        return f"查询日期列表失败: {_sanitize(str(exc))}"


@mcp.tool()
def get_topics(date: str, root: str = ".") -> str:
    """Get topic index for a date from the read-only database."""
    if not _DATE_RE.match(date):
        return f"无效日期格式: {date}，请使用 YYYY-MM-DD"

    try:
        repo = _open_repo(root)
        try:
            integration = repo.get_daily_integration(date)
            if integration is None:
                return f"日期 {date} 没有整合数据"

            details = repo.list_integration_items_with_details(integration.id)
            added = [detail for detail in details if detail["item"].decision == "added"]

            if not added:
                return f"日期 {date} 没有已确认的新闻"

            topic_map: dict[str, dict[str, Any]] = {}
            for detail in added:
                news = detail["news"]
                cluster_id = news.get("cluster_id") or "_uncategorized"
                if cluster_id not in topic_map:
                    topic_map[cluster_id] = {
                        "subject": _sanitize(
                            news.get("cluster_subject") or news.get("title", ""),
                            80,
                        ),
                        "item_count": 0,
                        "source_ids": set(),
                    }
                topic_map[cluster_id]["item_count"] += 1
                source_id = news.get("source_id", "")
                if source_id:
                    topic_map[cluster_id]["source_ids"].add(source_id)

            lines = [f"主题索引 ({date}, v{integration.version}, {integration.status}):"]
            for topic_item in topic_map.values():
                sources = ", ".join(sorted(topic_item["source_ids"]))
                lines.append(
                    f"- {topic_item['subject']}: {topic_item['item_count']} 条, 来源: {sources}"
                )
            return "\n".join(lines)
        finally:
            repo.close()
    except FileNotFoundError:
        return f"日期 {date} 没有整合数据"
    except Exception as exc:
        return f"查询主题失败: {_sanitize(str(exc))}"


@mcp.tool()
def search_evidence(keyword: str, date: str | None = None, root: str = ".") -> str:
    """Search confirmed integration items by title and source summary."""
    if not keyword or len(keyword.strip()) < 2:
        return "关键词至少需要 2 个字符"

    try:
        repo = _open_repo(root)
        try:
            if date:
                dates = [date] if _DATE_RE.match(date) else []
            else:
                dates = [item.business_date for item in repo.list_daily_integrations()]

            if not dates:
                return "没有可搜索的日期"

            results: list[str] = []
            for business_date in dates:
                integration = repo.get_daily_integration(business_date)
                if integration is None:
                    continue
                details = repo.list_integration_items_with_details(integration.id)
                added = [item for item in details if item["item"].decision == "added"]
                for item in added:
                    news = item["news"]
                    title = news.get("title", "")
                    summary = news.get("summary", "")
                    keyword_lower = keyword.lower()
                    if keyword_lower in title.lower() or keyword_lower in summary.lower():
                        results.append(
                            f"- [{_sanitize(title, 80)}]({_sanitize(news.get('url', ''), 120)})"
                            f" [{_sanitize(news.get('source_name', ''))}]"
                        )

            if not results:
                return f"未找到包含「{_sanitize(keyword)}」的条目"

            return f"搜索结果 ({len(results)} 条):\n" + "\n".join(results)
        finally:
            repo.close()
    except FileNotFoundError:
        return "没有可搜索的新闻数据库"
    except Exception as exc:
        return f"搜索失败: {_sanitize(str(exc))}"


def run_mcp_server(root: str = ".") -> None:
    """Run the read-only MCP server using stdio transport."""
    os.environ["NEWS_AI_ROOT"] = str(Path(root).resolve())
    mcp.run(transport="stdio")
