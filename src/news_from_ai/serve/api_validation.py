"""API response structure validation helpers.

Each function validates a single response dict and returns a list of
(field_path, expected_type, actual) tuples describing violations.
This keeps handler logic clean and makes validation testable independently.
"""

from __future__ import annotations

from typing import Any


def check_status_response(data: dict[str, Any]) -> list[tuple[str, str, Any]]:
    """Check /api/status response structure.

    Returns list of (field, expected_type, actual_value) violations.
    """
    violations: list[tuple[str, str, Any]] = []

    if not isinstance(data.get("date"), str):
        violations.append(("date", "str", type(data.get("date")).__name__))

    task = data.get("task")
    if not isinstance(task, dict):
        violations.append(("task", "dict", type(task).__name__))

    artifacts = data.get("artifacts")
    if not isinstance(artifacts, dict):
        violations.append(("artifacts", "dict", type(artifacts).__name__))
    else:
        artifact_fields = [
            "raw_json", "candidate_json", "localized_candidate_json",
            "review_decisions_json", "selected_json", "synthesis_pack_json",
            "topic_index_json", "evidence_index_json", "synthesis_state_json",
            "presentation_pack_json", "presentation_pack_state_json",
            "presentation_deck_md", "presentation_assets_json",
            "presentation_asset_manifest_json", "presentation_handoff_json",
            "presentation_handoff_md", "materials_manifest_json",
            "materials_manifest_md", "materials_bundle_json",
            "materials_bundle_md", "ppt_html", "ppt_outline_json",
            "image_prompts_json", "ppt_style_json", "script_md",
            "script_parts_json", "audio_manifest_json", "audio_mp3",
            "ppt_project_dir", "production_state_json",
            "event_translations_json", "event_scripts_json",
        ]
        for f in artifact_fields:
            if f not in artifacts:
                violations.append((f"artifacts.{f}", "present", "(missing)"))
            elif not isinstance(artifacts[f], bool):
                violations.append((
                    f"artifacts.{f}", "bool", type(artifacts[f]).__name__
                ))

    stages = data.get("stages")
    if not isinstance(stages, dict):
        violations.append(("stages", "dict", type(stages).__name__))
    else:
        stage_fields = [
            "collect", "curate", "localize", "review", "selection",
            "synthesis", "presentation", "presentation_assets", "handoff",
            "materials_manifest", "materials_bundle", "legacy_production",
            "legacy_script", "legacy_audio", "legacy_ppt",
        ]
        for field in stage_fields:
            value = stages.get(field)
            if value not in {"ready", "missing", "partial"}:
                violations.append((f"stages.{field}", "stage state", value))

    if isinstance(task, dict):
        _check_task_state_fields(task, "task", violations)

    return violations


def check_candidate_response(data: dict[str, Any]) -> list[tuple[str, str, Any]]:
    """Check /api/candidate response structure.

    Returns list of (field, expected_type, actual_value) violations.
    """
    violations: list[tuple[str, str, Any]] = []

    # Must be a top-level dict
    if not isinstance(data, dict):
        violations.append(("(root)", "dict", type(data).__name__))
        return violations

    # Core fields
    for field in ("date", "generated_at"):
        val = data.get(field)
        if not isinstance(val, str):
            violations.append((field, "str", type(val).__name__ if val is not None else "None"))

    # stats must be a dict with specific fields
    stats = data.get("stats")
    if not isinstance(stats, dict):
        violations.append(("stats", "dict", type(stats).__name__))
    else:
        stat_fields = [
            "total_crawled", "rejected_no_keyword", "rejected_promotional",
            "new_items", "repeated_items", "expired_items", "selected_pool",
        ]
        for sf in stat_fields:
            val = stats.get(sf)
            if val is not None and not isinstance(val, (int, float)):
                violations.append((f"stats.{sf}", "int/float", type(val).__name__))

    # categories must be a dict (reject None — CandidateFile.from_dict would crash)
    cats = data.get("categories")
    if not isinstance(cats, dict):
        violations.append(("categories", "dict", type(cats).__name__))

    return violations


