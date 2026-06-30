"""Presentation Intent Pack API routes (v0.16~v0.17).

Provides endpoints for managing presentation intent packs:
- GET    /api/presentation/state      - current pack state
- POST   /api/presentation/plan       - generate new draft (v0.17: supports mode param)
- GET    /api/presentation/pack       - get the full pack
- PUT    /api/presentation/pack       - save draft (whole pack + expected_revision)
- POST   /api/presentation/validate   - run full validation
- POST   /api/presentation/finalize   - finalize draft
- POST   /api/presentation/export/markdown  - export Markdown deck (v0.17)
"""
from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from news_from_ai.features.presentation.schema import (
    PRESENTATION_STATUS_DRAFT,
    PRESENTATION_STATUS_FAILED,
    PRESENTATION_STATUS_READY,
    PresentationPack,
)
from news_from_ai.features.presentation.service import (
    PresentationService,
)
from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def register_presentation_routes(app: Any, context: Any) -> None:
    """Register presentation-related routes."""
    register_route("GET", "/api/presentation/state", "_get_presentation_state_rt")
    register_route("POST", "/api/presentation/plan", "_post_presentation_plan_rt")
    register_route("GET", "/api/presentation/pack", "_get_presentation_pack_rt")
    register_route("PUT", "/api/presentation/pack", "_put_presentation_pack_rt")
    register_route("POST", "/api/presentation/validate", "_post_presentation_validate_rt")
    register_route("POST", "/api/presentation/finalize", "_post_presentation_finalize_rt")
    register_route(
        "POST", "/api/presentation/export/markdown",
        "_post_presentation_export_markdown_rt",
    )

    _attach_methods(app, context)


def _attach_methods(app: Any, context: Any) -> None:
    """Attach handler methods to the APIHandler class."""
    app._get_presentation_state_rt = lambda self: _handle_get_presentation_state(self)
    app._post_presentation_plan_rt = lambda self, body: _handle_post_presentation_plan(self, body)
    app._get_presentation_pack_rt = lambda self: _handle_get_presentation_pack(self)
    app._put_presentation_pack_rt = lambda self, body: _handle_put_presentation_pack(self, body)
    app._post_presentation_validate_rt = lambda self, _body: _handle_post_presentation_validate(self)  # noqa: E501
    app._post_presentation_finalize_rt = lambda self, body: _handle_post_presentation_finalize(self, body)  # noqa: E501
    app._post_presentation_export_markdown_rt = lambda self, body: _handle_post_presentation_export_markdown(self, body)  # noqa: E501


