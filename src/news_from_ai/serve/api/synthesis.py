"""Synthesis API routes (v0.15).

Provides endpoints for managing information integration pack generation:
- GET  /api/synthesis/state   - current build state
- POST /api/synthesis/build   - trigger/build a new pack
- GET  /api/synthesis/pack    - get the full pack
- GET  /api/synthesis/topics  - get topic index
- GET  /api/synthesis/evidence - get evidence index
"""
from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from news_from_ai.features.synthesis.schema import (
    SYNTHESIS_STATUS_BUILDING,
    SYNTHESIS_STATUS_FAILED,
    SYNTHESIS_STATUS_READY,
)
from news_from_ai.features.synthesis.service import SynthesisService
from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def register_synthesis_routes(app: Any, context: Any) -> None:
    """Register synthesis-related routes.

    Routes:
    GET  /api/synthesis/state
    POST /api/synthesis/build
    GET  /api/synthesis/pack
    GET  /api/synthesis/topics
    GET  /api/synthesis/evidence
    """
    register_route("GET", "/api/synthesis/state", "_get_synthesis_state_rt")
    register_route("POST", "/api/synthesis/build", "_post_synthesis_build_rt")
    register_route("GET", "/api/synthesis/pack", "_get_synthesis_pack_rt")
    register_route("GET", "/api/synthesis/topics", "_get_synthesis_topics_rt")
    register_route("GET", "/api/synthesis/evidence", "_get_synthesis_evidence_rt")

    _attach_methods(app, context)


def _attach_methods(app: Any, context: Any) -> None:
    """Attach handler methods to the APIHandler class."""

    app._get_synthesis_state_rt = lambda self: _handle_get_synthesis_state(self)
    app._post_synthesis_build_rt = lambda self, body: _handle_post_synthesis_build(self)
    app._get_synthesis_pack_rt = lambda self: _handle_get_synthesis_pack(self)
    app._get_synthesis_topics_rt = lambda self: _handle_get_synthesis_topics(self)
    app._get_synthesis_evidence_rt = lambda self: _handle_get_synthesis_evidence(self)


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

    # Acquire write lock directly (no pre-flight check — avoid TOCTOU race)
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

        # Set task_id for update isolation
        task_state_manager.set_task_id("synthesis-build")

        # Update task state using keyword args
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
        return HTTPStatus.OK, pack.to_dict()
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
