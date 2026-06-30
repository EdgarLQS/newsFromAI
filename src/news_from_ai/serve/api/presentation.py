"""Presentation Intent Pack API routes (v0.16~v0.18).

Provides endpoints for managing presentation intent packs:
- GET    /api/presentation/state      - current pack state
- POST   /api/presentation/plan       - generate new draft (v0.17: supports mode param)
- GET    /api/presentation/pack       - get the full pack
- PUT    /api/presentation/pack       - save draft (whole pack + expected_revision)
- POST   /api/presentation/validate   - run full validation
- POST   /api/presentation/finalize   - finalize draft
- POST   /api/presentation/export/markdown  - export Markdown deck (v0.17)
- POST   /api/presentation/assets/plan       - plan asset suggestions (v0.18)
- GET    /api/presentation/assets            - get asset suggestions (v0.18)
- PUT    /api/presentation/assets            - save asset review state (v0.18)
- POST   /api/presentation/export/asset-manifest - export asset manifest (v0.18)
"""
from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from news_from_ai.features.presentation.assets import (
    PresentationAssetFile,
    PresentationAssetService,
)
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
    register_route("POST", "/api/presentation/assets/plan", "_post_presentation_assets_plan_rt")
    register_route("GET", "/api/presentation/assets", "_get_presentation_assets_rt")
    register_route("PUT", "/api/presentation/assets", "_put_presentation_assets_rt")
    register_route(
        "POST", "/api/presentation/export/asset-manifest",
        "_post_presentation_export_asset_manifest_rt",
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
    app._post_presentation_assets_plan_rt = lambda self, body: _handle_post_presentation_assets_plan(self, body)  # noqa: E501
    app._get_presentation_assets_rt = lambda self: _handle_get_presentation_assets(self)
    app._put_presentation_assets_rt = lambda self, body: _handle_put_presentation_assets(self, body)  # noqa: E501
    app._post_presentation_export_asset_manifest_rt = lambda self, body: _handle_post_presentation_export_asset_manifest(self, body)  # noqa: E501


def _expected_revision_from_body(body: dict[str, Any] | None) -> int | str:
    expected_revision = body.get("expected_revision") if isinstance(body, dict) else None
    if expected_revision is None:
        return "必填字段缺失: expected_revision"
    if not isinstance(expected_revision, int):
        return "expected_revision 必须是整数"
    return expected_revision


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
    """POST /api/presentation/plan - generate new draft from synthesis."""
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
    """PUT /api/presentation/pack - save draft with revision protection."""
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
    """POST /api/presentation/finalize - finalize a draft pack."""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        expected_revision = _expected_revision_from_body(body)
        if isinstance(expected_revision, str):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": expected_revision}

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
    """POST /api/presentation/export/markdown - export Markdown deck."""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}

    try:
        expected_revision = _expected_revision_from_body(body)
        if isinstance(expected_revision, str):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": expected_revision}

        service = PresentationService(paths=handler.paths)
        success, result = service.export_markdown(expected_revision)

        if not success:
            error_msg = result if isinstance(result, str) else "导出失败"
            if "conflict" in error_msg.lower():
                return HTTPStatus.CONFLICT, {"error": error_msg}
            if "Cannot export" in error_msg:
                return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": error_msg}
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": error_msg}

        return HTTPStatus.OK, result

    except Exception as e:
        logger.exception("Failed to export markdown deck: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_post_presentation_assets_plan(
    handler: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/presentation/assets/plan - generate asset suggestions."""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}
    try:
        expected_revision = _expected_revision_from_body(body)
        if isinstance(expected_revision, str):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": expected_revision}
        service = PresentationAssetService(paths=handler.paths)
        success, result = service.plan_assets(expected_revision)
        if not success:
            error_msg = result if isinstance(result, str) else "资产规划失败"
            if "conflict" in error_msg.lower():
                return HTTPStatus.CONFLICT, {"error": error_msg}
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": error_msg}
        if isinstance(result, PresentationAssetFile):
            return HTTPStatus.CREATED, result.to_dict()
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "资产规划返回值异常"}
    except Exception as e:
        logger.exception("Failed to plan presentation assets: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_get_presentation_assets(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/presentation/assets."""
    try:
        service = PresentationAssetService(paths=handler.paths)
        assets = service.get_assets()
        if assets is None:
            return HTTPStatus.NOT_FOUND, {"error": "无演示素材资产，请先生成资产清单"}
        return HTTPStatus.OK, assets.to_dict()
    except Exception as e:
        logger.exception("Failed to get presentation assets: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_put_presentation_assets(
    handler: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """PUT /api/presentation/assets - save asset review state."""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}
    try:
        expected_revision = _expected_revision_from_body(body)
        if isinstance(expected_revision, str):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": expected_revision}
        asset_data = body.get("assets") if isinstance(body, dict) else None
        if not isinstance(asset_data, dict):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": "必填字段缺失: assets"}
        try:
            asset_file = PresentationAssetFile.from_dict(asset_data)
        except (KeyError, ValueError, TypeError) as e:
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": f"assets 解析失败: {e}"}
        service = PresentationAssetService(paths=handler.paths)
        success, result = service.save_assets(asset_file, expected_revision)
        if not success:
            error_msg = result if isinstance(result, str) else "资产保存失败"
            if "conflict" in error_msg.lower():
                return HTTPStatus.CONFLICT, {"error": error_msg}
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": error_msg}
        if isinstance(result, PresentationAssetFile):
            return HTTPStatus.OK, {"message": "演示素材资产已保存", "assets": result.to_dict()}
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "资产保存返回值异常"}
    except Exception as e:
        logger.exception("Failed to save presentation assets: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()


def _handle_post_presentation_export_asset_manifest(
    handler: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/presentation/export/asset-manifest."""
    from news_from_ai.serve.task_state import task_state_manager

    if not task_state_manager.try_acquire_write_lock():
        return HTTPStatus.CONFLICT, {"error": "写任务锁已被占用"}
    try:
        expected_revision = _expected_revision_from_body(body)
        if isinstance(expected_revision, str):
            return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": expected_revision}
        service = PresentationAssetService(paths=handler.paths)
        success, result = service.export_asset_manifest(expected_revision)
        if not success:
            error_msg = result if isinstance(result, str) else "asset manifest 导出失败"
            if "conflict" in error_msg.lower():
                return HTTPStatus.CONFLICT, {"error": error_msg}
            if "stale" in error_msg.lower() or "Cannot export" in error_msg:
                return HTTPStatus.UNPROCESSABLE_ENTITY, {"error": error_msg}
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": error_msg}
        if isinstance(result, dict):
            return HTTPStatus.OK, result
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "asset manifest 返回值异常"}
    except Exception as e:
        logger.exception("Failed to export presentation asset manifest: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
    finally:
        task_state_manager.release_write_lock()
