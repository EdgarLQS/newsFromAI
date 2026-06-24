"""PPT project package exporter.

Writes the deck outline and supporting files into a ppt-master-compatible
project directory structure.
"""

from __future__ import annotations

import shutil
from datetime import date
from pathlib import Path
from typing import Any

from news_from_ai.ppt.builder import build_deck_outline_with_script_parts
from news_from_ai.ppt.enrich import build_enriched_context
from news_from_ai.ppt.models import PptProjectExportResult
from news_from_ai.storage.json_io import read_json, write_json


def _project_name(date_str: str) -> str:
    """Generate project directory name, e.g. ai_news_daily_ppt169_20260624."""
    clean_date = date_str.replace("-", "")
    return f"ai_news_daily_ppt169_{clean_date}"


def _determine_target_dir(
    date_str: str,
    project_root: str | Path | None,
    fallback_base: Path,
) -> tuple[Path, bool]:
    """Determine the export target directory.

    Returns:
        Tuple of (target_dir, fallback_used).
    """
    project_name = _project_name(date_str)

    if project_root:
        root = Path(project_root)
        if root.exists():
            return root / project_name, False

    # Fallback to output/YYYY-MM-DD/ppt-project/
    return fallback_base / project_name, True


def _clean_target_dir(target_dir: Path) -> None:
    """Remove known generated subdirs and files inside target_dir.

    Does NOT remove target_dir itself so symlinks / parent ownership survive.
    """
    if not target_dir.exists():
        return
    for name in ("sources", "analysis", "notes", "images"):
        child = target_dir / name
        if child.is_dir():
            shutil.rmtree(str(child))
    for name in ("README.md", "design_spec.md", "spec_lock.md"):
        child = target_dir / name
        if child.exists():
            child.unlink()


def _write_readme(target_dir: Path, fallback_used: bool, date_str: str) -> None:
    """Write project README.md."""
    lines = [
        f"# AI 资讯日报 PPT 项目 · {date_str}",
        "",
        "由 newsFromAI v0.7 export-ppt-project 自动生成。",
        "",
    ]
    if fallback_used:
        lines.extend([
            "## 使用方式",
            "",
            "此项目包位于降级输出路径。如需在 ppt-master 中使用，请手动移动到：",
            "",
            "```bash",
            "mv <project_dir> /path/to/ppt-master/projects/",
            "```",
            "",
        ])
    lines.extend([
        "## 项目结构",
        "",
        "```",
        "sources/          -- 上游原始产出副本 (selected.json, script.md, script_parts.json)",
        "analysis/         -- PPT 项目新增分析产物 (news_context.json)",
        "notes/            -- 逐页讲稿 (*.md) 及总汇总 (total.md)",
        "images/           -- 占位目录（请放入配图）",
        "```",
        "",
    ])
    lines.append("")
    target_dir.joinpath("README.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def _write_design_spec(
    target_dir: Path,
    outline_dict: dict[str, Any],
    enrichment_mode: str,
) -> None:
    """Write design_spec.md with structure info."""
    pages = outline_dict.get("pages", [])
    event_count = sum(1 for p in pages if p.get("page_type") == "event")

    lines = [
        "# Design Spec",
        "",
        f"- Total pages: {len(pages)}",
        f"- Event pages: {event_count}",
        f"- Enrichment mode: {enrichment_mode}",
        "- Skeleton: cover → agenda → event pages → ending",
        "- Per-page: deck_title, deck_summary, key_points, why_it_matters, notes_text",
        "",
    ]
    for p in pages:
        lines.append(f"## Page {p['page_no']}: {p.get('page_type', 'unknown')}")
        lines.append(f"- Title: {p.get('title', '')}")
        if p.get("summary"):
            lines.append(f"- Summary: {p['summary']}")
        if p.get("source_item_ids"):
            lines.append(f"- Source items: {', '.join(p['source_item_ids'])}")
        lines.append("")

    target_dir.joinpath("design_spec.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def _write_spec_lock(target_dir: Path, date_str: str) -> None:
    """Write spec_lock.md snapshot."""
    lines = [
        "# Spec Lock",
        "",
        f"- Generated at: {date.today().isoformat()}",
        f"- Date: {date_str}",
        "- Generator: newsFromAI v0.7 export-ppt-project",
        "- Output format: ppt-master project package",
        "- Structure: fixed skeleton (cover + agenda + events + ending)",
        "",
    ]
    target_dir.joinpath("spec_lock.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def _write_notes(
    target_dir: Path,
    outline_dict: dict[str, Any],
) -> None:
    """Write per-page notes files and total.md."""
    notes_dir = target_dir / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)

    pages = outline_dict.get("pages", [])
    all_notes: list[str] = []

    for p in pages:
        page_no = p["page_no"]
        page_type = p["page_type"]
        title = p.get("title", "")
        summary = p.get("summary", "")
        bullets = p.get("bullets", [])
        notes_text = p.get("notes_text", "")

        # Determine page type prefix
        if page_type == "cover":
            prefix = "cover"
        elif page_type == "agenda":
            prefix = "agenda"
        elif page_type == "event":
            prefix = f"event_{page_no - 2:d}"
        elif page_type == "ending":
            prefix = "ending"
        else:
            prefix = page_type

        lines = [
            f"# Page {page_no}: {prefix} - {title}",
            "",
        ]
        if summary:
            lines.append(f"{summary}")
            lines.append("")
        if bullets:
            for b in bullets:
                lines.append(f"- {b}")
            lines.append("")
        if notes_text:
            lines.append(f"**讲稿：** {notes_text}")
            lines.append("")

        note_content = "\n".join(lines)
        note_path = notes_dir / f"{page_no:02d}_{prefix}.md"
        note_path.write_text(note_content.rstrip() + "\n", encoding="utf-8")

        all_notes.append(f"## Page {page_no}: {title}\n\n{note_content.strip()}\n")

    # Write total.md
    total_content = "# PPT 讲稿汇总\n\n" + "\n---\n\n".join(all_notes) + "\n"
    notes_dir.joinpath("total.md").write_text(total_content, encoding="utf-8")


