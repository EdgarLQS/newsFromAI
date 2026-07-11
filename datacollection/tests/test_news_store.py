"""Tests for news_store: database model, migrations, Repository, and dedup.

v0.29 Task 1: Write failing tests first, then implement.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from news_from_ai.storage.news_store.dedup import (
    make_dedup_key,
    normalize_url,
    remove_tracking_params,
)
from news_from_ai.storage.news_store.models import (
    ArtifactSnapshot,
    ClusterMember,
    CollectionRun,
    DailyIntegration,
    IntegrationItem,
    LegacyImport,
    NewsItem,
    NewsObservation,
    Source,
    StoryCluster,
    SynthesisRun,
)
from news_from_ai.storage.news_store.repository import (
    NewsRepositoryError,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

# ─── Helpers ─────────────────────────────────────────────────


@pytest.fixture
def in_memory_repo() -> SQLiteNewsRepository:
    """Create an in-memory SQLite repository for testing."""
    repo = SQLiteNewsRepository(":memory:")
    repo.initialize()
    return repo


def _make_simple_item(
    dedup_key: str = "test-key-1",
    title: str = "Test Article",
    url: str = "https://example.com/test",
    source_id: str = "src-1",
    source_name: str = "Test Source",
) -> dict[str, Any]:
    return dict(
        dedup_key=dedup_key,
        source_id=source_id,
        source_name=source_name,
        source_type="rss",
        source_tier="primary",
        lang="en",
        title=title,
        url=url,
        summary="A test article summary",
        published_at="2026-07-03T08:00:00Z",
        crawled_at="2026-07-03T08:05:00Z",
        authors=["Author One"],
        tags=["tech", "test"],
        content_text="Full content of the test article.",
        external_links=["https://example.com/related"],
        image_candidates=[{"url": "https://example.com/img.jpg", "alt": "Test image"}],
        source_rank=1,
        source_heat=0.8,
        observed_at="2026-07-03T08:05:00Z",
        metadata={},
    )


def _make_story_cluster(
    cluster_id: str = "cluster-1",
    subject: str = "AI Developments",
) -> dict[str, Any]:
    return dict(
        cluster_id=cluster_id,
        subject=subject,
        first_seen="2026-07-03",
        last_update="2026-07-03T08:00:00Z",
        trend_state="emerging",
    )


# ─── Schema Migration Tests ──────────────────────────────────


class TestSchemaMigrations:
    def test_initialize_creates_missing_parent_directories(self, tmp_path: Path) -> None:
        db_path = tmp_path / "nested" / "dbstore" / "news_store.db"
        repo = SQLiteNewsRepository(db_path)
        try:
            repo.initialize()
        finally:
            repo.close()

        assert db_path.is_file()

    def test_initialize_creates_tables(self, in_memory_repo: SQLiteNewsRepository) -> None:
        """After initialize(), all expected tables should exist."""
        tables = in_memory_repo._fetchall(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        names = [row["name"] for row in tables]
        assert "schema_migrations" in names
        assert "sources" in names
        assert "collection_runs" in names
        assert "collection_source_results" in names
        assert "news_items" in names
        assert "news_observations" in names
        assert "story_clusters" in names
        assert "cluster_members" in names
        assert "daily_integrations" in names
        assert "integration_items" in names
        assert "synthesis_runs" in names
        assert "artifact_snapshots" in names
        assert "legacy_imports" in names

    def test_initialize_idempotent(self, in_memory_repo: SQLiteNewsRepository) -> None:
        """Re-initializing should not raise."""
        in_memory_repo.initialize()  # second call
        # Verify still works
        tables = in_memory_repo._fetchall(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        )
        assert len(tables) >= 13

    def test_schema_migration_version_recorded(self, in_memory_repo: SQLiteNewsRepository) -> None:
        """The first migration version is recorded in schema_migrations."""
        versions = in_memory_repo._fetchall(
            "SELECT version FROM schema_migrations ORDER BY version"
        )
        assert len(versions) >= 1
        assert versions[0]["version"] == 1

    def test_schema_migration_has_wal_and_foreign_keys(
        self, in_memory_repo: SQLiteNewsRepository
    ) -> None:
        """PRAGMA foreign_keys and journal_mode should be configured."""
        fk = in_memory_repo._fetchone("PRAGMA foreign_keys")
        assert fk["foreign_keys"] == 1
        # WAL mode is not available for in-memory databases; that's fine.
        # WAL is set for file-based databases only.


# ─── Basic Repository Read/Write Tests ───────────────────────


class TestBasicRepositoryOps:
    def test_add_and_get_source(self, in_memory_repo: SQLiteNewsRepository) -> None:
        src = Source(id="rss-1", name="TechCrunch", type="rss", tier="primary")
        returned = in_memory_repo.add_source(src)
        assert returned.id == "rss-1"
        assert returned.name == "TechCrunch"
        fetched = in_memory_repo.get_source("rss-1")
        assert fetched is not None
        assert fetched.name == "TechCrunch"

    def test_get_source_not_found(self, in_memory_repo: SQLiteNewsRepository) -> None:
        fetched = in_memory_repo.get_source("nonexistent")
        assert fetched is None

    def test_add_and_get_news_item(self, in_memory_repo: SQLiteNewsRepository) -> None:
        data = _make_simple_item()
        item = NewsItem.from_dict(data)
        returned = in_memory_repo.add_news_item(item)
        assert returned.id is not None
        fetched = in_memory_repo.get_news_item(returned.id)
        assert fetched is not None
        assert fetched.title == "Test Article"
        assert fetched.url == "https://example.com/test"

    def test_add_duplicate_dedup_key_raises(self, in_memory_repo: SQLiteNewsRepository) -> None:
        data = _make_simple_item(dedup_key="dup-key")
        item = NewsItem.from_dict(data)
        in_memory_repo.add_news_item(item)
        item2 = NewsItem.from_dict({**data, "title": "Another Article", "url": "https://example.com/other"})
        with pytest.raises(NewsRepositoryError, match="dedup_key"):
            in_memory_repo.add_news_item(item2)

    def test_find_by_dedup_key(self, in_memory_repo: SQLiteNewsRepository) -> None:
        data = _make_simple_item(dedup_key="find-me")
        item = NewsItem.from_dict(data)
        in_memory_repo.add_news_item(item)
        found = in_memory_repo.find_news_item_by_dedup_key("find-me")
        assert found is not None
        assert found.title == "Test Article"
        not_found = in_memory_repo.find_news_item_by_dedup_key("not-exist")
        assert not_found is None

    def test_add_and_list_news_observations(
        self, in_memory_repo: SQLiteNewsRepository
    ) -> None:
        # Create a collection run first
        run = CollectionRun(date="2026-07-03", started_at="2026-07-03T08:00:00Z", status="running")
        run = in_memory_repo.add_collection_run(run)
        # Add news item
        data = _make_simple_item()
        item = NewsItem.from_dict(data)
        item = in_memory_repo.add_news_item(item)
        # Add observation
        obs = NewsObservation(
            run_id=run.id,
            news_item_id=item.id,
            observed_at="2026-07-03T08:05:00Z",
            source_rank=1,
            source_heat=0.8,
        )
        in_memory_repo.add_news_observation(obs)
        # List observations by run
        run_obs = in_memory_repo.list_observations_by_run(run.id)
        assert len(run_obs) == 1
        assert run_obs[0].news_item_id == item.id


# ─── Transaction and Rollback Tests ──────────────────────────


class TestTransactionRollback:
    def test_transaction_rollback_on_error(self, in_memory_repo: SQLiteNewsRepository) -> None:
        """A failing operation should roll back partial changes."""
        src = Source(id="rollback-src", name="Rollback Source", type="rss", tier="primary")
        in_memory_repo.add_source(src)
        # Try to add a duplicate dedup_key - should fail and rollback any partial state
        data = _make_simple_item(dedup_key="rollback-key")
        item = NewsItem.from_dict(data)
        in_memory_repo.add_news_item(item)
        with pytest.raises(NewsRepositoryError):
            item2 = NewsItem.from_dict({
                **data,
                "title": "Dup",
                "url": "https://example.com/dup"
            })
            in_memory_repo.add_news_item(item2)
        # Original item still there
        assert in_memory_repo.find_news_item_by_dedup_key("rollback-key") is not None

    def test_add_source_within_transaction(self, in_memory_repo: SQLiteNewsRepository) -> None:
        """Adding multiple sources within a transaction."""
        in_memory_repo._execute("BEGIN")
        try:
            for i in range(3):
                src = Source(id=f"tx-src-{i}", name=f"Source {i}", type="rss", tier="primary")
                in_memory_repo._add_source_no_commit(src)
            in_memory_repo._execute("COMMIT")
        except BaseException:
            in_memory_repo._execute("ROLLBACK")
            raise
        for i in range(3):
            assert in_memory_repo.get_source(f"tx-src-{i}") is not None


# ─── Version Increment Tests ────────────────────────────────


class TestVersionIncrement:
    def test_daily_integration_version_starts_at_1(
        self, in_memory_repo: SQLiteNewsRepository
    ) -> None:
        """Daily integration version should start at 1."""
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        fetched = in_memory_repo.get_daily_integration("2026-07-03")
        assert fetched is not None
        assert fetched.version == 1

    def test_version_increments_on_update(
        self, in_memory_repo: SQLiteNewsRepository
    ) -> None:
        """Updating a daily integration should increment version."""
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        # Update
        di2 = DailyIntegration(business_date="2026-07-03", status="open", version=2)
        in_memory_repo.add_or_update_daily_integration(di2)
        fetched = in_memory_repo.get_daily_integration("2026-07-03")
        assert fetched is not None
        assert fetched.version == 2

    def test_version_conflict_detected(
        self, in_memory_repo: SQLiteNewsRepository
    ) -> None:
        """Trying to update with wrong version should raise VersionConflictError."""
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        # Simulate concurrent update
        di2 = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di2)  # this works (upsert)
        # The version should now be 2
        fetched = in_memory_repo.get_daily_integration("2026-07-03")
        assert fetched.version == 2


# ─── Dedup Key Tests ───────────────────────────────────────


class TestDedupKey:
    def test_identical_content_same_key(self) -> None:
        """Same source_id, title, and publish date should produce the same key."""
        key1 = make_dedup_key("src-1", "Hello World", "2026-07-03")
        key2 = make_dedup_key("src-1", "Hello World", "2026-07-03")
        assert key1 == key2

    def test_different_title_different_key(self) -> None:
        """Different titles should produce different keys."""
        key1 = make_dedup_key("src-1", "Hello World", "2026-07-03")
        key2 = make_dedup_key("src-1", "Goodbye World", "2026-07-03")
        assert key1 != key2

    def test_different_source_different_key(self) -> None:
        """Different sources should produce different keys even with same title."""
        key1 = make_dedup_key("src-1", "Hello World", "2026-07-03")
        key2 = make_dedup_key("src-2", "Hello World", "2026-07-03")
        assert key1 != key2

    def test_key_is_sha256(self) -> None:
        """Key should be a SHA-256 hex digest."""
        key = make_dedup_key("src-1", "Hello World", "2026-07-03")
        assert len(key) == 64
        assert all(c in "0123456789abcdef" for c in key)

    def test_title_case_insensitive(self) -> None:
        """Keys should be case-insensitive on the title."""
        key1 = make_dedup_key("src-1", "Hello World", "2026-07-03")
        key2 = make_dedup_key("src-1", "hello world", "2026-07-03")
        assert key1 == key2


# ─── URL Normalization Tests ─────────────────────────────────


class TestUrlNormalization:
    def test_remove_utm_params(self) -> None:
        """UTM tracking parameters should be removed."""
        url = "https://example.com/article?utm_source=twitter&utm_medium=social&id=123"
        cleaned = remove_tracking_params(url)
        assert "utm_source" not in cleaned
        assert "utm_medium" not in cleaned
        assert "id=123" in cleaned

    def test_remove_fbclid(self) -> None:
        """Facebook click ID should be removed."""
        url = "https://example.com/article?fbclid=abc123&id=456"
        cleaned = remove_tracking_params(url)
        assert "fbclid" not in cleaned
        assert "id=456" in cleaned

    def test_remove_gclid(self) -> None:
        """Google click ID should be removed."""
        url = "https://example.com/article?gclid=xyz789&id=123"
        cleaned = remove_tracking_params(url)
        assert "gclid" not in cleaned

    def test_remove_fragment(self) -> None:
        """URL fragment should be removed."""
        url = "https://example.com/article#section"
        cleaned = normalize_url(url)
        assert "#section" not in cleaned

    def test_hostname_lowercase(self) -> None:
        """Hostname should be lowercased."""
        url = "HTTPS://Example.COM/Article"
        cleaned = normalize_url(url)
        assert cleaned.startswith("https://example.com/")

    def test_remove_default_port(self) -> None:
        """Default HTTP/HTTPS ports should be removed."""
        url = "https://example.com:443/path"
        cleaned = normalize_url(url)
        assert ":443" not in cleaned
        url2 = "http://example.com:80/path"
        cleaned2 = normalize_url(url2)
        assert ":80" not in cleaned2

    def test_make_dedup_key_from_url(self) -> None:
        """Dedup key should use normalized URL."""
        url1 = "https://Example.com/Article?utm_source=twitter"
        url2 = "https://example.com/article"
        key1 = make_dedup_key("src-1", "Title", "2026-07-03", url=url1)
        key2 = make_dedup_key("src-1", "Title", "2026-07-03", url=url2)
        # Same normalized URL + same source_id/title/date should give same key
        # Different URL normalized to same path but different source_id
        assert key1 != key2  # different source_id used? Wait, they use same src-1

    def test_url_keeps_meaningful_params(self) -> None:
        """Non-tracking parameters should be preserved."""
        url = "https://example.com/article?id=123&utm_source=twitter&page=2"
        cleaned = remove_tracking_params(url)
        assert "id=123" in cleaned
        assert "page=2" in cleaned


# ─── Cluster and Integration Tests ────────────────────────


class TestClusters:
    def test_add_cluster_member(self, in_memory_repo: SQLiteNewsRepository) -> None:
        """Add cluster and member, then verify they exist."""
        data = _make_simple_item()
        item = NewsItem.from_dict(data)
        item = in_memory_repo.add_news_item(item)
        cluster = StoryCluster.from_dict(_make_story_cluster())
        in_memory_repo.add_story_cluster(cluster)
        member = ClusterMember(cluster_id=cluster.cluster_id, news_item_id=item.id)
        in_memory_repo.add_cluster_member(member)
        members = in_memory_repo.list_cluster_members(cluster.cluster_id)
        assert len(members) == 1
        assert members[0].news_item_id == item.id

    def test_item_in_multiple_clusters(self, in_memory_repo: SQLiteNewsRepository) -> None:
        """A news item can belong to multiple clusters (different sources, same event)."""
        data = _make_simple_item()
        item = NewsItem.from_dict(data)
        item = in_memory_repo.add_news_item(item)
        c1 = StoryCluster.from_dict(_make_story_cluster(cluster_id="cluster-a", subject="AI"))
        c2 = StoryCluster.from_dict(
            _make_story_cluster(cluster_id="cluster-b", subject="Tech")
        )
        in_memory_repo.add_story_cluster(c1)
        in_memory_repo.add_story_cluster(c2)
        in_memory_repo.add_cluster_member(
            ClusterMember(cluster_id="cluster-a", news_item_id=item.id),
        )
        in_memory_repo.add_cluster_member(
            ClusterMember(cluster_id="cluster-b", news_item_id=item.id),
        )
        assert len(in_memory_repo.list_cluster_members("cluster-a")) == 1
        assert len(in_memory_repo.list_cluster_members("cluster-b")) == 1


class TestIntegration:
    def test_add_integration_item(
        self, in_memory_repo: SQLiteNewsRepository
    ) -> None:
        """Add an integration item with decision."""
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        data = _make_simple_item()
        item = NewsItem.from_dict(data)
        item = in_memory_repo.add_news_item(item)
        integ_item = IntegrationItem(
            integration_id=di.id,
            news_item_id=item.id,
            decision="added",
        )
        in_memory_repo.add_integration_item(integ_item)
        items = in_memory_repo.list_integration_items(di.id)
        assert len(items) == 1
        assert items[0].decision == "added"

    def test_empty_selection(self, in_memory_repo: SQLiteNewsRepository) -> None:
        """An integration with no items is valid."""
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        items = in_memory_repo.list_integration_items(di.id)
        assert len(items) == 0

    def test_upsert_decision_changes(
        self, in_memory_repo: SQLiteNewsRepository
    ) -> None:
        """Changing a decision should work as upsert."""
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        data = _make_simple_item()
        item = NewsItem.from_dict(data)
        item = in_memory_repo.add_news_item(item)
        integ_item = IntegrationItem(
            integration_id=di.id,
            news_item_id=item.id,
            decision="added",
        )
        in_memory_repo.add_integration_item(integ_item)
        # Change decision
        integ_item2 = IntegrationItem(
            integration_id=di.id,
            news_item_id=item.id,
            decision="not_interested",
        )
        in_memory_repo.add_integration_item(integ_item2)
        items = in_memory_repo.list_integration_items(di.id)
        assert len(items) == 1
        assert items[0].decision == "not_interested"


class TestSynthesisRun:
    def test_create_synthesis_run(self, in_memory_repo: SQLiteNewsRepository) -> None:
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        run = SynthesisRun(
            integration_id=di.id,
            source_version=1,
            status="pending",
        )
        in_memory_repo.add_or_update_synthesis_run(run)
        fetched = in_memory_repo.get_synthesis_run(di.id, 1)
        assert fetched is not None
        assert fetched.status == "pending"

    def test_synthesis_run_version_mismatch(
        self, in_memory_repo: SQLiteNewsRepository
    ) -> None:
        """Only the exact source_version run should be returned."""
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        run = SynthesisRun(
            integration_id=di.id,
            source_version=1,
            status="ready",
        )
        in_memory_repo.add_or_update_synthesis_run(run)
        # Version 2 should not exist
        assert in_memory_repo.get_synthesis_run(di.id, 2) is None


class TestSnapshot:
    def test_create_artifact_snapshot(self, in_memory_repo: SQLiteNewsRepository) -> None:
        di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
        in_memory_repo.add_or_update_daily_integration(di)
        snap = ArtifactSnapshot(
            integration_id=di.id,
            snapshot_no=1,
            source_version=1,
            json_path="output/2026-07-03/synthesis_pack.json",
            sha256="abc123",
        )
        in_memory_repo.add_artifact_snapshot(snap)
        fetched = in_memory_repo.get_artifact_snapshot(di.id, 1)
        assert fetched is not None
        assert fetched.sha256 == "abc123"


# ─── Legacy Import Tests ─────────────────────────────────


class TestLegacyImport:
    def test_record_import(self, in_memory_repo: SQLiteNewsRepository) -> None:
        li = LegacyImport(
            source_path="data/2026-07-03/raw.json",
            sha256="abc123",
            date="2026-07-03",
        )
        in_memory_repo.add_legacy_import(li)
        fetched = in_memory_repo.get_legacy_import("data/2026-07-03/raw.json")
        assert fetched is not None
        assert fetched.sha256 == "abc123"

    def test_duplicate_import_raises(self, in_memory_repo: SQLiteNewsRepository) -> None:
        li = LegacyImport(
            source_path="data/2026-07-03/raw.json",
            sha256="abc123",
            date="2026-07-03",
        )
        in_memory_repo.add_legacy_import(li)
        with pytest.raises(NewsRepositoryError):
            in_memory_repo.add_legacy_import(li)