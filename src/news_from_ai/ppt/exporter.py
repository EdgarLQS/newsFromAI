"""PPT project package exporter.

Writes the deck outline and supporting files into a ppt-master-compatible
project directory structure.

v0.8: Adds handoff artifacts (handoff.md, ppt_master_prompt.md,
      ppt_master_manifest.json) and ppt-master status checking.
v0.9: Adds project_hash for stale artifact detection, and backup logic
      when re-exporting over existing ppt-master artifacts.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import date, datetime

try:
    from datetime import UTC
except ImportError:
    from datetime import timezone
    UTC = timezone.utc  # noqa: UP017
from pathlib import Path
from typing import Any

from news_from_ai.ppt.builder import build_deck_outline_with_script_parts
from news_from_ai.ppt.enrich import build_enriched_context
from news_from_ai.ppt.models import PptProjectExportResult
from news_from_ai.ppt.ppt_master import (
    STATUS_MISSING_PPT_MASTER,
    STATUS_MISSING_PROJECT,
    STATUS_PPTX_READY,
    STATUS_READY_FOR_GENERATION,
    check_ppt_master_status,
    get_project_path,
    resolve_ppt_master_root,
    status_display_name,
)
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
    Does NOT remove backup/ directory (preserves prior backups).
    """
    if not target_dir.exists():
        return
    for name in ("sources", "analysis", "notes", "images"):
        child = target_dir / name
        if child.is_dir():
            shutil.rmtree(str(child))
    # Note: exports/ is intentionally NOT cleaned here so that ppt-master
    # generated PPTX files survive re-export of the project package.
    # Also: backup/ is preserved.
    for name in ("README.md", "design_spec.md", "spec_lock.md",
                 "handoff.md", "ppt_master_prompt.md", "ppt_master_manifest.json"):
        child = target_dir / name
        if child.exists():
            child.unlink()