def check_production_detail_response(
    data: dict[str, Any],
) -> list[tuple[str, str, Any]]:
    """Check /api/production-detail response structure.

    Returns list of (field, expected_type, actual_value) violations.
    """
    violations: list[tuple[str, str, Any]] = []

    # selected_exists
    if "selected_exists" not in data:
        violations.append(("selected_exists", "present", "(missing)"))
    elif not isinstance(data["selected_exists"], bool):
        violations.append((
            "selected_exists", "bool", type(data["selected_exists"]).__name__
        ))

    # items must be a list
    items = data.get("items")
    if not isinstance(items, list):
        violations.append(("items", "list", type(items).__name__))

    # materials_by_item_id must be a dict
    mats = data.get("materials_by_item_id")
    if not isinstance(mats, dict):
        violations.append((
            "materials_by_item_id", "dict", type(mats).__name__
        ))

    # artifacts must be a dict with boolean values
    artifacts = data.get("artifacts")
    if not isinstance(artifacts, dict):
        violations.append(("artifacts", "dict", type(artifacts).__name__))
    else:
        for f in ("selected_json", "ppt_html", "script_parts_json",
                   "audio_manifest_json", "audio_mp3", "ppt_project_dir"):
            val = artifacts.get(f)
            if not isinstance(val, bool):
                violations.append((f"artifacts.{f}", "bool", type(val).__name__))

    # timestamps must be a dict
    timestamps = data.get("timestamps")
    if not isinstance(timestamps, dict):
        violations.append(("timestamps", "dict", type(timestamps).__name__))

    # ppt_master_status must be a dict
    pms = data.get("ppt_master_status")
    if not isinstance(pms, dict):
        violations.append((
            "ppt_master_status", "dict", type(pms).__name__
        ))

    # v0.13: production_state must be dict or None
    ps = data.get("production_state")
    if ps is not None and not isinstance(ps, dict):
        violations.append(("production_state", "dict/None", type(ps).__name__))

    # v0.13: progress must be dict
    progress = data.get("progress")
    if progress is not None and not isinstance(progress, dict):
        violations.append(("progress", "dict/None", type(progress).__name__))

    # v0.13: translations_by_item_id must be dict
    trans = data.get("translations_by_item_id")
    if trans is not None and not isinstance(trans, dict):
        violations.append(("translations_by_item_id", "dict/None", type(trans).__name__))

    # v0.13: scripts_by_item_id must be dict
    scrs = data.get("scripts_by_item_id")
    if scrs is not None and not isinstance(scrs, dict):
        violations.append(("scripts_by_item_id", "dict/None", type(scrs).__name__))

    # v0.14: ppt_outline must be dict or None
    outline = data.get("ppt_outline")
    if outline is not None and not isinstance(outline, dict):
        violations.append(("ppt_outline", "dict/None", type(outline).__name__))

    # v0.14: image_prompts_by_slide_id must be dict or None
    img = data.get("image_prompts_by_slide_id")
    if img is not None and not isinstance(img, dict):
        violations.append(("image_prompts_by_slide_id", "dict/None", type(img).__name__))

    # v0.14: ppt_style must be dict or None
    style = data.get("ppt_style")
    if style is not None and not isinstance(style, dict):
        violations.append(("ppt_style", "dict/None", type(style).__name__))

    # v0.14: ppt_outline_status must be str or None
    pos = data.get("ppt_outline_status")
    if pos is not None and not isinstance(pos, str):
        violations.append(("ppt_outline_status", "str/None", type(pos).__name__))

    # v0.14: ppt_progress must be dict or None
    pp = data.get("ppt_progress")
    if pp is not None and not isinstance(pp, dict):
        violations.append(("ppt_progress", "dict/None", type(pp).__name__))

    return violations


# -- Internal helpers ----------------------------------------------------------


def _check_task_state_fields(
    data: dict[str, Any],
    prefix: str,
    violations: list[tuple[str, str, Any]],
) -> None:
    """Check standard task state fields in an API response dict."""
    _expect_str_field(data, "status", prefix, violations)
    _expect_str_field(data, "task_type", prefix, violations, nullable=True)
    _expect_str_field(data, "step", prefix, violations, nullable=True)
    _expect_str_field(data, "message", prefix, violations, nullable=True)
    _expect_str_field(data, "error", prefix, violations, nullable=True)

    pp = data.get("progress_percent")
    if pp is not None and (not isinstance(pp, int) or isinstance(pp, bool)):
        violations.append((f"{prefix}.progress_percent", "int/None", type(pp).__name__))

    csi = data.get("current_step_index")
    if csi is not None and (not isinstance(csi, int) or isinstance(csi, bool)):
        violations.append((f"{prefix}.current_step_index", "int/None", type(csi).__name__))

    ts = data.get("total_steps")
    if ts is not None and (not isinstance(ts, int) or isinstance(ts, bool)):
        violations.append((f"{prefix}.total_steps", "int/None", type(ts).__name__))

    sl = data.get("step_label")
    if sl is not None and not isinstance(sl, str):
        violations.append((f"{prefix}.step_label", "str/None", type(sl).__name__))


def _expect_str_field(
    data: dict[str, Any],
    field: str,
    prefix: str,
    violations: list[tuple[str, str, Any]],
    nullable: bool = False,
) -> None:
    """Validate a field is str or (if nullable) str/None.

    When nullable=False (default), a missing value (None key not present)
    is flagged as a violation — the field is required.
    """
    val = data.get(field)
    full_name = f"{prefix}.{field}" if prefix else field
    if nullable and val is None:
        return
    if val is None:
        violations.append((full_name, "str", "(missing)"))
    elif not isinstance(val, str):
        violations.append((full_name, "str/None", type(val).__name__))
