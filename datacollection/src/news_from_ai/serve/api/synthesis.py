"""Synthesis API routes (v0.15~v0.30)."""
from __future__ import annotations

import logging
import re
from http import HTTPStatus
from typing import Any
from urllib.parse import parse_qs, urlparse

from news_from_ai.features.editorial_quality import enrich_synthesis_pack
from news_from_ai.features.synthesis.schema import (
    SYNTHESIS_STATUS_BUILDING,
    SYNTHESIS_STATUS_FAILED,
    SYNTHESIS_STATUS_READY,
)
from news_from_ai.features.synthesis.service import SynthesisService
from news_from_ai.serve.router import MatchMode, register_route
from news_from_ai.storage.news_store.dedup import normalize_url

logger = logging.getLogger(__name__)

EXPORT_MIN_ITEMS = 5
EXPORT_MAX_ITEMS = 10
SUMMARY_MIN_CHARS = 40
SUMMARY_MAX_CHARS = 100
_STAT_ONLY_RE = re.compile(
    r"^\s*(?:points?|comments?|by|score|作者|分数|得分|评论|"
    r"[\d\s|/:：,，.-])+\s*$",
    re.IGNORECASE,
)
_LEGACY_HN_SCORE_RE = re.compile(
    r"(?:\b(?:score|points?|pts?)\s*[:：]?\s*(?P<score>\d+)\b|\b(?P<score_alt>\d+)\s*(?:points?|pts?)\b)",
    re.IGNORECASE,
)
_LEGACY_HN_COMMENTS_RE = re.compile(
    r"(?:\bcomments?\s*[:：]?\s*(?P<comments>\d+)\b|\b(?P<comments_alt>\d+)\s*comments?\b)",
    re.IGNORECASE,
)
_LEGACY_HN_AUTHOR_RE = re.compile(r"\bby\s*[:：]?\s*(?P<author>[^|,，]+)", re.IGNORECASE)


def register_synthesis_routes(app: Any, context: Any) -> None:
    """Register synthesis-related routes."""
    register_route("GET", "/api/synthesis/state", "_get_synthesis_state_rt")
    register_route("POST", "/api/synthesis/build", "_post_synthesis_build_rt")
    register_route("GET", "/api/synthesis/pack", "_get_synthesis_pack_rt")
    register_route("GET", "/api/synthesis/topics", "_get_synthesis_topics_rt")
    register_route("GET", "/api/synthesis/evidence", "_get_synthesis_evidence_rt")
    register_route(
        "GET",
        "/api/synthesis/live",
        "_get_synthesis_live_rt",
        match_mode=MatchMode.PREFIX,
    )
    register_route(
        "GET",
        "/api/synthesis/version",
        "_get_synthesis_version_rt",
        match_mode=MatchMode.PREFIX,
    )
    register_route(
        "GET",
        "/api/synthesis/export",
        "_get_synthesis_export_rt",
        match_mode=MatchMode.PREFIX,
    )
    register_route("POST", "/api/synthesis/close", "_post_synthesis_close_rt")
    register_route("POST", "/api/synthesis/reopen", "_post_synthesis_reopen_rt")
    _attach_methods(app, context)


def _attach_methods(app: Any, context: Any) -> None:
    """Attach handler methods to the APIHandler class."""
    app._get_synthesis_state_rt = lambda self: _handle_get_synthesis_state(self)
    app._post_synthesis_build_rt = lambda self, body: _handle_post_synthesis_build(self)
    app._get_synthesis_pack_rt = lambda self: _handle_get_synthesis_pack(self)
    app._get_synthesis_topics_rt = lambda self: _handle_get_synthesis_topics(self)
    app._get_synthesis_evidence_rt = lambda self: _handle_get_synthesis_evidence(self)
    app._get_synthesis_live_rt = lambda self, path: _handle_get_synthesis_live(self, path)
    app._get_synthesis_version_rt = lambda self, path: _handle_get_synthesis_version(self, path)
    app._get_synthesis_export_rt = lambda self, path: _handle_get_synthesis_export(self, path)
    app._post_synthesis_close_rt = lambda self, body: _handle_post_synthesis_close(self)
    app._post_synthesis_reopen_rt = lambda self, body: _handle_post_synthesis_reopen(self)


