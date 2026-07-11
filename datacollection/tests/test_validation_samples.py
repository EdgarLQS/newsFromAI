from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.dispatch import main as dispatch_main
from news_from_ai.features.validation import build_sample_matrix, render_sample_matrix_markdown
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import NewsItem
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import date_paths


def _candidate(
    business_date: str,
    index: int,
    *,
    source_type: str = "rss",
    source_id: str | None = None,
    repeat_count: int = 1,
    multi_sources: list[str] | None = None,
    with_content: bool = True,
) -> dict[str, object]:
    resolved_source_id = source_id or f"source-{business_date}-{index}"
    return {
        "id": f"candidate-{business_date}-{index}",
        "cluster_id": f"cluster-{business_date}-{index}",
        "category": "ai",
        "title": f"AI news {business_date} #{index}",
        "summary": f"Original summary for {business_date} item {index}.",
        "source_id": resolved_source_id,
        "source_name": "Hacker News" if source_type == "hn" else "Example Source",
        "source_type": source_type,
        "source_tier": "primary",
        "url": f"https://example.com/{business_date}/{index}",
        "published_at": f"{business_date}T08:{index:02d}:00Z",
        "first_seen": f"{business_date}T09:{index:02d}:00Z",
        "repeat_count": repeat_count,
        "multi_sources": multi_sources or [resolved_source_id],
        "event_status": "new",
        "freshness_status": "fresh",
        "score": 80,
        "score_breakdown": {"content_quality": 5, "trend": 3, "interest": 4},
        "priority_label": "high",
        "lang": "en",
        "display_title": None,
        "display_summary": None,
        "translation_status": "pending",
        "tags": ["ai"],
        "authors": ["Example Author"],
        "has_materials": with_content,
        "content_excerpt": "Candidate excerpt" if with_content else None,
        "external_links": [f"https://example.com/{business_date}/{index}/paper"],
        "image_candidates": [],
    }


def _write_candidate_file(
    root: Path,
    business_date: str,
    items: list[dict[str, object]],
) -> None:
    paths = date_paths(business_date, root)
    paths.ensure_data_dir()
    payload = {
        "date": business_date,
        "generated_at": f"{business_date}T12:00:00Z",
        "stats": {"total": len(items)},
        "categories": {
            "ai": {
                "name": "AI",
                "description": "AI news",
                "order": 1,
                "items": items,
            }
        },
    }
    paths.candidate_json.write_text(json.dumps(payload), encoding="utf-8")


def _persist_items(
    root: Path,
    items: list[dict[str, object]],
    *,
    source_heat: float | None = None,
) -> None:
    db_dir = root / "dbstore"
    db_dir.mkdir(parents=True, exist_ok=True)
    repo = SQLiteNewsRepository(db_dir / "news_store.db")
    repo.initialize()
    try:
        for item in items:
            source_id = str(item["source_id"])
            title = str(item["title"])
            published_at = str(item["published_at"])
            url = str(item["url"])
            repo.add_news_item(NewsItem(
                dedup_key=make_dedup_key(source_id, title, published_at, url),
                source_id=source_id,
                source_name=str(item["source_name"]),
                source_type=str(item["source_type"]),
                source_tier="primary",
                lang="en",
                title=title,
                url=url,
                summary=str(item["summary"]),
                published_at=published_at,
                crawled_at=str(item["first_seen"]),
                observed_at=str(item["first_seen"]),
                authors=["Database Author"],
                tags=["ai", "validated"],
                content_text="Complete extracted article content.",
                external_links=list(item["external_links"]),
                source_heat=source_heat,
            ))
    finally:
        repo.close()


