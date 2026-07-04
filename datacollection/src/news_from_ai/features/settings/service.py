"""Settings service - user preferences management."""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import Any

from news_from_ai.core.json_io import read_json, write_json_atomic
from news_from_ai.core.paths import user_preferences_json_path

logger = logging.getLogger(__name__)

# Config.local.yaml write whitelist - only these top-level keys may be written
CONFIG_LOCAL_WHITELIST: frozenset[str] = frozenset({
    "ppt_master",
    "agent_runner",
    "interests",
    "llm",
    "tts",
})


def load_user_preferences(root: str | Path) -> dict[str, Any]:
    """Load user preferences with schema validation.

    Returns a dict with schema_version, interest_weights, script_generation.
    Falls back to defaults if file is missing or corrupted.
    """
    pref_path = user_preferences_json_path(root)
    if not pref_path.exists():
        return _default_preferences()

    try:
        data = read_json(pref_path)
        if not isinstance(data, dict):
            logger.warning("user_preferences.json is not a dict, using defaults")
            return _default_preferences()
        return _normalize_preferences(data)
    except (FileNotFoundError, ValueError) as e:
        logger.warning("Failed to read user_preferences.json: %s", e)
        return _default_preferences()


def save_user_preferences(root: str | Path, preferences: dict[str, Any]) -> None:
    """Save user preferences atomically.

    Validates the structure before writing. Creates parent directory if needed.
    Preserves unspecified existing sections so partial updates do not wipe
    unrelated preferences.
    """
    pref_path = user_preferences_json_path(root)
    existing = load_user_preferences(root)
    merged = dict(existing)
    merged.update(preferences)
    validated = _validate_preferences(merged)
    pref_path.parent.mkdir(parents=True, exist_ok=True)
    write_json_atomic(pref_path, validated)
    logger.info("User preferences saved to %s", pref_path)


def load_interest_profile(root: str | Path) -> dict[str, Any]:
    """Load only the interest-related preferences.

    Returns: { interest_weights: dict, blocked_tags: list }
    """
    prefs = load_user_preferences(root)
    return {
        "interest_weights": prefs.get("interest_weights", {}),
        "blocked_tags": prefs.get("blocked_tags", []),
    }


def load_script_preferences(root: str | Path) -> dict[str, Any]:
    """Load only the script generation preferences.

    Returns: { default_purpose: str, default_target_length: int }
    """
    prefs = load_user_preferences(root)
    script_gen = prefs.get("script_generation", {})
    if not isinstance(script_gen, dict):
        script_gen = {}
    return {
        "default_purpose": script_gen.get("default_purpose", "daily_briefing"),
        "default_target_length": int(script_gen.get("default_target_length", 200)),
    }


def save_config_local(root: str | Path, config: dict[str, Any]) -> bool:
    """Save whitelisted fields to config.local.yaml.

    Only writes whitelisted top-level keys. Preserves all existing keys.
    Uses atomic write via tempfile + os.replace.

    Returns True on success, False on failure.
    """
    config_path = Path(root) / "config.local.yaml"

    import yaml

    # Load existing config.local.yaml if it exists
    existing: dict[str, Any] = {}
    if config_path.exists():
        try:
            with config_path.open("r", encoding="utf-8") as fh:
                existing = yaml.safe_load(fh) or {}
        except (yaml.YAMLError, OSError) as e:
            logger.warning("Failed to read config.local.yaml: %s", e)

    # Only overwrite whitelisted keys
    for key in CONFIG_LOCAL_WHITELIST:
        if key in config:
            existing[key] = config[key]

    # Atomic write
    tmp_path = None
    try:
        config_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_path_str = tempfile.mkstemp(
            dir=config_path.parent,
            prefix=f".{config_path.name}.",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_path_str)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            yaml.dump(existing, fh, allow_unicode=True, sort_keys=False)
        os.replace(tmp_path, config_path)
        tmp_path = None
        logger.info("config.local.yaml saved")
        return True
    except (OSError, yaml.YAMLError) as e:
        logger.error("Failed to save config.local.yaml: %s", e)
        return False
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def _default_preferences() -> dict[str, Any]:
    """Return default user preferences."""
    return {
        "schema_version": 1,
        "interest_weights": {},
        "blocked_tags": [],
        "script_generation": {
            "default_purpose": "daily_briefing",
            "default_target_length": 200,
        },
    }