def _handle_get_synthesis_state(handler: Any) -> tuple[int, dict[str, Any] | str]:
    try:
        return HTTPStatus.OK, SynthesisService(paths=handler.paths).get_state().to_dict()
    except Exception as exc:
        logger.exception("Failed to get synthesis state: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}


def _handle_post_synthesis_build(handler: Any) -> tuple[int, dict[str, Any] | str]:
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}
    try:
        state = SynthesisService(paths=handler.paths).build()
        status_code = HTTPStatus.OK
        if state.status == SYNTHESIS_STATUS_BUILDING:
            status_code = HTTPStatus.ACCEPTED
        elif state.status == SYNTHESIS_STATUS_FAILED:
            status_code = HTTPStatus.INTERNAL_SERVER_ERROR
        task_state_manager.set_task_id("synthesis-build")
        task_state_manager.update(
            status="success" if state.status == SYNTHESIS_STATUS_READY else state.status,
            step="synthesis",
            message=state.message or "",
            task_type="synthesis",
        )
        return status_code, state.to_dict()
    except Exception as exc:
        logger.exception("Synthesis build failed: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}
    finally:
        task_state_manager.release_write_lock()


def _handle_get_synthesis_pack(handler: Any) -> tuple[int, dict[str, Any] | str]:
    try:
        pack = SynthesisService(paths=handler.paths).get_pack()
        if pack is None:
            return HTTPStatus.OK, {
                "status": "not_found",
                "date": handler.paths.date,
                "topics": [],
                "summary": {"topic_count": 0, "item_count": 0, "fact_count": 0},
                "message": "无信息整合包，请先生成",
            }
        data = pack.to_dict()
        data.update(enrich_synthesis_pack(pack))
        return HTTPStatus.OK, data
    except Exception as exc:
        logger.exception("Failed to get synthesis pack: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}


def _handle_get_synthesis_topics(handler: Any) -> tuple[int, dict[str, Any] | str]:
    try:
        index = SynthesisService(paths=handler.paths).get_topic_index()
        if index is None:
            return HTTPStatus.NOT_FOUND, {"error": "无主题索引，请先生成信息整合包"}
        return HTTPStatus.OK, index.to_dict()
    except Exception as exc:
        logger.exception("Failed to get topic index: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}


def _handle_get_synthesis_evidence(handler: Any) -> tuple[int, dict[str, Any] | str]:
    try:
        index = SynthesisService(paths=handler.paths).get_evidence_index()
        if index is None:
            return HTTPStatus.NOT_FOUND, {"error": "无证据索引，请先生成信息整合包"}
        return HTTPStatus.OK, index.to_dict()
    except Exception as exc:
        logger.exception("Failed to get evidence index: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}


def _get_db_repo(handler: Any) -> Any:
    from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

    repo = SQLiteNewsRepository(handler.paths.news_store_db)
    repo.initialize()
    return repo


def _sync_localized_candidates(handler: Any) -> None:
    try:
        from news_from_ai.serve.api.selection import sync_localized_candidates_to_db

        sync_localized_candidates_to_db(handler.paths)
    except Exception as exc:
        logger.warning("Failed to sync localized candidates before synthesis read: %s", exc)


def _request_date(handler: Any, request_path: str | None = None) -> str:
    if request_path:
        query = parse_qs(urlparse(request_path).query)
        values = query.get("date")
        if values and values[0].strip():
            return values[0].strip()
    return handler.paths.date


def _run_updated_at(synthesis_run: Any) -> str:
    if synthesis_run is None:
        return ""
    return synthesis_run.completed_at or synthesis_run.started_at or ""


def _handle_get_synthesis_live(
    handler: Any,
    request_path: str | None = None,
) -> tuple[int, dict[str, Any] | str]:
    try:
        _sync_localized_candidates(handler)
        repo = _get_db_repo(handler)
        try:
            date = _request_date(handler, request_path)
            di = repo.get_daily_integration(date)
            if di is None:
                return HTTPStatus.OK, {
                    "business_date": date,
                    "status": "not_found",
                    "version": 0,
                    "updated_at": "",
                    "synthesis_status": "not_started",
                    "topics": [],
                    "items": 0,
                    "confirmed": 0,
                }

            synthesis_run = repo.get_synthesis_run(di.id, di.version)
            syn_status = synthesis_run.status if synthesis_run else "not_started"
            details = repo.list_integration_items_with_details(di.id)
            confirmed = [d for d in details if d["item"].decision == "added"]

            topics_by_cluster: dict[str, dict[str, Any]] = {}
            for detail in confirmed:
                news = detail["news"]
                cluster_id = news.get("cluster_id") or "uncategorized"
                if cluster_id not in topics_by_cluster:
                    topics_by_cluster[cluster_id] = {
                        "cluster_id": cluster_id,
                        "title": (news.get("cluster_subject") or news.get("title", ""))[:80],
                        "items": [],
                    }
                metadata = news.get("metadata", {})
                topics_by_cluster[cluster_id]["items"].append({
                    "id": news["id"],
                    "title": news.get("title", ""),
                    "display_title": metadata.get("display_title", ""),
                    "display_summary": metadata.get("display_summary", ""),
                    "translation_status": metadata.get("translation_status", ""),
                    "url": news.get("url", ""),
                    "source_name": news.get("source_name", ""),
                    "summary": _resolved_summary(news),
                    "published_at": news.get("published_at", ""),
                    "tags": news.get("tags", []),
                })

            return HTTPStatus.OK, {
                "business_date": di.business_date,
                "status": di.status,
                "version": di.version,
                "updated_at": _run_updated_at(synthesis_run),
                "synthesis_status": syn_status,
                "topics": list(topics_by_cluster.values()),
                "items": len(details),
                "confirmed": len(confirmed),
            }
        finally:
            repo.close()
    except Exception as exc:
        logger.exception("Failed to get live synthesis: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}


def _handle_get_synthesis_export(
    handler: Any,
    request_path: str | None = None,
) -> tuple[int, list[dict[str, Any]] | dict[str, Any] | str]:
    """GET /api/synthesis/export - return a validated plain JSON array."""
    try:
        _sync_localized_candidates(handler)
        repo = _get_db_repo(handler)
        try:
            date = _request_date(handler, request_path)
            di = repo.get_daily_integration(date)
            if di is None:
                return HTTPStatus.UNPROCESSABLE_ENTITY, {
                    "error": "导出失败：该日期没有整合数据",
                    "issues": [{"field": "date", "message": f"日期 {date} 没有整合数据"}],
                }
            details = repo.list_integration_items_with_details(di.id)
            confirmed = [d for d in details if d["item"].decision == "added"]
            payload, issues = _build_export_payload(confirmed)
            if issues:
                return HTTPStatus.UNPROCESSABLE_ENTITY, {
                    "error": "导出失败：新闻条目未通过校验",
                    "issues": issues,
                }
            return HTTPStatus.OK, payload
        finally:
            repo.close()
    except Exception as exc:
        logger.exception("Failed to export synthesis JSON: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}


def _build_export_payload(
    confirmed: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    issues: list[dict[str, Any]] = []
    if not (EXPORT_MIN_ITEMS <= len(confirmed) <= EXPORT_MAX_ITEMS):
        issues.append(
            {
                "field": "items",
                "message": (
                    f"导出条目数必须为 {EXPORT_MIN_ITEMS}～{EXPORT_MAX_ITEMS} 条，"
                    f"当前为 {len(confirmed)} 条"
                ),
            }
        )

    payload: list[dict[str, Any]] = []
    seen_urls: dict[str, int] = {}
    for index, detail in enumerate(confirmed):
        item_issues: list[dict[str, Any]] = []
        export_item = _news_to_export_item(detail["news"], index, item_issues)
        normalized = export_item.pop("_normalized_url", "")
        if normalized in seen_urls:
            item_issues.append({
                "index": index,
                "field": "url",
                "message": f"URL 与第 {seen_urls[normalized] + 1} 条重复",
            })
        elif normalized:
            seen_urls[normalized] = index
        issues.extend(item_issues)
        payload.append(export_item)

    return ([], issues) if issues else (payload, [])


def _news_to_export_item(
    news: dict[str, Any],
    index: int,
    issues: list[dict[str, Any]],
) -> dict[str, Any]:
    metadata = news.get("metadata") or {}
    legacy_meta = _parse_legacy_hn_summary(news.get("summary", ""))
    resolved_summary = _resolved_summary(news)

    item: dict[str, Any] = {
        "title": _clean_text(metadata.get("display_title") or news.get("title")),
        "url": _clean_text(news.get("url")),
        "source": _clean_text(news.get("source_name") or news.get("source_id")),
        "summary": resolved_summary,
    }

    for field, value in item.items():
        if not value:
            issues.append({"index": index, "field": field, "message": f"{field} 为必填字段"})

    normalized_url = ""
    if item["url"]:
        try:
            parsed = urlparse(item["url"])
            if parsed.scheme not in {"http", "https"}:
                raise ValueError("URL 仅支持 http/https")
            normalized_url = normalize_url(item["url"])
        except ValueError as exc:
            issues.append({"index": index, "field": "url", "message": str(exc)})
    item["_normalized_url"] = normalized_url

    if item["summary"] and not _is_broadcastable_chinese_summary(item["summary"]):
        issues.append(
            {
                "index": index,
                "field": "summary",
                "message": (
                    "summary 必须是 40～100 个中文字符的可播报摘要，"
                    "且不能仅为作者、分数或评论等统计信息"
                ),
            }
        )

    published_at = _normalize_published_at(news.get("published_at"))
    if published_at:
        item["publishedAt"] = published_at

    author = (
        _normalize_author(news.get("authors"))
        or _clean_text(metadata.get("author"))
        or legacy_meta.get("author", "")
    )
    if author:
        item["author"] = author

    score = _optional_non_negative_int(
        news.get(
            "source_heat",
            metadata.get("score", metadata.get("points", legacy_meta.get("score"))),
        ),
    )
    if score is not None:
        item["score"] = score

    comments = _optional_non_negative_int(
        metadata.get("comments", metadata.get("comment_count", legacy_meta.get("comments"))),
    )
    if comments is not None:
        item["comments"] = comments

    return item


def _clean_text(value: Any) -> str:
    return "" if value is None else str(value).strip()


def _normalize_published_at(value: Any) -> str:
    text = _clean_text(value)
    return text[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", text) else ""


def _normalize_author(value: Any) -> str:
    if isinstance(value, list):
        return "、".join(_clean_text(v) for v in value if _clean_text(v))
    return _clean_text(value)


def _optional_non_negative_int(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _parse_legacy_hn_summary(summary: str) -> dict[str, Any]:
    text = _clean_text(summary)
    if not text:
        return {}
    data: dict[str, Any] = {}

    author = _LEGACY_HN_AUTHOR_RE.search(text)
    if author:
        value = _clean_text(author.group("author"))
        if value:
            data["author"] = value

    score = _LEGACY_HN_SCORE_RE.search(text)
    if score:
        value = score.group("score") or score.group("score_alt")
        if value:
            data["score"] = value

    comments = _LEGACY_HN_COMMENTS_RE.search(text)
    if comments:
        value = comments.group("comments") or comments.group("comments_alt")
        if value:
            data["comments"] = value

    if not data:
        return {}
    return data


def _resolved_summary(news: dict[str, Any]) -> str:
    metadata = news.get("metadata") or {}
    summary = _clean_text(metadata.get("display_summary") or news.get("summary"))
    if summary and _is_broadcastable_chinese_summary(summary):
        return summary

    title = _clean_text(metadata.get("display_title") or news.get("title"))
    source = _clean_text(news.get("source_name") or news.get("source_id"))
    headline = _truncate_summary_text(title, 24)

    if source and headline:
        fallback = (
            f"这是一条来自{source}的新闻，主题是{headline}。"
            "原始摘要无法直接播报，请结合原文链接查看背景、进展和完整细节。"
        )
    elif headline:
        fallback = (
            f"这是一条新闻，主题是{headline}。"
            "原始摘要无法直接播报，请结合原文链接查看背景、进展和完整细节。"
        )
    elif source:
        fallback = (
            f"这是一条来自{source}的新闻，"
            "原始摘要无法直接播报，请结合原文链接查看背景、进展和完整细节。"
        )
    else:
        fallback = "这是一条新闻，原始摘要无法直接播报，请结合原文链接查看背景、进展和完整细节。"

    if _is_broadcastable_chinese_summary(fallback):
        return fallback
    return "这是一条新闻，原始摘要无法直接播报，请结合原文链接查看背景、进展和完整细节。"


def _truncate_summary_text(text: str, limit: int) -> str:
    cleaned = _clean_text(text)
    if len(cleaned) <= limit:
        return cleaned
    return cleaned[:limit].rstrip("，,。．. ") + "…"


def _is_broadcastable_chinese_summary(summary: str) -> bool:
    text = _clean_text(summary)
    if _STAT_ONLY_RE.match(text):
        return False
    chinese_chars = re.findall(r"[\u4e00-\u9fff]", text)
    return SUMMARY_MIN_CHARS <= len(chinese_chars) <= SUMMARY_MAX_CHARS


def _handle_get_synthesis_version(
    handler: Any,
    request_path: str | None = None,
) -> tuple[int, dict[str, Any] | str]:
    try:
        repo = _get_db_repo(handler)
        try:
            date = _request_date(handler, request_path)
            di = repo.get_daily_integration(date)
            if di is None:
                return HTTPStatus.OK, {
                    "business_date": date,
                    "version": 0,
                    "updated_at": "",
                    "synthesis_status": "not_started",
                    "status": "not_found",
                }
            synthesis_run = repo.get_synthesis_run(di.id, di.version)
            return HTTPStatus.OK, {
                "business_date": di.business_date,
                "version": di.version,
                "updated_at": _run_updated_at(synthesis_run),
                "status": di.status,
                "synthesis_status": synthesis_run.status if synthesis_run else "not_started",
            }
        finally:
            repo.close()
    except Exception as exc:
        logger.exception("Failed to get synthesis version: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}


def _handle_post_synthesis_close(
    handler: Any,
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any] | str]:
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}
    try:
        repo = _get_db_repo(handler)
        try:
            date = handler.paths.date
            di = repo.get_daily_integration(date)
            if di is None:
                return HTTPStatus.BAD_REQUEST, {"error": f"日期 {date} 还没有整合数据"}
            if di.status == "closed":
                return HTTPStatus.OK, {
                    "business_date": date,
                    "status": "closed",
                    "version": di.version,
                    "message": "该日期已关闭",
                }
            synthesis_run = repo.get_synthesis_run(di.id, di.version)
            if synthesis_run is None or synthesis_run.status != "ready":
                return HTTPStatus.CONFLICT, {
                    "error": "摘要未就绪，请等待生成完成后再关闭",
                    "synthesis_status": synthesis_run.status if synthesis_run else "not_started",
                }

            from news_from_ai.features.synthesis.snapshot import publish_snapshot

            snapshot_result = publish_snapshot(repo=repo, paths=handler.paths, date=date)
            return HTTPStatus.OK, {
                "business_date": date,
                "status": "closed",
                "version": di.version,
                "snapshot_no": snapshot_result["snapshot_no"],
                "files": snapshot_result["files"],
                "message": "当日整合已关闭，快照已发布",
            }
        finally:
            repo.close()
    except ValueError as exc:
        return HTTPStatus.CONFLICT, {"error": str(exc)}
    except Exception as exc:
        logger.exception("Failed to close synthesis: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}
    finally:
        task_state_manager.release_write_lock()


def _handle_post_synthesis_reopen(
    handler: Any,
    body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any] | str]:
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}
    try:
        repo = _get_db_repo(handler)
        try:
            date = handler.paths.date
            di = repo.get_daily_integration(date)
            if di is None:
                return HTTPStatus.BAD_REQUEST, {"error": f"日期 {date} 没有整合数据"}
            if di.status == "open":
                return HTTPStatus.OK, {
                    "business_date": date,
                    "status": "open",
                    "version": di.version,
                    "message": "该日期已经是打开状态",
                }
            repo.update_daily_integration_status(date, "open")
            return HTTPStatus.OK, {
                "business_date": date,
                "status": "open",
                "version": di.version,
                "message": f"日期 {date} 已重新打开，可继续编辑",
            }
        finally:
            repo.close()
    except Exception as exc:
        logger.exception("Failed to reopen synthesis: %s", exc)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)}
    finally:
        task_state_manager.release_write_lock()
