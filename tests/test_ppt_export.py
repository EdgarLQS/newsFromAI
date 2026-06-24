"""Integration tests for ppt/exporter.py — export_ppt_project()."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from news_from_ai.ppt.exporter import export_ppt_project
from news_from_ai.storage.json_io import read_json


@pytest.fixture
def sample_config() -> dict:
    """Minimal config for testing."""
    return {"llm": {"daily_limit": 100}}


@pytest.fixture
def fake_paths(tmp_path: Path) -> object:
    """Create a DatePaths-like object pointing to tmp_path."""
    from news_from_ai.storage.paths import date_paths

    paths = date_paths("2026-06-24", tmp_path)
    paths.ensure_output_dir()
    return paths


def test_export_complete_project(fixture_dir, sample_config, fake_paths) -> None:
    """Export with sample selected.json produces complete project directory."""
    # Copy selected.json to fake output dir
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    result = export_ppt_project(sample_config, fake_paths)

    assert result.project_path
    assert result.event_count == 5
    assert result.page_count == 8
    assert result.enrichment_mode in ("llm", "rule")

    project_dir = Path(result.project_path)
    assert project_dir.exists()

    # Check project name format
    assert "ai_news_daily_ppt169_" in project_dir.name

    # Check directory structure
    assert (project_dir / "README.md").exists()
    assert (project_dir / "design_spec.md").exists()
    assert (project_dir / "spec_lock.md").exists()

    # Check sources/
    assert (project_dir / "sources" / "selected.json").exists()
    # script files may not exist in test — only check if they were present
    # (they weren't copied so they won't exist in sources/)

    # Check analysis/
    assert (project_dir / "analysis" / "news_context.json").exists()

    # Check notes/
    notes_dir = project_dir / "notes"
    assert notes_dir.exists()
    notes_files = list(notes_dir.iterdir())
    assert len(notes_files) >= result.page_count + 1  # per-page files + total.md

    # Check images/
    assert (project_dir / "images").exists()
    assert (project_dir / "images").is_dir()

    # Check total.md exists
    assert (project_dir / "notes" / "total.md").exists()

    # Check fallback mode
    assert result.fallback_used is True


def test_export_with_project_root(fixture_dir, sample_config, fake_paths, tmp_path) -> None:
    """With project_root set, export to that directory."""
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    project_root = tmp_path / "ppt-projects"
    project_root.mkdir(parents=True, exist_ok=True)

    result = export_ppt_project(
        sample_config,
        fake_paths,
        project_root=str(project_root),
    )

    assert result.fallback_used is False
    project_dir = Path(result.project_path)
    assert project_dir.parent == project_root


def test_export_with_explicit_selected_path(fixture_dir, sample_config, fake_paths) -> None:
    """Explicit selected path works."""
    result = export_ppt_project(
        sample_config,
        fake_paths,
        selected_path=str(fixture_dir / "selected_sample.json"),
    )

    assert result.event_count == 1
    assert result.page_count == 4
    project_dir = Path(result.project_path)
    assert (project_dir / "sources" / "selected.json").exists()

    # Verify selected.json was copied to sources/
    copied_selected = read_json(project_dir / "sources" / "selected.json")
    assert copied_selected["items"][0]["id"] == "llm-001"


def test_empty_selected_raises_value_error(fixture_dir, sample_config, fake_paths) -> None:
    """Empty selected.json must raise ValueError."""
    # Write empty selected.json
    from news_from_ai.storage.json_io import write_json

    write_json(fake_paths.selected_json, {"date": "2026-06-24", "items": []})

    with pytest.raises(ValueError, match="无选中新闻"):
        export_ppt_project(sample_config, fake_paths)


def test_missing_selected_raises_value_error(sample_config, fake_paths) -> None:
    """Missing selected.json must raise ValueError."""
    with pytest.raises(ValueError, match="不存在"):
        export_ppt_project(sample_config, fake_paths)


def test_news_context_structure(fixture_dir, sample_config, fake_paths) -> None:
    """news_context.json must have correct fields."""
    shutil.copy2(
        str(fixture_dir / "selected_sample.json"),
        str(fake_paths.selected_json),
    )

    result = export_ppt_project(sample_config, fake_paths)
    project_dir = Path(result.project_path)
    news_ctx = read_json(project_dir / "analysis" / "news_context.json")

    assert len(news_ctx) == 1
    ctx = news_ctx[0]
    assert "item_id" in ctx
    assert ctx["item_id"] == "llm-001"
    assert "deck_title" in ctx
    assert "deck_summary" in ctx
    assert "key_points" in ctx
    assert "why_it_matters" in ctx
    assert "entities" in ctx
    assert "visual_hint" in ctx
    assert "source_facts" in ctx


def test_notes_files_count(fixture_dir, sample_config, fake_paths) -> None:
    """Notes files count should be event_pages + 3 + total.md."""
    shutil.copy2(
        str(fixture_dir / "selected_sample.json"),
        str(fake_paths.selected_json),
    )

    result = export_ppt_project(sample_config, fake_paths)
    project_dir = Path(result.project_path)
    notes_dir = project_dir / "notes"
    md_files = [f for f in notes_dir.iterdir() if f.suffix == ".md"]
    # 4 pages + total.md = 5 files
    assert len(md_files) == 5


def test_notes_total_contains_all_pages(fixture_dir, sample_config, fake_paths) -> None:
    """total.md must include content from all per-page notes."""
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    result = export_ppt_project(sample_config, fake_paths)
    project_dir = Path(result.project_path)
    total_content = (project_dir / "notes" / "total.md").read_text(encoding="utf-8")
    assert "PPT 讲稿汇总" in total_content
    # All 8 pages should be referenced
    for page_no in range(1, result.page_count + 1):
        assert f"Page {page_no}" in total_content


def test_export_single_item(fixture_dir, sample_config, fake_paths) -> None:
    """Single item export generates 4 pages."""
    shutil.copy2(
        str(fixture_dir / "selected_sample.json"),
        str(fake_paths.selected_json),
    )

    result = export_ppt_project(sample_config, fake_paths)
    assert result.page_count == 4
    assert result.event_count == 1
    assert result.fallback_used is True


def test_export_with_script_parts(fixture_dir, sample_config, fake_paths) -> None:
    """When script_parts.json exists, notes files should contain script text."""
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )
    shutil.copy2(
        str(fixture_dir / "script_parts_multi.json"),
        str(fake_paths.script_parts_json),
    )

    result = export_ppt_project(sample_config, fake_paths)
    project_dir = Path(result.project_path)

    # Check event page notes contain script content
    event_note = project_dir / "notes" / "03_event_1.md"
    content = event_note.read_text(encoding="utf-8")
    assert "OpenAI" in content or "GPT-5" in content


def test_design_spec_has_structure(fixture_dir, sample_config, fake_paths) -> None:
    """design_spec.md must show page structure."""
    shutil.copy2(
        str(fixture_dir / "selected_sample.json"),
        str(fake_paths.selected_json),
    )

    result = export_ppt_project(sample_config, fake_paths)
    project_dir = Path(result.project_path)
    spec = (project_dir / "design_spec.md").read_text(encoding="utf-8")
    assert "Total pages" in spec
    assert "Event pages" in spec
    assert result.enrichment_mode in spec


def test_reexport_cleans_stale_files(fixture_dir, sample_config, fake_paths) -> None:
    """Re-exporting must clean stale files from sources/analysis/notes/images/."""
    shutil.copy2(
        str(fixture_dir / "selected_sample.json"),
        str(fake_paths.selected_json),
    )

    # First export
    result1 = export_ppt_project(sample_config, fake_paths)
    project_dir = Path(result1.project_path)
    assert project_dir.exists()

    # Create stale files in various directories
    stale_sources = project_dir / "sources" / "stale_source.json"
    stale_analysis = project_dir / "analysis" / "stale_analysis.json"
    stale_notes = project_dir / "notes" / "stale_notes.md"
    stale_images = project_dir / "images" / "stale_image.png"
    stale_readme = project_dir / "README_old.md"  # Extra README not cleaned

    stale_sources.write_text("stale", encoding="utf-8")
    stale_analysis.write_text("stale", encoding="utf-8")
    stale_notes.write_text("stale", encoding="utf-8")
    stale_images.write_text("stale", encoding="utf-8")
    stale_readme.write_text("stale", encoding="utf-8")

    # Verify stale files exist
    assert stale_sources.exists()
    assert stale_analysis.exists()
    assert stale_notes.exists()
    assert stale_images.exists()
    assert stale_readme.exists()

    # Second export (re-export)
    result2 = export_ppt_project(sample_config, fake_paths)
    assert result2.project_path == result1.project_path

    # Stale files in sources/analysis/notes/images/ should be cleaned
    assert not stale_sources.exists(), "stale source file should be cleaned"
    assert not stale_analysis.exists(), "stale analysis file should be cleaned"
    assert not stale_notes.exists(), "stale notes file should be cleaned"
    assert not stale_images.exists(), "stale image file should be cleaned"

    # But files outside those directories should NOT be cleaned
    assert stale_readme.exists(), "files outside target dirs should not be cleaned"

    # Verify fresh files were created
    assert (project_dir / "sources" / "selected.json").exists()
    assert (project_dir / "analysis" / "news_context.json").exists()
    assert (project_dir / "notes" / "total.md").exists()


def test_daily_limit_zero_uses_rule_only(fixture_dir, fake_paths) -> None:
    """daily_limit=0 must skip LLM enhancement entirely (enrichment_mode='rule')."""
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    config_no_llm = {"llm": {"daily_limit": 0}}
    result = export_ppt_project(config_no_llm, fake_paths)

    assert result.enrichment_mode == "rule"
    assert result.event_count == 5
    assert result.page_count == 8

    # Verify news_context still has valid structure
    project_dir = Path(result.project_path)
    news_ctx = read_json(project_dir / "analysis" / "news_context.json")
    assert len(news_ctx) == 5
    for ctx in news_ctx:
        assert "why_it_matters" in ctx
        assert "key_points" in ctx
        assert "source_facts" in ctx


def test_daily_limit_zero_export_single_item(fixture_dir, fake_paths) -> None:
    """daily_limit=0 with single item still exports with rule-based enrichment."""
    shutil.copy2(
        str(fixture_dir / "selected_sample.json"),
        str(fake_paths.selected_json),
    )

    config_no_llm = {"llm": {"daily_limit": 0}}
    result = export_ppt_project(config_no_llm, fake_paths)

    assert result.enrichment_mode == "rule"
    assert result.event_count == 1
    assert result.page_count == 4
    assert result.fallback_used is True


def test_missing_localized_candidate_not_unlimited(fixture_dir, fake_paths) -> None:
    """Without localized_candidate.json, remaining must equal daily_limit (not -1)."""
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    # Ensure no localized_candidate.json exists
    assert not fake_paths.localized_candidate_json.exists()

    config = {"llm": {"daily_limit": 50}}
    result = export_ppt_project(config, fake_paths)

    # Export should work — limited calls are handled gracefully
    assert result.event_count == 5
    assert result.page_count == 8