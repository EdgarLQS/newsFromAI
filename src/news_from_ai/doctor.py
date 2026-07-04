"""Doctor command - v0.14.6

Diagnostic checks for environment, config, credentials, and service status.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any


def check_python() -> dict[str, Any]:
    """Check Python version and command"""
    result = {
        "name": "Python",
        "status": "unknown",
        "details": None,
        "error": None,
    }

    python_cmd = sys.executable
    if not python_cmd:
        result["status"] = "error"
        result["error"] = "Python executable not found"
        return result

    try:
        import sys as _sys
        version = f"{_sys.version_info.major}.{_sys.version_info.minor}.{_sys.version_info.micro}"
        result["details"] = f"{python_cmd} (v{version})"
        result["status"] = "ok"
    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    return result


def check_news_ai_command() -> dict[str, Any]:
    """Check news-ai CLI command"""
    result = {
        "name": "news-ai CLI",
        "status": "unknown",
        "details": None,
        "error": None,
    }

    if shutil.which("news-ai"):
        result["status"] = "ok"
        result["details"] = shutil.which("news-ai")
    elif shutil.which("python3"):
        # Try python -m
        try:
            proc = subprocess.run(
                ["python3", "-m", "news_from_ai", "--help"],
                capture_output=True,
                timeout=5,
            )
            if proc.returncode == 0:
                result["status"] = "ok"
                result["details"] = "python3 -m news_from_ai"
            else:
                result["status"] = "error"
                result["error"] = "news-ai not found"
        except Exception as e:
            result["status"] = "error"
            result["error"] = str(e)
    else:
        result["status"] = "error"
        result["error"] = "news-ai command not found"

    return result


def check_config(root: str | Path, config_path: str | None = None) -> dict[str, Any]:
    """Check config file and merge"""
    result: dict[str, Any] = {
        "name": "配置文件",
        "status": "unknown",
        "details": "",
        "error": None,
    }

    root_path = Path(root)
    config_file = root_path / (config_path or "config.yaml")
    local_config = root_path / "config.local.yaml"

    if not config_file.exists():
        result["status"] = "error"
        result["error"] = f"Config not found: {config_file}"
        result["details"] = None
        return result

    result["details"] = str(config_file)

    try:
        from news_from_ai.config.loader import load_config

        # Try to load and validate
        config = load_config(config_file)

        if local_config.exists():
            result["details"] = f"{result['details']} + {local_config.name}"

        # Check for common issues
        ppt_master = config.get("ppt_master", {}).get("root", "")
        if ppt_master and not Path(ppt_master).exists():
            result["status"] = "warning"
            result["error"] = f"ppt_master.root not found: {ppt_master}"
        else:
            result["status"] = "ok"

    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    return result


def check_llm_credentials(config: dict[str, Any]) -> dict[str, Any]:
    """Check LLM API credentials"""
    result = {
        "name": "LLM API",
        "status": "unknown",
        "details": None,
        "error": None,
    }

    llm_config = config.get("llm", {})
    api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")

    api_key = os.environ.get(api_key_env)
    if api_key:
        result["status"] = "ok"
        result["details"] = f"环境变量 {api_key_env} (已设置)"
    else:
        result["status"] = "warning"
        result["error"] = f"环境变量 {api_key_env} 未设置，LLM 功能不可用"

    return result


def check_tts_credentials(config: dict[str, Any]) -> dict[str, Any]:
    """Check TTS API credentials"""
    result = {
        "name": "TTS API",
        "status": "unknown",
        "details": None,
        "error": None,
    }

    tts_config = config.get("tts", {})
    api_key_env = tts_config.get("api_key_env", "NEWS_FROM_AI_TTS_API_KEY")

    # TTS can reuse LLM key
    api_key = os.environ.get(api_key_env)
    if not api_key:
        # Try LLM key as fallback
        llm_config = config.get("llm", {})
        llm_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
        api_key = os.environ.get(llm_key_env)
        if api_key:
            result["details"] = f"复用 {llm_key_env}"

    if api_key:
        result["status"] = "ok"
        if not result["details"]:
            result["details"] = f"环境变量 {api_key_env} (已设置)"
    else:
        result["status"] = "warning"
        result["error"] = f"环境变量 {api_key_env} 未设置，TTS 功能不可用"

    return result


def check_ppt_master(config: dict[str, Any]) -> dict[str, Any]:
    """Check ppt-master path"""
    result = {
        "name": "ppt-master",
        "status": "unknown",
        "details": None,
        "error": None,
    }

    ppt_master_root = config.get("ppt_master", {}).get("root", "")
    if not ppt_master_root:
        result["status"] = "warning"
        result["error"] = "ppt_master.root 未配置"
        return result

    root_path = Path(ppt_master_root)
    result["details"] = str(root_path)

    if not root_path.exists():
        result["status"] = "warning"
        result["error"] = f"目录不存在: {root_path}"
        return result

    # Check for key files
    if (root_path / "package.json").exists():
        result["status"] = "ok"
    else:
        result["status"] = "warning"
        result["error"] = "目录存在但缺少 package.json"

    return result


def check_claude_cli(config: dict[str, Any]) -> dict[str, Any]:
    """Check Claude CLI command"""
    result = {
        "name": "Claude CLI",
        "status": "unknown",
        "details": None,
        "error": None,
    }

    agent_config = config.get("agent_runner", {})
    claude_cmd = agent_config.get("command", "claude")

    if shutil.which(claude_cmd):
        result["status"] = "ok"
        result["details"] = shutil.which(claude_cmd)
    else:
        result["status"] = "warning"
        result["error"] = f"Claude CLI 未找到: {claude_cmd}"

    return result


def check_server_status(root: str | Path) -> dict[str, Any]:
    """Check server status"""
    result = {
        "name": "服务状态",
        "status": "unknown",
        "details": None,
        "error": None,
    }

    try:
        from news_from_ai.serve.server_status import check_server_status

        status = check_server_status(root)

        if not status["status_file_exists"]:
            result["status"] = "info"
            result["details"] = "未运行"
            return result

        result["details"] = f"PID {status['pid']}, {status['host']}:{status['port']}"

        if status["running"]:
            result["status"] = "ok"
        elif status["stale"]:
            result["status"] = "warning"
            result["error"] = f"状态过期: {status['error']}"
        else:
            result["status"] = "warning"
            result["error"] = status.get("error", "未知状态")

    except Exception as e:
        result["status"] = "error"
        result["error"] = str(e)

    return result


def check_output_dir(root: str | Path) -> dict[str, Any]:
    """Check output directory is writable"""
    result: dict[str, Any] = {
        "name": "输出目录",
        "status": "unknown",
        "details": "",
        "error": None,
    }

    output_dir = Path(root) / "output"
    result["details"] = str(output_dir)

    if not output_dir.exists():
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            result["status"] = "ok"
            result["details"] = f"{result['details']} (已创建)"
        except Exception as e:
            result["status"] = "error"
            result["error"] = f"无法创建: {e}"
        return result

    # Test write
    test_file = output_dir / ".doctor_test_write"
    try:
        test_file.write_text("test")
        test_file.unlink()
        result["status"] = "ok"
    except Exception as e:
        result["status"] = "error"
        result["error"] = f"不可写: {e}"

    return result


def run_doctor(root: str | Path = ".", config_path: str | None = None) -> list[dict[str, Any]]:
    """Run all diagnostic checks"""
    checks = []

    # Basic environment
    checks.append(check_python())
    checks.append(check_news_ai_command())

    # Config
    config_check = check_config(root, config_path)
    checks.append(config_check)

    # Load config for further checks
    config = {}
    if config_check["status"] == "ok":
        try:
            from news_from_ai.config.loader import load_config

            config_file = Path(root) / (config_path or "config.yaml")
            config = load_config(config_file)
        except Exception:
            pass

    # Credentials
    checks.append(check_llm_credentials(config))
    checks.append(check_tts_credentials(config))

    # External tools
    checks.append(check_ppt_master(config))
    checks.append(check_claude_cli(config))

    # Service
    checks.append(check_server_status(root))

    # Directories
    checks.append(check_output_dir(root))

    return checks


def print_doctor_report(checks: list[dict[str, Any]]) -> None:
    """Print formatted diagnostic report"""
    print("=" * 60)
    print("AI 资讯日报 - 环境诊断报告")
    print("=" * 60)
    print()

    status_icons = {
        "ok": "✓",
        "warning": "⚠",
        "error": "✗",
        "info": "ℹ",
        "unknown": "?",
    }

    for check in checks:
        icon = status_icons.get(check["status"], "?")
        print(f"{icon} {check['name']}")

        if check["details"]:
            print(f"  {check['details']}")

        if check["error"]:
            print(f"  ⚠ {check['error']}")

        print()

    # Summary
    ok_count = sum(1 for c in checks if c["status"] == "ok")
    warn_count = sum(1 for c in checks if c["status"] == "warning")
    error_count = sum(1 for c in checks if c["status"] == "error")

    print("-" * 60)
    print(f"总计: {ok_count} 通过, {warn_count} 警告, {error_count} 错误")

    if error_count > 0:
        print("\n❌ 存在错误，请修复后重试")
    elif warn_count > 0:
        print("\n⚠ 存在警告，部分功能可能不可用")
    else:
        print("\n✓ 所有检查通过")
