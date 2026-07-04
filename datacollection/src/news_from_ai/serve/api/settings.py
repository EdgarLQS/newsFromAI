"""Settings routes - migrated from handlers.py v0.14.8."""

from __future__ import annotations

import logging
from http import HTTPStatus
from typing import Any

from news_from_ai.serve.router import register_route

logger = logging.getLogger(__name__)


def _extract_sources_snapshot(config: dict[str, Any]) -> list[dict[str, Any]]:
    """Return a safe snapshot of configured news sources.

    Prefer the current acquisition.rss.feeds layout, but fall back to the
    legacy rss.sources path for compatibility with older configs.
    """
    sources: list[dict[str, Any]] = []

    acquisition = config.get("acquisition", {})
    if isinstance(acquisition, dict):
        rss = acquisition.get("rss", {})
        if isinstance(rss, dict):
            raw_sources = rss.get("feeds", [])
            if isinstance(raw_sources, list):
                for src in raw_sources:
                    if isinstance(src, dict):
                        sources.append(
                            {
                                "name": src.get("name", ""),
                                "type": src.get("type", "rss"),
                                "enabled": bool(src.get("enabled", True)),
                            }
                        )

    if sources:
        return sources

    raw_sources = config.get("rss", {}).get("sources", [])
    if isinstance(raw_sources, list):
        for src in raw_sources:
            if isinstance(src, dict):
                sources.append(
                    {
                        "name": src.get("name", ""),
                        "type": src.get("type", "rss"),
                        "enabled": bool(src.get("enabled", True)),
                    }
                )
    return sources


def register_settings_routes(app: Any, context: Any) -> None:
    """Register settings-related routes."""
    register_route("GET", "/api/settings/preferences", "_get_preferences_rt")
    register_route("GET", "/api/settings/config", "_get_config_snapshot_rt")
    register_route("POST", "/api/settings/preferences", "_save_preferences_rt")
    register_route("POST", "/api/settings/config", "_save_config_rt")
    register_route("POST", "/api/settings/capabilities/test", "_test_capability_rt")

    _attach_methods(app, context)


def _attach_methods(app: Any, context: Any) -> None:
    """Attach handler methods to the APIHandler class."""
    app._get_preferences_rt = lambda self: _handle_get_preferences(self, context)
    app._get_config_snapshot_rt = lambda self: _handle_get_config_snapshot(self, context)
    app._save_preferences_rt = lambda self, body: _handle_save_preferences(self, context, body)
    app._save_config_rt = lambda self, body: _handle_save_config(self, context, body)
    app._test_capability_rt = lambda self, body: _handle_test_capability(self, context, body)


def _handle_get_preferences(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/settings/preferences - 获取用户偏好"""
    try:
        from news_from_ai.features.settings.service import (
            load_script_preferences,
            load_user_preferences,
        )

        prefs = load_user_preferences(handler.paths.root)
        script_gen = load_script_preferences(handler.paths.root)

        return HTTPStatus.OK, {
            "preferences": {
                "interest_weights": prefs.get("interest_weights", {}),
                "blocked_tags": prefs.get("blocked_tags", []),
                "script_generation": script_gen,
                "synthesis": prefs.get("synthesis", {}),
            },
        }
    except Exception as e:
        logger.exception("获取偏好失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_get_config_snapshot(handler: Any, context: Any) -> tuple[int, dict[str, Any] | str]:
    """GET /api/settings/config - 获取非敏感的配置快照"""
    import os

    try:
        config = handler.config

        llm = config.get("llm", {})
        llm_safe = {
            "base_url": llm.get("base_url", ""),
            "model": llm.get("model", ""),
            "configured": bool(
                os.environ.get(llm.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY"), "")
            ),
        }

        tts = config.get("tts", {})
        tts_safe = {
            "enabled": bool(tts.get("enabled", True)),
            "provider": tts.get("provider", "siliconflow"),
            "model": tts.get("model", "FunAudioLLM/CosyVoice2-0.5B"),
            "voice": tts.get("voice", "alex"),
            "configured": bool(
                os.environ.get(tts.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY"), "")
                or os.environ.get(llm.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY"), "")
            ),
        }

        agent = config.get("agent_runner", {})
        agent_safe = {
            "enabled": bool(agent.get("enabled", False)),
            "configured": bool(agent.get("command", "")) and bool(agent.get("enabled", False)),
        }

        ppt = config.get("ppt_master", {})
        ppt_safe = {
            "enabled": bool(ppt.get("enabled", True)),
            "configured": bool(ppt.get("root", "")),
        }

        return HTTPStatus.OK, {
            "llm": llm_safe,
            "tts": tts_safe,
            "agent": agent_safe,
            "ppt_master": ppt_safe,
            "sources": _extract_sources_snapshot(config),
        }
    except Exception as e:
        logger.exception("获取配置快照失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_save_preferences(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/settings/preferences - 保存用户偏好"""
    try:
        from news_from_ai.features.settings.service import save_user_preferences

        preferences = body.get("preferences", body)
        if not isinstance(preferences, dict):
            return HTTPStatus.BAD_REQUEST, {"error": "preferences 必须是对象"}

        save_user_preferences(handler.paths.root, preferences)
        return HTTPStatus.OK, {"message": "偏好已保存"}
    except ValueError as e:
        return HTTPStatus.BAD_REQUEST, {"error": str(e)}
    except Exception as e:
        logger.exception("保存偏好失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_save_config(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/settings/config - 保存配置到 config.local.yaml"""
    try:
        from news_from_ai.features.settings.service import save_config_local

        if not isinstance(body, dict):
            return HTTPStatus.BAD_REQUEST, {"error": "请求体必须是对象"}

        ok = save_config_local(handler.paths.root, body)
        if ok:
            return HTTPStatus.OK, {"message": "配置已保存"}
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "保存配置失败"}
    except Exception as e:
        logger.exception("保存配置失败: %s", e)
        return HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(e)}


