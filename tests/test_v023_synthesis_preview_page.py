"""Tests for v0.23 synthesis preview page and workbench cleanup."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "src" / "news_from_ai" / "serve" / "templates"
STATIC_DIR = ROOT / "src" / "news_from_ai" / "serve" / "static"


def test_synthesis_page_route_registered_and_returns_template(tmp_path: Path) -> None:
    """GET /synthesis should be a registered HTML page route."""
    from news_from_ai.serve.handlers import APIHandler
    from news_from_ai.serve.router import clear_routes, get_route_handler, register_routes
    from news_from_ai.storage.paths import date_paths

    clear_routes()
    register_routes(APIHandler, None)

    assert get_route_handler("GET", "/synthesis") == "_get_synthesis_page_rt"

    handler = APIHandler({}, date_paths("2026-07-01", str(tmp_path)))
    status_code, response = handler.handle_request("GET", "/synthesis")

    assert status_code == 200
    assert isinstance(response, str)
    assert "信息整合预览" in response
    assert "/static/js/pages/synthesis.js" in response
    assert "/static/css/synthesis.css" in response


def test_synthesis_static_assets_exist() -> None:
    """The new page must reference real static assets."""
    assert (TEMPLATE_DIR / "synthesis.html").exists()
    assert (STATIC_DIR / "css" / "synthesis.css").exists()
    assert (STATIC_DIR / "js" / "pages" / "synthesis.js").exists()


def test_workbench_template_drops_preview_panel_and_adds_synthesis_nav() -> None:
    """Root workbench should be selection-focused with a /synthesis entry."""
    html = (TEMPLATE_DIR / "workbench.html").read_text(encoding="utf-8")

    assert "workbench-two-col" in html
    assert "id=\"synthesisPreviewLink\"" in html
    assert "href=\"/synthesis\"" in html
    assert "整合预览" in html

    assert "previewCard" not in html
    assert "previewContent" not in html
    assert "preview-tab" not in html
    assert "信息详情" not in html


def test_workbench_js_auto_redirects_for_sync_and_async_synthesis() -> None:
    """Successful sync and async synthesis builds should navigate to /synthesis."""
    js = (STATIC_DIR / "js" / "pages" / "workbench.js").read_text(encoding="utf-8")

    assert 'apiPost("/api/synthesis/build", {})' in js
    assert 'apiGet("/api/synthesis/state")' in js
    assert 'window.location.assign("/synthesis")' in js
    assert 'response.status === "ready" || response.status === "partial"' in js
    assert 'response.status === "failed"' in js


def test_workbench_js_removes_embedded_preview_renderers() -> None:
    """The root workbench should not retain detail or embedded synthesis preview renderers."""
    js = (STATIC_DIR / "js" / "pages" / "workbench.js").read_text(encoding="utf-8")

    assert "function showPreview" not in js
    assert "renderSynthesisPreview" not in js
    assert ".preview-tab" not in js


def test_synthesis_js_is_read_only_and_handles_empty_error_states() -> None:
    """The /synthesis page should only read the pack and render page states."""
    js = (STATIC_DIR / "js" / "pages" / "synthesis.js").read_text(encoding="utf-8")

    assert 'apiGet("/api/synthesis/pack")' in js
    assert "/api/synthesis/build" not in js
    assert "暂无信息整合包" in js
    assert "加载整合包失败" in js
    assert "retryLoadSynthesis" in js


def test_templates_do_not_use_inline_event_handlers() -> None:
    """Page templates should avoid inline JS handlers for untrusted content surfaces."""
    for template_name in ["workbench.html", "synthesis.html"]:
        html = (TEMPLATE_DIR / template_name).read_text(encoding="utf-8").lower()
        assert "onclick=" not in html
        assert "onerror=" not in html
        assert "onload=" not in html
