from __future__ import annotations

import json
from pathlib import Path

import pytest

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
        "API_KEY=os.environ[actual-secret-value",
        'API_KEY=os.environ["TOKEN"]-actual-secret-value',
        'API_KEY=os.environ["TOKEN"] actual-secret-value',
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


def test_safe_export_allows_environment_variable_reference(tmp_path: Path) -> None:
    _write_candidate(
        tmp_path,
        excerpt='client = OpenAI(api_key=os.environ["AWS_BEARER_TOKEN_BEDROCK"])',
    )

    exported = build_candidate_export(date_paths(DATE, tmp_path))

    assert exported.payload["candidates"][0]["contentExcerpt"].startswith("client = OpenAI")


def test_safe_export_allows_code_snippet_with_dummy_key(tmp_path: Path) -> None:
    """api_key=\"sagemaker\" is a dummy sentinel value, not a real secret."""
    _write_candidate(
        tmp_path,
        excerpt=(
            'client = OpenAI(\n'
            '    base_url="https://sagemaker.ai/endpoints/my-endpoint/openai/v1",\n'
            '    api_key="sagemaker",\n'
            '    http_client=httpx.AsyncClient(auth=SageMakerTokenAuth()),\n'
            ')'
        ),
    )

    exported = build_candidate_export(date_paths(DATE, tmp_path))
    assert "sagemaker" in exported.payload["candidates"][0]["contentExcerpt"]
