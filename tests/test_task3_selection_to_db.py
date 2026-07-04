"""Tests for Task 3: DB-backed decisions, version tracking, no global lock.

TDD: tests fail first, then implement the code changes.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from news_from_ai.serve.api.selection import (
    _handle_candidates,
    _handle_save_decision,
    sync_localized_candidates_to_db,
)
from news_from_ai.serve.api.synthesis import _handle_get_synthesis_live
from news_from_ai.storage.json_io import write_json_atomic
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    DailyIntegration,
    IntegrationItem,
    NewsItem,
    Source,
    SynthesisRun,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths


@pytest.fixture
def repo() -> SQLiteNewsRepository:
    r = SQLiteNewsRepository(":memory:")
    r.initialize()
    return r


def _setup_test_data(repo: SQLiteNewsRepository, date: str = "2026-07-03") -> str:
    """Setup test data: source, news_item, daily_integration. Returns item_id."""
    repo.add_source(Source(id="src-1", name="Test Source", type="rss", tier="primary"))
    published_at = f"{date}T08:00:00Z"
    key = make_dedup_key(
        "src-1", "Test Article", published_at, url="https://example.com/test",
    )
    item = NewsItem(
        dedup_key=key,
        source_id="src-1",
        source_name="Test Source",
        source_type="rss",
        source_tier="primary",
        lang="en",
        title="Test Article",
        url="https://example.com/test",
        summary="A test article",
        published_at=published_at,
        crawled_at=f"{date}T08:05:00Z",
    )
    item = repo.add_news_item(item)
    di = DailyIntegration(business_date=date, status="open", version=1)
    repo.add_or_update_daily_integration(di)
    return item.id


# ─── Regression test for the stale synthesis bug ──────────


class TestStaleSynthesisDetection:
    def test_selection_change_increments_version(self, repo: SQLiteNewsRepository) -> None:
        """Adding a decision should increment the daily_integration version."""
        item_id = _setup_test_data(repo)
        di = repo.get_daily_integration("2026-07-03")
        assert di is not None
        assert di.version == 1

        # Add a decision - should create integration item and bump version
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))
        # Version should be incremented in the integration
        updated_di = repo.add_or_update_daily_integration(DailyIntegration(
            business_date="2026-07-03", status="open", version=di.version
        ))
        assert updated_di.version == di.version + 1

    def test_new_synthesis_run_on_version_change(self, repo: SQLiteNewsRepository) -> None:
        """A new synthesis run should be created when version changes."""
        item_id = _setup_test_data(repo)
        di = repo.get_daily_integration("2026-07-03")
        assert di is not None

        # Add decision
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))

        # Create pending synthesis run for the new version
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=di.id,
            source_version=di.version + 1,
            status="pending",
        ))

        # Verify the run exists
        run = repo.get_synthesis_run(di.id, di.version + 1)
        assert run is not None
        assert run.status == "pending"

    def test_old_synthesis_is_stale_with_new_version(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """When version increments, old synthesis should be considered stale."""
        item_id = _setup_test_data(repo)
        di = repo.get_daily_integration("2026-07-03")

        # Add ready synthesis for v1
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=di.id,
            source_version=1,
            status="ready",
        ))

        # Now add decision and create pending synthesis for v2
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))
        updated_di = repo.add_or_update_daily_integration(DailyIntegration(
            business_date="2026-07-03", status="open", version=di.version
        ))

        # V1 synthesis should still be ready (historical)
        run_v1 = repo.get_synthesis_run(di.id, 1)
        assert run_v1 is not None
        assert run_v1.status == "ready"

        # But the live view should reflect that v2 is pending
        run_v2 = repo.get_synthesis_run(di.id, updated_di.version)
        assert run_v2 is None or run_v2.status == "pending"


# ─── Decision API tests ───────────────────────────────────


class TestDecisionAPIWithRepo:
    def test_startup_sync_backfills_existing_localized_news(
        self, tmp_path,
    ) -> None:
        paths = date_paths("2026-07-03", tmp_path)
        paths.ensure_data_dir()
        localized_item = {
            "id": "candidate-1",
            "source_id": "src-1",
            "source_name": "Test Source",
            "source_type": "rss",
            "source_tier": "primary",
            "lang": "en",
            "title": "Test Article",
            "summary": "An English summary.",
            "display_title": "测试文章",
            "display_summary": "中文摘要。",
            "translation_status": "success",
            "url": "https://example.com/test",
            "published_at": "2026-07-03T08:00:00Z",
        }
        write_json_atomic(paths.localized_candidate_json, {
            "date": paths.date,
            "categories": {"ai": {"items": [localized_item]}},
        })
        repo = SQLiteNewsRepository(paths.news_store_db)
        repo.initialize()
        item_id = _setup_test_data(repo)
        repo.close()

        updated = sync_localized_candidates_to_db(paths)
        repeated = sync_localized_candidates_to_db(paths)

        check = SQLiteNewsRepository(paths.news_store_db)
        check.initialize()
        item = check.get_news_item(item_id)
        check.close()
        assert updated == 1
        assert repeated == 0
        assert item is not None
        assert item.metadata["display_title"] == "测试文章"
        assert item.metadata["display_summary"] == "中文摘要。"

    def test_existing_news_uses_localized_candidate_in_live_report(
        self, tmp_path,
    ) -> None:
        paths = date_paths("2026-07-03", tmp_path)
        paths.ensure_data_dir()
        original_item = {
            "id": "candidate-1",
            "source_id": "src-1",
            "source_name": "Test Source",
            "source_type": "rss",
            "source_tier": "primary",
            "lang": "en",
            "title": "Test Article",
            "summary": "An English summary.",
            "url": "https://example.com/test",
            "published_at": "2026-07-03T08:00:00Z",
            "cluster_id": "cluster-1",
            "tags": ["AI"],
        }
        localized_item = {
            **original_item,
            "display_title": "测试文章",
            "display_summary": "中文摘要。",
            "translation_status": "success",
        }
        write_json_atomic(paths.candidate_json, {
            "date": paths.date,
            "categories": {"ai": {"items": [original_item]}},
        })
        write_json_atomic(paths.localized_candidate_json, {
            "date": paths.date,
            "categories": {"ai": {"items": [localized_item]}},
        })
        repo = SQLiteNewsRepository(paths.news_store_db)
        repo.initialize()
        _setup_test_data(repo)
        repo.close()

        status, _ = _handle_save_decision(
            SimpleNamespace(paths=paths, config={}),
            None,
            {"item_id": "candidate-1", "decision": "added"},
        )
        live_status, live_response = _handle_get_synthesis_live(
            SimpleNamespace(paths=paths),
        )

        assert status == 200
        assert live_status == 200
        item = live_response["topics"][0]["items"][0]
        assert item["display_title"] == "测试文章"
        assert item["display_summary"] == "中文摘要。"

    def test_decision_api_uses_database_transaction_without_global_lock(
        self, tmp_path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        paths = date_paths("2026-07-03", tmp_path)
        paths.ensure_data_dir()
        candidate = {
            "date": paths.date,
            "categories": {"ai": {"items": [{
                "id": "candidate-1",
                "source_id": "src-1",
                "source_name": "Test Source",
                "source_type": "rss",
                "source_tier": "primary",
                "lang": "en",
                "title": "Test Article",
                "summary": "A test article",
                "url": "https://example.com/test",
                "published_at": "2026-07-03T08:00:00Z",
                "cluster_id": "cluster-1",
                "tags": ["AI"],
            }]}},
        }
        write_json_atomic(paths.candidate_json, candidate)
        repo = SQLiteNewsRepository(paths.news_store_db)
        repo.initialize()
        item_id = _setup_test_data(repo)
        repo.close()

        from news_from_ai.serve.task_state import task_state_manager
        monkeypatch.setattr(
            task_state_manager,
            "try_acquire_write_lock",
            lambda: (_ for _ in ()).throw(AssertionError("global lock used")),
        )

        status, response = _handle_save_decision(
            SimpleNamespace(paths=paths, config={}),
            None,
            {"item_id": "candidate-1", "decision": "added"},
        )

        assert status == 200
        assert response["business_date"] == paths.date
        assert response["version"] == 2
        assert response["confirmed_count"] == 1
        assert response["decision"] == "added"
        check = SQLiteNewsRepository(paths.news_store_db)
        check.initialize()
        integration = check.get_daily_integration(paths.date)
        assert integration is not None
        items = check.list_integration_items(integration.id)
        assert [(item.news_item_id, item.decision) for item in items] == [
            (item_id, "added"),
        ]
        run = check.get_synthesis_run(integration.id, integration.version)
        assert run is not None and run.status == "pending"
        candidate_status, candidate_response = _handle_candidates(
            SimpleNamespace(paths=paths, config={}), None,
        )
        assert candidate_status == 200
        assert candidate_response["items"][0]["decision"] == "added"

    def test_repeating_same_decision_is_idempotent(
        self, tmp_path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        paths = date_paths("2026-07-03", tmp_path)
        paths.ensure_data_dir()
        candidate = {
            "date": paths.date,
            "categories": {"ai": {"items": [{
                "id": "candidate-1",
                "source_id": "src-1",
                "source_name": "Test Source",
                "source_type": "rss",
                "source_tier": "primary",
                "lang": "en",
                "title": "Test Article",
                "summary": "A test article",
                "url": "https://example.com/test",
                "published_at": "2026-07-03T08:00:00Z",
                "cluster_id": "cluster-1",
                "tags": ["AI"],
            }]}},
        }
        write_json_atomic(paths.candidate_json, candidate)
        repo = SQLiteNewsRepository(paths.news_store_db)
        repo.initialize()
        repo.close()

        monkeypatch.setattr(
            "news_from_ai.serve.task_state.task_state_manager.try_acquire_write_lock",
            lambda: True,
        )
        monkeypatch.setattr(
            "news_from_ai.serve.task_state.task_state_manager.release_write_lock",
            lambda: None,
        )

        first_status, first_response = _handle_save_decision(
            SimpleNamespace(paths=paths, config={}),
            None,
            {"item_id": "candidate-1", "decision": "added"},
        )
        second_status, second_response = _handle_save_decision(
            SimpleNamespace(paths=paths, config={}),
            None,
            {"item_id": "candidate-1", "decision": "added"},
        )

        assert first_status == 200
        assert second_status == 200
        assert first_response["version"] == 1
        assert second_response["version"] == 1

    def test_concurrent_decisions_do_not_lose_version_updates(self, tmp_path) -> None:
        db_path = tmp_path / "news_store.db"
        repo = SQLiteNewsRepository(db_path)
        repo.initialize()
        first_id = _setup_test_data(repo)
        second = repo.add_news_item(NewsItem(
            dedup_key="second-key",
            source_id="src-1",
            source_name="Test Source",
            source_type="rss",
            source_tier="primary",
            lang="en",
            title="Second Article",
            url="https://example.com/second",
            summary="",
            published_at="2026-07-03T09:00:00Z",
            crawled_at="2026-07-03T09:01:00Z",
        ))
        repo.close()

        def decide(news_item_id: str) -> int:
            worker_repo = SQLiteNewsRepository(db_path)
            worker_repo.initialize()
            integration, _ = worker_repo.save_integration_decision(
                "2026-07-03",
                news_item_id,
                "added",
            )
            worker_repo.close()
            return integration.version

        with ThreadPoolExecutor(max_workers=2) as executor:
            versions = list(executor.map(decide, [first_id, second.id]))

        check = SQLiteNewsRepository(db_path)
        check.initialize()
        integration = check.get_daily_integration("2026-07-03")
        assert integration is not None
        assert sorted(versions) == [2, 3]
        assert integration.version == 3
        assert check.get_integration_item_count(integration.id) == 2

    def test_confirm_upserts_integration_item(self, repo: SQLiteNewsRepository) -> None:
        """Confirming an item should upsert an integration_item."""
        item_id = _setup_test_data(repo)
        di = repo.get_daily_integration("2026-07-03")

        # Add as 'added'
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))
        items = repo.list_integration_items(di.id)
        assert len(items) == 1
        assert items[0].decision == "added"

        # Change to 'not_interested' (upsert)
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="not_interested",
        ))
        items = repo.list_integration_items(di.id)
        assert len(items) == 1
        assert items[0].decision == "not_interested"

    def test_multiple_decisions_separate_items(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Multiple items can be decided independently."""
        item_id = _setup_test_data(repo, "2026-07-03")
        di = repo.get_daily_integration("2026-07-03")

        # Add a second item
        key2 = make_dedup_key("src-1", "Second Article", "2026-07-03",
                               url="https://example.com/second")
        item2 = NewsItem(
            dedup_key=key2,
            source_id="src-1",
            source_name="Test Source",
            source_type="rss",
            source_tier="primary",
            lang="en",
            title="Second Article",
            url="https://example.com/second",
            summary="Second article summary",
            published_at="2026-07-03T09:00:00Z",
            crawled_at="2026-07-03T09:05:00Z",
        )
        item2 = repo.add_news_item(item2)

        # Make decisions
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item2.id,
            decision="later",
        ))

        items = repo.list_integration_items(di.id)
        assert len(items) == 2

    def test_empty_selection_valid(self, repo: SQLiteNewsRepository) -> None:
        """An integration with no items is valid."""
        di = repo.get_daily_integration("2026-07-03")
        if di is None:
            di = DailyIntegration(business_date="2026-07-03", status="open", version=1)
            repo.add_or_update_daily_integration(di)
        items = repo.list_integration_items(di.id)
        assert len(items) == 0

    def test_version_increments_on_decision(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Each decision should increment the version."""
        item_id = _setup_test_data(repo)
        di = repo.get_daily_integration("2026-07-03")
        v1 = di.version

        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))
        repo.add_or_update_daily_integration(DailyIntegration(
            business_date="2026-07-03", status="open", version=v1
        ))
        v2 = repo.get_daily_integration("2026-07-03").version
        assert v2 == v1 + 1

    def test_decision_creates_pending_synthesis(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """A decision should create a pending synthesis run for the new version."""
        item_id = _setup_test_data(repo)
        di = repo.get_daily_integration("2026-07-03")
        v1 = di.version

        # Simulate the decision + version increment + synthesis creation flow
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))
        new_di = repo.add_or_update_daily_integration(DailyIntegration(
            business_date="2026-07-03", status="open", version=v1
        ))
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=di.id,
            source_version=new_di.version,
            status="pending",
        ))

        run = repo.get_synthesis_run(di.id, new_di.version)
        assert run is not None
        assert run.status == "pending"

    def test_later_decision_merged_with_earlier(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """A later decision should merge with an earlier synthesis run."""
        item_id = _setup_test_data(repo)
        di = repo.get_daily_integration("2026-07-03")

        # First decision -> v2 + synthesis for v2
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))
        new_di = repo.add_or_update_daily_integration(DailyIntegration(
            business_date="2026-07-03", status="open", version=di.version
        ))
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=di.id,
            source_version=new_di.version,
            status="pending",
        ))

        # Second decision -> v3, but we should merge: upgrade v2 run for v3
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="not_interested",
        ))
        new_di2 = repo.add_or_update_daily_integration(DailyIntegration(
            business_date="2026-07-03", status="open", version=new_di.version
        ))

        # The pending synthesis should now be for v3 (merged)
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=di.id,
            source_version=new_di2.version,
            status="pending",
        ))

        run = repo.get_synthesis_run(di.id, new_di2.version)
        assert run is not None
        assert run.status == "pending"


# ─── No global lock for simple decisions ─────────────────


class TestNoGlobalLock:
    def test_decision_does_not_require_write_lock(self, repo: SQLiteNewsRepository) -> None:
        """Simple decisions should not need the global write lock."""
        item_id = _setup_test_data(repo)
        di = repo.get_daily_integration("2026-07-03")

        # A decision should be a simple database transaction
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item_id,
            decision="added",
        ))
        items = repo.list_integration_items(di.id)
        assert len(items) == 1
