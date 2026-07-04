"""RSS feed 验证器 — 验证 feed 的可访问性和结构完整性。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import feedparser
import requests


@dataclass
class FeedValidationResult:
    """单个 feed 的验证结果。"""

    url: str
    accessible: bool
    """HTTP 请求是否成功（2xx）。"""

    bozo: bool
    """feedparser 是否检测到解析异常。"""

    bozo_exception: str | None
    """bozo 异常的文本描述。"""

    entry_count: int
    """feed 中 entries 的数量。"""

    sample_entry: dict[str, Any] | None
    """第一条 entry 的结构检查结果。"""

    error: str | None = None
    """如果 HTTP 请求本身失败，记录异常信息。"""

    @property
    def ok(self) -> bool:
        """综合判定 feed 是否可用。"""
        if not self.accessible:
            return False
        if self.entry_count == 0:
            return False
        if self.sample_entry is None:
            return False
        if not self.sample_entry.get("has_title"):
            return False
        if not self.sample_entry.get("has_link"):
            return False
        if not self.sample_entry.get("has_date"):
            return False
        return True

    def summary_lines(self) -> list[str]:
        """生成人类可读的摘要行。"""
        lines: list[str] = []
        status = "✅" if self.ok else "❌"
        lines.append(f"{status} {self.url}")

        if self.error:
            lines.append(f"   HTTP 错误: {self.error}")
        elif not self.accessible:
            lines.append("   HTTP 请求失败")
        else:
            lines.append(f"   Entries: {self.entry_count}")
            if self.bozo:
                exc = self.bozo_exception or "unknown"
                lines.append(f"   ⚠️ Bozo: {exc}")
            if self.sample_entry:
                fields_ok = []
                fields_missing = []
                for key in ("has_title", "has_link", "has_date"):
                    if self.sample_entry.get(key):
                        fields_ok.append(key.replace("has_", ""))
                    else:
                        fields_missing.append(key.replace("has_", ""))
                if fields_ok:
                    lines.append(f"   ✓ 字段: {', '.join(fields_ok)}")
                if fields_missing:
                    lines.append(f"   ✗ 缺少: {', '.join(fields_missing)}")
            else:
                lines.append("   ✗ 无可用 entry 样例")
        return lines


def _check_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """检查单条 entry 是否包含必要字段。"""
    return {
        "has_title": bool(entry.get("title")),
        "has_link": bool(entry.get("link")),
        "has_date": bool(entry.get("published") or entry.get("updated")),
    }


def validate_feed(url: str, *, timeout: int = 30) -> FeedValidationResult:
    """验证单个 RSS feed 的可访问性和结构。

    Args:
        url: Feed URL
        timeout: HTTP 请求超时（秒）

    Returns:
        FeedValidationResult 实例
    """
    # 尝试 HTTP 请求
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
    except Exception as exc:
        return FeedValidationResult(
            url=url,
            accessible=False,
            bozo=False,
            bozo_exception=None,
            entry_count=0,
            sample_entry=None,
            error=str(exc),
        )

    # 解析 feed
    parsed = feedparser.parse(response.content)
    entries = list(parsed.entries)
    bozo = bool(getattr(parsed, "bozo", False))
    bozo_exception = str(getattr(parsed, "bozo_exception", "")) if bozo else None

    # 检查第一条 entry
    sample: dict[str, Any] | None = None
    if entries:
        sample = _check_entry(dict(entries[0]))

    return FeedValidationResult(
        url=url,
        accessible=True,
        bozo=bozo,
        bozo_exception=bozo_exception,
        entry_count=len(entries),
        sample_entry=sample,
    )


def validate_feeds_from_config(
    config: dict[str, Any], *, timeout: int = 30
) -> list[tuple[dict[str, Any], FeedValidationResult]]:
    """验证 config.yaml 中所有启用的 RSS 源。

    Returns:
        (source_config, FeedValidationResult) 列表
    """
    from news_from_ai.config.loader import enabled_rss_feeds

    results: list[tuple[dict[str, Any], FeedValidationResult]] = []
    for source in enabled_rss_feeds(config):
        result = validate_feed(source["url"], timeout=timeout)
        results.append((source, result))
    return results
