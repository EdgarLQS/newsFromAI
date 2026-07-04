"""Tests for v0.28/v0.29 read-only MCP server tools.

v0.29: MCP tools now query the news_store database instead of
reading JSON files. Tests use an in-memory SQLite database.
"""
from __future__ import annotations

from pathlib import Path

from news_from_ai.mcp.server import (
    get_topics,
    list_dates,
    search_evidence,
)
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    ClusterMember,
    DailyIntegration,
    IntegrationItem,
    NewsItem,
    Source,
    StoryCluster,
    SynthesisRun,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository


def _setup_test_db(db_path: str) -> None:
    """Set up a test database with sample data."""
    repo = SQLiteNewsRepository(db_path)
    repo.initialize()

    # Source
    if repo.get_source("test-source") is None:
        repo.add_source(Source(
            id="test-source", name="Test Source",
            type="rss", tier="primary", lang="en",
        ))

    # News items
    item1 = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key("test-source", "GPT-5 Launch", "2026-07-02", "https://x.com/gpt5"),
        source_id="test-source", source_name="Test Source",
        source_type="rss", source_tier="primary", lang="en",
        title="OpenAI releases GPT-5",
        url="https://techcrunch.com/gpt5",
        summary="OpenAI announced the release of GPT-5 with improved reasoning.",
        published_at="2026-07-02T08:00:00Z",
        crawled_at="2026-07-02T08:05:00Z",
        tags=["AI", "OpenAI", "GPT-5"],
    ))
    item2 = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key("test-source", "Gemini 3", "2026-07-02", "https://x.com/gemini3"),
        source_id="test-source", source_name="Test Source",
        source_type="rss", source_tier="primary", lang="en",
        title="Google launches Gemini 3",
        url="https://theverge.com/gemini3",
        summary="Google's latest model features multi-modal capabilities.",
        published_at="2026-07-02T09:00:00Z",
        crawled_at="2026-07-02T09:05:00Z",
        tags=["AI", "Google", "Gemini"],
    ))

    # Daily integration
    di = repo.add_or_update_daily_integration(DailyIntegration(
        business_date="2026-07-02", status="open", version=2,
    ))

    # Integration items
    repo.add_integration_item(IntegrationItem(
        integration_id=di.id, news_item_id=item1.id, decision="added",
        origin="selection_workbench",
    ))
    repo.add_story_cluster(StoryCluster(
        cluster_id="models-launch",
        subject="Model launches",
    ))
    for item in (item1, item2):
        repo.add_cluster_member(ClusterMember(
            cluster_id="models-launch",
            news_item_id=item.id,
        ))
    repo.add_integration_item(IntegrationItem(
        integration_id=di.id, news_item_id=item2.id, decision="added",
        origin="selection_workbench",
    ))

    # Synthesis run
    repo.add_or_update_synthesis_run(SynthesisRun(
        integration_id=di.id, source_version=2, status="ready",
    ))

    repo.close()


# ─── list_dates ─────────────────────────────────────────────


def test_list_dates_empty(tmp_path: Path) -> None:
    """Empty DB returns no dates."""
    result = list_dates(root=str(tmp_path))
    assert "暂无" in result or "没有" in result or not result
    assert not (tmp_path / "news_store.db").exists()


def test_list_dates_with_data(tmp_path: Path) -> None:
    """DB with data lists dates."""
    _setup_test_db(str(tmp_path / "news_store.db"))
    result = list_dates(root=str(tmp_path))
    assert "2026-07-02" in result
    assert "v2" in result


# ─── get_topics ─────────────────────────────────────────────


def test_get_topics_found(tmp_path: Path) -> None:
    """get_topics returns topic data for valid date."""
    _setup_test_db(str(tmp_path / "news_store.db"))
    result = get_topics(date="2026-07-02", root=str(tmp_path))
    assert "错误" not in result
    assert "Model launches" in result


def test_get_topics_invalid_date() -> None:
    """get_topics returns error for bad date format."""
    result = get_topics(date="bad-date", root=".")
    assert "无效日期格式" in result


def test_get_topics_missing_date(tmp_path: Path) -> None:
    """get_topics returns message for nonexistent date."""
    result = get_topics(date="2099-01-01", root=str(tmp_path))
    assert "没有" in result or "没有整合数据" in result


# ─── search_evidence ────────────────────────────────────────


def test_search_evidence_found(tmp_path: Path) -> None:
    """search_evidence finds matching items."""
    _setup_test_db(str(tmp_path / "news_store.db"))
    result = search_evidence(keyword="GPT-5", date="2026-07-02", root=str(tmp_path))
    assert "未找到" not in result
    assert "GPT-5" in result


def test_search_evidence_not_found(tmp_path: Path) -> None:
    """search_evidence returns empty matches for non-matching keyword."""
    _setup_test_db(str(tmp_path / "news_store.db"))
    result = search_evidence(keyword="NonexistentKeyword", date="2026-07-02", root=str(tmp_path))
    assert "未找到" in result


def test_search_evidence_short_keyword() -> None:
    """search_evidence rejects very short keywords."""
    result = search_evidence(keyword="x", root=".")
    assert "至少" in result


def test_run_mcp_server_import() -> None:
    """Ensure run_mcp_server can be imported."""
    from news_from_ai.mcp.server import run_mcp_server

    assert callable(run_mcp_server)


def test_fastmcp_import() -> None:
    """Ensure FastMCP is properly initialized."""
    from news_from_ai.mcp.server import mcp

    assert mcp is not None
    assert mcp.name == "news-ai-mcp"
