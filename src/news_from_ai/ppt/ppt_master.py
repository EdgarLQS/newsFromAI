"""ppt-master root path resolution and status checking.

v0.8: Provides path resolution with priority:
  1. NEWS_FROM_AI_PPT_MASTER_ROOT environment variable
  2. config.yaml ppt_master.root
  3. Default probe (checks known locations)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

# Default probe locations on this machine
_DEFAULT_PROBE_PATHS: list[str] = [
    "/Users/edgarlqs/Documents/GitHub/ppt-master",
    "/Users/edgarlqs/Documents/GitHub/ppt-master ",  # trailing space — exists on this machine
]

# Possible values for ppt-master status
STATUS_MISSING_PROJECT = "missing_project"
STATUS_MISSING_PPT_MASTER = "missing_ppt_master"
STATUS_READY_FOR_GENERATION = "ready_for_generation"
STATUS_PPTX_READY = "pptx_ready"
STATUS_STALE_PPTX = "stale_pptx"
STATUS_STALE_SVG = "stale_svg"
STATUS_SVG_READY = "svg_ready"
STATUS_PARTIAL = "partial"


def resolve_ppt_master_root(
    config: dict[str, Any],
    _default_probe_paths: list[str] | None = None,
    skip_probe: bool = False,
) -> tuple[Path, bool, str | None]:
    """Resolve ppt-master root directory path.

    Priority:
      1. NEWS_FROM_AI_PPT_MASTER_ROOT environment variable
      2. config.yaml ppt_master.root
      3. Default probe (check known directories) — skipped when skip_probe=True

    Args:
        config: Full config dict (reads ppt_master.root).
        _default_probe_paths: Override default probe paths (for testing).
        skip_probe: If True, only check env var and config; skip default probe
                     and raise FileNotFoundError if neither is set.

    Returns:
        Tuple of (resolved Path, whether path exists, trailing_space_warning or None).
    """
    probe_paths = (
        _DEFAULT_PROBE_PATHS if _default_probe_paths is None else _default_probe_paths
    )

    raw_path: str | None = None

    # Priority 1: Environment variable
    env_val = os.environ.get("NEWS_FROM_AI_PPT_MASTER_ROOT")
    if env_val:
        raw_path = env_val

    # Priority 2: config.yaml — if path doesn't exist, fall through to probe
    if raw_path is None:
        ppt_master_cfg = config.get("ppt_master", {})
        if isinstance(ppt_master_cfg, dict):
            cfg_path = ppt_master_cfg.get("root")
            if cfg_path:
                cfg_str = str(cfg_path)
                # Try rstrip first (covers: config has trailing space, real dir clean)
                candidate = Path(cfg_str.rstrip()).expanduser()
                if candidate.exists():
                    raw_path = cfg_str  # keep original for trailing-space warning
                else:
                    # Fallback: try original (covers: real dir also has trailing space)
                    candidate = Path(cfg_str).expanduser()
                    if candidate.exists():
                        raw_path = cfg_str
                # else: path doesn't exist — let default probe try next

    # Priority 3: Default probe (skipped when skip_probe=True)
    if raw_path is None and not skip_probe:
        for probe in probe_paths:
            p = Path(probe).expanduser()
            if p.exists():
                raw_path = probe
                break

    # If still nothing found, raise a descriptive error
    if raw_path is None:
        raise FileNotFoundError(
            "ppt-master 根目录未找到。请通过以下任一方式指定：\n"
            "  1. 设置环境变量 NEWS_FROM_AI_PPT_MASTER_ROOT\n"
            "  2. 在 config.yaml 中添加 ppt_master.root\n"
            "  3. 确保默认探测路径存在（如 ~/Documents/GitHub/ppt-master）"
        )

    # Resolve: rstrip first to avoid trailing-space issues in later tools,
    # then expanduser + resolve for canonical path.
    raw_stripped = raw_path.rstrip()
    resolved = Path(raw_stripped).expanduser().resolve()

    # Check for trailing space (raw_path may differ from resolved due to expanduser)
    trailing_space_warning: str | None = None
    if raw_path != raw_stripped:
        trailing_space_warning = (
            f"检测到尾随空格：'{raw_path}'。建议修正目录名以免后续工具出错。"
        )
        # If the stripped path doesn't exist but the original trailing-space path does,
        # fall back to using the original path to keep it working despite the dirty name.
        if not resolved.exists():
            original = Path(raw_path).expanduser()
            if original.exists():
                resolved = original.resolve()

    return resolved, resolved.exists(), trailing_space_warning


def get_project_path(ppt_master_root: Path, date_str: str) -> Path:
    """Get expected project path inside ppt-master projects directory.

    Uses the same naming convention as export-ppt-project.
    """
    clean_date = date_str.replace("-", "")
    project_name = f"ai_news_daily_ppt169_{clean_date}"
    return ppt_master_root / "projects" / project_name


def check_ppt_master_status(
    ppt_master_root: Path,
    project_path: Path,
) -> tuple[str, str | None]:
    """Check ppt-master status for a given project.

    Returns:
        Tuple of (status_code, latest_pptx_path_or_none).

    Status codes:
        missing_project       — project package doesn't exist in ppt-master projects/
        missing_ppt_master    — ppt-master root doesn't exist or SKILL.md missing
        ready_for_generation  — project exists, ppt-master ready, no PPTX yet
        pptx_ready            — project exists, ppt-master ready, PPTX files found (fresh)
        stale_pptx            — PPTX exists but older than manifest
        stale_svg             — SVG exists but older than manifest
        svg_ready             — SVG files generated, no PPTX yet
        partial               — incomplete artifacts
    """
    # Check ppt-master root
    if not ppt_master_root.exists():
        return STATUS_MISSING_PPT_MASTER, None

    skill_md = ppt_master_root / "skills" / "ppt-master" / "SKILL.md"
    if not skill_md.exists():
        return STATUS_MISSING_PPT_MASTER, None

    # Check project package
    if not project_path.exists():
        return STATUS_MISSING_PROJECT, None

    # Load manifest for stale detection
    manifest_path = project_path / "ppt_master_manifest.json"
    manifest_mtime: float = 0
    if manifest_path.exists():
        try:
            manifest_mtime = manifest_path.stat().st_mtime
        except OSError:
            pass

    # Check for PPTX files
    exports_dir = project_path / "exports"
    pptx_files: list[Path] = []
    if exports_dir.exists():
        try:
            pptx_files = sorted(
                exports_dir.glob("*.pptx"),
                key=lambda f: f.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            pptx_files = []

    if pptx_files:
        latest_pptx = pptx_files[0]
        # Check if PPTX is stale (older than manifest)
        try:
            pptx_mtime = latest_pptx.stat().st_mtime
            if manifest_mtime > 0 and pptx_mtime < manifest_mtime:
                return STATUS_STALE_PPTX, str(latest_pptx)
        except OSError:
            pass
        return STATUS_PPTX_READY, str(latest_pptx)

    # Check SVG files
    svg_output_dir = project_path / "svg_output"
    svg_final_dir = project_path / "svg_final"
    svg_count = 0
    latest_svg_mtime: float = 0

    for svg_dir in (svg_output_dir, svg_final_dir):
        if svg_dir.exists():
            try:
                svg_files = list(svg_dir.glob("*.svg"))
                svg_count += len(svg_files)
                for sf in svg_files:
                    try:
                        mtime = sf.stat().st_mtime
                        if mtime > latest_svg_mtime:
                            latest_svg_mtime = mtime
                    except OSError:
                        pass
            except OSError:
                pass

    if svg_count > 0:
        # Check if SVGs are stale
        if manifest_mtime > 0 and latest_svg_mtime < manifest_mtime:
            return STATUS_STALE_SVG, None
        return STATUS_SVG_READY, None

    return STATUS_READY_FOR_GENERATION, None


def status_display_name(status: str) -> str:
    """Return a human-readable Chinese status label."""
    labels = {
        STATUS_MISSING_PROJECT: "缺少项目包",
        STATUS_MISSING_PPT_MASTER: "ppt-master 未就绪",
        STATUS_READY_FOR_GENERATION: "等待生成 PPTX",
        STATUS_PPTX_READY: "PPTX 已就绪",
        STATUS_STALE_PPTX: "PPTX 已过期",
        STATUS_STALE_SVG: "SVG 已过期",
        STATUS_SVG_READY: "SVG 已生成",
        STATUS_PARTIAL: "部分完成",
    }
    return labels.get(status, status)
