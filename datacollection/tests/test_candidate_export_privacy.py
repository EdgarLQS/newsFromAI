from __future__ import annotations

import json
from pathlib import Path

import pytest

from news_from_ai import dispatch
from news_from_ai.features.candidates import CandidateExportError, build_candidate_export
from news_from_ai.storage.paths import date_paths


DATE = "2026-07-11"


def _write_candidate(root: Path, *, excerpt: str, url: str = "https://example.com/news") -> None:
    paths = date_paths(DATE, root)
    paths.ensure_data_dir()
    payload = {
        "date": DATE,
        "generated_at": "2026-07-11T12:00:00Z",
        "stats": {"total": 1},
        "categories": {
            "news": {
                "name": "News",
                "description": "",
                "order": 1,
                "items": [
                    {
                        "id": "candidate-private",
                        "cluster_id": "cluster-private",
                        "category": "news",
                        "title": "Privacy test",
                        "summary": "Source summary",
                        "source_id": "source",
                        "source_name": "Source",
                        "source_type": "rss",
                        "source_tier": "primary",
                        "url": url,
                        "published_at": "2026-07-11T08:00:00Z",
                        "first_seen": "2026-07-11T08:05:00Z",
                        "repeat_count": 1,
                        "multi_sources": ["source"],
                        "event_status": "new",
                        "freshness_status": "fresh",
                        "score": 1,
                        "score_breakdown": {"content_quality": 1},
                        "priority_label": "normal",
                        "lang": "en",
                        "translation_status": "pending",
                        "tags": [],
                        "authors": [],
                        "has_materials": True,
                        "content_excerpt": excerpt,
                        "external_links": [],
                        "image_candidates": [],
                    }
                ],
            }
        },
    }
    paths.candidate_json.write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.parametrize(
    "sensitive_text",
    [
        "Local file: /Users/edgar/private/.env",
        "API_KEY=super-secret-value",
        "Windows file: C:\\Users\\edgar\\private\\settings.json",
    ],
)
def test_safe_export_blocks_sensitive_content(tmp_path: Path, sensitive_text: str) -> None:
    _write_candidate(tmp_path, excerpt=sensitive_text)

    with pytest.raises(CandidateExportError) as exc_info:
        build_candidate_export(date_paths(DATE, tmp_path))

    assert all(issue["field"] == "privacy" for issue in exc_info.value.issues)
    assert sensitive_text not in str(exc_info.value)


def test_safe_export_blocks_sensitive_url_query(tmp_path: Path) -> None:
    _write_candidate(
        tmp_path,
        excerpt="Safe excerpt",
        url="https://example.com/news?access_token=secret-value",
    )

    with pytest.raises(CandidateExportError) as exc_info:
        build_candidate_export(date_paths(DATE, tmp_path))

    assert any(issue["field"] == "privacy" for issue in exc_info.value.issues)


def test_cli_does_not_write_output_when_privacy_gate_fails(tmp_path: Path) -> None:
    _write_candidate(tmp_path, excerpt="Cookie=session-secret-value")
    output = tmp_path / "candidate-export.json"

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

    assert exit_code == 1
    assert not output.exists()


def test_dispatch_does_not_treat_global_option_value_as_command(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: list[str] = []

    def fake_legacy_main(args: list[str]) -> int:
        received.extend(args)
        return 0

    monkeypatch.setattr(dispatch, "legacy_main", fake_legacy_main)

    args = ["--config", "candidates", "doctor"]
    assert dispatch.main(args) == 0
    assert received == args
