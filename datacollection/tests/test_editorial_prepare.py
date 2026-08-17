from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from news_from_ai.dispatch import main
from news_from_ai.storage.paths import date_paths


class _Response:
    def __init__(self, body: str, content_type: str) -> None:
        self.content = body.encode()
        self.headers = {"content-type": content_type}
        self._body = body

    def raise_for_status(self) -> None:
        return None

    def iter_content(self, **_: Any) -> list[str]:
        return [self._body]


def _write_candidate_fixture(root: Path, business_date: str) -> None:
    paths = date_paths(business_date, root)
    paths.ensure_data_dir()
    paths.candidate_json.write_text(
        json.dumps(
            {
                "date": business_date,
                "generated_at": f"{business_date}T08:00:00Z",
                "stats": {"selected_pool": 1},
                "categories": {
                    "llm": {
                        "name": "大模型新发布",
                        "description": "官方模型更新",
                        "order": 1,
                        "items": [
                            {
                                "id": "item-1",
                                "cluster_id": "cluster-1",
                                "category": "llm",
                                "title": "Example model update",
                                "summary": "A documented capability changed.",
                                "url": "https://example.com/official-update",
                                "source_id": "example-official",
                                "source_name": "Example Official",
                                "source_type": "rss",
                                "source_tier": "primary",
                                "lang": "en",
                                "published_at": f"{business_date}T06:00:00Z",
                                "score": 5,
                                "first_seen": f"{business_date}T06:05:00Z",
                                "freshness_status": "fresh",
                                "event_status": "new",
                                "repeat_count": 1,
                                "multi_sources": ["example-official"],
                                "score_breakdown": {"content_quality": 5},
                                "priority_label": "high",
                            }
                        ],
                    }
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _write_role_config(path: Path) -> None:
    roles = ["discovery", "benchmark", "research", "incident"]
    feeds = [
        {
            "id": role,
            "name": role.title(),
            "type": "rss",
            "tier": "temporary" if role == "incident" else "supplementary",
            "source_role": role,
            "enabled": True,
            "url": f"https://feed.example/{role}",
            "lang": "en",
        }
        for role in roles
    ]
    config = {
        "acquisition": {
            "rss": {
                "enabled": True,
                "freshness_filter": {"enabled": True, "max_age_days": 2},
                "feeds": feeds,
            },
            "api": {"enabled": False, "sources": []},
            "manual_watchlist": [],
        }
    }
    import yaml

    path.write_text(yaml.safe_dump(config, sort_keys=False), encoding="utf-8")


def _role_feed_response(url: str) -> _Response:
    role = url.rsplit("/", 1)[-1]
    feed = f"""<rss version="1.0"><channel><item>
      <title>{role} candidate</title>
      <link>https://item.example/{role}</link>
      <description>{role} source material.</description>
      <pubDate>Sun, 19 Jul 2026 06:00:00 GMT</pubDate>
    </item></channel></rss>"""
    return _Response(feed, "application/rss+xml")


def test_prepare_writes_json_and_markdown_editorial_pack(
    tmp_path: Path,
    capsys: Any,
) -> None:
    business_date = "2026-07-19"
    _write_candidate_fixture(tmp_path, business_date)
    editorial_root = tmp_path / "output" / "editorial"
    editorial_root.mkdir(parents=True)
    (editorial_root / "publication-ledger.csv").write_text(
        "date,event_id,title,platform,url,published_at\n"
        "2026-07-18,cluster-1,Earlier report,公众号,"
        "https://example.com/published,2026-07-18T09:00:00+08:00\n",
        encoding="utf-8",
    )

    result = main([
        "--root",
        str(tmp_path),
        "--config",
        str(Path(__file__).parents[1] / "config.yaml"),
        "prepare",
        "--date",
        business_date,
    ])

    output_dir = tmp_path / "output" / "editorial" / business_date
    payload = json.loads((output_dir / "candidates.json").read_text(encoding="utf-8"))
    markdown = (output_dir / "candidates.md").read_text(encoding="utf-8")

    assert result == 0
    stdout = capsys.readouterr().out
    assert str(tmp_path) not in stdout
    assert '\"outputDir\": \"output/editorial/2026-07-19\"' in stdout
    assert payload["date"] == business_date
    assert payload["candidates"][0]["url"] == "https://example.com/official-update"
    assert payload["candidates"][0]["publicationHistory"] == [{
        "date": "2026-07-18",
        "platform": "公众号",
        "url": "https://example.com/published",
        "publishedAt": "2026-07-18T09:00:00+08:00",
    }]
    assert "# 2026-07-19 AI 资讯候选" in markdown
    assert "Example model update" in markdown
    assert "https://example.com/official-update" in markdown
    assert "事件标识：cluster-1" in markdown
    assert "采集用途：primary" in markdown
    assert "核查要求：回到官方公告、产品文档或原始发布核查" in markdown
    assert "已发布：2026-07-18 · 公众号" in markdown
    assert "## 官方人工检查" in markdown
    assert "https://www.anthropic.com/news" in markdown
    assert "https://mistral.ai/news/" in markdown
    assert "https://learn.microsoft.com/en-us/azure/ai-foundry/whats-new" in markdown
    assert "https://lmarena.ai/leaderboard" in markdown
    assert "用途：benchmark" in markdown
    ledger = tmp_path / "output" / "editorial" / "publication-ledger.csv"
    feedback = tmp_path / "output" / "editorial" / "weekly-feedback.md"
    assert ledger.read_text(encoding="utf-8").startswith("date,event_id,title,platform,url,published_at")
    assert feedback.read_text(encoding="utf-8").startswith("# 每周反馈")


def test_prepare_exports_environment_variable_reference(
    tmp_path: Path,
) -> None:
    business_date = "2026-07-19"
    _write_candidate_fixture(tmp_path, business_date)
    paths = date_paths(business_date, tmp_path)
    candidate = json.loads(paths.candidate_json.read_text(encoding="utf-8"))
    candidate["categories"]["llm"]["items"][0]["content_excerpt"] = (
        'client = OpenAI(api_key=os.environ["AWS_BEARER_TOKEN_BEDROCK"])'
    )
    paths.candidate_json.write_text(json.dumps(candidate), encoding="utf-8")

    result = main([
        "--root",
        str(tmp_path),
        "--config",
        str(Path(__file__).parents[1] / "config.yaml"),
        "prepare",
        "--date",
        business_date,
    ])

    output = tmp_path / "output" / "editorial" / business_date / "candidates.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert result == 0
    assert payload["candidates"][0]["contentExcerpt"].startswith("client = OpenAI")


def test_prepare_collects_when_daily_candidate_does_not_exist(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    business_date = "2026-07-19"
    feed = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Official</title><item>
      <title>OpenAI launches model workflow update</title>
      <link>https://example.com/official-update</link>
      <description>A documented capability changed for developers.</description>
      <pubDate>Sun, 19 Jul 2026 06:00:00 GMT</pubDate>
    </item><item>
      <title>A clever terminal trick</title>
      <link>https://example.com/terminal-trick</link>
      <description>No editorial keyword is required for the candidate inbox.</description>
      <pubDate>Sun, 19 Jul 2026 05:00:00 GMT</pubDate>
    </item></channel></rss>"""
    article = """<html><head><meta name="description" content="Official update" /></head>
    <body><article>This official model update changes a real developer workflow.</article></body></html>"""

    def fake_get(url: str, **_: Any) -> _Response:
        if url in {"https://example.com/official-update", "https://example.com/terminal-trick"}:
            return _Response(article, "text/html")
        return _Response(feed, "application/rss+xml")

    monkeypatch.setattr("requests.get", fake_get)
    config = Path(__file__).parents[1] / "config.yaml"

    result = main([
        "--root",
        str(tmp_path),
        "--config",
        str(config),
        "prepare",
        "--date",
        business_date,
    ])

    output = tmp_path / "output" / "editorial" / business_date / "candidates.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert result == 0
    assert {item["title"] for item in payload["candidates"]} == {
        "OpenAI launches model workflow update",
        "A clever terminal trick",
    }


def test_prepare_retains_all_source_roles_in_candidate_pool(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    business_date = "2026-07-19"
    config = tmp_path / "config.yaml"
    _write_role_config(config)

    def fake_get(url: str, **_: Any) -> _Response:
        if url.startswith("https://item.example/"):
            return _Response("<html><article>Source material.</article></html>", "text/html")
        return _role_feed_response(url)

    monkeypatch.setattr("requests.get", fake_get)
    result = main([
        "--root", str(tmp_path), "--config", str(config),
        "prepare", "--date", business_date,
    ])

    output = tmp_path / "output" / "editorial" / business_date / "candidates.json"
    raw = tmp_path / "output" / "datacollection" / f"data_{business_date}" / "raw.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    raw_items = json.loads(raw.read_text(encoding="utf-8"))
    assert result == 0
    assert {item["sourceRole"] for item in payload["candidates"]} == {
        "discovery", "benchmark", "research", "incident",
    }
    assert {item["source_role"] for item in raw_items} == {
        "discovery", "benchmark", "research", "incident",
    }
    markdown = (output.parent / "candidates.md").read_text(encoding="utf-8")
    assert "采集用途：benchmark" in markdown
    assert "采集用途：incident" in markdown


def test_prepare_refresh_recollects_an_existing_daily_candidate(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    business_date = "2026-07-19"
    _write_candidate_fixture(tmp_path, business_date)
    feed = """<rss version="1.0"><channel><item>
      <title>New afternoon model update</title>
      <link>https://example.com/new-afternoon-update</link>
      <description>A newly published official update.</description>
      <pubDate>Sun, 19 Jul 2026 10:00:00 GMT</pubDate>
    </item></channel></rss>"""
    article = "<html><article>A newly published official model update.</article></html>"

    def fake_get(url: str, **_: Any) -> _Response:
        if url == "https://example.com/new-afternoon-update":
            return _Response(article, "text/html")
        return _Response(feed, "application/rss+xml")

    monkeypatch.setattr("requests.get", fake_get)
    config = Path(__file__).parents[1] / "config.yaml"

    result = main([
        "--root", str(tmp_path), "--config", str(config),
        "prepare", "--date", business_date, "--refresh",
    ])

    output = tmp_path / "output" / "editorial" / business_date / "candidates.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert result == 0
    assert {item["title"] for item in payload["candidates"]} == {
        "New afternoon model update",
    }


def test_prepare_does_not_enrich_or_export_feed_history(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    old_items = "".join(
        f"<item><title>Archived item {index}</title>"
        f"<link>https://example.com/archive/{index}</link>"
        "<pubDate>Thu, 01 Jan 2026 06:00:00 GMT</pubDate></item>"
        for index in range(50)
    )
    recent_items = """
      <item><title>Yesterday update</title>
        <link>https://example.com/recent/yesterday</link>
        <pubDate>Sun, 19 Jul 2026 06:00:00 GMT</pubDate></item>
      <item><title>Today update</title>
        <link>https://example.com/recent/today</link>
        <pubDate>Mon, 20 Jul 2026 06:00:00 GMT</pubDate></item>
    """
    feed = f"<rss version='2.0'><channel>{old_items}{recent_items}</channel></rss>"
    article_requests: list[str] = []

    def fake_get(url: str, **_: Any) -> _Response:
        if url.startswith("https://example.com/"):
            article_requests.append(url)
            return _Response("<html><article>Useful recent update.</article></html>", "text/html")
        return _Response(feed, "application/rss+xml")

    monkeypatch.setattr("requests.get", fake_get)
    config = Path(__file__).parents[1] / "config.yaml"

    result = main([
        "--root", str(tmp_path), "--config", str(config),
        "prepare", "--date", "2026-07-20",
    ])

    output = tmp_path / "output" / "editorial" / "2026-07-20" / "candidates.json"
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert result == 0
    assert {item["title"] for item in payload["candidates"]} == {
        "Yesterday update",
        "Today update",
    }
    assert set(article_requests) == {
        "https://example.com/recent/yesterday",
        "https://example.com/recent/today",
    }


def test_prepare_reports_actionable_error_when_all_sources_fail(
    tmp_path: Path,
    monkeypatch: Any,
    capsys: Any,
) -> None:
    analysis = tmp_path / "output" / "editorial" / "2026-07-19" / "analysis-1000.md"
    analysis.parent.mkdir(parents=True)
    analysis.write_text("existing analysis\n", encoding="utf-8")

    def failed_get(url: str, **_: Any) -> _Response:
        raise OSError(f"network unavailable for {url}")

    monkeypatch.setattr("requests.get", failed_get)
    config = Path(__file__).parents[1] / "config.yaml"
    result = main([
        "--root", str(tmp_path), "--config", str(config),
        "prepare", "--date", "2026-07-19",
    ])

    error = capsys.readouterr().err
    assert result == 1
    assert "所有启用来源均采集失败" in error
    assert "请检查网络和 config.yaml 中的来源地址后重试" in error
    assert analysis.read_text(encoding="utf-8") == "existing analysis\n"


def test_prepare_fails_when_all_core_sources_fail_with_stale_incident_data(
    tmp_path: Path,
    monkeypatch: Any,
    capsys: Any,
) -> None:
    business_date = "2026-07-19"
    existing_raw = tmp_path / "output" / "datacollection" / f"data_{business_date}" / "raw.json"
    existing_candidate = tmp_path / "output" / "datacollection" / f"data_{business_date}" / "candidate.json"
    existing_editorial = tmp_path / "output" / "editorial" / business_date
    existing_analysis = existing_editorial / "analysis-1000.md"
    for path in (existing_raw, existing_candidate, existing_analysis):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"existing {path.name}\n", encoding="utf-8")

    old_incident_feed = """<rss version="1.0"><channel><item>
      <title>Old incident</title>
      <link>https://status.example/old-incident</link>
      <description>An incident from outside the freshness window.</description>
      <pubDate>Thu, 16 Jul 2026 06:00:00 GMT</pubDate>
    </item></channel></rss>"""

    def fake_get(url: str, **_: Any) -> _Response:
        if url in {"https://feed.example/core-a", "https://feed.example/core-b"}:
            raise OSError(f"network unavailable for {url}")
        return _Response(old_incident_feed, "application/rss+xml")

    monkeypatch.setattr("requests.get", fake_get)
    config = tmp_path / "config.yaml"
    config.write_text(
        """
acquisition:
  rss:
    enabled: true
    freshness_filter:
      enabled: true
      max_age_days: 2
    feeds:
      - id: core-a
        name: Core A
        type: rss
        tier: core
        enabled: true
        url: https://feed.example/core-a
        lang: en
      - id: core-b
        name: Core B
        type: rss
        tier: core
        enabled: true
        url: https://feed.example/core-b
        lang: en
      - id: incident
        name: Incident
        type: rss
        tier: temporary
        source_role: incident
        enabled: true
        url: https://feed.example/incident
        lang: en
  api:
    enabled: false
    sources: []
  manual_watchlist: []
""",
        encoding="utf-8",
    )

    result = main([
        "--root", str(tmp_path), "--config", str(config),
        "prepare", "--date", business_date, "--refresh",
    ])

    error = capsys.readouterr().err
    assert result == 1
    assert "所有核心来源均采集失败" in error
    assert "请检查网络和 config.yaml 中的来源地址后重试" in error
    assert existing_raw.read_text(encoding="utf-8") == "existing raw.json\n"
    assert existing_candidate.read_text(encoding="utf-8") == "existing candidate.json\n"
    assert existing_analysis.read_text(encoding="utf-8") == "existing analysis-1000.md\n"

    with sqlite3.connect(tmp_path / "dbstore" / "news_store.db") as connection:
        status = connection.execute(
            "SELECT status FROM collection_runs ORDER BY started_at DESC LIMIT 1"
        ).fetchone()[0]
    assert status == "failed"


def test_prepare_sanitizes_missing_absolute_config_path(
    tmp_path: Path,
    capsys: Any,
) -> None:
    missing = tmp_path / "private" / "missing-config.yaml"
    result = main([
        "--root", str(tmp_path), "--config", str(missing),
        "prepare", "--date", "2026-07-19",
    ])

    error = capsys.readouterr().err
    assert result == 1
    assert str(tmp_path) not in error
    assert "missing-config.yaml" in error
    assert "请检查 --config 指向的 YAML 文件后重试" in error


def test_prepare_requires_config_when_replaying_cached_candidates(
    tmp_path: Path,
    capsys: Any,
) -> None:
    _write_candidate_fixture(tmp_path, "2026-07-19")
    missing = tmp_path / "missing-config.yaml"

    result = main([
        "--root", str(tmp_path), "--config", str(missing),
        "prepare", "--date", "2026-07-19",
    ])

    assert result == 1
    assert "missing-config.yaml" in capsys.readouterr().err
    assert not (tmp_path / "output" / "editorial" / "2026-07-19").exists()


def test_prepare_keeps_latest_fifty_publications_in_ledger_order(
    tmp_path: Path,
) -> None:
    business_date = "2026-07-19"
    _write_candidate_fixture(tmp_path, business_date)
    editorial_root = tmp_path / "output" / "editorial"
    editorial_root.mkdir(parents=True)
    rows = ["date,event_id,title,platform,url,published_at"]
    rows.extend(
        "2026-07-18,cluster-1,Earlier report,公众号,"
        f"https://example.com/published/{index},"
        f"2026-07-18T09:00:{index:02d}+08:00"
        for index in range(51)
    )
    (editorial_root / "publication-ledger.csv").write_text(
        "\n".join(rows) + "\n",
        encoding="utf-8",
    )

    assert main([
        "--root", str(tmp_path),
        "--config", str(Path(__file__).parents[1] / "config.yaml"),
        "prepare", "--date", business_date,
    ]) == 0

    output = editorial_root / business_date / "candidates.json"
    history = json.loads(output.read_text(encoding="utf-8"))["candidates"][0][
        "publicationHistory"
    ]
    assert len(history) == 50
    assert history[0]["url"] == "https://example.com/published/1"
    assert history[-1]["url"] == "https://example.com/published/50"
