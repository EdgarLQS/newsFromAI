"""Trend routes for the workbench."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from news_from_ai.serve.router import register_route
from news_from_ai.storage.json_io import read_json

logger = logging.getLogger(__name__)


def register_trend_routes(app: Any, context: Any) -> None:
    """Register trend-related routes."""
    register_route("GET", "/api/trend", "_get_trend_rt")
    app._get_trend_rt = lambda self: _handle_get_trend(self)


def _handle_get_trend(handler: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/trend - return the current trend index if present."""
    try:
        trend_path = handler.paths.trend_index_json
        if not trend_path.exists():
            return HTTPStatus.NOT_FOUND, {"error": "无趋势索引，请先运行 trend 命令"}
        data = read_json(trend_path)
        if not isinstance(data, dict):
            return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "trend_index.json 格式无效"}
        return HTTPStatus.OK, data
    except Exception as e:
        logger.exception("Failed to get trend index: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}
