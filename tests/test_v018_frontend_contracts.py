from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_presentation_template_is_live_report_page() -> None:
    html = _read("src/news_from_ai/serve/templates/presentation.html")
    # v0.29: /presentation is now the live news report page
    assert "AI 新闻报告" in html or "新闻报告" in html or "报告" in html
    assert "presentationRoot" in html
    assert "presentation.js" in html
    assert "presentation.css" in html


def test_presentation_template_has_back_link() -> None:
    html = _read("src/news_from_ai/serve/templates/presentation.html")
    assert "返回工作台" in html
    assert "/" in html


def test_presentation_module_binds_actions_without_inline_handlers() -> None:
    js = _read("src/news_from_ai/serve/static/js/pages/presentation.js")

    assert "onclick=" not in js
    assert 'addEventListener("click"' in js
    assert 'data-action="refresh"' in js
    assert 'data-action="download"' in js


def test_presentation_download_uses_server_validated_json_export() -> None:
    js = _read("src/news_from_ai/serve/static/js/pages/presentation.js")

    assert "下载 JSON" in js
    assert "/api/synthesis/export" in js
    assert "application/json;charset=utf-8" in js
    assert "generateMarkdownFromDOM" not in js
    assert "下载 Markdown" not in js


def test_presentation_polling_tracks_version_and_synthesis_status() -> None:
    js = _read("src/news_from_ai/serve/static/js/pages/presentation.js")

    assert "lastVersion" in js
    assert "lastSynthesisStatus" in js
    assert "versionData.synthesis_status" in js
    assert "nextVersion !== lastVersion || nextSynthesisStatus !== lastSynthesisStatus" in js


def test_production_template_is_frozen_legacy_adapter() -> None:
    html = _read("src/news_from_ai/serve/templates/production.html")

    assert "Production Deprecated" in html
    assert "旧输出适配器" in html
    assert "不再承载新功能" in html
    assert "/presentation" in html


def test_docs_promote_current_entry() -> None:
    readme = _read("README.md")
    architecture = _read("docs/architecture.md")
    docs_index = _read("docs/README.md")

    assert "docs/history.md" in readme
    assert "docs/architecture.md" in readme
    assert "docs/README.md" in readme
    assert "v0.29" in readme
    assert "news_store.db" in readme
    assert "news-ai storage migrate-json" in readme
    assert "news-ai handoff" not in readme
    assert "news-ai materials" not in readme
    assert "news_store.db" in architecture
    assert "presentation_handoff" not in architecture
    assert "materials_bundle" not in architecture
    assert "architecture.md" in docs_index
    assert "history.md" in docs_index
    assert "README.md" in docs_index
    assert "v0.24-end-to-end-editorial-quality-loop-plan.md" not in docs_index
    assert "v0.19-handoff-browser-acceptance-plan.md" not in docs_index


def test_playwright_config_includes_all_browser_specs() -> None:
    config = _read("playwright.config.ts")

    assert "testDir: 'tests'" in config
    assert "tests/browser" not in config
    assert "webServer:" in config
    assert "python -m news_from_ai serve" in config
    assert "NO_PROXY" in config
