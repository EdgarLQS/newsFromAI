"""Tests for render-audio CLI command."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from news_from_ai.cli import main
from news_from_ai.storage.paths import date_paths

_MINIMAL_CONFIG = """
acquisition:
  rss:
    enabled: true
    feeds:
      - id: test
        name: Test
        type: rss
        tier: core
        enabled: true
        url: https://example.com/feed
        lang: en
curation:
  categories:
    - id: llm
      name: LLM
      keywords: ["LLM"]
tts:
  enabled: true
  base_url: https://api.siliconflow.cn/v1
  model: FunAudioLLM/CosyVoice2-0.5B
  voice: alex
  timeout: 60
  max_retries: 2
"""


def test_render_audio_dry_run_no_script_parts(
    tmp_path: Path, capsys: pytest.CaptureFixture
) -> None:
    """--dry-run with missing script_parts.json should report error."""
    config_path = tmp_path / "config.yaml"
    config_path.write_text(_MINIMAL_CONFIG, encoding="utf-8")

    result = main([
        "--config", str(config_path),
        "--root", str(tmp_path),
        "render-audio",
        "--date", "2026-06-24",
        "--dry-run",
    ])

    assert result == 1
    captured = capsys.readouterr()
    assert "script_parts.json" in captured.out


def test_render_audio_dry_run_success(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    """--dry-run with valid script_parts.json should report segment count."""
    config_path = tmp_path / "config.yaml"
    config_path.write_text(_MINIMAL_CONFIG, encoding="utf-8")

    # Create script_parts.json
    paths = date_paths("2026-06-24", tmp_path)
    paths.ensure_output_dir()
    parts = [
        {"slide": 1, "title": "开场", "text": "大家好", "est_s": 10},
        {"slide": 2, "title": "新闻", "text": "最新消息", "est_s": 15},
    ]
    paths.script_parts_json.write_text(
        json.dumps(parts, ensure_ascii=False), encoding="utf-8"
    )

    with patch.dict("os.environ", {"NEWS_FROM_AI_TTS_API_KEY": "test-key"}):
        result = main([
            "--config", str(config_path),
            "--root", str(tmp_path),
            "render-audio",
            "--date", "2026-06-24",
            "--dry-run",
        ])

    assert result == 0
    captured = capsys.readouterr()
    assert "2" in captured.out  # 2 segments