def _write_readme(target_dir: Path, fallback_used: bool, date_str: str) -> None:
    """Write project README.md."""
    lines = [
        f"# AI 资讯日报 PPT 项目 · {date_str}",
        "",
        "由 newsFromAI v0.8 export-ppt-project 自动生成。",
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
        "- Generator: newsFromAI v0.8 export-ppt-project",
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


def _write_handoff_md(
    target_dir: Path,
    date_str: str,
    ppt_master_root: Path | None,
    status_str: str | None,
    status_label: str,
    fallback_used: bool = False,
) -> None:
    """Write handoff.md — human-readable instructions for the human operator."""
    lines = [
        f"# PPT 项目包交接说明 · {date_str}",
        "",
        "由 newsFromAI v0.8 自动生成。",
        "",
        "## 项目包位置",
        "",
        f"  {target_dir}",
        "",
    ]

    if fallback_used:
        lines.extend([
            "⚠️ 项目导出了降级输出路径（未配置 ppt-master 集成或配置路径无效）。",
            "",
        ])

    if ppt_master_root:
        lines.extend([
            "## ppt-master 根目录",
            "",
            f"  {ppt_master_root}",
            "",
        ])

    lines.extend([
        "## 当前状态",
        "",
        f"  {status_label}",
        "",
        "## 下一步操作",
        "",
    ])

    if status_str == STATUS_MISSING_PPT_MASTER:
        lines.extend([
            "1. 确认 ppt-master 仓库已克隆到上述路径",
            "2. 确认 skills/ppt-master/SKILL.md 存在",
            "3. 重新执行导出",
        ])
    elif status_str == STATUS_MISSING_PROJECT:
        lines.extend([
            "1. 将项目包移动到 ppt-master 的 projects/ 目录下" if not ppt_master_root else (
                f"1. 将项目包移动到 {ppt_master_root}/projects/"
                f"ai_news_daily_ppt169_{date_str.replace('-', '')}/"
            ),
            "2. 在 ppt-master 中运行工作流",
        ])
    elif status_str == STATUS_READY_FOR_GENERATION:
        lines.extend([
            "1. 在 ppt-master 中运行工作流，使用 ppt_master_prompt.md 作为提示词",
            "2. 生成的 PPTX 将出现在 exports/ 目录下",
        ])
    elif status_str == STATUS_PPTX_READY:
        lines.extend([
            "1. PPTX 文件已就绪，可直接使用",
            "2. 如需重新生成，在 ppt-master 中再次运行工作流",
        ])
    else:
        lines.extend([
            "1. 将项目放置在 ppt-master 的 projects/ 目录下",
            "2. 使用 ppt_master_prompt.md 作为 Agent 提示词",
            "3. 运行 ppt-master 工作流以生成 PPTX",
        ])

    lines.append("")

    target_dir.joinpath("handoff.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def _write_ppt_master_prompt(
    target_dir: Path,
    date_str: str,
    event_count: int,
    notes_files: list[str],
) -> None:
    """Write ppt_master_prompt.md — agent prompt for ppt-master workflow.

    Fixed template + dynamic project context.
    """
    notes_list_str = "\n".join(f"  - {f}" for f in notes_files)

    lines = [
        "# ppt-master 工作流提示词",
        "",
        "## 项目信息",
        "",
        f"- 日期: {date_str}",
        f"- 项目路径: {target_dir}",
        f"- 事件页数量: {event_count}",
        "- Notes 文件:",
        f"{notes_list_str}",
        "",
        "## 工作流程",
        "",
        "1. 读取 design_spec.md 了解每页设计要求",
        "2. 读取 notes/ 目录下的所有 notes 文件作为讲稿内容",
        "3. 读取 sources/selected.json 获取上游数据",
        "4. 读取 analysis/news_context.json 获取每篇新闻的增强素材"
        "（标签、作者、内容摘录、外部链接、配图候选）",
        "5. 使用这些素材生成每页的内容和视觉设计",
        "6. 使用 ppt-master 工作流生成 SVG 页面",
        "7. 将 notes 内容拆分到对应页面",
        "8. 运行后处理脚本生成可编辑 PPTX",
        "9. 将 PPTX 输出到 exports/ 目录",
        "",
        "## 约束",
        "",
        "- 不要修改 newsFromAI 源数据（sources/ 目录下的文件）",
        "- 只在导出的项目目录内生成 ppt-master 产物",
        "- 本项目的目标是生成可编辑 PPTX，不要求生成视频",
        "- 每页设计风格保持一致",
        "- 封面和结束页使用全局设计",
        "- **不得编造图片、作者、标签、数据或来源；没有图片候选时用版式、"
        "图标、抽象视觉表达，不假装有真实配图**",
        "",
    ]

    lines.append("")  # trailing newline
    target_dir.joinpath("ppt_master_prompt.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )


def _compute_project_hash(
    selected_data: dict[str, Any],
    outline_dict: dict[str, Any] | None = None,
) -> str:
    """计算项目包内容哈希，用于陈旧检测。

    包含 selected items 的标题、摘要、来源、分类等关键字段，
    以及生成 deck 用到的 outline 页面结构。

    Returns:
        16 字符的 SHA256 哈希前缀。
    """
    items = selected_data.get("items", [])
    item_details = []
    for item in items:
        item_details.append({
            "id": item.get("id", ""),
            "title": item.get("display_title") or item.get("title", ""),
            "summary": item.get("display_summary") or item.get("summary", ""),
            "source": item.get("source_name") or item.get("source_id", ""),
            "category": item.get("category", ""),
            "priority": item.get("priority_label", ""),
        })
    hash_input: dict[str, Any] = {
        "date": selected_data.get("date", ""),
        "items": sorted(item_details, key=lambda x: x["id"]),
        "page_count": len(outline_dict.get("pages", [])) if outline_dict else 0,
    }
    content = json.dumps(hash_input, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]


def _backup_existing_artifacts(export_dir: Path) -> Path | None:
    """备份项目包中已有的 ppt-master 产物。

    备份 svg_output/, svg_final/, notes/, exports/ 到 backup/ 目录。
    返回备份目录路径，如果没有需要备份的内容返回 None。
    """
    artifact_dirs = ["svg_output", "svg_final", "notes", "exports"]
    has_artifacts = False
    for d in artifact_dirs:
        if (export_dir / d).exists() and any((export_dir / d).iterdir()):
            has_artifacts = True
            break

    if not has_artifacts:
        return None

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = export_dir / "backup" / f"news_from_ai_reexport_{timestamp}"
    backup_dir.mkdir(parents=True, exist_ok=True)

    for d in artifact_dirs:
        src = export_dir / d
        if src.exists():
            dst = backup_dir / d
            shutil.copytree(str(src), str(dst))

    return backup_dir


def _write_manifest(
    target_dir: Path,
    date_str: str,
    ppt_master_root: Path | None,
    event_count: int,
    notes_files: list[str],
    project_hash: str = "",
) -> None:
    """Write ppt_master_manifest.json — machine-readable status."""
    exports_dir = target_dir / "exports"

    manifest = {
        "date": date_str,
        "project_path": str(target_dir),
        "ppt_master_root": str(ppt_master_root) if ppt_master_root else "",
        "event_count": event_count,
        "notes_files": notes_files,
        "expected_exports_dir": str(exports_dir),
        "created_at": datetime.now(UTC).isoformat(),
        "project_hash": project_hash,
    }

    write_json(target_dir / "ppt_master_manifest.json", manifest)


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

    # Resolve ppt-master root for export path — only env/config (skip_probe=True).
    # Default probe is used later (step 7) only for status display, not for writing.
    ppt_master_root: Path | None = None
    root_exists: bool = False
    trailing_space_warning: str | None = None
    if project_root is None:
        try:
            ppt_master_root, root_exists, trailing_space_warning = (
                resolve_ppt_master_root(config, skip_probe=True)
            )
        except FileNotFoundError:
            pass  # fall back to output/.../ppt-project
        else:
            if root_exists:
                # Auto-create projects/ so a fresh clone of ppt-master works
                # without manual mkdir (P2 fix).
                projects_dir = ppt_master_root / "projects"
                projects_dir.mkdir(parents=True, exist_ok=True)
                project_root = str(projects_dir)

    export_dir, fallback_used = _determine_target_dir(
        date_str=date_str,
        project_root=project_root,
        fallback_base=paths.ppt_project_dir,
    )

    # 6. Write project directory (clean first to avoid stale files on re-export)
    # v0.9: Backup existing ppt-master artifacts before cleaning
    backup_path = _backup_existing_artifacts(export_dir)
    if backup_path:
        print(f"  📦 已备份旧产物到: {backup_path}")

    _clean_target_dir(export_dir)
    export_dir.mkdir(parents=True, exist_ok=True)

    outline_dict = outline.to_dict()

    _write_readme(export_dir, fallback_used, date_str)
    _write_design_spec(export_dir, outline_dict, enrichment_mode)
    _write_spec_lock(export_dir, date_str)
    _copy_source_files(export_dir, paths, sel_path)
    _write_news_context(export_dir, enriched_context)
    _write_notes(export_dir, outline_dict)
    _ensure_images_dir(export_dir)

    # 7. Write v0.8 handoff artifacts
    total_pages = len(outline_dict.get("pages", []))
    event_count = sum(1 for p in outline_dict.get("pages", []) if p.get("page_type") == "event")

    # Resolve ppt-master root if not already done in step 5
    ppt_master_status: str = ""
    status_label: str = "未检测"
    if ppt_master_root is None:
        # Only resolve if step 5 didn't already do it (e.g. no ppt_master.root in config,
        # or project_root was explicitly provided by the caller).
        try:
            ppt_master_root, root_exists, trailing_space_warning = (
                resolve_ppt_master_root(config)
            )
        except FileNotFoundError:
            ppt_master_root = None
            root_exists = False
            print("  ℹ️  未检测到 ppt-master 根目录（不影响项目包导出）")

    # Check status
    if ppt_master_root and root_exists:
        project_in_ppt_master = get_project_path(ppt_master_root, date_str)
        ppt_master_status, _pptx = check_ppt_master_status(
            ppt_master_root, project_in_ppt_master
        )
        status_label = status_display_name(ppt_master_status)
    elif ppt_master_root:
        ppt_master_status = STATUS_MISSING_PPT_MASTER
        status_label = "ppt-master 未就绪"
    else:
        ppt_master_status = ""
        status_label = "未检测到 ppt-master 根目录"

    # Collect notes files
    notes_dir = export_dir / "notes"
    notes_files: list[str] = []
    if notes_dir.exists():
        notes_files = sorted(
            f.name for f in notes_dir.iterdir()
            if f.suffix == ".md" and f.name != "total.md"
        )

    # Write handoff files
    project_hash = _compute_project_hash(selected_data, outline_dict)
    _write_handoff_md(
        export_dir, date_str,
        ppt_master_root=ppt_master_root,
        status_str=ppt_master_status or None,
        status_label=status_label,
        fallback_used=fallback_used,
    )
    _write_ppt_master_prompt(
        export_dir, date_str,
        event_count=event_count,
        notes_files=notes_files,
    )
    _write_manifest(
        export_dir, date_str,
        ppt_master_root=ppt_master_root,
        event_count=event_count,
        notes_files=notes_files,
        project_hash=project_hash,
    )

    # Print trailing space warning
    if trailing_space_warning:
        print(f"  ⚠️  {trailing_space_warning}")

    # 8. Return result
    return PptProjectExportResult(
        project_path=str(export_dir),
        fallback_used=fallback_used,
        page_count=total_pages,
        event_count=event_count,
        enrichment_mode=enrichment_mode,
        handoff_path=str(export_dir / "handoff.md"),
        prompt_path=str(export_dir / "ppt_master_prompt.md"),
        manifest_path=str(export_dir / "ppt_master_manifest.json"),
        ppt_master_status=ppt_master_status,
        trailing_space_warning=trailing_space_warning or "",
        project_hash=project_hash,
        backup_path=str(backup_path) if backup_path else "",
    )