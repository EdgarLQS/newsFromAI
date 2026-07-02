from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_presentation_template_exposes_asset_workflow() -> None:
    html = _read("src/news_from_ai/serve/templates/presentation.html")

    assert "素材资产" in html
    assert "btnPlanAssets" in html
    assert "btnSaveAssets" in html
    assert "btnExportAssetManifest" in html
    assert "/api/presentation/assets/plan" in html
    assert "/api/presentation/assets" in html
    assert "/api/presentation/export/asset-manifest" in html
    assert "assetData.status === 'stale'" in html


def test_presentation_template_exposes_handoff_workflow() -> None:
    html = _read("src/news_from_ai/serve/templates/presentation.html")

    assert "btnExportHandoff" in html
    assert "handoffMeta" in html
    assert "/api/presentation/export/handoff" in html
    assert "expected_revision: rev" in html
    assert "presentation_handoff" in html
    assert "markdown_file_name" in html
    assert "assetData.status === 'stale'" in html


def test_production_template_is_frozen_legacy_adapter() -> None:
    html = _read("src/news_from_ai/serve/templates/production.html")

    assert "Production Deprecated" in html
    assert "旧输出适配器" in html
    assert "不再承载新功能" in html
    assert "/presentation" in html


def test_docs_promote_v019_as_current_entry() -> None:
    readme = _read("README.md")
    docs_index = _read("docs/README.md")

    assert "docs/history.md" in readme
    assert "docs/architecture.md" in readme
    assert "docs/README.md" in readme
    assert "v0.24" in readme
    assert "v0.23" in readme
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
