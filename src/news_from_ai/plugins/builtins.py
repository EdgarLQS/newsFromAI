"""Built-in capability plugins for PluginRegistry registration."""
from __future__ import annotations

import os
from typing import Any

from news_from_ai.plugins.base import CapabilityPlugin


class LLMPlugin(CapabilityPlugin):
    """LLM (OpenAI-compatible) capability plugin."""

    def __init__(self, config: dict[str, Any]) -> None:
        self._config = config

    @property
    def id(self) -> str:
        return "llm"

    @property
    def enabled(self) -> bool:
        return True

    def describe(self) -> dict[str, Any]:
        llm = self._config.get("llm", {})
        return {
            "id": "llm",
            "name": "大语言模型 (OpenAI-compatible)",
            "enabled": True,
            "configured": self._has_key(),
            "model": llm.get("model", ""),
            "base_url": llm.get("base_url", ""),
        }

    def check(self) -> dict[str, Any]:
        if not self._has_key():
            return {"status": "unconfigured", "message": "LLM API Key 未配置", "detail": None}
        base_url = self._config.get("llm", {}).get("base_url", "")
        if not base_url:
            return {"status": "unconfigured", "message": "LLM Base URL 未配置", "detail": None}
        return {"status": "ok", "message": f"已配置 ({base_url})", "detail": None}

    def _has_key(self) -> bool:
        llm = self._config.get("llm", {})
        env = llm.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
        return bool(os.environ.get(env, ""))


class TTSPlugin(CapabilityPlugin):
    """TTS (text-to-speech) capability plugin."""

    def __init__(self, config: dict[str, Any]) -> None:
        self._config = config

    @property
    def id(self) -> str:
        return "tts"

    @property
    def enabled(self) -> bool:
        return bool(self._config.get("tts", {}).get("enabled", True))

    def describe(self) -> dict[str, Any]:
        tts = self._config.get("tts", {})
        llm = self._config.get("llm", {})
        return {
            "id": "tts",
            "name": "语音合成 (TTS)",
            "enabled": self.enabled,
            "configured": self._has_key(tts, llm),
            "provider": tts.get("provider", "siliconflow"),
            "model": tts.get("model", ""),
            "voice": tts.get("voice", ""),
        }

    def check(self) -> dict[str, Any]:
        if not self.enabled:
            return {"status": "unconfigured", "message": "TTS 已禁用", "detail": None}
        tts = self._config.get("tts", {})
        llm = self._config.get("llm", {})
        if not self._has_key(tts, llm):
            return {"status": "unconfigured", "message": "TTS API Key 未配置", "detail": None}
        return {"status": "ok", "message": "已配置", "detail": None}

    def _has_key(self, tts: dict[str, Any], llm: dict[str, Any]) -> bool:
        tts_env = tts.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY")
        llm_env = llm.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
        return bool(os.environ.get(tts_env, "") or os.environ.get(llm_env, ""))


class AgentPlugin(CapabilityPlugin):
    """Agent (Claude CLI runner) capability plugin."""

    def __init__(self, config: dict[str, Any]) -> None:
        self._config = config

    @property
    def id(self) -> str:
        return "agent"

    @property
    def enabled(self) -> bool:
        return bool(self._config.get("agent_runner", {}).get("enabled", False))

    def describe(self) -> dict[str, Any]:
        return {
            "id": "agent",
            "name": "Agent Runner (Claude CLI)",
            "enabled": self.enabled,
            "configured": self.enabled,
        }

    def check(self) -> dict[str, Any]:
        if not self.enabled:
            return {"status": "unavailable", "message": "Agent 已禁用", "detail": None}
        command = self._config.get("agent_runner", {}).get("command", "claude")
        import shutil
        if shutil.which(command):
            return {"status": "ok", "message": f"命令可用: {command}", "detail": None}
        return {"status": "unavailable", "message": f"命令未找到: {command}", "detail": None}


class PptExportPlugin(CapabilityPlugin):
    """PPT-master export capability plugin."""

    def __init__(self, config: dict[str, Any]) -> None:
        self._config = config

    @property
    def id(self) -> str:
        return "ppt_export"

    @property
    def enabled(self) -> bool:
        return bool(self._config.get("ppt_master", {}).get("enabled", True))

    def describe(self) -> dict[str, Any]:
        ppt = self._config.get("ppt_master", {})
        return {
            "id": "ppt_export",
            "name": "PPT 项目导出 (ppt-master)",
            "enabled": self.enabled,
            "configured": bool(ppt.get("root", "")),
        }

    def check(self) -> dict[str, Any]:
        if not self.enabled:
            return {"status": "unconfigured", "message": "PPT 导出已禁用", "detail": None}
        ppt = self._config.get("ppt_master", {})
        root = ppt.get("root", "")
        if not root:
            return {"status": "unconfigured", "message": "ppt-master 路径未配置", "detail": None}
        from pathlib import Path
        if not Path(root).expanduser().exists():
            return {"status": "misconfigured", "message": f"路径不存在: {root}", "detail": None}
        return {"status": "ok", "message": "已配置", "detail": None}


class InterestPlugin(CapabilityPlugin):
    """Interest matching capability plugin."""

    def __init__(self, paths: Any) -> None:
        self._paths = paths

    @property
    def id(self) -> str:
        return "interest"

    @property
    def enabled(self) -> bool:
        return True

    def describe(self) -> dict[str, Any]:
        return {
            "id": "interest",
            "name": "兴趣匹配 (rule-based)",
            "enabled": True,
            "configured": True,
        }

    def check(self) -> dict[str, Any]:
        return {"status": "ok", "message": "规则引擎已就绪", "detail": None}