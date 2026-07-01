"""Static HTML page routes for the web workbench."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
from typing import Any

from news_from_ai.serve.router import register_route

_TEMPLATE_ROOT = Path(__file__).resolve().parents[1] / "templates"


def register_page_routes(app: Any, context: Any) -> None:
    """Register standalone page routes that are not data APIs."""
    register_route("GET", "/synthesis", "_get_synthesis_page_rt")
    _attach_methods(app)


def _attach_methods(app: Any) -> None:
    app._get_synthesis_page_rt = lambda self: _handle_get_synthesis_page()


def _handle_get_synthesis_page() -> tuple[int, str]:
    """GET /synthesis - return the read-only synthesis preview page."""
    template_path = _TEMPLATE_ROOT / "synthesis.html"
    if not template_path.exists():
        return HTTPStatus.INTERNAL_SERVER_ERROR, "信息整合预览页模板不存在"
    return HTTPStatus.OK, template_path.read_text(encoding="utf-8")
