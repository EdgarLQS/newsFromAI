"""Presentation handoff export API routes (v0.19)."""
from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from news_from_ai.features.presentation.handoff import PresentationHandoffService
from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def register_handoff_routes(app: Any, context: Any) -> None:
    """Register v0.19 handoff route."""
    register_route(
        "POST",
        "/api/presentation/export/handoff",
        "_post_presentation_export_handoff_rt",
    )
    app._post_presentation_export_handoff_rt = lambda self, body: _handle_export_handoff(
        self,
        body,
    )


def _expected_revision_from_body(body: dict[str, Any] | None) -> int | str:
    expected_revision = body.get("expected_revision") if isinstance(body, dict) else None
    if expected_revision is None:
        return "必填字段缺失: expected_revision"
    if not isinstance(expected_revision, int):
        return "expected_revision 必须是整数"
    return expected_revision


def _handle_export_handoff(
    handler: Any,
    body: dict[str, Any] | None,
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/presentation/export/handoff."""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}
    try:
        expected_revision = _expected_revision_from_body(body)
        if isinstance(expected_revision, str):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": expected_revision}
        service = PresentationHandoffService(paths=handler.paths)
        success, result = service.export_handoff(expected_revision)
        if not success:
            error_msg = result if isinstance(result, str) else "handoff 导出失败"
            if "conflict" in error_msg.lower():
                return HTTPStatus.CONFLICT, {"error": error_msg}
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": error_msg}
        if isinstance(result, dict):
            return HTTPStatus.OK, result
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "handoff 返回值异常"}
    except Exception as e:
        logger.exception("Failed to export presentation handoff: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()
