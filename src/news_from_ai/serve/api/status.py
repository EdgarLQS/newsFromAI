"""Status routes - migrated from handlers.py v0.14.8."""

from __future__ import annotations

import logging
import os
from http import HTTPStatus
from pathlib import Path
from typing import Any

from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


STAGE_READY = "ready"
STAGE_MISSING = "missing"
STAGE_PARTIAL = "partial"


def register_status_routes(app: Any, context: Any) -> None:
    """Register status-related GET routes.

    Routes registered via route table are dispatched before legacy handlers.
    """
    register_route("GET", "/api/status", "_get_status_rt")
    register_route("GET", "/api/capabilities", "_get_capabilities_rt")

    # Attach handler methods to the APIHandler class
    _attach_methods(app, context)


def _attach_methods(app: Any, context: Any) -> None:
    """Attach handler methods to the APIHandler class."""
    app._get_status_rt = lambda self: _handle_get_status(self, context)
    app._get_capabilities_rt = lambda self: _handle_get_capabilities(self, context)


def _stage_state(*values: bool) -> str:
    if all(values):
        return STAGE_READY
    if any(values):
        return STAGE_PARTIAL
    return STAGE_MISSING


def build_status_payload(handler: Any) -> dict[str, Any]:
    """Build the canonical /api/status response contract."""
    from news_from_ai.serve.task_state import task_state_manager
    from news_from_ai.storage.json_io import read_json

    paths = handler.paths
    task_state = task_state_manager.state.to_dict()

    def exists(name: str) -> bool:
        path = getattr(paths, name, None)
        if not isinstance(path, (str, os.PathLike)):
            return False
        return bool(Path(path).exists())

    artifacts = {
        "raw_json": exists("raw_json"),
        "candidate_json": exists("candidate_json"),
        "localized_candidate_json": exists("localized_candidate_json"),
        "review_decisions_json": exists("review_decisions_json"),
        "selected_json": exists("selected_json"),
        "synthesis_pack_json": exists("synthesis_pack_json"),
        "topic_index_json": exists("topic_index_json"),
        "evidence_index_json": exists("evidence_index_json"),
        "trend_index_json": exists("trend_index_json"),
        "synthesis_state_json": exists("synthesis_state_json"),
        "presentation_pack_json": exists("presentation_pack_json"),
        "presentation_pack_state_json": exists("presentation_pack_state_json"),
        "presentation_deck_md": exists("presentation_deck_md"),
        "presentation_assets_json": exists("presentation_assets_json"),
        "presentation_asset_manifest_json": exists("presentation_asset_manifest_json"),
        "presentation_handoff_json": exists("presentation_handoff_json"),
        "presentation_handoff_md": exists("presentation_handoff_md"),
        "materials_manifest_json": exists("materials_manifest_json"),
        "materials_manifest_md": exists("materials_manifest_md"),
        "materials_bundle_json": exists("materials_bundle_json"),
        "materials_bundle_md": exists("materials_bundle_md"),
        "ppt_html": exists("ppt_html"),
        "ppt_outline_json": exists("ppt_outline_json"),
        "image_prompts_json": exists("image_prompts_json"),
        "ppt_style_json": exists("ppt_style_json"),
        "script_md": exists("script_md"),
        "script_parts_json": exists("script_parts_json"),
        "audio_manifest_json": exists("audio_manifest_json"),
        "audio_mp3": exists("audio_mp3"),
        "ppt_project_dir": exists("ppt_project_dir"),
        "production_state_json": exists("production_state_json"),
        "event_translations_json": exists("event_translations_json"),
        "event_scripts_json": exists("event_scripts_json"),
    }
    stages = {
        "collect": _stage_state(artifacts["raw_json"]),
        "curate": _stage_state(artifacts["candidate_json"]),
        "localize": _stage_state(artifacts["localized_candidate_json"]),
        "review": _stage_state(artifacts["review_decisions_json"]),
        "selection": _stage_state(artifacts["selected_json"]),
        "synthesis": _stage_state(
            artifacts["synthesis_pack_json"],
            artifacts["topic_index_json"],
            artifacts["evidence_index_json"],
        ),
        "trend": _stage_state(artifacts["trend_index_json"]),
        "presentation": _stage_state(
            artifacts["presentation_pack_json"],
            artifacts["presentation_pack_state_json"],
            artifacts["presentation_deck_md"],
        ),
        "presentation_assets": _stage_state(
            artifacts["presentation_assets_json"],
            artifacts["presentation_asset_manifest_json"],
        ),
        "handoff": _stage_state(
            artifacts["presentation_handoff_json"],
            artifacts["presentation_handoff_md"],
        ),
        "materials_manifest": _stage_state(
            artifacts["materials_manifest_json"],
            artifacts["materials_manifest_md"],
        ),
        "materials_bundle": _stage_state(
            artifacts["materials_bundle_json"],
            artifacts["materials_bundle_md"],
        ),
        "legacy_production": _stage_state(artifacts["production_state_json"]),
        "legacy_script": _stage_state(artifacts["script_parts_json"]),
        "legacy_audio": _stage_state(artifacts["audio_mp3"]),
        "legacy_ppt": _stage_state(artifacts["ppt_html"]),
    }

    response: dict[str, Any] = {
        "date": paths.date,
        "task": task_state,
        "artifacts": artifacts,
        "stages": stages,
    }

    localized_candidate_json = getattr(paths, "localized_candidate_json", None)
    if isinstance(localized_candidate_json, (str, os.PathLike)) and Path(
        localized_candidate_json
    ).exists():
        localized_candidate_path = Path(localized_candidate_json)
        try:
            candidate_data = read_json(localized_candidate_path)
            if isinstance(candidate_data, dict):
                candidate = candidate_data.get("candidate", candidate_data)
                if isinstance(candidate, dict) and "stats" in candidate:
                    response["distribution"] = candidate["stats"]
        except (FileNotFoundError, ValueError):
            pass

    ppt_outline_json = getattr(paths, "ppt_outline_json", None)
    if isinstance(ppt_outline_json, (str, os.PathLike)) and Path(ppt_outline_json).exists():
        ppt_outline_path = Path(ppt_outline_json)
        try:
            outline_data = read_json(ppt_outline_path)
            if isinstance(outline_data, dict):
                response["ppt_outline_status"] = outline_data.get(
                    "outline_status", "not_started"
                )
        except (FileNotFoundError, ValueError):
            pass

    return response


