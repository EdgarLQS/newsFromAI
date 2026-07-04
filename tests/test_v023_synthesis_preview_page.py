"""Tests for v0.23 / v0.29: workbench and presentation page integration.

v0.29: /synthesis page has been removed. /presentation is the live report page.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "src" / "news_from_ai" / "serve" / "templates"
STATIC_DIR = ROOT / "src" / "news_from_ai" / "serve" / "static"


def test_synthesis_page_route_no_longer_exists() -> None:
    """GET /synthesis should no longer be a registered route."""
    from news_from_ai.serve.router import clear_routes, get_route_handler

    clear_routes()
    assert get_route_handler("GET", "/synthesis") is None


def test_synthesis_static_assets_deleted() -> None:
    """The old synthesis static assets should be deleted."""
    assert not (TEMPLATE_DIR / "synthesis.html").exists()
    assert not (STATIC_DIR / "css" / "synthesis.css").exists()
    assert not (STATIC_DIR / "js" / "pages" / "synthesis.js").exists()


def test_workbench_template_links_to_presentation() -> None:
    """Root workbench should link to /presentation, not /synthesis."""
    html = (TEMPLATE_DIR / "workbench.html").read_text(encoding="utf-8")

    assert "workbench-two-col" in html
    assert "id=\"synthesisPreviewLink\"" in html
    assert "href=\"/presentation\"" in html
    assert "整合预览" in html


def test_workbench_js_redirects_to_presentation() -> None:
    """Successful synthesis builds should navigate to /presentation."""
    js = (STATIC_DIR / "js" / "pages" / "workbench.js").read_text(encoding="utf-8")

    assert 'apiPost("/api/synthesis/build", {})' in js
    assert 'apiGet("/api/synthesis/state")' in js
    assert 'window.location.assign("/presentation")' in js
    assert 'response.status === "ready" || response.status === "partial"' in js


def test_presentation_js_and_css_exist() -> None:
    """The new presentation page assets should exist."""
    assert (TEMPLATE_DIR / "presentation.html").exists()
    assert (STATIC_DIR / "css" / "presentation.css").exists()
    assert (STATIC_DIR / "js" / "pages" / "presentation.js").exists()


def test_presentation_js_has_live_api_and_polling() -> None:
    """The presentation JS should use live API and polling."""
    js = (STATIC_DIR / "js" / "pages" / "presentation.js").read_text(encoding="utf-8")

    assert "apiGet(`/api/synthesis/live${buildDateQuery()}`)" in js
    assert "apiGet(`/api/synthesis/version${buildDateQuery()}`)" in js
    assert "downloadJson" in js
    assert 'a.download = `ai-news-report-${currentDateLabel()}.json`;' in js
    assert "stopPolling" in js


def test_templates_do_not_use_inline_event_handlers() -> None:
    """Page templates should avoid inline JS handlers for untrusted content surfaces."""
    for template_name in ["workbench.html", "production.html"]:
        html = (TEMPLATE_DIR / template_name).read_text(encoding="utf-8").lower()
        assert "onclick=" not in html
        assert "onerror=" not in html
        assert "onload=" not in html