def _handle_test_capability(
    handler: Any, context: Any, body: dict[str, Any]
) -> tuple[int, dict[str, Any] | str]:
    """POST /api/settings/capabilities/test - 测试能力连接"""
    cap_type = body.get("type", "")
    if not cap_type:
        return HTTPStatus.BAD_REQUEST, {"error": "type 不能为空"}

    if cap_type == "llm":
        return _test_llm(handler, body)
    elif cap_type == "tts":
        return _test_tts(handler, body)
    else:
        return HTTPStatus.BAD_REQUEST, {"error": f"不支持的能力类型: {cap_type}"}


def _test_llm(handler: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any] | str]:
    """测试 LLM 连接（临时使用提交的密钥）"""
    import os
    import urllib.error
    import urllib.request

    api_key = body.get("api_key")
    if not api_key:
        llm_config = handler.config.get("llm", {})
        api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
        api_key = os.environ.get(api_key_env)

    base_url = body.get("base_url", handler.config.get("llm", {}).get("base_url", ""))
    model = body.get("model", handler.config.get("llm", {}).get("model", ""))

    if not api_key:
        return HTTPStatus.OK, {
            "status": "unconfigured",
            "message": "未提供 API Key",
            "detail": None,
        }

    try:
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {api_key}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                return HTTPStatus.OK, {
                    "status": "ok",
                    "message": f"连接成功（{base_url}）",
                    "detail": {"provider": base_url, "model": model},
                }
            return HTTPStatus.OK, {
                "status": "error",
                "message": f"连接失败: HTTP {resp.status}",
                "detail": None,
            }
    except urllib.error.URLError as e:
        return HTTPStatus.OK, {
            "status": "error",
            "message": f"连接失败: {e.reason}",
            "detail": None,
        }
    except Exception as e:
        return HTTPStatus.OK, {
            "status": "error",
            "message": f"连接失败: {e}",
            "detail": None,
        }


def _test_tts(handler: Any, body: dict[str, Any]) -> tuple[int, dict[str, Any] | str]:
    """测试 TTS 连接"""
    import os
    import urllib.error
    import urllib.request

    tts_config = handler.config.get("tts", {})
    api_key = body.get("api_key")
    if not api_key:
        api_key_env = tts_config.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY")
        api_key = os.environ.get(api_key_env) or os.environ.get("NEWS_FROM_AI_LLM_API_KEY")

    llm_config = handler.config.get("llm", {})
    base_url = body.get("base_url", tts_config.get("base_url", llm_config.get("base_url", "")))

    if not api_key:
        return HTTPStatus.OK, {
            "status": "unconfigured",
            "message": "未提供 API Key",
            "detail": None,
        }

    try:
        req = urllib.request.Request(
            f"{base_url.rstrip('/')}/models",
            headers={"Authorization": f"Bearer {api_key}"},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status == 200:
                return HTTPStatus.OK, {
                    "status": "ok",
                    "message": f"连接成功（{base_url}）",
                    "detail": None,
                }
            return HTTPStatus.OK, {
                "status": "error",
                "message": f"连接失败: HTTP {resp.status}",
                "detail": None,
            }
    except urllib.error.URLError as e:
        return HTTPStatus.OK, {
            "status": "error",
            "message": f"连接失败: {e.reason}",
            "detail": None,
        }
    except Exception as e:
        return HTTPStatus.OK, {
            "status": "error",
            "message": f"连接失败: {e}",
            "detail": None,
        }
