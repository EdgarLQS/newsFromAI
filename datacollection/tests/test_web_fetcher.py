from __future__ import annotations

from typing import Any
from unittest import mock

from news_from_ai.acquisition import web_fetcher
from news_from_ai.acquisition.web_fetcher import (
    WebChangelogSourceAdapter,
    _normalize_iso_date,
    _parse_zhipu_changelog,
)

ZHIPU_FIXTURE = """
<div>
  <div id="2026-08-26">
    <div class="lg:sticky">
      <button>2026-08-26</button>
      <div class="px-1">GLM-5.3-Flash 原生多模态模型上线</div>
    </div>
    <div class="flex-1">
      <div class="prose-sm">
        <span>👀</span>
        <ul>
          <li>原生融入视觉能力，主动观察界面。</li>
          <li>混合架构：总参 320B，激活 18B。</li>
        </ul>
      </div>
    </div>
  </div>
  <div id="2026-8-19">
    <div class="lg:sticky">
      <button>2026-8-19</button>
      <div class="px-1">GLM-5.3 新一代旗舰模型上线</div>
    </div>
    <div class="flex-1">
      <div class="prose-sm">
        <span>💬</span>
        <ul>
          <li>编程能力较 GLM-5.2 提升 50%。</li>
        </ul>
      </div>
    </div>
  </div>
  <!-- third real-style entry with a zero-padded date -->
  <div id="2026-06-16">
    <div class="lg:sticky">
      <button>2026-06-16</button>
      <div class="px-1">GLM-5.2 新一代旗舰模型上线</div>
    </div>
    <div class="flex-1"><div class="prose-sm"><ul><li>1M 无损上下文。</li></ul></div></div>
  </div>
  <!-- bad date: should be skipped -->
  <div id="not-a-date">
    <button>not-a-date</button>
    <div class="px-1">应被跳过</div>
    <ul><li>无</li></ul>
  </div>
</div>
"""

BASE_URL = "https://docs.bigmodel.cn/cn/update/new-releases"


def test_normalize_iso_date_handles_unpadded_and_padded() -> None:
    assert _normalize_iso_date("2026-8-19") == "2026-08-19T00:00:00Z"
    assert _normalize_iso_date("2026-08-26") == "2026-08-26T00:00:00Z"
    assert _normalize_iso_date("2026-13-01") is None
    assert _normalize_iso_date("garbage") is None


def test_parse_zhipu_changelog_extracts_title_body_anchor() -> None:
    items = _parse_zhipu_changelog(ZHIPU_FIXTURE, {"id": "zhipu-changelog"}, BASE_URL)
    titles = [it["title"] for it in items]
    assert titles == [
        "GLM-5.3-Flash 原生多模态模型上线",
        "GLM-5.3 新一代旗舰模型上线",
        "GLM-5.2 新一代旗舰模型上线",
    ]
    first = items[0]
    assert first["url"] == BASE_URL + "#2026-08-26"
    assert first["published_at"] == "2026-08-26T00:00:00Z"
    assert first["summary"].startswith("原生融入视觉能力")
    assert first["content_text"] is not None and "320B" in first["content_text"]
    assert first["external_id"] == first["url"]
    # second entry used an inconsistently padded date
    assert items[1]["published_at"] == "2026-08-19T00:00:00Z"
    # third entry: zero-padded date, anchor URL built from id
    assert items[2]["url"] == BASE_URL + "#2026-06-16"


def test_parse_zhipu_changelog_skips_bad_date() -> None:
    items = _parse_zhipu_changelog(ZHIPU_FIXTURE, {"id": "zhipu-changelog"}, BASE_URL)
    assert all("应被跳过" not in it["title"] for it in items)


def _source() -> dict[str, Any]:
    return {
        "id": "zhipu-changelog",
        "name": "智谱更新日志",
        "type": "web",
        "tier": "supplementary",
        "source_role": "primary",
        "enabled": True,
        "url": BASE_URL,
        "parser": "zhipu_changelog",
        "max_age_days": 7,
        "lang": "zh",
    }


def _config() -> dict[str, Any]:
    return {"acquisition": {"rss": {"enabled": True, "feeds": [_source()]}}}


def test_adapter_collect_builds_raw_items(tmp_path) -> None:
    runtime_db = str(tmp_path / "runtime.db")
    with mock.patch.object(web_fetcher, "_fetch_html", return_value=ZHIPU_FIXTURE):
        items = WebChangelogSourceAdapter().collect(_config(), runtime_db)
    assert len(items) == 3
    assert all(it.source_type == "web" for it in items)
    assert all(it.title and it.url and not it.error for it in items)
    assert items[0].lang == "zh"
    assert items[0].published_at == "2026-08-26T00:00:00Z"


def test_adapter_zero_entries_on_200_is_parse_failure(tmp_path) -> None:
    runtime_db = str(tmp_path / "runtime.db")
    # An unrelated non-empty page that yields no dated entries
    with mock.patch.object(web_fetcher, "_fetch_html", return_value="<html><body>redesign</body></html>"):
        items = WebChangelogSourceAdapter().collect(_config(), runtime_db)
    assert len(items) == 1
    assert items[0].error and "0 条" in items[0].error
    assert items[0].title == ""


def test_adapter_unknown_parser_raises_into_error_item(tmp_path) -> None:
    runtime_db = str(tmp_path / "runtime.db")
    cfg = _config()
    cfg["acquisition"]["rss"]["feeds"][0]["parser"] = "nope"
    with mock.patch.object(web_fetcher, "_fetch_html", return_value=ZHIPU_FIXTURE):
        items = WebChangelogSourceAdapter().collect(cfg, runtime_db)
    assert len(items) == 1
    assert items[0].error and "parser" in items[0].error


def test_adapter_network_failure_records_error(tmp_path) -> None:
    runtime_db = str(tmp_path / "runtime.db")
    with mock.patch.object(
        web_fetcher, "_fetch_html", side_effect=RuntimeError("connection reset")
    ):
        items = WebChangelogSourceAdapter().collect(_config(), runtime_db)
    assert len(items) == 1
    assert items[0].error == "connection reset"
    assert items[0].url == BASE_URL


def test_project_config_has_zhipu_changelog_web_feed() -> None:
    from news_from_ai.config.loader import load_config

    config = load_config("config.yaml")
    feeds = [f for f in config["acquisition"]["rss"]["feeds"] if f.get("type") == "web"]
    assert len(feeds) == 1
    assert feeds[0]["id"] == "zhipu-changelog"
    assert feeds[0]["parser"] == "zhipu_changelog"
    assert feeds[0]["url"] == BASE_URL
