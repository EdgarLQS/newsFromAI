from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, urlparse

_PERSONAL_PATH_PATTERNS = (
    re.compile(r"/Users/[^/\s]+/"),
    re.compile(r"/home/[^/\s]+/"),
    re.compile(r"[A-Za-z]:\\Users\\[^\\\s]+\\", re.IGNORECASE),
)
_SECRET_KEY_PATTERN = r"(?:api[_-]?key|access[_-]?token|authorization|cookie)"
_SECRET_ASSIGNMENT_RE = re.compile(
    rf"(?i)\b{_SECRET_KEY_PATTERN}\b\s*[:=]\s*['\"]?(?=[^\s'\"]*[^A-Za-z'\s\"])[^\s'\"]{{6,}}"
)
_SAFE_ENV_ASSIGNMENT_RE = re.compile(
    rf"(?i)\b{_SECRET_KEY_PATTERN}\b\s*[:=]\s*"
    r"os\.environ\[['\"][A-Za-z_][A-Za-z0-9_]*['\"]\]"
    r"(?=[ \t]*(?:[,;)\]}#]|$)|\r?\n)"
)
_SENSITIVE_QUERY_KEYS = {
    "api_key",
    "apikey",
    "access_token",
    "token",
    "authorization",
    "auth",
    "signature",
    "sig",
}


def find_candidate_privacy_issues(payload: dict[str, Any]) -> list[dict[str, Any]]:
    """Return generic field issues without echoing sensitive values."""
    issues: list[dict[str, Any]] = []
    for field_path, value in _walk_strings(payload):
        if _contains_personal_path(value):
            issues.append(
                {
                    "field": "privacy",
                    "path": field_path,
                    "message": "导出内容包含个人绝对路径",
                }
            )
            continue
        if _contains_secret_assignment(value):
            issues.append(
                {
                    "field": "privacy",
                    "path": field_path,
                    "message": "导出内容包含疑似密钥或授权信息",
                }
            )
            continue
        if _url_contains_sensitive_query(value):
            issues.append(
                {
                    "field": "privacy",
                    "path": field_path,
                    "message": "导出 URL 包含敏感查询参数",
                }
            )
    return issues


def _walk_strings(value: Any, path: str = "$") -> list[tuple[str, str]]:
    if isinstance(value, str):
        return [(path, value)]
    if isinstance(value, list):
        result: list[tuple[str, str]] = []
        for index, item in enumerate(value):
            result.extend(_walk_strings(item, f"{path}[{index}]"))
        return result
    if isinstance(value, dict):
        result = []
        for key, item in value.items():
            result.extend(_walk_strings(item, f"{path}.{key}"))
        return result
    return []


def _contains_personal_path(value: str) -> bool:
    return any(pattern.search(value) for pattern in _PERSONAL_PATH_PATTERNS)


def _contains_secret_assignment(value: str) -> bool:
    without_safe_env_references = _SAFE_ENV_ASSIGNMENT_RE.sub("", value)
    return _SECRET_ASSIGNMENT_RE.search(without_safe_env_references) is not None


def _url_contains_sensitive_query(value: str) -> bool:
    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https"} or not parsed.query:
        return False
    keys = {key.lower() for key in parse_qs(parsed.query, keep_blank_values=True)}
    return bool(keys & _SENSITIVE_QUERY_KEYS)
