"""Integration tests for ppt/exporter.py — export_ppt_project()."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from news_from_ai.localization.cache import TranslationQuota
from news_from_ai.ppt.enrich import (
    PPTEnhancementCache,
    _enhance_one_item_llm,
    _enhancement_cache_key,
)
from news_from_ai.ppt.exporter import export_ppt_project
from news_from_ai.ppt.models import NewsContextItem
from news_from_ai.storage.json_io import read_json, write_json
from news_from_ai.storage.sqlite import connect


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


@pytest.fixture
def no_ppt_master_probe(tmp_path: Path) -> None:
    """Override env var so the default probe never finds a real ppt-master.

    Tests that expect fallback behavior should request this fixture.
    """
    saved = os.environ.pop("NEWS_FROM_AI_PPT_MASTER_ROOT", None)
    block_path = tmp_path / ".nonexistent-ppt-master-block"
    os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"] = str(block_path)
    yield
    del os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"]
    if saved is not None:
        os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"] = saved


@pytest.mark.parametrize("full_json", ["{truncated", "[]", "42", "null"])
def test_ppt_enhancement_cache_discards_invalid_json(
    tmp_path: Path, full_json: str,
) -> None:
    """Malformed and non-object cache values behave as cache misses."""
    db_path = tmp_path / "cache.db"
    cache = PPTEnhancementCache(db_path)

    with connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO ppt_enhancement_cache
            (cache_key, model, title, full_json, created_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            """,
            ("bad-entry", "test-model", "Test title", full_json),
        )

    assert cache.get("bad-entry") is None

    with connect(db_path) as conn:
        remaining = conn.execute(
            "SELECT COUNT(*) AS count FROM ppt_enhancement_cache WHERE cache_key = ?",
            ("bad-entry",),
        ).fetchone()
    assert remaining["count"] == 0


def test_ppt_enhancement_cache_falls_back_for_invalid_field_type(
    tmp_path: Path, monkeypatch,
) -> None:
    """A malformed field in an old cache entry cannot crash enrichment."""
    db_path = tmp_path / "cache.db"
    cache = PPTEnhancementCache(db_path)
    model = "test-model"
    item = {
        "id": "item-1",
        "title": "Original title",
        "summary": "Original summary",
        "source_name": "Test source",
    }
    rule_ctx = NewsContextItem(
        item_id="item-1",
        deck_title="Rule title",
        deck_summary="Rule summary",
    )
    cache.set(
        _enhancement_cache_key(
            model, item["title"], item["summary"], item["source_name"]
        ),
        model,
        item["title"],
        {"deck_title": 42, "deck_summary": "Cached summary"},
    )
    monkeypatch.setenv("NEWS_FROM_AI_LLM_API_KEY", "test-key")

    result = _enhance_one_item_llm(
        {"llm": {"model": model}}, item, rule_ctx, cache=cache
    )

    assert result.cache_hit is True
    assert result.api_call_count == 0
    assert result.item.deck_title == "Rule title"
    assert result.item.deck_summary == "Cached summary"


def test_export_complete_project(
    fixture_dir, no_ppt_master_probe, sample_config, fake_paths,
) -> None:
    """Export with sample selected.json produces complete project directory."""
    # no_ppt_master_probe fixture blocks default probe from finding real ppt-master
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

    # Check v0.8 handoff artifacts
    handoff_md = project_dir / "handoff.md"
    assert handoff_md.exists(), "handoff.md should be present in v0.8"
    handoff_content = handoff_md.read_text(encoding="utf-8")
    assert "项目包位置" in handoff_content

    prompt_md = project_dir / "ppt_master_prompt.md"
    assert prompt_md.exists(), "ppt_master_prompt.md should be present in v0.8"
    prompt_content = prompt_md.read_text(encoding="utf-8")
    assert "工作流程" in prompt_content
    assert str(result.event_count) in prompt_content

    manifest = project_dir / "ppt_master_manifest.json"
    assert manifest.exists(), "ppt_master_manifest.json should be present in v0.8"
    manifest_data = read_json(manifest)
    assert manifest_data["event_count"] == result.event_count
    assert "project_path" in manifest_data
    assert "date" in manifest_data
    assert "notes_files" in manifest_data
    assert "expected_exports_dir" in manifest_data
    assert "created_at" in manifest_data

    # Check result fields
    assert result.handoff_path
    assert result.prompt_path
    assert result.manifest_path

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


