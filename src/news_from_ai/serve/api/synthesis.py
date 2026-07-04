"""Synthesis API routes (v0.15~v0.29).

Provides endpoints for managing information integration pack generation:
- GET  /api/synthesis/state       - current build state
- POST /api/synthesis/build       - trigger/build a new pack
- GET  /api/synthesis/pack        - get the full pack
- GET  /api/synthesis/topics      - get topic index
- GET  /api/synthesis/evidence    - get evidence index
- GET  /api/synthesis/live        - live report data from database
- GET  /api/synthesis/version     - version poll endpoint
- POST /api/synthesis/close       - close daily integration
- POST /api/synthesis/reopen      - reopen daily integration
"""
from __future__ import annotations

import logging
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

logger = logging.getLogger(__name__)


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
    app._get_synthesis_live_rt = lambda self, path: _handle_get_synthesis_live(
        self, path,
    )
    app._get_synthesis_version_rt = lambda self, path: _handle_get_synthesis_version(
        self, path,
    )
    app._post_synthesis_close_rt = lambda self, body: _handle_post_synthesis_close(self)
    app._post_synthesis_reopen_rt = lambda self, body: _handle_post_synthesis_reopen(self)


def _handle_get_synthesis_state(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/synthesis/state - return current synthesis state."""
    try:
        service = SynthesisService(paths=handler.paths)
        state = service.get_state()
        return HTTPStatus.OK, state.to_dict()
    except Exception as e:
        logger.exception("Failed to get synthesis state: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_post_synthesis_build(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """POST /api/synthesis/build - trigger synthesis pack build."""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        service = SynthesisService(paths=handler.paths)
        state = service.build()

        result = state.to_dict()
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

        return status_code, result

    except Exception as e:
        logger.exception("Synthesis build failed: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_get_synthesis_pack(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/synthesis/pack - get the full synthesis pack."""
    try:
        service = SynthesisService(paths=handler.paths)
        pack = service.get_pack()
        if pack is None:
            return HTTPStatus.OK, {
                "status": "not_found",
                "date": handler.paths.date,
                "topics": [],
                "summary": {
                    "topic_count": 0,
                    "item_count": 0,
                    "fact_count": 0,
                },
                "message": "无信息整合包，请先生成",
            }
        data = pack.to_dict()
        data.update(enrich_synthesis_pack(pack))
        return HTTPStatus.OK, data
    except Exception as e:
        logger.exception("Failed to get synthesis pack: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_get_synthesis_topics(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/synthesis/topics - get topic index."""
    try:
        service = SynthesisService(paths=handler.paths)
        index = service.get_topic_index()
        if index is None:
            return HTTPStatus.NOT_FOUND, {"error": "无主题索引，请先生成信息整合包"}
        return HTTPStatus.OK, index.to_dict()
    except Exception as e:
        logger.exception("Failed to get topic index: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_get_synthesis_evidence(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/synthesis/evidence - get evidence index."""
    try:
        service = SynthesisService(paths=handler.paths)
        index = service.get_evidence_index()
        if index is None:
            return HTTPStatus.NOT_FOUND, {"error": "无证据索引，请先生成信息整合包"}
        return HTTPStatus.OK, index.to_dict()
    except Exception as e:
        logger.exception("Failed to get evidence index: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


# ─── v0.29 Live Query API ────────────────────────────────


def _get_db_repo(handler: Any) -> Any:
    """Get a SQLiteNewsRepository for the handler's date."""
    from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

    repo = SQLiteNewsRepository(handler.paths.news_store_db)
    repo.initialize()
    return repo


def _request_date(handler: Any, request_path: str | None = None) -> str:
    """Resolve the business date from ?date=YYYY-MM-DD, falling back to paths.date."""
    if request_path:
        query = parse_qs(urlparse(request_path).query)
        values = query.get("date")
        if values and values[0].strip():
            return values[0].strip()
    return handler.paths.date


def _run_updated_at(synthesis_run: Any) -> str:
    if synthesis_run is None:
        return ""
    return (
        synthesis_run.completed_at
        or synthesis_run.started_at
        or ""
    )


def _handle_get_synthesis_live(
    handler: Any,
    request_path: str | None = None,
) -> tuple[int, dict[str, Any] | str]:
    """GET /api/synthesis/live - live report data from database.

    Returns date, status (open/closed), version, updated_at,
    synthesis_status (pending/ready/failed), topics and items.
    """
    try:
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

            # Get synthesis status
            synthesis_run = repo.get_synthesis_run(
                di.id, di.version,
            )
            syn_status = synthesis_run.status if synthesis_run else "not_started"

            # Get integration items
            details = repo.list_integration_items_with_details(di.id)

            # Build response
            confirmed = [d for d in details if d["item"].decision == "added"]
            topics_by_cluster: dict[str, dict[str, Any]] = {}
            for d in confirmed:
                news = d["news"]
                cluster_id = news.get("cluster_id") or "uncategorized"
                if cluster_id not in topics_by_cluster:
                    topics_by_cluster[cluster_id] = {
                        "cluster_id": cluster_id,
                        "title": (
                            news.get("cluster_subject") or news.get("title", "")
                        )[:80],
                        "items": [],
                    }
                topics_by_cluster[cluster_id]["items"].append({
                    "id": news["id"],
                    "title": news.get("title", ""),
                    "display_title": news.get(
                        "metadata", {},
                    ).get("display_title", ""),
                    "display_summary": news.get(
                        "metadata", {},
                    ).get("display_summary", ""),
                    "translation_status": news.get(
                        "metadata", {},
                    ).get("translation_status", ""),
                    "url": news.get("url", ""),
                    "source_name": news.get("source_name", ""),
                    "summary": news.get("summary", ""),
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
    except Exception as e:
        logger.exception("Failed to get live synthesis: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_get_synthesis_version(
    handler: Any,
    request_path: str | None = None,
) -> tuple[int, dict[str, Any] | str]:
    """GET /api/synthesis/version - version poll endpoint.

    Returns only date, version, synthesis_status, and updated_at
    for lightweight polling.
    """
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
            syn_status = synthesis_run.status if synthesis_run else "not_started"

            return HTTPStatus.OK, {
                "business_date": di.business_date,
                "version": di.version,
                "updated_at": _run_updated_at(synthesis_run),
                "status": di.status,
                "synthesis_status": syn_status,
            }
        finally:
            repo.close()
    except Exception as e:
        logger.exception("Failed to get synthesis version: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_post_synthesis_close(
    handler: Any, body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/synthesis/close - close the daily integration for current date.

    Requires synthesis to be 'ready' for the current version.
    On success, publishes snapshot files and updates status to 'closed'.
    """
    from news_from_ai.serve.task_state import task_state_manager
    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        repo = _get_db_repo(handler)
        try:
            date = handler.paths.date
            di = repo.get_daily_integration(date)
            if di is None:
                return HTTPStatus.BAD_REQUEST, {
                    "error": f"日期 {date} 还没有整合数据",
                }
            if di.status == "closed":
                return HTTPStatus.OK, {
                    "business_date": date,
                    "status": "closed",
                    "version": di.version,
                    "message": "该日期已关闭",
                }

            # Check synthesis is ready
            synthesis_run = repo.get_synthesis_run(di.id, di.version)
            if synthesis_run is None or synthesis_run.status != "ready":
                return HTTPStatus.CONFLICT, {
                    "error": "摘要未就绪，请等待生成完成后再关闭",
                    "synthesis_status": synthesis_run.status if synthesis_run else "not_started",
                }

            # v0.29: Publish snapshot files before closing
            from news_from_ai.features.synthesis.snapshot import publish_snapshot

            snapshot_result = publish_snapshot(
                repo=repo,
                paths=handler.paths,
                date=date,
            )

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
    except ValueError as e:
        return HTTPStatus.CONFLICT, {"error": str(e)}
    except Exception as e:
        logger.exception("Failed to close synthesis: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_post_synthesis_reopen(
    handler: Any, body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/synthesis/reopen - reopen a closed date for revision."""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        repo = _get_db_repo(handler)
        try:
            date = handler.paths.date
            di = repo.get_daily_integration(date)
            if di is None:
                return HTTPStatus.BAD_REQUEST, {
                    "error": f"日期 {date} 没有整合数据",
                }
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
    except Exception as e:
        logger.exception("Failed to reopen synthesis: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()
