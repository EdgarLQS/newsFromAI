"""Read-only MCP server for safe external AI client queries.

Provides tools that query the news_store database without creating or
modifying it. The current tool surface is legacy-compatible and will be
expanded only through the v0.31 read-only contract plan.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

mcp = FastMCP("news-ai-mcp")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _project_root(root: str = ".") -> Path:
    """Resolve the only project root an MCP call may read from."""
    configured_root = os.environ.get("NEWS_AI_ROOT")
    return Path(configured_root if configured_root else root).resolve()


def _news_store_path(root_path: Path) -> Path:
    """Resolve the current database layout with a legacy fallback.

    The monorepo stores runtime databases under ``dbstore/``. Older MCP
    fixtures and pre-monorepo installations may still place ``news_store.db``
    directly below the configured root, so that layout remains readable for
    one compatibility cycle.
    """
    current = root_path / "dbstore" / "news_store.db"
    if current.is_file():
        return current

    legacy = root_path / "news_store.db"
    if legacy.is_file():
        return legacy

    raise FileNotFoundError("news_store.db 不存在")


def _sanitize(value: Any, max_len: int = 200) -> str:
    """Sanitize a value for safe text output."""
    text = str(value)[:max_len]
    return re.sub(r"[^\w\s\-.,;:!?()/@']", "", text)


def _open_repo(root: str = ".") -> SQLiteNewsRepository:
    """Open the existing news database in SQLite read-only mode."""
    root_path = _project_root(root)
    db_path = _news_store_path(root_path)
    repo = SQLiteNewsRepository(db_path, read_only=True)
    repo.initialize()
    return repo


# ─── Tools ────────────────────────────────────────────────


@mcp.tool()
def list_dates(root: str = ".") -> str:
    """List available dates with integration status and current version."""
    try:
        repo = _open_repo(root)
        try:
            integrations = repo.list_daily_integrations()
            if not integrations:
                return "暂无已记录日期"
            lines = ["可用日期列表:"]
            for di in integrations:
                status_cn = "开放" if di.status == "open" else "已关闭"
                lines.append(
                    f"- {di.business_date}: {status_cn}, v{di.version}"
                )
            return "\n".join(lines)
        finally:
            repo.close()
    except FileNotFoundError:
        return "没有可用的新闻数据库"
    except Exception as e:
        return f"查询日期列表失败: {_sanitize(str(e))}"


@mcp.tool()
def get_topics(date: str, root: str = ".") -> str:
    """Get topic index for a date from the read-only database."""
    if not _DATE_RE.match(date):
        return f"无效日期格式: {date}，请使用 YYYY-MM-DD"

    try:
        repo = _open_repo(root)
        try:
            di = repo.get_daily_integration(date)
            if di is None:
                return f"日期 {date} 没有整合数据"

            details = repo.list_integration_items_with_details(di.id)
            added = [d for d in details if d["item"].decision == "added"]

            if not added:
                return f"日期 {date} 没有已确认的新闻"

            topic_map: dict[str, dict[str, Any]] = {}
            for d in added:
                news = d["news"]
                cluster_id = news.get("cluster_id") or "_uncategorized"
                if cluster_id not in topic_map:
                    topic_map[cluster_id] = {
                        "topic_id": cluster_id,
                        "subject": _sanitize(
                            news.get("cluster_subject") or news.get("title", ""),
                            80,
                        ),
                        "item_count": 0,
                        "source_ids": set(),
                    }
                topic_map[cluster_id]["item_count"] += 1
                sid = news.get("source_id", "")
                if sid:
                    topic_map[cluster_id]["source_ids"].add(sid)

            lines = [f"主题索引 ({date}, v{di.version}, {di.status}):"]
            for topic in topic_map.values():
                sources = ", ".join(sorted(topic["source_ids"]))
                lines.append(
                    f"- {topic['subject']}: {topic['item_count']} 条, "
                    f"来源: {sources}"
                )
            return "\n".join(lines)
        finally:
            repo.close()
    except FileNotFoundError:
        return f"日期 {date} 没有整合数据"
    except Exception as e:
        return f"查询主题失败: {_sanitize(str(e))}"


@mcp.tool()
def search_evidence(keyword: str, date: str | None = None, root: str = ".") -> str:
    """Search confirmed integration items by title and source summary."""
    if not keyword or len(keyword.strip()) < 2:
        return "关键词至少需要 2 个字符"

    try:
        repo = _open_repo(root)
        try:
            if date:
                dates = [date] if _DATE_RE.match(date) else []
            else:
                integrations = repo.list_daily_integrations()
                dates = [d.business_date for d in integrations]

            if not dates:
                return "没有可搜索的日期"

            results: list[str] = []
            for business_date in dates:
                di = repo.get_daily_integration(business_date)
                if di is None:
                    continue
                details = repo.list_integration_items_with_details(di.id)
                added = [x for x in details if x["item"].decision == "added"]
                for item in added:
                    news = item["news"]
                    title = news.get("title", "")
                    summary = news.get("summary", "")
                    kw_lower = keyword.lower()
                    if kw_lower in title.lower() or kw_lower in summary.lower():
                        results.append(
                            f"- [{_sanitize(title, 80)}]({_sanitize(news.get('url', ''), 120)})"
                            f" [{_sanitize(news.get('source_name', ''))}]"
                        )

            if not results:
                return f"未找到包含「{_sanitize(keyword)}」的条目"

            return f"搜索结果 ({len(results)} 条):\n" + "\n".join(results)
        finally:
            repo.close()
    except FileNotFoundError:
        return "没有可搜索的新闻数据库"
    except Exception as e:
        return f"搜索失败: {_sanitize(str(e))}"


def run_mcp_server(root: str = ".") -> None:
    """Run the read-only MCP server using stdio transport."""
    os.environ["NEWS_AI_ROOT"] = str(Path(root).resolve())
    mcp.run(transport="stdio")
