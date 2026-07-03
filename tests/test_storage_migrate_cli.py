"""Tests for Task 8: Legacy import of JSON and old SQLite data.

TDD: verify dry-run, first import, second import (skip), file hash changes, etc.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from news_from_ai.storage.json_io import write_json_atomic
from news_from_ai.storage.news_store.legacy_import import migrate_all_dates
from news_from_ai.storage.news_store.repository import NewsRepositoryError
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths


def _setup_date_files(
    tmp_path: Path, date: str = "2026-07-03", with_decisions: bool = True,
) -> None:
    """Create minimal JSON files for a date."""
    paths = date_paths(date, str(tmp_path))
    paths.ensure_data_dir()
    paths.ensure_output_dir()

    # raw.json
    raw_items = [
        {
            "source_id": "src-test",
            "source_name": "Test Source",
            "source_type": "rss",
            "source_tier": "primary",
            "lang": "en",
            "title": "Test Article One",
            "url": "https://example.com/1",
            "summary": "First test article",
            "published_at": f"{date}T08:00:00Z",
            "crawled_at": f"{date}T08:05:00Z",
        },
    ]
    write_json_atomic(paths.raw_json, raw_items)

    candidate = {
        "date": date,
        "categories": {"ai": {"items": [{
            "id": "item-001",
            **raw_items[0],
        }]}},
    }
    write_json_atomic(paths.candidate_json, candidate)

    # review_decisions.json (uses item_ids that match auto-generated IDs from raw import)
    if with_decisions:
        # First import raw to get the generated IDs, then reference them
        # For test simplicity, we use a matching item_id format
        decisions = {
            "schema_version": 1,
            "date": date,
            "items": [
                {
                    "item_id": "item-001",
                    "cluster_id": "cluster-test",
                    "source_hash": "abc123",
                    "decision": "added",
                    "origin": "selection_workbench",
                    "reason": "Good content",
                    "tags_feedback": [],
                    "decided_at": f"{date}T12:00:00Z",
                },
            ],
        }
        write_json_atomic(paths.review_decisions_json, decisions)

    # synthesis_pack.json
    pack = {
        "date": date,
        "generation_id": "legacy-gen",
        "selection_generation_id": "legacy-sel",
        "created_at": f"{date}T12:00:00Z",
        "topics": [],
        "summary": {"topic_count": 0, "item_count": 0, "fact_count": 0},
    }
    write_json_atomic(paths.synthesis_pack_json, pack)


def _run_import_and_get_repo(tmp_path: Path, dates: list[str]) -> SQLiteNewsRepository:
    """Import and return repository for verification."""
    migrate_all_dates(root=str(tmp_path), date_list=dates, dry_run=False)
    repo = SQLiteNewsRepository(tmp_path / "news_store.db")
    repo.initialize()
    return repo


class TestMigrateJson:
    def test_dry_run_reports_files(self, tmp_path: Path) -> None:
        """Dry-run should report what files would be imported."""
        _setup_date_files(tmp_path, with_decisions=False)
        results = migrate_all_dates(root=str(tmp_path), date_list=["2026-07-03"], dry_run=True)
        assert len(results) == 1
        r = results[0]
        assert r["date"] == "2026-07-03"
        assert r["raw_items"] >= 0
        assert r["synthesis"] is True
        assert not (tmp_path / "news_store.db").exists()

    def test_first_import_works(self, tmp_path: Path) -> None:
        """First import should import files successfully."""
        _setup_date_files(tmp_path, with_decisions=False)
        results = migrate_all_dates(root=str(tmp_path), date_list=["2026-07-03"], dry_run=False)
        assert len(results) == 1
        r = results[0]
        assert r["date"] == "2026-07-03"
        assert r["raw_items"] > 0

    def test_second_import_skips(self, tmp_path: Path) -> None:
        """Second import should skip already-imported dates."""
        _setup_date_files(tmp_path, with_decisions=False)
        migrate_all_dates(root=str(tmp_path), date_list=["2026-07-03"], dry_run=False)
        results = migrate_all_dates(root=str(tmp_path), date_list=["2026-07-03"], dry_run=False)
        assert len(results) == 1
        assert results[0].get("skipped") is True

    def test_new_file_after_initial_import_is_imported(self, tmp_path: Path) -> None:
        _setup_date_files(tmp_path, with_decisions=False)
        migrate_all_dates(root=tmp_path, date_list=["2026-07-03"])
        _setup_date_files(tmp_path, with_decisions=True)

        results = migrate_all_dates(root=tmp_path, date_list=["2026-07-03"])

        assert results[0]["errors"] == []
        assert results[0]["decisions"] == 1

    def test_imported_data_accessible_via_repo(self, tmp_path: Path) -> None:
        """After import, data should be accessible via the repository."""
        _setup_date_files(tmp_path, with_decisions=False)
        repo = _run_import_and_get_repo(tmp_path, ["2026-07-03"])
        try:
            # Check that items exist
            items = repo.list_news_items_by_source("src-test")
            assert len(items) >= 1
            assert items[0].title == "Test Article One"

            # Check daily integration exists
            di = repo.get_daily_integration("2026-07-03")
            assert di is not None
            assert di.status == "closed"

            # Check synthesis run exists
            run = repo.get_synthesis_run(di.id, di.version)
            assert run is not None
            assert run.status == "ready"
        finally:
            repo.close()

    def test_import_maps_candidate_ids_to_news_items(self, tmp_path: Path) -> None:
        _setup_date_files(tmp_path, with_decisions=True)

        results = migrate_all_dates(
            root=tmp_path, date_list=["2026-07-03"], dry_run=False,
        )

        assert results[0]["errors"] == []
        assert results[0]["decisions"] == 1
        repo = SQLiteNewsRepository(tmp_path / "news_store.db")
        repo.initialize()
        integration = repo.get_daily_integration("2026-07-03")
        assert integration is not None
        assert repo.get_integration_item_count(integration.id) == 1

    def test_changed_legacy_file_is_rejected(self, tmp_path: Path) -> None:
        _setup_date_files(tmp_path, with_decisions=False)
        migrate_all_dates(root=tmp_path, date_list=["2026-07-03"])
        paths = date_paths("2026-07-03", tmp_path)
        raw = paths.raw_json.read_text(encoding="utf-8")
        paths.raw_json.write_text(raw + "\n", encoding="utf-8")

        with pytest.raises(NewsRepositoryError, match="已变更"):
            migrate_all_dates(root=tmp_path, date_list=["2026-07-03"])

    def test_broken_date_rolls_back_all_imported_rows(self, tmp_path: Path) -> None:
        _setup_date_files(tmp_path, with_decisions=True)
        paths = date_paths("2026-07-03", tmp_path)
        paths.review_decisions_json.write_text("{broken", encoding="utf-8")

        results = migrate_all_dates(root=tmp_path, date_list=["2026-07-03"])

        assert results[0]["errors"]
        repo = SQLiteNewsRepository(tmp_path / "news_store.db")
        repo.initialize()
        assert repo.list_news_items_by_source("src-test") == []
        assert repo.get_daily_integration("2026-07-03") is None

    def test_multiple_dates_import(self, tmp_path: Path) -> None:
        """Multiple dates should import independently."""
        _setup_date_files(tmp_path, "2026-07-03", with_decisions=False)
        _setup_date_files(tmp_path, "2026-07-04", with_decisions=False)
        results = migrate_all_dates(
            root=str(tmp_path),
            date_list=["2026-07-03", "2026-07-04"],
            dry_run=False,
        )
        assert len(results) == 2
        assert results[0]["date"] == "2026-07-03"
        assert results[1]["date"] == "2026-07-04"

    def test_import_without_data_graceful(self, tmp_path: Path) -> None:
        """Importing dates with no data should be handled gracefully."""
        results = migrate_all_dates(
            root=str(tmp_path),
            date_list=["2026-07-03"],
            dry_run=False,
        )
        assert len(results) == 1
        assert results[0]["date"] == "2026-07-03"

    def test_cli_command_registered(self) -> None:
        """The storage migrate-json command should exist in the CLI."""
        from news_from_ai import cli

        # Just verify the module can be imported and has the function
        assert hasattr(cli, "handle_storage")
