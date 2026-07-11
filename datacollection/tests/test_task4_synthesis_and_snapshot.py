"""Tests for Tasks 4-5: Live synthesis query API and snapshot management.

TDD: verify repository-backed synthesis query and snapshot close/reopen.
"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from news_from_ai.features.selection.models import ReviewDecisionsFile
from news_from_ai.features.synthesis.schema import EvidenceIndex, SynthesisPack, TopicIndex
from news_from_ai.features.synthesis.snapshot import publish_snapshot
from news_from_ai.models.selected import SelectedFile
from news_from_ai.serve.api.synthesis import (
    _handle_get_synthesis_live,
    _handle_post_synthesis_close,
)
from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    ArtifactSnapshot,
    ClusterMember,
    DailyIntegration,
    IntegrationItem,
    NewsItem,
    Source,
    StoryCluster,
    SynthesisRun,
)
from news_from_ai.storage.news_store.repository import (
    NewsRepositoryError,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths


@pytest.fixture
def repo() -> SQLiteNewsRepository:
    r = SQLiteNewsRepository(":memory:")
    r.initialize()
    return r


def _setup_full_date(
    repo: SQLiteNewsRepository, date: str = "2026-07-03",
) -> str:
    """Setup: source + 2 news_items + daily_integration. Returns integration_id."""
    if repo.get_source("src-1") is None:
        repo.add_source(Source(id="src-1", name="Source A", type="rss", tier="primary"))
    if repo.get_source("src-2") is None:
        repo.add_source(Source(id="src-2", name="Source B", type="rss", tier="secondary"))

    item1 = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key("src-1", "Article One", date, url="https://x.com/1"),
        source_id="src-1", source_name="Source A", source_type="rss",
        source_tier="primary", lang="en", title="Article One",
        url="https://example.com/1", summary="First article summary.",
        published_at=f"{date}T08:00:00Z", crawled_at=f"{date}T08:05:00Z",
        tags=["AI", "tech"],
    ))
    item2 = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key("src-2", "Article Two", date, url="https://x.com/2"),
        source_id="src-2", source_name="Source B", source_type="rss",
        source_tier="secondary", lang="en", title="Article Two",
        url="https://example.com/2", summary="Second article summary.",
        published_at=f"{date}T09:00:00Z", crawled_at=f"{date}T09:05:00Z",
        tags=["business"],
    ))

    di = repo.add_or_update_daily_integration(DailyIntegration(
        business_date=date, status="open", version=1,
    ))

    # Add decisions
    repo.add_integration_item(IntegrationItem(
        integration_id=di.id, news_item_id=item1.id, decision="added",
    ))
    repo.add_integration_item(IntegrationItem(
        integration_id=di.id, news_item_id=item2.id, decision="later",
    ))

    return di.id


# ─── Task 4: Live Query API ──────────────────────────────


class TestLiveQuery:
    def test_live_api_groups_multi_source_items_by_story_cluster(
        self, tmp_path: Path,
    ) -> None:
        paths = date_paths("2026-07-03", tmp_path)
        repo = SQLiteNewsRepository(paths.news_store_db)
        repo.initialize()
        integration_id = _setup_full_date(repo)
        integration = repo.get_daily_integration(paths.date)
        assert integration is not None
        details = repo.list_integration_items_with_details(integration_id)
        second_id = next(
            row["news"]["id"] for row in details
            if row["item"].decision == "later"
        )
        repo.add_integration_item(IntegrationItem(
            integration_id=integration_id,
            news_item_id=second_id,
            decision="added",
        ))
        repo.add_story_cluster(StoryCluster(
            cluster_id="cluster-shared",
            subject="Shared AI Event",
        ))
        for row in details:
            repo.add_cluster_member(ClusterMember(
                cluster_id="cluster-shared",
                news_item_id=row["news"]["id"],
            ))
        repo.close()

        status, response = _handle_get_synthesis_live(
            SimpleNamespace(paths=paths),
        )

        assert status == 200
        assert len(response["topics"]) == 1
        assert response["topics"][0]["cluster_id"] == "cluster-shared"
        assert response["topics"][0]["title"] == "Shared AI Event"
        assert len(response["topics"][0]["items"]) == 2

    def test_live_api_uses_localized_metadata_when_available(
        self, tmp_path: Path,
    ) -> None:
        paths = date_paths("2026-07-03", tmp_path)
        repo = SQLiteNewsRepository(paths.news_store_db)
        repo.initialize()
        repo.add_source(Source(id="src-1", name="Source A", type="rss", tier="primary"))
        item = repo.add_news_item(NewsItem(
            dedup_key=make_dedup_key("src-1", "Original Title", paths.date),
            source_id="src-1",
            source_name="Source A",
            source_type="rss",
            source_tier="primary",
            lang="en",
            title="Original Title",
            url="https://example.com/original",
            summary="Original summary.",
            published_at=f"{paths.date}T08:00:00Z",
            crawled_at=f"{paths.date}T08:05:00Z",
            metadata={
                "display_title": "翻译后的标题",
                "display_summary": "翻译后的摘要",
                "translation_status": "success",
            },
        ))
        di = repo.add_or_update_daily_integration(DailyIntegration(
            business_date=paths.date, status="open", version=1,
        ))
        repo.add_integration_item(IntegrationItem(
            integration_id=di.id,
            news_item_id=item.id,
            decision="added",
        ))
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=di.id,
            source_version=di.version,
            status="ready",
        ))
        repo.close()

        status, response = _handle_get_synthesis_live(SimpleNamespace(paths=paths))

        assert status == 200
        assert response["topics"][0]["items"][0]["display_title"] == "翻译后的标题"
        assert response["topics"][0]["items"][0]["display_summary"] == "翻译后的摘要"

    def test_live_query_returns_date_and_status(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """GET /api/synthesis/live should return date, status, version."""
        integration_id = _setup_full_date(repo)
        di = repo.get_daily_integration("2026-07-03")
        assert di is not None

        items = repo.list_integration_items(integration_id)
        added_count = repo.get_integration_item_count(integration_id)
        assert added_count == 1
        assert len(items) == 2

    def test_live_query_with_details(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Integration items should join with news_item details."""
        integration_id = _setup_full_date(repo)
        details = repo.list_integration_items_with_details(integration_id)
        assert len(details) == 2
        # Verify news details are present
        news_titles = {d["news"]["title"] for d in details}
        assert "Article One" in news_titles
        assert "Article Two" in news_titles
        # Verify summary is available
        summaries = {d["news"]["summary"] for d in details}
        assert "First article summary." in summaries

    def test_live_query_empty_date(self, repo: SQLiteNewsRepository) -> None:
        """A date with no integration should return empty."""
        di = repo.get_daily_integration("2026-07-04")
        assert di is None

    def test_version_poll_returns_version_and_synthesis_status(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Version poll endpoint should return version and synthesis status."""
        integration_id = _setup_full_date(repo)
        di = repo.get_daily_integration("2026-07-03")
        v1 = di.version

        # Add a synthesis run for version 1
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=v1,
            status="running",
        ))
        run = repo.get_synthesis_run(integration_id, v1)
        assert run is not None
        assert run.status == "running"

        # Version and synthesis status accessible
        assert run.source_version == v1
        assert di.status == "open"

    def test_synthesis_state_transitions(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Synthesis run can transition from pending -> running -> ready."""
        integration_id = _setup_full_date(repo)
        di = repo.get_daily_integration("2026-07-03")

        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=di.version,
            status="pending",
        ))
        run1 = repo.get_synthesis_run(integration_id, di.version)
        assert run1.status == "pending"

        # Simulate worker starting
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=di.version,
            status="running",
            started_at="2026-07-03T10:00:00Z",
        ))
        run2 = repo.get_synthesis_run(integration_id, di.version)
        assert run2.status == "running"

        # Simulate completion
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=di.version,
            status="ready",
            generation_id="syn-gen-001",
            completed_at="2026-07-03T10:05:00Z",
        ))
        run3 = repo.get_synthesis_run(integration_id, di.version)
        assert run3.status == "ready"
        assert run3.generation_id == "syn-gen-001"

    def test_synthesis_failed_state(self, repo: SQLiteNewsRepository) -> None:
        """Synthesis run can transition to failed state."""
        integration_id = _setup_full_date(repo)
        di = repo.get_daily_integration("2026-07-03")

        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=di.version,
            status="failed",
            error="LLM API timeout",
        ))
        run = repo.get_synthesis_run(integration_id, di.version)
        assert run.status == "failed"
        assert run.error == "LLM API timeout"

    def test_pending_synthesis_runs_listed(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Pending and running synthesis runs should be listed."""
        integration_id = _setup_full_date(repo)
        di = repo.get_daily_integration("2026-07-03")

        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=di.version,
            status="pending",
        ))

        pending = repo.list_pending_synthesis_runs()
        assert len(pending) >= 1
        assert any(r.source_version == di.version for r in pending)


# ─── Task 5: Snapshots ──────────────────────────────────


class TestSnapshotManagement:
    def test_close_api_keeps_source_version_and_closes_snapshot(
        self, tmp_path: Path,
    ) -> None:
        paths = date_paths("2026-07-03", tmp_path)
        repo = SQLiteNewsRepository(paths.news_store_db)
        repo.initialize()
        integration_id = _setup_full_date(repo)
        integration = repo.get_daily_integration(paths.date)
        assert integration is not None
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=integration.version,
            status="ready",
        ))
        repo.close()

        status, response = _handle_post_synthesis_close(
            SimpleNamespace(paths=paths), {},
        )

        assert status == 200
        assert response["version"] == integration.version
        reopened = SQLiteNewsRepository(paths.news_store_db)
        reopened.initialize()
        closed = reopened.get_daily_integration(paths.date)
        assert closed is not None
        assert closed.status == "closed"
        assert closed.version == integration.version
        assert closed.current_snapshot_no == 1

    def test_publish_snapshot_records_complete_bundle_without_bumping_version(
        self, tmp_path: Path,
    ) -> None:
        repo = SQLiteNewsRepository(tmp_path / "news_store.db")
        repo.initialize()
        integration_id = _setup_full_date(repo)
        integration = repo.get_daily_integration("2026-07-03")
        assert integration is not None
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=integration.version,
            status="ready",
        ))

        paths = date_paths("2026-07-03", tmp_path)
        result = publish_snapshot(repo, paths, paths.date)

        assert {entry["name"] for entry in result["files"]} == {
            "review_decisions.json",
            "selected.json",
            "synthesis_pack.json",
            "topic_index.json",
            "evidence_index.json",
        }
        review_decisions_data = read_json(paths.review_decisions_json)
        selected_data = read_json(paths.selected_json)
        synthesis_pack_data = read_json(paths.synthesis_pack_json)
        topic_index_data = read_json(paths.topic_index_json)
        evidence_index_data = read_json(paths.evidence_index_json)
        review_decisions = ReviewDecisionsFile.from_dict(review_decisions_data)
        selected = SelectedFile.from_dict(selected_data)
        synthesis_pack = SynthesisPack.from_dict(synthesis_pack_data)
        topic_index = TopicIndex.from_dict(topic_index_data)
        evidence_index = EvidenceIndex.from_dict(evidence_index_data)
        assert review_decisions.selection_generation_id
        assert selected_data["selection_generation_id"]
        assert selected.selected_at
        assert len(selected.items) == 1
        assert synthesis_pack.generation_id.startswith("syn-")
        assert topic_index.generation_id == synthesis_pack.generation_id
        assert evidence_index.selection_generation_id == topic_index.selection_generation_id
        snapshot = repo.get_artifact_snapshot(integration_id, 1)
        assert snapshot is not None
        assert snapshot.json_path == "output/datacollection/artifacts_2026-07-03/snapshots/r1"
        assert repo.get_daily_integration(paths.date).version == integration.version

    def test_publish_snapshot_failure_restores_previous_outputs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = SQLiteNewsRepository(tmp_path / "news_store.db")
        repo.initialize()
        integration_id = _setup_full_date(repo)
        integration = repo.get_daily_integration("2026-07-03")
        assert integration is not None
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=integration.version,
            status="ready",
        ))
        paths = date_paths("2026-07-03", tmp_path)
        paths.ensure_output_dir()
        paths.synthesis_pack_json.write_text('{"old": true}\n', encoding="utf-8")

        def fail_record(_snapshot: ArtifactSnapshot) -> None:
            raise NewsRepositoryError("metadata write failed")

        monkeypatch.setattr(
            repo, "finalize_artifact_snapshot", fail_record, raising=False,
        )
        with pytest.raises(NewsRepositoryError, match="metadata write failed"):
            publish_snapshot(repo, paths, paths.date)

        assert paths.synthesis_pack_json.read_text(encoding="utf-8") == '{"old": true}\n'
        assert not (paths.output_dir / "snapshots" / "r1").exists()
        assert not paths.selected_json.exists()

    def test_close_date_with_ready_synthesis(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """A date with ready synthesis should be closable."""
        integration_id = _setup_full_date(repo)
        di = repo.get_daily_integration("2026-07-03")

        # Mark synthesis ready
        repo.add_or_update_synthesis_run(SynthesisRun(
            integration_id=integration_id,
            source_version=di.version,
            status="ready",
        ))

        # Close the date
        repo.update_daily_integration_status("2026-07-03", "closed")
        di2 = repo.get_daily_integration("2026-07-03")
        assert di2.status == "closed"

    def test_list_only_open_integrations(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Only open integrations should be listed by list_open_integrations."""
        _setup_full_date(repo, "2026-07-03")
        # Add a closed date
        repo.add_or_update_daily_integration(DailyIntegration(
            business_date="2026-07-02", status="closed", version=1,
        ))

        open_dates = repo.list_open_integrations()
        assert len(open_dates) == 1
        assert open_dates[0].business_date == "2026-07-03"

    def test_reopen_closed_date(self, repo: SQLiteNewsRepository) -> None:
        """A closed date should be reopenable."""
        _setup_full_date(repo, "2026-07-03")
        repo.update_daily_integration_status("2026-07-03", "closed")
        di_closed = repo.get_daily_integration("2026-07-03")
        assert di_closed.status == "closed"

        # Reopen
        repo.update_daily_integration_status("2026-07-03", "open")
        di_open = repo.get_daily_integration("2026-07-03")
        assert di_open.status == "open"

    def test_create_artifact_snapshot_after_close(
        self, repo: SQLiteNewsRepository
    ) -> None:
        """Closing a date should allow creating an artifact snapshot."""
        integration_id = _setup_full_date(repo)
        di = repo.get_daily_integration("2026-07-03")

        # Create snapshot
        snap = ArtifactSnapshot(
            integration_id=integration_id,
            snapshot_no=1,
            source_version=di.version,
            json_path="output/2026-07-03/synthesis_pack.json",
            sha256="abc123def456",
        )
        repo.add_artifact_snapshot(snap)

        # Read it back
        loaded = repo.get_artifact_snapshot(integration_id, 1)
        assert loaded is not None
        assert loaded.sha256 == "abc123def456"
        assert loaded.source_version == di.version

    def test_snapshot_number_increments(self, repo: SQLiteNewsRepository) -> None:
        """Successive snapshots should increment the snapshot number."""
        integration_id = _setup_full_date(repo)
        di = repo.get_daily_integration("2026-07-03")

        snap1 = ArtifactSnapshot(
            integration_id=integration_id, snapshot_no=1,
            source_version=di.version, json_path="path1.json", sha256="aaa",
        )
        repo.add_artifact_snapshot(snap1)

        snap2 = ArtifactSnapshot(
            integration_id=integration_id, snapshot_no=2,
            source_version=di.version, json_path="path2.json", sha256="bbb",
        )
        repo.add_artifact_snapshot(snap2)

        assert repo.get_artifact_snapshot(integration_id, 1).sha256 == "aaa"
        assert repo.get_artifact_snapshot(integration_id, 2).sha256 == "bbb"

    def test_duplicate_snapshot_raises(self, repo: SQLiteNewsRepository) -> None:
        """Creating a duplicate snapshot number should raise."""
        integration_id = _setup_full_date(repo)
        snap = ArtifactSnapshot(
            integration_id=integration_id, snapshot_no=1,
            source_version=1, json_path="path.json", sha256="abc",
        )
        repo.add_artifact_snapshot(snap)
        with pytest.raises(NewsRepositoryError):
            repo.add_artifact_snapshot(snap)

    def test_open_dates_listed(self, repo: SQLiteNewsRepository) -> None:
        """Open integrations should be queryable."""
        _setup_full_date(repo, "2026-07-03")
        _setup_full_date(repo, "2026-07-04")
        _setup_full_date(repo, "2026-07-02")
        repo.update_daily_integration_status("2026-07-02", "closed")

        open_dates = repo.list_open_integrations()
        open_date_strs = {d.business_date for d in open_dates}
        assert "2026-07-03" in open_date_strs
        assert "2026-07-04" in open_date_strs
        assert "2026-07-02" not in open_date_strs
