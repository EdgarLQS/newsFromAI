from __future__ import annotations

from unittest.mock import Mock

from news_from_ai.cli import handle_mcp, main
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
    class FakeRssAdapter:
        source_type = "rss"

        @staticmethod
        def collect(config, runtime_db):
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

    class FakeApiAdapter:
        @staticmethod
        def collect(config, runtime_db):
            return []

    import news_from_ai.acquisition.adapter as adapter_mod

    original_rss = adapter_mod._adapters.get("rss")
    original_api = adapter_mod._adapters.get("api")
    try:
        adapter_mod._adapters["rss"] = FakeRssAdapter
        if "api" in adapter_mod._adapters:
            adapter_mod._adapters["api"] = FakeApiAdapter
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
    finally:
        if original_rss:
            adapter_mod._adapters["rss"] = original_rss
        if original_api:
            adapter_mod._adapters["api"] = original_api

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


def test_handle_mcp_uses_configured_root_without_stdout(monkeypatch, tmp_path, capsys) -> None:
    called: dict[str, str] = {}

    def fake_run_mcp_server(*, root: str) -> None:
        called["root"] = root

    monkeypatch.setattr("news_from_ai.mcp.server.run_mcp_server", fake_run_mcp_server)

    handle_mcp({"_config_path": str(tmp_path / "config.yaml")}, root=str(tmp_path))

    captured = capsys.readouterr()
    assert captured.out == ""
    assert called["root"] == str(tmp_path)


# --- v0.5.1: sources validate CLI 测试 ---


def test_sources_validate_url(capsys, monkeypatch) -> None:
    """sources validate --url 验证单个 feed。"""
    from news_from_ai.acquisition.feed_validator import FeedValidationResult

    monkeypatch.setattr(
        "news_from_ai.acquisition.feed_validator.validate_feed",
        lambda url, timeout=30: FeedValidationResult(
            url=url,
            accessible=True,
            bozo=False,
            bozo_exception=None,
            entry_count=5,
            sample_entry={"has_title": True, "has_link": True, "has_date": True},
        ),
    )
    exit_code = main(["sources", "validate", "--url", "https://example.com/feed.xml"])
    assert exit_code == 0
    output = capsys.readouterr().out
    assert "✅" in output
    assert "https://example.com/feed.xml" in output


def test_sources_validate_all(capsys, monkeypatch) -> None:
    """sources validate --all 验证所有启用 RSS。"""
    from news_from_ai.acquisition.feed_validator import FeedValidationResult

    def fake_validate_feeds(config, timeout=30):  # noqa: ANN001
        return [
            (
                {"id": "test-feed", "name": "Test", "url": "https://example.com/feed"},
                FeedValidationResult(
                    url="https://example.com/feed",
                    accessible=True,
                    bozo=False,
                    bozo_exception=None,
                    entry_count=3,
                    sample_entry={"has_title": True, "has_link": True, "has_date": True},
                ),
            )
        ]

    monkeypatch.setattr(
        "news_from_ai.acquisition.feed_validator.validate_feeds_from_config",
        fake_validate_feeds,
    )
    exit_code = main(["sources", "validate", "--all"])
    assert exit_code == 0
    output = capsys.readouterr().out
    assert "验证通过" in output


def test_sources_validate_no_args_defaults_to_all(capsys, monkeypatch) -> None:
    """无参数默认验证所有启用 RSS（等价于 --all）。"""
    from news_from_ai.acquisition.feed_validator import FeedValidationResult

    def fake_validate_feeds(config, timeout=30):  # noqa: ANN001
        return [
            (
                {"id": "test-feed", "name": "Test", "url": "https://example.com/feed"},
                FeedValidationResult(
                    url="https://example.com/feed",
                    accessible=True,
                    bozo=False,
                    bozo_exception=None,
                    entry_count=3,
                    sample_entry={"has_title": True, "has_link": True, "has_date": True},
                ),
            )
        ]

    monkeypatch.setattr(
        "news_from_ai.acquisition.feed_validator.validate_feeds_from_config",
        fake_validate_feeds,
    )
    exit_code = main(["sources", "validate"])
    assert exit_code == 0
    output = capsys.readouterr().out
    assert "验证通过" in output


def test_sources_validate_returns_nonzero_on_failure(capsys, monkeypatch) -> None:
    """验证失败时返回退出码 1。"""
    from news_from_ai.acquisition.feed_validator import FeedValidationResult

    def fake_validate_feeds(config, timeout=30):  # noqa: ANN001
        return [
            (
                {"id": "bad-feed", "name": "Bad", "url": "https://invalid.example.com/feed"},
                FeedValidationResult(
                    url="https://invalid.example.com/feed",
                    accessible=False,
                    bozo=False,
                    bozo_exception=None,
                    entry_count=0,
                    sample_entry=None,
                    error="Connection refused",
                ),
            )
        ]

    monkeypatch.setattr(
        "news_from_ai.acquisition.feed_validator.validate_feeds_from_config",
        fake_validate_feeds,
    )
    exit_code = main(["sources", "validate"])
    assert exit_code == 1
    output = capsys.readouterr().out
    assert "验证失败" in output
