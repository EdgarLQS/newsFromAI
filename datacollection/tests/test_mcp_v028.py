"""Tests for the read-only MCP server tools.

The production monorepo stores ``news_store.db`` below ``dbstore/``. A direct
root-level database remains readable for one legacy compatibility cycle.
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

    if repo.get_source("test-source") is None:
        repo.add_source(Source(
            id="test-source", name="Test Source",
            type="rss", tier="primary", lang="en",
        ))

    item1 = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key(
            "test-source", "GPT-5 Launch", "2026-07-02", "https://x.com/gpt5"
        ),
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
        dedup_key=make_dedup_key(
            "test-source", "Gemini 3", "2026-07-02", "https://x.com/gemini3"
        ),
        source_id="test-source", source_name="Test Source",
        source_type="rss", source_tier="primary", lang="en",
        title="Google launches Gemini 3",
        url="https://theverge.com/gemini3",
        summary="Google's latest model features multi-modal capabilities.",
        published_at="2026-07-02T09:00:00Z",
        crawled_at="2026-07-02T09:05:00Z",
        tags=["AI", "Google", "Gemini"],
    ))

    di = repo.add_or_update_daily_integration(DailyIntegration(
        business_date="2026-07-02", status="open", version=2,
    ))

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

    repo.add_or_update_synthesis_run(SynthesisRun(
        integration_id=di.id, source_version=2, status="ready",
    ))
    repo.close()


# ─── database layout ───────────────────────────────────────


def test_list_dates_empty_does_not_create_database(tmp_path: Path) -> None:
    """A read-only MCP query never creates either current or legacy DB files."""
    result = list_dates(root=str(tmp_path))
    assert "暂无" in result or "没有" in result or not result
    assert not (tmp_path / "dbstore" / "news_store.db").exists()
    assert not (tmp_path / "news_store.db").exists()


def test_list_dates_uses_monorepo_dbstore_layout(tmp_path: Path) -> None:
    """The real repository layout resolves dbstore/news_store.db."""
    db_dir = tmp_path / "dbstore"
    db_dir.mkdir()
    _setup_test_db(str(db_dir / "news_store.db"))

    result = list_dates(root=str(tmp_path))

    assert "2026-07-02" in result
    assert "v2" in result
    assert not (tmp_path / "news_store.db").exists()


def test_list_dates_keeps_legacy_root_database_compatibility(tmp_path: Path) -> None:
    """Pre-monorepo root/news_store.db remains readable temporarily."""
    _setup_test_db(str(tmp_path / "news_store.db"))

    result = list_dates(root=str(tmp_path))

    assert "2026-07-02" in result
    assert "v2" in result


# ─── get_topics ─────────────────────────────────────────────


def test_get_topics_found(tmp_path: Path) -> None:
    db_dir = tmp_path / "dbstore"
    db_dir.mkdir()
    _setup_test_db(str(db_dir / "news_store.db"))

    result = get_topics(date="2026-07-02", root=str(tmp_path))

    assert "错误" not in result
    assert "Model launches" in result


def test_get_topics_invalid_date() -> None:
    result = get_topics(date="bad-date", root=".")
    assert "无效日期格式" in result


def test_get_topics_missing_date(tmp_path: Path) -> None:
    result = get_topics(date="2099-01-01", root=str(tmp_path))
    assert "没有" in result or "没有整合数据" in result


# ─── search_evidence ────────────────────────────────────────


def test_search_evidence_found(tmp_path: Path) -> None:
    db_dir = tmp_path / "dbstore"
    db_dir.mkdir()
    _setup_test_db(str(db_dir / "news_store.db"))

    result = search_evidence(keyword="GPT-5", date="2026-07-02", root=str(tmp_path))

    assert "未找到" not in result
    assert "GPT-5" in result


def test_search_evidence_not_found(tmp_path: Path) -> None:
    db_dir = tmp_path / "dbstore"
    db_dir.mkdir()
    _setup_test_db(str(db_dir / "news_store.db"))

    result = search_evidence(
        keyword="NonexistentKeyword", date="2026-07-02", root=str(tmp_path)
    )

    assert "未找到" in result


def test_search_evidence_short_keyword() -> None:
    result = search_evidence(keyword="x", root=".")
    assert "至少" in result


def test_run_mcp_server_import() -> None:
    from news_from_ai.mcp.server import run_mcp_server

    assert callable(run_mcp_server)


def test_fastmcp_import() -> None:
    from news_from_ai.mcp.server import mcp

    assert mcp is not None
    assert mcp.name == "news-ai-mcp"
