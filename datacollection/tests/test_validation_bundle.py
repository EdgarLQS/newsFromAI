from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.dispatch import main as dispatch_main
from news_from_ai.storage.paths import date_paths

DATE = "2026-07-10"


def _write_hn_candidate(root: Path) -> None:
    paths = date_paths(DATE, root)
    paths.ensure_data_dir()
    payload = {
        "date": DATE,
        "generated_at": f"{DATE}T12:00:00Z",
        "stats": {"total": 1},
        "categories": {
            "ai": {
                "name": "AI",
                "description": "AI news",
                "order": 1,
                "items": [{
                    "id": "candidate-hn-1",
                    "cluster_id": "cluster-hn-1",
                    "category": "ai",
                    "title": "Show HN: Example AI tool",
                    "summary": "An original source summary for the example item.",
                    "source_id": "hacker-news-api",
                    "source_name": "Hacker News",
                    "source_type": "hn",
                    "source_tier": "secondary",
                    "url": "https://example.com/show-hn-tool",
                    "published_at": f"{DATE}T08:00:00Z",
                    "first_seen": f"{DATE}T08:05:00Z",
                    "repeat_count": 1,
                    "multi_sources": ["hacker-news-api"],
                    "event_status": "new",
                    "freshness_status": "fresh",
                    "score": 70,
                    "score_breakdown": {
                        "content_quality": 4,
                        "trend": 4,
                        "interest": 3,
                    },
                    "priority_label": "medium",
                    "lang": "en",
                    "display_title": None,
                    "display_summary": None,
                    "translation_status": "pending",
                    "tags": ["open-source"],
                    "authors": ["example-user"],
                    "has_materials": True,
                    "content_excerpt": "Example extracted article content.",
                    "external_links": ["https://github.com/example/tool"],
                    "image_candidates": [],
                }],
            }
        },
    }
    paths.candidate_json.write_text(json.dumps(payload), encoding="utf-8")


def test_validation_prepare_writes_reused_scenario_files(tmp_path: Path) -> None:
    _write_hn_candidate(tmp_path)
    output_dir = tmp_path / "validation-output"

    exit_code = dispatch_main([
        "--root",
        str(tmp_path),
        "validation",
        "prepare",
        "--output-dir",
        str(output_dir),
    ])

    assert exit_code == 0
    manifest_path = output_dir / "validation-manifest.json"
    assert manifest_path.is_file()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    samples = manifest["samples"]
    assert {sample["scenario"] for sample in samples} == {
        "high_hn",
        "sparse",
        "incomplete",
    }
    assert {sample["date"] for sample in samples} == {DATE}
    for sample in samples:
        assert (output_dir / sample["candidateFile"]).is_file()
        assert sample["resultFile"] == f"{sample['scenario']}-{DATE}.validation.json"
        assert not (output_dir / sample["resultFile"]).exists()
    assert (output_dir / "sample-matrix.json").is_file()
    assert (output_dir / "sample-matrix.md").is_file()
    assert str(tmp_path) not in json.dumps(manifest, ensure_ascii=False)
