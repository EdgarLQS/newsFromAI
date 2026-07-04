from __future__ import annotations

from news_from_ai.curation.auto_select import auto_select
from news_from_ai.storage.json_io import read_json, write_json


def test_auto_select_picks_top_items_in_stable_order(fixture_dir) -> None:
    candidate = read_json(fixture_dir / "candidate_sample.json")
    candidate["categories"]["industry"]["items"] = [
        _item(
            item_id="industry-001",
            score=9,
            priority="medium",
            event="new_event",
            published_at="2026-06-23T07:00:00Z",
        ),
        _item(
            item_id="industry-002",
            score=9,
            priority="high",
            event="ongoing_update",
            published_at="2026-06-23T06:00:00Z",
        ),
    ]

    selected = auto_select(candidate, count=2)

    assert [item.id for item in selected.items] == ["industry-002", "industry-001"]
    assert selected.date == "2026-06-23"
    assert selected.selected_at.endswith("Z")


def test_auto_select_uses_available_items_when_candidate_count_is_lower(fixture_dir) -> None:
    candidate = read_json(fixture_dir / "candidate_sample.json")

    selected = auto_select(candidate, count=8)

    assert len(selected.items) == 1


def test_cli_auto_select_writes_selected_json(fixture_dir, tmp_path) -> None:
    candidate_dir = tmp_path / "data" / "2026-06-23"
    candidate_dir.mkdir(parents=True)
    write_json(candidate_dir / "candidate.json", read_json(fixture_dir / "candidate_sample.json"))

    from news_from_ai.cli import main

    exit_code = main(
        [
            "--root",
            str(tmp_path),
            "auto-select",
            "--date",
            "2026-06-23",
            "--count",
            "8",
        ]
    )

    selected = read_json(tmp_path / "output" / "2026-06-23" / "selected.json")
    assert exit_code == 0
    assert selected["date"] == "2026-06-23"
    assert len(selected["items"]) == 1


def _item(
    item_id: str,
    score: int,
    priority: str,
    event: str,
    published_at: str,
) -> dict[str, object]:
    return {
        "id": item_id,
        "cluster_id": f"cluster-{item_id}",
        "category": "industry",
        "title": f"News {item_id}",
        "summary": "Summary",
        "source_id": "source",
        "source_name": "Source",
        "source_type": "rss",
        "source_tier": "core",
        "url": f"https://example.com/{item_id}",
        "published_at": published_at,
        "first_seen": "2026-06-23",
        "repeat_count": 1,
        "multi_sources": ["source"],
        "event_status": event,
        "freshness_status": "fresh",
        "score": score,
        "score_breakdown": {"tier": 2, "event": 3, "multi_source": 0, "freshness": 1},
        "priority_label": priority,
    }
