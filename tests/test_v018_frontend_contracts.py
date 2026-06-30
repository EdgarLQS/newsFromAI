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


def test_production_template_is_frozen_legacy_adapter() -> None:
    html = _read("src/news_from_ai/serve/templates/production.html")

    assert "Production Deprecated" in html
    assert "旧输出适配器" in html
    assert "不再承载新功能" in html
    assert "/presentation" in html


def test_docs_promote_v018_as_current_entry() -> None:
    readme = _read("README.md")
    docs_index = _read("docs/README.md")

    assert "v0.18" in readme
    assert "presentation_assets.json" in readme
    assert "presentation_asset_manifest.r{revision}.json" in readme
    plan_name = (
        "2026-06-30-v0.18-presentation-asset-layer-browser-acceptance-"
        "production-freeze-plan.md"
    )
    assert plan_name in readme
    assert plan_name in docs_index
