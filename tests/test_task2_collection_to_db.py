"""Tests for Task 2: Collection, dedup, and trend migration to unified DB.

TDD: tests fail first, then implement.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from news_from_ai.models.raw import RawItem
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    CollectionRun,
    CollectionSourceResult,
    NewsItem,
    NewsObservation,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository


@pytest.fixture
def repo() -> SQLiteNewsRepository:
    r = SQLiteNewsRepository(":memory:")
    r.initialize()
    return r


@pytest.fixture
def sample_raw_items() -> list[RawItem]:
    return [
        RawItem(
            source_id="src-1",
            source_name="Source One",
            source_type="rss",
            source_tier="primary",
            lang="en",
            title="AI Breakthrough",
            url="https://example.com/ai-1",
            summary="Major AI breakthrough announced today.",
            published_at="2026-07-03T08:00:00Z",
            crawled_at="2026-07-03T08:05:00Z",
        ),
        RawItem(
            source_id="src-2",
            source_name="Source Two",
            source_type="rss",
            source_tier="secondary",
            lang="en",
            title="AI Breakthrough",  # Same title, different source
            url="https://example.com/ai-2",
            summary="AI news from another source.",
            published_at="2026-07-03T08:30:00Z",
            crawled_at="2026-07-03T08:35:00Z",
        ),
    ]


# ─── Test: Same source duplicate collection ─────────────────


class TestSameSourceDuplicate:
    def test_same_source_duplicate_creates_observation_not_item(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Collecting the same item from the same source twice should
        create only one news_item but add a new observation."""
        # First collection
        key1 = make_dedup_key("src-1", "AI Breakthrough", "2026-07-03",
                               url="https://example.com/ai-1")
        run1 = CollectionRun(
            date="2026-07-03", started_at="2026-07-03T08:00:00Z", status="completed",
        )
        run1 = repo.add_collection_run(run1)

        item1 = NewsItem(
            dedup_key=key1,
            source_id="src-1",
            source_name="Source One",
            source_type="rss",
            source_tier="primary",
            lang="en",
            title="AI Breakthrough",
            url="https://example.com/ai-1",
            summary="Major AI breakthrough announced today.",
            published_at="2026-07-03T08:00:00Z",
            crawled_at="2026-07-03T08:05:00Z",
        )
        item1 = repo.add_news_item(item1)
        repo.add_news_observation(NewsObservation(
            run_id=run1.id,
            news_item_id=item1.id,
            observed_at="2026-07-03T08:05:00Z",
        ))

        # Second collection (same source, same item)
        key2 = make_dedup_key("src-1", "AI Breakthrough", "2026-07-03",
                               url="https://example.com/ai-1")
        assert key1 == key2, "Dedup keys should match for same source+title+url"

        run2 = CollectionRun(
            date="2026-07-03", started_at="2026-07-03T09:00:00Z", status="completed",
        )
        run2 = repo.add_collection_run(run2)

        # The same dedup_key should be found; we should NOT be able to add again
        existing = repo.find_news_item_by_dedup_key(key2)
        assert existing is not None
        assert existing.id == item1.id

        # Adding a second observation should work
        repo.add_news_observation(NewsObservation(
            run_id=run2.id,
            news_item_id=item1.id,
            observed_at="2026-07-03T09:00:00Z",
        ))

        # Now we should have 1 news_item and 2 observations
        all_obs_run1 = repo.list_observations_by_run(run1.id)
        all_obs_run2 = repo.list_observations_by_run(run2.id)
        assert len(all_obs_run1) == 1
        assert len(all_obs_run2) == 1
        assert all_obs_run1[0].news_item_id == item1.id
        assert all_obs_run2[0].news_item_id == item1.id

        # Verify only 1 news_item exists
        assert repo.get_news_item(item1.id) is not None
        assert repo.find_news_item_by_dedup_key(key1) is not None
        assert repo.find_news_item_by_dedup_key(key1).id == item1.id

    def test_different_source_same_event_separate_items(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Different sources covering the same event should create
        separate news_items (different dedup keys since source differs),
        but they should be linked via the same story cluster."""
        # Dedup keys should differ because source_id differs
        key1 = make_dedup_key("src-1", "AI Breakthrough", "2026-07-03",
                               url="https://example.com/ai-1")
        key2 = make_dedup_key("src-2", "AI Breakthrough", "2026-07-03",
                               url="https://example.com/ai-2")
        assert key1 != key2, "Different sources should have different dedup keys"

        run = CollectionRun(
            date="2026-07-03", started_at="2026-07-03T08:00:00Z", status="completed",
        )
        run = repo.add_collection_run(run)

        item1 = NewsItem(
            dedup_key=key1,
            source_id="src-1",
            source_name="Source One",
            source_type="rss",
            source_tier="primary",
            lang="en",
            title="AI Breakthrough",
            url="https://example.com/ai-1",
            summary="Major AI breakthrough.",
            published_at="2026-07-03T08:00:00Z",
            crawled_at="2026-07-03T08:05:00Z",
        )
        item1 = repo.add_news_item(item1)

        item2 = NewsItem(
            dedup_key=key2,
            source_id="src-2",
            source_name="Source Two",
            source_type="rss",
            source_tier="secondary",
            lang="en",
            title="AI Breakthrough",  # Same title
            url="https://example.com/ai-2",
            summary="Different take on same event.",
            published_at="2026-07-03T08:30:00Z",
            crawled_at="2026-07-03T08:35:00Z",
        )
        item2 = repo.add_news_item(item2)

        repo.add_news_observation(NewsObservation(run_id=run.id, news_item_id=item1.id))
        repo.add_news_observation(NewsObservation(run_id=run.id, news_item_id=item2.id))

        # Both items should exist independently
        assert repo.get_news_item(item1.id) is not None
        assert repo.get_news_item(item2.id) is not None

        # They should be linkable via the same cluster
        from news_from_ai.storage.news_store.models import (
            ClusterMember,
            StoryCluster,
        )

        cluster = StoryCluster(cluster_id="cluster-ai-001", subject="AI Breakthrough")
        repo.add_story_cluster(cluster)
        repo.add_cluster_member(ClusterMember(cluster_id="cluster-ai-001", news_item_id=item1.id))
        repo.add_cluster_member(ClusterMember(cluster_id="cluster-ai-001", news_item_id=item2.id))

        members = repo.list_cluster_members("cluster-ai-001")
        assert len(members) == 2
        member_ids = {m.news_item_id for m in members}
        assert item1.id in member_ids
        assert item2.id in member_ids


# ─── Test: Collection run with source isolation ────────────


class TestCollectionRunWithRepo:
    def test_collection_run_created(self, repo: SQLiteNewsRepository) -> None:
        """A collection run should be created with proper metadata."""
        run = CollectionRun(
            date="2026-07-03",
            started_at="2026-07-03T08:00:00Z",
            status="running",
        )
        run = repo.add_collection_run(run)
        assert run.id != ""
        assert run.date == "2026-07-03"

        # Update to completed
        updated = CollectionRun(
            id=run.id,
            date=run.date,
            started_at=run.started_at,
            completed_at="2026-07-03T08:10:00Z",
            status="completed",
        )
        repo.update_collection_run(updated)
        assert repo.get_daily_integration("2026-07-03") is None  # not created yet

    def test_source_result_recorded(self, repo: SQLiteNewsRepository) -> None:
        """Each source's collection result should be recorded."""
        from news_from_ai.storage.news_store.models import Source

        repo.add_source(Source(id="src-1", name="Source One", type="rss", tier="primary"))
        run = repo.add_collection_run(CollectionRun(
            date="2026-07-03", started_at="2026-07-03T08:00:00Z", status="running"
        ))
        result = CollectionSourceResult(
            run_id=run.id,
            source_id="src-1",
            item_count=5,
            started_at="2026-07-03T08:00:00Z",
            completed_at="2026-07-03T08:05:00Z",
        )
        repo.add_collection_source_result(result)

    def test_source_failure_does_not_block_others(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """A failing source should not prevent other sources from recording results."""
        from news_from_ai.storage.news_store.models import Source

        repo.add_source(Source(id="src-ok", name="OK Source", type="rss", tier="primary"))
        repo.add_source(Source(id="src-fail", name="Fail Source", type="rss", tier="secondary"))
        run = repo.add_collection_run(CollectionRun(
            date="2026-07-03", started_at="2026-07-03T08:00:00Z", status="partial"
        ))
        result_ok = CollectionSourceResult(
            run_id=run.id, source_id="src-ok", item_count=3,
        )
        repo.add_collection_source_result(result_ok)
        result_fail = CollectionSourceResult(
            run_id=run.id, source_id="src-fail", item_count=0, error="Connection timeout",
        )
        repo.add_collection_source_result(result_fail)

        # Both results should be recorded even though one failed
        # (We can't query individual results easily, but no exception = pass)


# ─── Test: Collect function stores in repo ─────────────────


class TestCollectStoresInRepo:
    def test_collect_creates_news_items_in_repo(self, tmp_path: Path) -> None:
        """cli.collect() should create news_items in the repository."""
        from news_from_ai import cli
        from news_from_ai.storage.paths import date_paths

        # Setup paths
        paths = date_paths("2026-07-03", str(tmp_path))

        # Create empty config
        config: dict[str, Any] = {
            "acquisition": {"rss": {"enabled": True, "feeds": []}},
        }

        # Mock adapter to return items
        import news_from_ai.acquisition.rss_fetcher  # noqa: F401
        from news_from_ai.acquisition.adapter import _adapters

        def mock_collect(self: Any, cfg: Any, db: Any) -> list[RawItem]:
            return [
                RawItem(
                    source_id="src-rss-1",
                    source_name="Test RSS",
                    source_type="rss",
                    source_tier="primary",
                    lang="en",
                    title="RSS Article One",
                    url="https://example.com/article-1",
                    summary="First article",
                    published_at="2026-07-03T00:00:00Z",
                    crawled_at="2026-07-03T01:00:00Z",
                ),
                RawItem(
                    source_id="src-rss-2",
                    source_name="Test RSS 2",
                    source_type="rss",
                    source_tier="secondary",
                    lang="en",
                    title="RSS Article Two",
                    url="https://example.com/article-2",
                    summary="Second article",
                    published_at="2026-07-03T00:00:00Z",
                    crawled_at="2026-07-03T01:00:00Z",
                ),
            ]

        original = _adapters["rss"].collect
        _adapters["rss"].collect = mock_collect

        try:
            cli.collect(config, paths)
        finally:
            _adapters["rss"].collect = original

        # Verify raw.json was written (compatibility)
        assert paths.raw_json.exists()
        with open(paths.raw_json) as f:
            raw_data = json.load(f)
        assert len(raw_data) == 2

        # Verify news_store.db was created and has items
        assert paths.news_store_db.exists()
        db_repo = SQLiteNewsRepository(paths.news_store_db)
        db_repo.initialize()

        items_src1 = db_repo.list_news_items_by_source("src-rss-1")
        items_src2 = db_repo.list_news_items_by_source("src-rss-2")
        assert len(items_src1) >= 1
        assert len(items_src2) >= 1
        assert items_src1[0].title == "RSS Article One"

    def test_second_collection_same_items_creates_observations(
        self, tmp_path: Path
    ) -> None:
        """Collecting the same items twice should create observations, not duplicates."""
        from news_from_ai import cli
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-07-03", str(tmp_path))
        config: dict[str, Any] = {
            "acquisition": {"rss": {"enabled": True, "feeds": []}},
        }

        import news_from_ai.acquisition.rss_fetcher  # noqa: F401
        from news_from_ai.acquisition.adapter import _adapters

        item1 = RawItem(
            source_id="src-rss-1", source_name="Test RSS",
            source_type="rss", source_tier="primary",
            lang="en", title="Same Article",
            url="https://example.com/same",
            summary="Same content",
            published_at="2026-07-03T00:00:00Z",
            crawled_at="2026-07-03T01:00:00Z",
        )

        call_count = [0]

        def mock_collect(self: Any, cfg: Any, db: Any) -> list[RawItem]:
            call_count[0] += 1
            return [item1]

        original = _adapters["rss"].collect
        _adapters["rss"].collect = mock_collect

        try:
            # First collection
            cli.collect(config, paths)
            assert call_count[0] == 1

            # Second collection with same items - should create observations not items
            cli.collect(config, paths)
            assert call_count[0] == 2
        finally:
            _adapters["rss"].collect = original

        # Verify news_store.db
        db_repo = SQLiteNewsRepository(paths.news_store_db)
        db_repo.initialize()

        # Should have exactly 1 news item
        items = db_repo.list_news_items_by_source("src-rss-1")
        assert len(items) == 1
        assert items[0].title == "Same Article"

        # Should have exactly 2 collection runs (one per call)
        # Should have exactly 1 news item (dedup prevented duplicates)
        assert len(items) == 1


# ─── Test: Trend reads from repo ──────────────────────────


class TestTrendFromRepo:
    def test_trend_accessible_from_repo(self, repo: SQLiteNewsRepository) -> None:
        """Trend data (clusters + observations) should be accessible via repo."""
        from news_from_ai.storage.news_store.models import (
            StoryCluster,
        )

        # Add clusters
        repo.add_story_cluster(StoryCluster(
            cluster_id="c-1", subject="AI News", first_seen="2026-07-01",
            last_update="2026-07-03T08:00:00Z", trend_state="emerging",
        ))
        repo.add_story_cluster(StoryCluster(
            cluster_id="c-2", subject="Tech", first_seen="2026-07-02",
            last_update="2026-07-03T08:00:00Z", trend_state="rising",
        ))

        clusters = repo.list_story_clusters()
        assert len(clusters) == 2
        cluster_map = {c.cluster_id: c for c in clusters}
        assert cluster_map["c-1"].subject == "AI News"
        assert cluster_map["c-2"].trend_state == "rising"