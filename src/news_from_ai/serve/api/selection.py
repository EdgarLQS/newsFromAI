"""Selection routes - migrated from handlers.py v0.14.8."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def register_selection_routes(app: Any, context: Any) -> None:
    """Register selection-related routes."""
    register_route("GET", "/api/selection/candidates", "_selection_candidates_rt")
    register_route("GET", "/api/selection/decisions", "_selection_decisions_rt")
    register_route("POST", "/api/selection/decision", "_save_selection_decision_rt")
    register_route("POST", "/api/selection/publish", "_publish_selection_rt")
    register_route("POST", "/api/selection/migrate", "_migrate_selection_rt")

    _attach_methods(app, context)


def _attach_methods(app: Any, context: Any) -> None:
    """Attach handler methods to the APIHandler class."""
    app._selection_candidates_rt = lambda self: _handle_candidates(self, context)
    app._selection_decisions_rt = lambda self: _handle_decisions(self, context)
    app._save_selection_decision_rt = lambda self, body: _handle_save_decision(self, context, body)
    app._publish_selection_rt = lambda self, body: _handle_publish(self, context, body)
    app._migrate_selection_rt = lambda self, body: _handle_migrate(self, context, body)


def _get_selection_service(handler: Any) -> Any:
    """Get SelectionService instance."""
    from news_from_ai.features.selection.service import SelectionService

    return SelectionService(paths=handler.paths, config=handler.config)


def _handle_candidates(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/selection/candidates - 获取候选新闻（含兴趣匹配）"""
    try:
        svc = _get_selection_service(handler)
        result = svc.list_candidates()
        if result.get("status") == "not_found":
            return HTTPStatus.NOT_FOUND, {"error": "候选数据不存在"}
        return HTTPStatus.OK, result
    except Exception as e:
        logger.exception("获取候选新闻失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_decisions(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/selection/decisions - 获取已有决定"""
    try:
        svc = _get_selection_service(handler)
        decisions = svc.list_decisions()
        if decisions is None:
            return HTTPStatus.OK, {"items": [], "date": handler.paths.date}
        return HTTPStatus.OK, decisions.to_dict()
    except Exception as e:
        logger.exception("获取决定失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_save_decision(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/selection/decision - 保存决定"""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
    try:
        item_id = body.get("item_id", "")
        decision = body.get("decision", "")
        reason = body.get("reason", "")
        tags_feedback = body.get("tags_feedback")

        if not item_id:
            return HTTPStatus.BAD_REQUEST, {"error": "item_id 不能为空"}
        if not decision:
            return HTTPStatus.BAD_REQUEST, {"error": "decision 不能为空"}

        valid_decisions = {"added", "not_interested", "later", "skipped"}
        if decision not in valid_decisions:
            return HTTPStatus.BAD_REQUEST, {"error": f"无效的决定: {decision}"}

        if tags_feedback is not None and not isinstance(tags_feedback, list):
            return HTTPStatus.BAD_REQUEST, {"error": "tags_feedback 必须是列表"}

        svc = _get_selection_service(handler)
        result = svc.save_decision(
            item_id=item_id,
            decision=decision,
            reason=reason,
            tags_feedback=tags_feedback,
        )

        if result.get("status") == "error":
            return HTTPStatus.BAD_REQUEST, {"error": result["error"]}
        if result.get("status") == "conflict":
            return HTTPStatus.CONFLICT, {"error": result["error"]}

        return HTTPStatus.OK, result
    except Exception as e:
        logger.exception("保存决定失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_publish(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/selection/publish - 发布选择到 selected.json"""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
    try:
        svc = _get_selection_service(handler)
        result = svc.publish_selection()
        if result.get("status") == "error":
            return HTTPStatus.BAD_REQUEST, {"error": result["error"]}

        if result.get("count", 0) > 0:
            from news_from_ai.storage.json_io import read_json

            try:
                selected = read_json(handler.paths.selected_json)
                from news_from_ai.production.state import initialize_from_selected

                initialize_from_selected(handler.paths, selected)
            except Exception:
                logger.warning("初始化 production_state 失败", exc_info=True)

        return HTTPStatus.OK, result
    except Exception as e:
        logger.exception("发布选择失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_migrate(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/selection/migrate - 迁移旧版本选择"""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "已有任务正在运行，请等待完成"}
    try:
        svc = _get_selection_service(handler)
        result = svc.migrate_legacy_selection()
        if result.get("status") == "error":
            return HTTPStatus.BAD_REQUEST, {"error": result["error"]}
        return HTTPStatus.OK, result
    except Exception as e:
        logger.exception("迁移选择失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()