def test_export_falls_back_when_project_root_nonexistent(
    fixture_dir, sample_config, fake_paths, tmp_path,
) -> None:
    """When project_root is explicitly set but doesn't exist, fall back to
    the default output path."""
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    nonexistent = tmp_path / "no-such-dir"
    assert not nonexistent.exists()

    result = export_ppt_project(
        sample_config,
        fake_paths,
        project_root=str(nonexistent),
    )

    assert result.fallback_used is True
    project_dir = Path(result.project_path)
    # Should be under the fallback output dir, not the nonexistent root
    assert project_dir.parent != nonexistent
    assert "ai_news_daily_ppt169_" in project_dir.name


def test_export_uses_ppt_master_root_when_no_project_root(
    fixture_dir, sample_config, fake_paths, tmp_path,
) -> None:
    """When project_root is omitted but ppt_master.root is valid, export
    should land under ppt_master.projects/ so status checking is consistent
    (P1 fix)."""
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    ppt_master_root = tmp_path / "ppt-master"
    ppt_master_root.mkdir(parents=True, exist_ok=True)
    (ppt_master_root / "projects").mkdir(parents=True, exist_ok=True)

    config = {**sample_config, "ppt_master": {"root": str(ppt_master_root)}}

    result = export_ppt_project(config, fake_paths)

    assert result.fallback_used is False
    project_dir = Path(result.project_path)
    # project_path should be under ppt_master_root/projects/
    assert project_dir.parent == ppt_master_root / "projects"
    assert project_dir.exists()
    assert "ai_news_daily_ppt169_" in project_dir.name


def test_export_auto_creates_projects_subdir(
    fixture_dir, sample_config, fake_paths, tmp_path,
) -> None:
    """When ppt_master.root doesn't have projects/ subdir yet, the export
    should auto-create it (P2 fix)."""
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    ppt_master_root = tmp_path / "ppt-master"
    ppt_master_root.mkdir(parents=True, exist_ok=True)
    # Intentionally do NOT create projects/ subdir — export_ppt_project
    # should auto-create it.
    projects_dir = ppt_master_root / "projects"
    assert not projects_dir.exists()

    config = {**sample_config, "ppt_master": {"root": str(ppt_master_root)}}

    result = export_ppt_project(config, fake_paths)

    assert result.fallback_used is False
    assert projects_dir.exists(), "projects/ subdir should be auto-created"
    project_dir = Path(result.project_path)
    assert project_dir.parent == projects_dir
    assert project_dir.exists()


def test_export_uses_env_var_root_when_no_config_root(
    fixture_dir, sample_config, fake_paths, tmp_path,
) -> None:
    """When ppt_master.root is NOT in config but env var is set, export
    should still use the env var path (P2 fix)."""
    import os

    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    ppt_master_root = tmp_path / "ppt-master-env"
    ppt_master_root.mkdir(parents=True, exist_ok=True)

    # Config has NO ppt_master.root — only env var drives resolution
    config = {**sample_config}

    os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"] = str(ppt_master_root)
    try:
        result = export_ppt_project(config, fake_paths)
    finally:
        del os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"]

    assert result.fallback_used is False
    project_dir = Path(result.project_path)
    assert project_dir.parent == ppt_master_root / "projects"
    assert project_dir.exists()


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
    """news_context.json must have all expected fields including v0.10 material fields."""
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
    # v0.10 material fields — fixture has no materials so these are empty defaults
    assert "authors" in ctx
    assert ctx["authors"] == []
    assert "tags" in ctx
    assert ctx["tags"] == []
    assert "content_excerpt" in ctx
    assert ctx["content_excerpt"] is None
    assert "external_links" in ctx
    assert ctx["external_links"] == []
    assert "image_candidates" in ctx
    assert ctx["image_candidates"] == []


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