def _prepare_five_scenarios(root: Path) -> dict[str, str]:
    dates = {
        "normal": "2026-07-01",
        "high_hn": "2026-07-02",
        "duplicate": "2026-07-03",
        "sparse": "2026-07-04",
        "incomplete": "2026-07-05",
    }

    normal = [_candidate(dates["normal"], index) for index in range(6)]
    _write_candidate_file(root, dates["normal"], normal)
    _persist_items(root, normal)

    high_hn = [
        _candidate(
            dates["high_hn"],
            index,
            source_type="hn" if index == 0 else "rss",
            source_id="hacker-news-api" if index == 0 else None,
        )
        for index in range(6)
    ]
    _write_candidate_file(root, dates["high_hn"], high_hn)
    _persist_items(root, high_hn, source_heat=500)

    duplicate = [
        _candidate(
            dates["duplicate"],
            index,
            repeat_count=3 if index < 4 else 1,
            multi_sources=["source-a", "source-b"] if index < 4 else None,
        )
        for index in range(6)
    ]
    _write_candidate_file(root, dates["duplicate"], duplicate)
    _persist_items(root, duplicate)

    sparse = [_candidate(dates["sparse"], index) for index in range(2)]
    _write_candidate_file(root, dates["sparse"], sparse)
    _persist_items(root, sparse)

    incomplete = [
        _candidate(dates["incomplete"], index, with_content=False)
        for index in range(6)
    ]
    _write_candidate_file(root, dates["incomplete"], incomplete)
    return dates


def test_build_sample_matrix_recommends_five_distinct_scenarios(tmp_path: Path) -> None:
    expected = _prepare_five_scenarios(tmp_path)

    matrix = build_sample_matrix(tmp_path)
    recommendations = {item.scenario: item for item in matrix.recommendations}

    assert matrix.dates_scanned == 5
    assert matrix.usable_dates == 5
    assert not matrix.skipped
    assert recommendations["normal"].metrics is not None
    assert recommendations["normal"].metrics.date == expected["normal"]
    assert recommendations["high_hn"].metrics is not None
    assert recommendations["high_hn"].metrics.date == expected["high_hn"]
    assert recommendations["duplicate"].metrics is not None
    assert recommendations["duplicate"].metrics.date == expected["duplicate"]
    assert recommendations["sparse"].metrics is not None
    assert recommendations["sparse"].metrics.date == expected["sparse"]
    assert recommendations["incomplete"].metrics is not None
    assert recommendations["incomplete"].metrics.date == expected["incomplete"]

    chosen_dates = {
        item.metrics.date
        for item in matrix.recommendations
        if item.metrics is not None
    }
    assert len(chosen_dates) == 5


def test_empty_history_returns_unavailable_recommendations(tmp_path: Path) -> None:
    matrix = build_sample_matrix(tmp_path)

    assert matrix.dates_scanned == 0
    assert matrix.usable_dates == 0
    assert all(item.status == "unavailable" for item in matrix.recommendations)


def test_invalid_candidate_file_is_skipped_without_exposing_path(tmp_path: Path) -> None:
    paths = date_paths("2026-07-06", tmp_path)
    paths.ensure_data_dir()
    paths.candidate_json.write_text("{invalid", encoding="utf-8")

    matrix = build_sample_matrix(tmp_path)
    serialized = json.dumps(matrix.to_dict(), ensure_ascii=False)

    assert matrix.dates_scanned == 1
    assert matrix.usable_dates == 0
    assert matrix.skipped[0]["reason"] == "candidate_file_invalid"
    assert str(tmp_path) not in serialized


def test_markdown_contains_review_checklist_without_absolute_root(tmp_path: Path) -> None:
    _prepare_five_scenarios(tmp_path)

    markdown = render_sample_matrix_markdown(build_sample_matrix(tmp_path))

    assert "# ChatGPT 历史样本验证矩阵" in markdown
    assert "高热度 Hacker News 日" in markdown
    assert "导出候选 JSON" in markdown
    assert str(tmp_path) not in markdown


def test_validation_samples_cli_writes_markdown(tmp_path: Path) -> None:
    _prepare_five_scenarios(tmp_path)
    output_path = tmp_path / "sample-matrix.md"

    exit_code = dispatch_main([
        "--root",
        str(tmp_path),
        "validation",
        "samples",
        "--format",
        "markdown",
        "--output",
        str(output_path),
    ])

    assert exit_code == 0
    assert output_path.is_file()
    assert "正常完整日" in output_path.read_text(encoding="utf-8")
