from __future__ import annotations

import json
from pathlib import Path

import pytest

from news_from_ai import dispatch
from news_from_ai.features.candidates.export import (
    CandidateExportError,
    build_candidate_export,
)
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import NewsItem
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths


DATE = "2026-07-11"


def _candidate_item(**overrides: object) -> dict[str, object]:
    item: dict[str, object] = {
        "id": "candidate-1",
        "cluster_id": "cluster-1",
        "category": "models",
        "title": "Original model announcement",
        "summary": "Original source summary.",
        "source_id": "official-source",
        "source_name": "Official Source",
        "source_type": "rss",
        "source_tier": "primary",
        "url": "https://example.com/model?utm_source=test",
        "published_at": "2026-07-11T08:00:00Z",
        "first_seen": "2026-07-11T08:05:00Z",
        "repeat_count": 1,
        "multi_sources": ["official-source"],
        "event_status": "new",
        "freshness_status": "fresh",
        "score": 99,
        "score_breakdown": {"content_quality": 5, "trend": 5, "interest": 5},
        "priority_label": "high",
        "lang": "en",
        "display_title": "不应导出的中文标题",
        "display_summary": "不应导出的中文摘要",
        "translation_status": "success",
        "tags": ["model"],
        "authors": ["Candidate Author"],
        "has_materials": True,
        "content_excerpt": "Candidate excerpt",
        "external_links": ["https://example.com/paper"],
        "image_candidates": [{"url": "https://example.com/image.png", "type": "og:image"}],
    }
    item.update(overrides)
    return item


def _write_candidate_file(root: Path, items: list[dict[str, object]]) -> None:
    paths = date_paths(DATE, root)
    paths.ensure_data_dir()
    payload = {
        "date": DATE,
        "generated_at": "2026-07-11T12:00:00Z",
        "stats": {"total": len(items)},
        "categories": {
            "models": {
                "name": "Models",
                "description": "Model news",
                "order": 1,
                "items": items,
            }
        },
    }
    paths.candidate_json.write_text(json.dumps(payload), encoding="utf-8")


def _write_news_store(root: Path, *, metadata: dict[str, object] | None = None) -> NewsItem:
    db_dir = root / "dbstore"
    db_dir.mkdir(parents=True, exist_ok=True)
    repo = SQLiteNewsRepository(db_dir / "news_store.db")
    repo.initialize()
    item = repo.add_news_item(NewsItem(
        dedup_key=make_dedup_key(
            "official-source",
            "Original model announcement",
            "2026-07-11T08:00:00Z",
            "https://example.com/model?utm_source=test",
        ),
        source_id="official-source",
        source_name="Official Source DB",
        source_type="rss",
        source_tier="primary",
        lang="en",
        title="Original model announcement",
        url="https://example.com/model?utm_source=test",
        summary="Database source summary.",
        published_at="2026-07-11T08:00:00Z",
        crawled_at="2026-07-11T08:04:00Z",
        observed_at="2026-07-11T08:05:00Z",
        authors=["Database Author"],
        tags=["model", "official"],
        content_text="A" * 7000,
        external_links=[
            "https://example.com/paper",
            "https://github.com/example/model",
        ],
        source_heat=123.5,
        metadata=metadata or {"comments": 42, "api_key": "must-not-leak"},
    ))
    repo.close()
    return item


def test_export_uses_database_facts_and_excludes_derived_fields(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path, [_candidate_item()])
    db_item = _write_news_store(tmp_path)

    result = build_candidate_export(date_paths(DATE, tmp_path))

    assert result.warnings == ()
    assert result.payload["schemaVersion"] == "1.0"
    assert result.payload["date"] == DATE
    exported = result.payload["candidates"][0]
    assert exported["id"] == db_item.id
    assert exported["title"] == "Original model announcement"
    assert exported["source"] == "Official Source DB"
    assert exported["summaryOriginal"] == "Database source summary."
    assert exported["authors"] == ["Database Author"]
    assert exported["sourceHeat"] == 123.5
    assert exported["comments"] == 42
    assert exported["duplicateGroupId"] == "cluster-1"
    assert len(exported["contentExcerpt"]) == 6000
    assert exported["evidence"][0]["url"].startswith("https://example.com/model")
    assert "display_title" not in exported
    assert "display_summary" not in exported
    assert "score" not in exported
    assert "api_key" not in json.dumps(result.payload)


def test_export_falls_back_to_candidate_file_without_creating_database(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path, [_candidate_item()])

    result = build_candidate_export(date_paths(DATE, tmp_path))

    exported = result.payload["candidates"][0]
    assert exported["id"] == "candidate-1"
    assert exported["source"] == "Official Source"
    assert exported["summaryOriginal"] == "Original source summary."
    assert result.warnings
    assert not (tmp_path / "dbstore" / "news_store.db").exists()


def test_export_rejects_duplicate_normalized_urls(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path, [
        _candidate_item(id="candidate-1"),
        _candidate_item(
            id="candidate-2",
            cluster_id="cluster-2",
            url="https://example.com/model",
        ),
    ])

    with pytest.raises(CandidateExportError) as exc_info:
        build_candidate_export(date_paths(DATE, tmp_path))

    assert any(issue["field"] == "url" for issue in exc_info.value.issues)


def test_export_rejects_non_http_url(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path, [_candidate_item(url="file:///tmp/private-news.html")])

    with pytest.raises(CandidateExportError) as exc_info:
        build_candidate_export(date_paths(DATE, tmp_path))

    assert any(issue["field"] == "url" for issue in exc_info.value.issues)
    assert "/tmp/private-news.html" not in str(exc_info.value)


def test_export_rejects_candidate_date_mismatch(tmp_path: Path) -> None:
    paths = date_paths(DATE, tmp_path)
    paths.ensure_data_dir()
    payload = {
        "date": "2026-07-10",
        "generated_at": "2026-07-11T12:00:00Z",
        "stats": {"total": 1},
        "categories": {
            "models": {
                "name": "Models",
                "description": "Model news",
                "order": 1,
                "items": [_candidate_item()],
            }
        },
    }
    paths.candidate_json.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(CandidateExportError) as exc_info:
        build_candidate_export(paths)

    assert any(issue["field"] == "date" for issue in exc_info.value.issues)


def test_candidate_command_writes_json_file(tmp_path: Path) -> None:
    _write_candidate_file(tmp_path, [_candidate_item()])
    output = tmp_path / "exports" / "candidates.json"

    exit_code = dispatch.main([
        "--root",
        str(tmp_path),
        "candidates",
        "export",
        "--date",
        DATE,
        "--output",
        str(output),
    ])

    assert exit_code == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["schemaVersion"] == "1.0"
    assert payload["candidates"][0]["id"] == "candidate-1"


def test_dispatch_forwards_existing_commands_unchanged(monkeypatch: pytest.MonkeyPatch) -> None:
    received: list[str] = []

    def fake_legacy_main(args: list[str]) -> int:
        received.extend(args)
        return 7

    monkeypatch.setattr(dispatch, "legacy_main", fake_legacy_main)

    assert dispatch.main(["doctor"]) == 7
    assert received == ["doctor"]