def _copy_source_files(target_dir: Path, paths: Any, sel_path: Path) -> None:
    """Copy source files (selected.json, script.md, script_parts.json) to sources/."""
    sources_dir = target_dir / "sources"
    sources_dir.mkdir(parents=True, exist_ok=True)

    # Copy the actual selected.json file used
    shutil.copy2(str(sel_path), str(sources_dir / "selected.json"))

    # Copy script.md if exists
    if paths.script_md.exists():
        shutil.copy2(str(paths.script_md), str(sources_dir / "script.md"))

    # Copy script_parts.json if exists
    if paths.script_parts_json.exists():
        shutil.copy2(str(paths.script_parts_json), str(sources_dir / "script_parts.json"))


def _write_news_context(
    target_dir: Path,
    context_dict: dict[str, Any],
) -> None:
    """Write analysis/news_context.json from enriched context as serializable dicts."""
    analysis_dir = target_dir / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)

    # Convert NewsContextItem objects to dicts
    items_list = [ctx.to_dict() for ctx in context_dict.values()]
    write_json(analysis_dir / "news_context.json", items_list)


def _ensure_images_dir(target_dir: Path) -> None:
    """Ensure images/ directory exists (as placeholder)."""
    (target_dir / "images").mkdir(parents=True, exist_ok=True)


def export_ppt_project(
    config: dict[str, Any],
    paths: Any,
    selected_path: str | Path | None = None,
    project_root: str | Path | None = None,
) -> PptProjectExportResult:
    """Export a ppt-master compatible project package.

    Args:
        config: Full config from config.yaml.
        paths: DatePaths object for the target date.
        selected_path: Optional explicit path to selected.json.
        project_root: Optional root path for ppt-master projects directory.

    Returns:
        PptProjectExportResult with project path and metadata.

    Raises:
        ValueError: If selected.json has no items or doesn't exist.
    """
    # 1. Load selected.json
    sel_path = Path(selected_path) if selected_path else paths.selected_json
    if not sel_path.exists():
        raise ValueError(f"selected.json 不存在: {sel_path}")

    selected_data = read_json(sel_path)
    items = selected_data.get("items", [])
    if not items:
        raise ValueError("无选中新闻，无法导出 PPT 项目包")

    # 2. Load script_parts.json (optional)
    script_parts_data = None
    if paths.script_parts_json.exists():
        script_parts_data = read_json(paths.script_parts_json)

    # 3. Build enriched context with PPT-specific cache and remaining quota
    #    (priority lower than translation — use whatever calls remain)
    from news_from_ai.ppt.enrich import PPTEnhancementCache

    cache = PPTEnhancementCache(paths.translation_cache_db)
    cache.cleanup_expired(config.get("llm", {}).get("cache_ttl_days", 7))

    # Compute remaining API calls from localization stats
    daily_limit = config.get("llm", {}).get("daily_limit", 100)
    if daily_limit <= 0:
        # Explicit limit of 0 or negative means no LLM calls allowed
        remaining = 0
    elif paths.localized_candidate_json.exists():
        loc_data = read_json(paths.localized_candidate_json)
        loc_stats = loc_data.get("localization_stats") or {}
        used = (loc_stats.get("api_calls", 0) or 0)
        remaining = max(0, daily_limit - used)
    else:
        # No localization done yet, full quota available
        remaining = daily_limit

    enriched_context, enrichment_mode = build_enriched_context(
        config, items, remaining_api_calls=remaining, cache=cache,
    )

    # 4. Build deck outline (with script_parts notes if available)
    outline = build_deck_outline_with_script_parts(
        selected_data=selected_data,
        script_parts_data=script_parts_data,
        enriched=enriched_context,
    )

    # 5. Determine target directory
    date_str = selected_data.get("date", paths.date)
    export_dir, fallback_used = _determine_target_dir(
        date_str=date_str,
        project_root=project_root,
        fallback_base=paths.ppt_project_dir,
    )

    # 6. Write project directory (clean first to avoid stale files on re-export)
    _clean_target_dir(export_dir)
    export_dir.mkdir(parents=True, exist_ok=True)

    _write_readme(export_dir, fallback_used, date_str)
    _write_design_spec(export_dir, outline.to_dict(), enrichment_mode)
    _write_spec_lock(export_dir, date_str)
    _copy_source_files(export_dir, paths, sel_path)
    _write_news_context(export_dir, enriched_context)
    _write_notes(export_dir, outline.to_dict())
    _ensure_images_dir(export_dir)

    # 7. Return result
    total_pages = len(outline.pages)
    event_count = sum(1 for p in outline.pages if p.page_type == "event")

    return PptProjectExportResult(
        project_path=str(export_dir),
        fallback_used=fallback_used,
        page_count=total_pages,
        event_count=event_count,
        enrichment_mode=enrichment_mode,
    )