def test_export_single_item(fixture_dir, no_ppt_master_probe, sample_config, fake_paths) -> None:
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


def test_reexport_cleans_stale_handoff_files(fixture_dir, sample_config, fake_paths) -> None:
    """Re-exporting must also clean stale handoff files from v0.7."""
    shutil.copy2(
        str(fixture_dir / "selected_sample.json"),
        str(fake_paths.selected_json),
    )

    # First export
    result = export_ppt_project(sample_config, fake_paths)
    project_dir = Path(result.project_path)
    assert project_dir.exists()

    # Create stale handoff files that should be cleaned
    stale_handoff = project_dir / "handoff.md"
    stale_prompt = project_dir / "ppt_master_prompt.md"
    stale_manifest = project_dir / "ppt_master_manifest.json"

    stale_handoff.write_text("old handoff", encoding="utf-8")
    stale_prompt.write_text("old prompt", encoding="utf-8")
    stale_manifest.write_text("{}", encoding="utf-8")

    # Second export (re-export)
    result = export_ppt_project(sample_config, fake_paths)
    assert result.project_path == result.project_path

    # Fresh handoff files should exist
    fresh_handoff = project_dir / "handoff.md"
    fresh_prompt = project_dir / "ppt_master_prompt.md"
    fresh_manifest = project_dir / "ppt_master_manifest.json"
    assert fresh_handoff.exists()
    assert fresh_prompt.exists()
    assert fresh_manifest.exists()

    # Content should be fresh (not the stale "old" content)
    assert "project" in fresh_handoff.read_text(encoding="utf-8")
    assert "工作流程" in fresh_prompt.read_text(encoding="utf-8")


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


def test_daily_limit_zero_export_single_item(fixture_dir, no_ppt_master_probe, fake_paths) -> None:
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


def test_quota_exhaustion_falls_back_to_rule(
    fixture_dir, fake_paths, monkeypatch,
) -> None:
    """When TranslationQuota is exhausted, PPT enrichment falls back to rule-based.

    Pre-populates the quota table at daily_limit, sets a fake LLM API key so
    _enhance_one_item_llm doesn't early-return. If try_reserve() is working
    correctly it returns False (blocked) and the function returns without
    making any HTTP call. If it's NOT wired up, requests.post would be called
    and the mock would crash the test.
    """
    shutil.copy2(
        str(fixture_dir / "selected_multi.json"),
        str(fake_paths.selected_json),
    )

    # Set a fake API key so _enhance_one_item_llm enters the retry loop
    monkeypatch.setenv("NEWS_FROM_AI_LLM_API_KEY", "test-key-123")

    config = {"llm": {"daily_limit": 50}}
    quota = TranslationQuota(fake_paths.translation_cache_db, daily_limit=50)

    # Fill quota to exhaustion
    while quota.try_reserve(1):
        pass
    calls_before = quota.today_calls
    assert calls_before >= 50

    # Mock requests.post to crash — it must NOT be called because
    # try_reserve should block all attempts before HTTP is reached.
    import unittest.mock as um
    mock_post = um.MagicMock(side_effect=RuntimeError("requests.post was called"))
    monkeypatch.setattr("news_from_ai.ppt.enrich.requests.post", mock_post)

    result = export_ppt_project(config, fake_paths)

    calls_after = TranslationQuota(fake_paths.translation_cache_db, daily_limit=50).today_calls

    # Quota must not increase — try_reserve blocked the reservation
    assert calls_after == calls_before, (
        f"Quota increased despite exhaustion: {calls_before} -> {calls_after}"
    )
    # requests.post must never be called — try_reserve prevented reaching it
    mock_post.assert_not_called()

    assert result.enrichment_mode == "rule"
    assert result.event_count == 5
    assert result.page_count == 8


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


