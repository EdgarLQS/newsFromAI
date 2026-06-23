from __future__ import annotations

from unittest.mock import Mock

from news_from_ai.cli import main
from news_from_ai.models.raw import RawItem


def test_render_output_accepts_downloaded_selected_path(fixture_dir, tmp_path) -> None:
    selected = fixture_dir / "selected_sample.json"
    exit_code = main(
        [
            "--root",
            str(tmp_path),
            "render-output",
            "--date",
            "2026-06-23",
            "--selected",
            str(selected),
        ]
    )
    assert exit_code == 0
    assert (tmp_path / "output" / "2026-06-23" / "ppt.html").exists()
    assert (tmp_path / "output" / "2026-06-23" / "script.md").exists()


def test_daily_auto_generates_full_output(monkeypatch, tmp_path) -> None:
    def fake_collect_rss(config, runtime_db):  # noqa: ANN001
        return [
            RawItem(
                source_id="techcrunch-ai",
                source_name="TechCrunch AI",
                source_type="rss",
                source_tier="core",
                title="OpenAI launches GPT-5",
                summary="OpenAI announced a new model.",
                url="https://example.com/openai-gpt5",
                published_at="2026-06-23T08:00:00Z",
                crawled_at="2026-06-23T10:00:00Z",
                lang="en",
            )
        ]

    monkeypatch.setattr("news_from_ai.cli.collect_rss", fake_collect_rss)

    exit_code = main(
        [
            "--root",
            str(tmp_path),
            "daily",
            "--date",
            "2026-06-23",
            "--mode",
            "auto",
            "--count",
            "8",
        ]
    )

    assert exit_code == 0
    assert (tmp_path / "output" / "2026-06-23" / "selected.json").exists()
    assert (tmp_path / "output" / "2026-06-23" / "ppt.html").exists()
    assert (tmp_path / "output" / "2026-06-23" / "script.md").exists()


def test_schedule_status_is_safe_when_not_installed(monkeypatch, tmp_path, capsys) -> None:
    """Test that schedule status doesn't call real scheduler when task is not installed."""
    # Mock the scheduler backend to avoid calling real schtasks/launchctl
    mock_backend = Mock()
    mock_backend.status.return_value = "未安装: \\NewsFromAI Daily"
    monkeypatch.setattr("news_from_ai.cli.get_scheduler_backend", lambda: mock_backend)

    exit_code = main(["--root", str(tmp_path), "schedule", "status"])

    assert exit_code == 0
    output = capsys.readouterr().out
    assert "未安装" in output
    mock_backend.status.assert_called_once()