def _handle_get_status(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/status - 获取服务器和任务状态"""
    try:
        return HTTPStatus.OK, build_status_payload(handler)
    except Exception as e:
        logger.exception("获取状态失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_get_capabilities(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/capabilities - 获取能力状态

    v0.14.8: Uses PluginRegistry for capability descriptions.
    Falls back to legacy config-based checks if registry is empty.
    """
    import os

    from news_from_ai.serve.task_state import task_state_manager

    config = handler.config
    paths = handler.paths

    capabilities: dict[str, Any] = {}

    # v0.14.8: Try registry first
    registry = context.registry if context else None
    if registry and registry.has_type("llm"):
        for pid in ["llm", "tts", "agent", "ppt_export", "interest"]:
            try:
                plugin = registry.get(pid, pid)
                desc = plugin.describe()
                check = plugin.check()
                capabilities[pid] = {
                    "status": check["status"],
                    "message": check["message"],
                    **desc,
                    "credential_present": desc.get("configured", False),
                }
            except KeyError:
                pass
        capabilities["readiness"] = {
            "has_selection": bool(paths.selected_json.exists()),
            "has_script": bool(paths.script_parts_json.exists()),
            "has_production_state": bool(paths.production_state_json.exists()),
            "task_running": task_state_manager.state.status not in ("idle", "success", "failed"),
        }
        return HTTPStatus.OK, capabilities

    # Legacy fallback
    llm_config = config.get("llm", {})
    key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    has_api_key = bool(os.environ.get(key_env))
    capabilities["llm"] = {
        "status": "configured" if has_api_key else "unconfigured",
        "credential_present": has_api_key,
    }

    tts_config = config.get("tts", {})
    tts_enabled = tts_config.get("enabled", True)
    if not tts_enabled:
        capabilities["tts"] = {"status": "unconfigured", "message": "TTS 已在配置中禁用"}
    else:
        tts_key_env = tts_config.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY")
        has_tts_key = bool(os.environ.get(tts_key_env)) or has_api_key
        capabilities["tts"] = {
            "status": "configured" if has_tts_key else "unconfigured",
            "credential_present": has_tts_key,
        }

    ppt_config = config.get("ppt_master", {})
    ppt_enabled = ppt_config.get("enabled", True)
    ppt_root = ppt_config.get("root", "")
    if not ppt_enabled:
        capabilities["ppt_master"] = {"status": "unconfigured", "message": "PPT 导出已在配置中禁用"}
    elif ppt_root:
        from pathlib import Path
        if Path(ppt_root).exists():
            capabilities["ppt_master"] = {"status": "configured"}
        else:
            capabilities["ppt_master"] = {
                "status": "misconfigured", "message": f"目录不存在: {ppt_root}",
            }
    else:
        capabilities["ppt_master"] = {"status": "unconfigured"}

    agent_config = config.get("agent_runner", {})
    agent_enabled = agent_config.get("enabled", False)
    agent_command = agent_config.get("command", "claude")
    if not agent_enabled:
        capabilities["agent"] = {"status": "unavailable", "message": "Agent 未启用"}
    else:
        import shutil
        if shutil.which(agent_command):
            capabilities["agent"] = {"status": "configured"}
        else:
            capabilities["agent"] = {"status": "unavailable"}

    capabilities["readiness"] = {
        "has_selection": bool(paths.selected_json.exists()),
        "has_script": bool(paths.script_parts_json.exists()),
        "has_production_state": bool(paths.production_state_json.exists()),
        "task_running": task_state_manager.state.status not in ("idle", "success", "failed"),
    }
    return HTTPStatus.OK, capabilities
