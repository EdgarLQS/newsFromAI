"""Server status file management - v0.14.6

Manages logs/server.json lifecycle:
- Write on successful bind
- Clean on normal exit
- Detect stale PID
- Verify process ownership
"""

from __future__ import annotations

import json
import logging
import os
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


def get_server_status_path(root: str | Path = ".") -> Path:
    """Get path to server status file"""
    return Path(root) / "logs" / "server.json"


def write_server_status(
    root: str | Path,
    pid: int,
    host: str,
    port: int,
    date: str,
) -> None:
    """Write server status file atomically after successful bind"""
    status_path = get_server_status_path(root)
    status_path.parent.mkdir(parents=True, exist_ok=True)

    status = {
        "pid": pid,
        "host": host,
        "port": port,
        "root": str(Path(root).resolve()),
        "date": date,
        "started_at": datetime.now().isoformat(timespec="seconds"),
    }

    # Atomic write
    tmp_path = status_path.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(status, f, indent=2, ensure_ascii=False)
    tmp_path.rename(status_path)
    logger.info(f"Server status written to {status_path}")


def read_server_status(root: str | Path = ".") -> dict[str, Any] | None:
    """Read server status file, returns None if not found or invalid"""
    status_path = get_server_status_path(root)
    if not status_path.exists():
        return None

    try:
        with status_path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"Failed to read server status: {e}")
        return None


def remove_server_status(root: str | Path = ".", verify_pid: int | None = None) -> None:
    """Remove server status file

    Args:
        root: Project root directory
        verify_pid: If provided, only remove if the PID in the status file matches.
                   This prevents accidentally removing status when another process
                   has taken over the same status file.
    """
    status_path = get_server_status_path(root)
    if status_path.exists():
        # If verify_pid is provided, check that it matches the PID in the file
        if verify_pid is not None:
            current_status = read_server_status(root)
            if current_status is None:
                logger.warning("Cannot verify PID: status file unreadable")
                return
            file_pid = current_status.get("pid")
            if file_pid != verify_pid:
                logger.warning(
                    f"Refusing to remove server status: requested PID {verify_pid} "
                    f"doesn't match file PID {file_pid}"
                )
                return

        try:
            status_path.unlink()
            logger.info(f"Server status removed: {status_path}")
        except OSError as e:
            logger.warning(f"Failed to remove server status: {e}")


def is_pid_alive(pid: int) -> bool:
    """Check if a PID is alive"""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        # Process exists but we don't have permission to signal it
        return True


def get_pid_command(pid: int) -> str | None:
    """Get the command line of a process"""
    try:
        if sys.platform == "darwin":
            result = subprocess.run(
                ["ps", "-p", str(pid), "-o", "command="],
                capture_output=True,
                text=True,
                timeout=5,
            )
        else:
            cmdline_path = Path(f"/proc/{pid}/cmdline")
            if cmdline_path.exists():
                with cmdline_path.open("r") as f:
                    return f.read().replace("\x00", " ").strip()
            result = subprocess.run(
                ["ps", "-p", str(pid), "-o", "args="],
                capture_output=True,
                text=True,
                timeout=5,
            )

        if result.returncode == 0:
            return result.stdout.strip()
        return None
    except (subprocess.TimeoutExpired, OSError) as e:
        logger.debug(f"Failed to get PID command: {e}")
        return None


def is_process_ours(pid: int, expected_root: str | Path) -> bool:
    """Check if a PID belongs to our project

    Tightened check: verify both command line markers AND that the process
    was started from the expected project root directory.
    """
    cmd = get_pid_command(pid)
    if not cmd:
        return False

    # Check if command contains our project markers
    expected_root_str = str(Path(expected_root).resolve())
    markers = [
        "news-ai",
        "news_from_ai",
    ]

    has_marker = any(marker in cmd for marker in markers)
    if not has_marker:
        return False

    # Additional verification: check if process was started from our root
    # This prevents accidentally killing other projects that might use "news-ai" in their path
    try:
        # On macOS/Linux, check the working directory of the process
        if sys.platform == "darwin" or sys.platform.startswith("linux"):
            cwd_path = Path(f"/proc/{pid}/cwd")
            if cwd_path.exists() and cwd_path.is_symlink():
                process_cwd = str(cwd_path.resolve())
                # Process must be running from our project root or a subdirectory
                if not process_cwd.startswith(expected_root_str):
                    logger.warning(
                        f"PID {pid} has our markers but CWD {process_cwd} "
                        f"doesn't match expected {expected_root_str}"
                    )
                    return False
    except (OSError, PermissionError) as e:
        logger.debug(f"Failed to check process CWD: {e}")
        # Fall back to marker-only check if we can't verify CWD

    return True