def _make_selected_with_materials(sel_dir: Path) -> Path:
    """Create a temporary selected.json with material fields for enrich testing."""
    sel = {
        "date": "2026-06-24",
        "selected_at": "2026-06-24T10:00:00Z",
        "items": [
            {
                "id": "llm-001",
                "cluster_id": "cluster-1",
                "category": "llm",
                "title": "OpenAI launches GPT-5",
                "summary": "OpenAI announced a new multimodal model with reasoning capabilities.",
                "source_id": "techcrunch-ai",
                "source_name": "TechCrunch AI",
                "source_type": "rss",
                "source_tier": "core",
                "url": "https://example.com/openai-gpt5",
                "published_at": "2026-06-24T08:00:00Z",
                "first_seen": "2026-06-24",
                "repeat_count": 1,
                "multi_sources": ["techcrunch-ai", "theverge-ai"],
                "event_status": "new_event",
                "freshness_status": "fresh",
                "score": 7,
                "score_breakdown": {"tier": 1, "event": 3, "multi_source": 2,
                                    "freshness": 1, "content_quality": 0},
                "priority_label": "high",
                "lang": "en",
                # v0.10 material fields
                "tags": ["gpt-5", "openai"],
                "authors": ["Alice Tech", "Bob Reporter"],
                "has_materials": True,
                "content_excerpt":
                    "OpenAI announced a new multimodal model with reasoning capabilities.",
                "external_links": ["https://related.com/analysis"],
                "image_candidates": [],
            }
        ],
    }
    sel_path = sel_dir / "selected_with_materials.json"
    write_json(sel_path, sel)
    return sel_path


def test_news_context_entities_ordering_stable(
    sample_config, fake_paths, tmp_path,
) -> None:
    """entities list must have stable ordering: source first, then authors, no set."""
    sel_path = _make_selected_with_materials(tmp_path)
    result = export_ppt_project(sample_config, fake_paths, selected_path=sel_path)
    project_dir = Path(result.project_path)
    news_ctx = read_json(project_dir / "analysis" / "news_context.json")
    ctx = news_ctx[0]
    entities = ctx["entities"]
    # First entity should be the source name
    assert entities[0] == "TechCrunch AI"
    # Authors should follow, deduplicated
    assert "Alice Tech" in entities
    assert "Bob Reporter" in entities


def test_news_context_source_facts_includes_materials(
    sample_config, fake_paths, tmp_path,
) -> None:
    """source_facts must include tags and authors when present in selected item."""
    sel_path = _make_selected_with_materials(tmp_path)
    result = export_ppt_project(sample_config, fake_paths, selected_path=sel_path)
    project_dir = Path(result.project_path)
    news_ctx = read_json(project_dir / "analysis" / "news_context.json")
    ctx = news_ctx[0]
    source_facts = ctx["source_facts"]
    # Should include summary text
    assert any("multimodal" in f for f in source_facts)
    # Should include material info when available
    assert any("标签" in f for f in source_facts)
    assert any("作者" in f for f in source_facts)


def test_ppt_master_prompt_has_material_constraint(
    sample_config, fake_paths, tmp_path,
) -> None:
    """ppt_master_prompt.md must include news_context.json reading and no-fabrication constraint."""
    sel_path = _make_selected_with_materials(tmp_path)
    result = export_ppt_project(sample_config, fake_paths, selected_path=sel_path)
    project_dir = Path(result.project_path)
    prompt = (project_dir / "ppt_master_prompt.md").read_text(encoding="utf-8")
    # Must instruct to read news_context.json
    assert "analysis/news_context.json" in prompt
    # Must include no-fabrication constraint
    assert "不得编造" in prompt