def _handle_get_presentation_state(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/presentation/state."""
    try:
        service = PresentationService(paths=handler.paths)
        state = service.get_state()
        return HTTPStatus.OK, state.to_dict()
    except Exception as e:
        logger.exception("Failed to get presentation state: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_post_presentation_plan(
    handler: Any, body: dict[str, Any] | None = None
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/presentation/plan - generate new draft from synthesis.

    Body (optional):
    - mode: "auto" | "rule" — override planner mode (v0.17)
    """
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        mode = None
        if body and isinstance(body, dict):
            mode = body.get("mode")
            if mode is not None and mode not in ("auto", "rule"):
                return HTTPStatus.UNPROCESSABLE_ENTITY, {
                    "error": "mode 必须是 'auto' 或 'rule'",
                }

        service = PresentationService(paths=handler.paths)
        state = service.plan(mode=mode)

        result = state.to_dict()
        status_code = HTTPStatus.OK

        if state.status == PRESENTATION_STATUS_FAILED:
            status_code = HTTPStatus.INTERNAL_SERVER_ERROR
        elif state.status == PRESENTATION_STATUS_DRAFT:
            status_code = HTTPStatus.CREATED

        task_state_manager.set_task_id("presentation-plan")
        ready = state.status in (PRESENTATION_STATUS_DRAFT, PRESENTATION_STATUS_READY)
        task_state_manager.update(
            status="success" if ready else state.status,
            step="presentation",
            message=state.error or "演示策划包已生成",
            task_type="presentation",
        )

        return status_code, result

    except Exception as e:
        logger.exception("Presentation planning failed: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_get_presentation_pack(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/presentation/pack."""
    try:
        service = PresentationService(paths=handler.paths)
        pack = service.get_pack()
        if pack is None:
            return HTTPStatus.NOT_FOUND, {"error": "无演示策划包，请先规划"}
        return HTTPStatus.OK, pack.to_dict()
    except Exception as e:
        logger.exception("Failed to get presentation pack: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_put_presentation_pack(
    handler: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """PUT /api/presentation/pack - save draft with revision protection.

    Body must contain:
    - pack: the full presentation pack dict
    - expected_revision: int
    """
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        pack_data = body.get("pack")
        expected_revision = body.get("expected_revision")

        if not pack_data or expected_revision is None:
            return HTTPStatus.UNPROCESSABLE_ENTITY, {
                "error": "必填字段缺失: pack, expected_revision",
            }

        if not isinstance(expected_revision, int):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "expected_revision 必须是整数"}

        try:
            pack = PresentationPack.from_dict(pack_data)
        except (KeyError, ValueError, TypeError) as e:
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": f"pack 解析失败: {e}"}

        service = PresentationService(paths=handler.paths)
        success, error_msg = service.save_pack(pack, expected_revision)

        if not success:
            if error_msg and "conflict" in error_msg.lower():
                return HTTPStatus.CONFLICT, {"error": error_msg}
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": error_msg or "保存失败"}

        new_state = service.get_state()
        return HTTPStatus.OK, {"message": "演示策划包已保存", "state": new_state.to_dict()}

    except Exception as e:
        logger.exception("Failed to save presentation pack: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_post_presentation_validate(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """POST /api/presentation/validate - run full validation."""
    try:
        service = PresentationService(paths=handler.paths)
        result, state = service.validate()
        return HTTPStatus.OK, {
            "validation": result.to_dict(),
            "state": state.to_dict(),
        }
    except Exception as e:
        logger.exception("Failed to validate presentation pack: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_post_presentation_finalize(
    handler: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/presentation/finalize - finalize a draft pack.

    Body must contain:
    - expected_revision: int
    """
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        expected_revision = body.get("expected_revision")
        if expected_revision is None:
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "必填字段缺失: expected_revision"}
        if not isinstance(expected_revision, int):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "expected_revision 必须是整数"}

        service = PresentationService(paths=handler.paths)
        success, error_msg = service.finalize(expected_revision)

        if not success:
            if error_msg and "conflict" in error_msg.lower():
                return HTTPStatus.CONFLICT, {"error": error_msg}
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": error_msg or "定稿失败"}

        new_state = service.get_state()
        return HTTPStatus.OK, {"message": "演示策划包已定稿", "state": new_state.to_dict()}

    except Exception as e:
        logger.exception("Failed to finalize presentation pack: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_post_presentation_export_markdown(
    handler: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/presentation/export/markdown - export Markdown deck.

    Body must contain:
    - expected_revision: int

    Only allowed when status is 'ready' and revision matches.
    """
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        expected_revision = body.get("expected_revision") if isinstance(body, dict) else None
        if expected_revision is None:
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "必填字段缺失: expected_revision"}
        if not isinstance(expected_revision, int):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "expected_revision 必须是整数"}

        service = PresentationService(paths=handler.paths)
        success, result = service.export_markdown(expected_revision)

        if not success:
            error_msg = result if isinstance(result, str) else "导出失败"
            if "conflict" in error_msg.lower():
                return HTTPStatus.CONFLICT, {"error": error_msg}
            if "Cannot export" in error_msg:
                return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": error_msg}
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": error_msg}

        # result is dict with file_name, pack_id, revision, markdown
        return HTTPStatus.OK, result

    except Exception as e:
        logger.exception("Failed to export markdown deck: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()