def check_server_status(root: str | Path = ".") -> dict[str, Any]:
    """Check server status and return detailed info"""
    status = read_server_status(root)
    result: dict[str, Any] = {
        "status_file_exists": status is not None,
        "running": False,
        "stale": False,
        "pid": None,
        "host": None,
        "port": None,
        "date": None,
        "started_at": None,
        "process_alive": False,
        "process_ours": False,
        "http_healthy": False,
        "error": None,
    }

    if status is None:
        return result

    result["pid"] = status.get("pid")
    result["host"] = status.get("host")
    result["port"] = status.get("port")
    result["date"] = status.get("date")
    result["started_at"] = status.get("started_at")

    pid = result["pid"]
    if pid is None:
        result["error"] = "status file missing pid"
        return result

    result["process_alive"] = is_pid_alive(pid)
    result["process_ours"] = is_process_ours(pid, root)

    if not result["process_alive"]:
        result["stale"] = True
        result["error"] = f"PID {pid} not alive (stale status file)"
    elif not result["process_ours"]:
        result["stale"] = True
        result["error"] = f"PID {pid} not owned by this project"
    else:
        # Try HTTP health check
        host = result["host"] or "127.0.0.1"
        port = result["port"] or 4310
        try:
            import urllib.error
            import urllib.request

            url = f"http://{host}:{port}/api/status"
            req = urllib.request.Request(url, method="GET")
            req.add_header("Accept", "application/json")

            with urllib.request.urlopen(req, timeout=5) as response:
                if response.status == 200:
                    result["http_healthy"] = True
                    result["running"] = True
                else:
                    result["error"] = f"HTTP status {response.status}"
        except (urllib.error.URLError, urllib.error.HTTPError, OSError) as e:
            result["error"] = f"HTTP health check failed: {e}"

    return result


def stop_server(root: str | Path = ".", timeout: int = 10) -> dict[str, Any]:
    """Stop the server gracefully"""
    result: dict[str, Any] = {
        "success": False,
        "pid": None,
        "action": None,
        "error": None,
    }

    status = read_server_status(root)
    if status is None:
        result["action"] = "no status file"
        result["success"] = True
        return result

    pid = status.get("pid")
    if pid is None:
        result["action"] = "no pid in status"
        result["success"] = True
        return result

    result["pid"] = pid

    if not is_pid_alive(pid):
        result["action"] = "process not alive, cleaning stale status"
        remove_server_status(root, verify_pid=pid)
        result["success"] = True
        return result

    if not is_process_ours(pid, root):
        expected_root_str = str(Path(root).resolve())
        if str(Path(status.get("root", "")).resolve()) != expected_root_str:
            result["action"] = "refused"
            result["error"] = f"PID {pid} not owned by this project, refusing to stop"
            result["success"] = False
            return result
        logger.warning(
            "PID %s lacks the usual command markers, but status root matches %s; continuing stop",
            pid,
            expected_root_str,
        )

    # Send SIGTERM
    try:
        os.kill(pid, signal.SIGTERM)
        result["action"] = f"sent SIGTERM to {pid}"
    except ProcessLookupError:
        result["action"] = "process already exited"
        remove_server_status(root, verify_pid=pid)
        result["success"] = True
        return result
    except PermissionError:
        result["action"] = "refused"
        result["error"] = f"no permission to stop PID {pid}"
        result["success"] = False
        return result

    # Wait for process to exit
    import time
    start_time = time.time()
    while time.time() - start_time < timeout:
        if not is_pid_alive(pid):
            result["success"] = True
            remove_server_status(root, verify_pid=pid)
            return result
        time.sleep(0.5)

    # Timeout
    result["action"] = f"timeout after {timeout}s"
    result["error"] = f"Process {pid} did not exit within {timeout}s, manual intervention required"
    result["success"] = False
    return result