def _safe_int(value: Any, default: int = 0) -> int:
    """Safely convert a value to int, returning *default* on failure."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _normalize_preferences(data: dict[str, Any]) -> dict[str, Any]:
    """Normalize preferences, filling in missing keys with defaults."""
    prefs = _default_preferences()
    for key in ("schema_version",):
        if key in data:
            prefs[key] = data[key]
    if "interest_weights" in data and isinstance(data["interest_weights"], dict):
        prefs["interest_weights"] = {
            k: _safe_int(v) for k, v in data["interest_weights"].items()
            if isinstance(k, str)
        }
    if "blocked_tags" in data and isinstance(data["blocked_tags"], list):
        prefs["blocked_tags"] = [str(t) for t in data["blocked_tags"]]
    if "script_generation" in data and isinstance(data["script_generation"], dict):
        sg = data["script_generation"]
        normalized_sg: dict[str, Any] = {}
        normalized_sg["default_purpose"] = str(sg.get("default_purpose", "daily_briefing"))
        normalized_sg["default_target_length"] = _safe_int(sg.get("default_target_length"), 200)
        prefs["script_generation"] = normalized_sg
    if "synthesis" in data and isinstance(data["synthesis"], dict):
        syn = data["synthesis"]
        prefs["synthesis"] = {
            "max_topics": max(1, min(50, _safe_int(syn.get("max_topics"), 10))),
            "facts_per_topic": max(1, min(20, _safe_int(syn.get("facts_per_topic"), 5))),
            "summary_length": max(50, min(1000, _safe_int(syn.get("summary_length"), 200))),
            "keep_open_questions": bool(syn.get("keep_open_questions", True)),
            "evidence_strictness": (
                syn.get("evidence_strictness", "moderate")
                if syn.get("evidence_strictness", "moderate") in ("strict", "moderate", "loose")
                else "moderate"
            ),
            "allow_llm_merge": bool(syn.get("allow_llm_merge", True)),
            "enable_fallback": bool(syn.get("enable_fallback", True)),
        }
    return prefs


def _validate_preferences(preferences: dict[str, Any]) -> dict[str, Any]:
    """Validate and return a clean preferences dict.

    Raises ValueError if structure is invalid.
    """
    if not isinstance(preferences, dict):
        raise ValueError("preferences must be a dict")

    result: dict[str, Any] = {
        "schema_version": max(1, _safe_int(preferences.get("schema_version"), 1)),
    }

    # interest_weights: dict of str->int
    iw = preferences.get("interest_weights", {})
    if iw is not None and isinstance(iw, dict):
        result["interest_weights"] = {}
        for k, v in iw.items():
            if not isinstance(k, str):
                continue
            safe_v = _safe_int(v)
            result["interest_weights"][k] = max(-10, min(10, safe_v))
    else:
        result["interest_weights"] = {}

    # blocked_tags: list of strings
    bt = preferences.get("blocked_tags", [])
    if bt is not None and isinstance(bt, list):
        result["blocked_tags"] = [str(t) for t in bt]
    else:
        result["blocked_tags"] = []

    # script_generation
    sg = preferences.get("script_generation", {})
    if sg is not None and isinstance(sg, dict):
        result["script_generation"] = {
            "default_purpose": str(sg.get("default_purpose", "daily_briefing")),
            "default_target_length": max(
                50, min(2000, _safe_int(sg.get("default_target_length"), 200))
            ),
        }
    else:
        result["script_generation"] = {
            "default_purpose": "daily_briefing",
            "default_target_length": 200,
        }

    # synthesis: information integration pack configuration
    syn = preferences.get("synthesis", {})
    if syn is not None and isinstance(syn, dict):
        result["synthesis"] = {
            "max_topics": max(
                1, min(50, _safe_int(syn.get("max_topics"), 10))
            ),
            "facts_per_topic": max(
                1, min(20, _safe_int(syn.get("facts_per_topic"), 5))
            ),
            "summary_length": max(
                50, min(1000, _safe_int(syn.get("summary_length"), 200))
            ),
            "keep_open_questions": bool(syn.get("keep_open_questions", True)),
            "evidence_strictness": (
                syn.get("evidence_strictness", "moderate")
                if syn.get("evidence_strictness", "moderate") in ("strict", "moderate", "loose")
                else "moderate"
            ),
            "allow_llm_merge": bool(syn.get("allow_llm_merge", True)),
            "enable_fallback": bool(syn.get("enable_fallback", True)),
        }
    else:
        result["synthesis"] = {
            "max_topics": 10,
            "facts_per_topic": 5,
            "summary_length": 200,
            "keep_open_questions": True,
            "evidence_strictness": "moderate",
            "allow_llm_merge": True,
            "enable_fallback": True,
        }

    return result
