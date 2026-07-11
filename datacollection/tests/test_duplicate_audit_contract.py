from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.features.candidates import build_candidate_export
from news_from_ai.features.validation.samples import (
    build_sample_matrix,
    render_sample_matrix_markdown,
)
from news_from_ai.storage.paths import date_paths

DATE = "2026-07-11"


def _candidate_item() -> dict[str, object]:
    return {
        "id": "candidate-1",
        "cluster_id": "cluster-1",
        "category": "models",
        "title": "Example model announcement",
        "summary": "Original summary.",
        "source_id": "source-a",
        "source_name": "Source A",
        "source_type": "rss",
        "source_tier": "primary",
        "url": "https://example.com/model",
        "published_at": "2026-07-11T08:00:00Z",
        "first_seen": "2026-07-11T08:05:00Z",
        "repeat_count": 3,
        "multi_sources": ["source-b", "source-a", "source-b", " "],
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
        "authors": [],
        "has_materials": False,
        "content_excerpt": None,
        "external_links": [],
        "image_candidates": [],
    }


def test_candidate_export_exposes_ordered_unique_multi_sources(tmp_path: Path) -> None:
    paths = date_paths(DATE, tmp_path)
    paths.ensure_data_dir()
    paths.candidate_json.write_text(
        json.dumps(
            {
                "date": DATE,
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
        ),
        encoding="utf-8",
    )

    result = build_candidate_export(paths)

    assert result.payload["candidates"][0]["multiSources"] == [
        "source-b",
        "source-a",
    ]


def test_unavailable_markdown_is_blocked_without_execution_checklist(
    tmp_path: Path,
) -> None:
    markdown = render_sample_matrix_markdown(build_sample_matrix(tmp_path))

    assert "### 正常完整日 — 未推荐" in markdown
    assert "> 阻断：" in markdown
    assert "该场景未生成候选文件，也不进入日报或 PPT 验收。" in markdown
    assert "导出候选 JSON" not in markdown
