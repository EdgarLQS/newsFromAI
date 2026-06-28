"""Status routes - migrated from handlers.py v0.14.8."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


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


def _handle_get_status(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/status - 获取服务器和任务状态"""
    from news_from_ai.serve.task_state import task_state_manager
    from news_from_ai.storage.json_io import read_json

    try:
        paths = handler.paths
        task_state = task_state_manager.state.to_dict()

        response: dict[str, Any] = {
            "date": paths.date,
            "task": task_state,
            "artifacts": {
                "has_collect": bool(paths.raw_json.exists()),
                "has_curate": bool(paths.candidate_json.exists()),
                "has_localized": bool(paths.localized_candidate_json.exists()),
                "has_selection": bool(paths.selected_json.exists()),
                "has_synthesis": bool(paths.synthesis_pack_json.exists()),
                "has_topic_index": bool(paths.topic_index_json.exists()),
                "has_evidence_index": bool(paths.evidence_index_json.exists()),
                "has_ppt": bool(paths.ppt_html.exists()),
                "has_script": bool(paths.script_parts_json.exists()),
                "has_audio": bool(paths.audio_mp3.exists()),
                "has_production_state": bool(paths.production_state_json.exists()),
            },
        }

        if paths.localized_candidate_json.exists():
            try:
                candidate_data = read_json(paths.localized_candidate_json)
                if isinstance(candidate_data, dict):
                    candidate = candidate_data.get("candidate", candidate_data)
                    if isinstance(candidate, dict) and "stats" in candidate:
                        response["distribution"] = candidate["stats"]
            except (FileNotFoundError, ValueError):
                pass

        if paths.ppt_outline_json:
            response["artifacts"]["has_ppt_outline"] = bool(paths.ppt_outline_json.exists())

        if paths.ppt_outline_json and paths.ppt_outline_json.exists():
            try:
                outline_data = read_json(paths.ppt_outline_json)
                if isinstance(outline_data, dict):
                    response["artifacts"]["ppt_outline_status"] = outline_data.get(
                        "outline_status", "not_started"
                    )
            except (FileNotFoundError, ValueError):
                pass

        if paths.review_decisions_json:
            response["artifacts"]["has_review_decisions"] = bool(
                paths.review_decisions_json.exists()
            )

        return HTTPStatus.OK, response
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