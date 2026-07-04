"""Script parameter resolution service.

Resolves script generation parameters (target_length, output_purpose)
using a priority chain: request value > previous value (regen only) >
user preference > project config > compatible default.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

# Defaults when nothing else is available
DEFAULT_TARGET_LENGTH = 200
DEFAULT_OUTPUT_PURPOSE = "daily_briefing"

# Allowed purposes with their descriptions
ALLOWED_PURPOSES = frozenset({
    "brief",           # 120 words
    "daily_briefing",  # 200 words
    "detailed",        # 350 words
    "article_material",  # 800 words
    "ppt_speaker_note",  # 150 words
})


def resolve_script_options(
    request_target_length: int | None = None,
    request_output_purpose: str | None = None,
    previous_target_length: int | None = None,
    previous_output_purpose: str | None = None,
    user_preferences: dict[str, Any] | None = None,
    project_config: dict[str, Any] | None = None,
    is_regen: bool = False,
) -> dict[str, Any]:
    """Resolve script generation parameters with the following priority:

    1. Explicit request value (highest)
    2. Previous item value (only for re-generation, request doesn't override)
    3. User preference (data/user_preferences.json)
    4. Project config (config.yaml / config.local.yaml)
    5. Compatible default (lowest)

    Args:
        request_target_length: Explicit target length from request.
        request_output_purpose: Explicit output purpose from request.
        previous_target_length: Target length from last generation (event_scripts.json).
        previous_output_purpose: Output purpose from last generation (event_scripts.json).
        user_preferences: User preferences dict (loaded from user_preferences.json).
        project_config: Project config dict (loaded from config.yaml/config.local.yaml).
        is_regen: True if this is a re-generation (affects previous value priority).

    Returns:
        Dict with resolved target_length and output_purpose.
    """
    result: dict[str, Any] = {}

    # Resolve target_length
    if request_target_length is not None:
        result["target_length"] = _clamp_target_length(request_target_length)
    elif is_regen and previous_target_length is not None:
        result["target_length"] = _clamp_target_length(previous_target_length)
    else:
        result["target_length"] = _resolve_user_pref(
            "default_target_length",
            int,
            user_preferences,
            project_config,
            DEFAULT_TARGET_LENGTH,
        )
        result["target_length"] = _clamp_target_length(result["target_length"])

    # Resolve output_purpose
    if request_output_purpose is not None:
        result["output_purpose"] = _normalize_purpose(request_output_purpose)
    elif is_regen and previous_output_purpose is not None:
        result["output_purpose"] = _normalize_purpose(previous_output_purpose)
    else:
        result["output_purpose"] = _resolve_user_pref(
            "default_purpose",
            str,
            user_preferences,
            project_config,
            DEFAULT_OUTPUT_PURPOSE,
        )
        result["output_purpose"] = _normalize_purpose(result["output_purpose"])

    return result


def load_user_preferences_for_script(root: str | Path) -> dict[str, Any] | None:
    """Load user preferences dict for script resolution.

    Returns None if preferences file doesn't exist or is corrupted.
    """
    try:
        from news_from_ai.features.settings.service import load_user_preferences
        return load_user_preferences(root)
    except Exception:
        return None


def _clamp_target_length(value: int) -> int:
    """Clamp target_length to [50, 2000]."""
    return max(50, min(2000, int(value)))


def _normalize_purpose(purpose: str) -> str:
    """Normalize output purpose to an allowed value."""
    if purpose in ALLOWED_PURPOSES:
        return purpose
    return DEFAULT_OUTPUT_PURPOSE


def _resolve_user_pref(
    key: str,
    value_type: type,
    user_preferences: dict[str, Any] | None = None,
    project_config: dict[str, Any] | None = None,
    default: Any = None,
) -> Any:
    """Resolve a preference from user prefs -> project config -> default."""
    if user_preferences:
        sg = user_preferences.get("script_generation", {})
        if isinstance(sg, dict) and key in sg:
            try:
                return value_type(sg[key])
            except (ValueError, TypeError):
                pass

    if project_config:
        sg = project_config.get("script_generation", {})
        if isinstance(sg, dict) and key in sg:
            try:
                return value_type(sg[key])
            except (ValueError, TypeError):
                pass

    return default
