"""Web Changelog Source Adapter.

Collects items from vendor changelog pages that publish no RSS/Atom feed and
expose no GitHub Releases. The first and currently only supported page is the
智谱 GLM 更新日志 at docs.bigmodel.cn/cn/update/new-releases, which renders
dated entries (date button + title + bullet body) as server-side HTML.

Configuration (in config.yaml under acquisition.rss.feeds, sharing the same
list as RSS feeds so the freshness filter and manual-check plumbing stay
unified):

.. code-block:: yaml

    acquisition:
      rss:
        feeds:
          - id: "zhipu-changelog"
            name: "智谱更新日志"
            type: "web"
            tier: "supplementary"
            source_role: "primary"
            enabled: true
            url: "https://docs.bigmodel.cn/cn/update/new-releases"
            parser: "zhipu_changelog"   # selects the HTML parser below
            max_age_days: 7
            lang: "zh"

Robustness contract: a HTTP 200 that yields zero parsed entries is a parse
failure, not "no news this week" — the page likely changed structure and the
parser must be fixed. Such a source records success=False with an explicit
error and emits a single error RawItem, so the editorial pipeline surfaces it
instead of silently dropping the source.
"""

from __future__ import annotations

import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import requests
from bs4 import BeautifulSoup

from news_from_ai.acquisition.adapter import SourceAdapter, register_adapter
from news_from_ai.acquisition.cleaner import utc_now_iso
from news_from_ai.acquisition.runtime_status import record_source_run
from news_from_ai.models.raw import RawItem

logger = logging.getLogger(__name__)

_MAX_PAGE_BYTES = 8_000_000
_DEFAULT_HEADERS = {
    "User-Agent": "news-from-ai/1.0 (+https://github.com/EdgarLQS/newsFromAI)",
    "Accept": "text/html,application/xhtml+xml,*/*",
}

# entry anchors look like id="2026-08-26" or the inconsistently zero-padded
# id="2026-8-19" actually used on the page.
_DATE_ID_RE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")

_PARSERS: dict[str, Any] = {}


def register_parser(name: str) -> Any:
    """Decorator: register an HTML changelog parser under ``name``.

    A parser has the signature ``parse(html: str, source: dict, base_url: str)
    -> list[dict[str, Any]]`` and returns raw-item-shaped dicts with at least
    title, url, summary, published_at, content_text.
    """

    def decorator(func: Any) -> Any:
        if name in _PARSERS and _PARSERS[name] is not func:
            raise ValueError(f"parser '{name}' already registered")
        _PARSERS[name] = func
        return func

    return decorator


def _fetch_html(url: str, *, timeout: int = 30, max_bytes: int = _MAX_PAGE_BYTES) -> str:
    """Fetch an HTML page body with a size cap and a real User-Agent."""
    resp = requests.get(url, timeout=timeout, headers=_DEFAULT_HEADERS)
    resp.raise_for_status()
    content = getattr(resp, "content", None)
    if content is not None and len(content) > max_bytes:
        raise ValueError(f"Page response too large: {len(content)} bytes")
    text = getattr(resp, "text", None)
    if text is not None:
        return text
    return (content or b"").decode("utf-8", errors="replace")


def _normalize_iso_date(date_str: str) -> str | None:
    """Normalize '2026-8-19' or '2026-08-26' to ISO '2026-08-19T00:00:00Z'.

    Returns None when the string cannot be parsed as a calendar date.
    """
    parts = date_str.split("-")
    if len(parts) != 3:
        return None
    try:
        y, m, d = (int(p) for p in parts)
        dt = datetime(y, m, d, tzinfo=UTC)
    except ValueError:
        return None
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


@register_parser("zhipu_changelog")
def _parse_zhipu_changelog(html: str, source: dict[str, Any], base_url: str) -> list[dict[str, Any]]:
    """Parse the 智谱 GLM 更新日志 page into raw-item dicts.

    Each entry is a ``<div id="YYYY-M(M)-DD">`` with two columns:
    a left sticky column carrying ``<button>date</button>`` and a sibling
    ``<div>title</div>``; and a right ``prose-sm`` column carrying the
    ``<ul><li>…</li></ul>`` body. Extraction is structural (no Tailwind class
    matching) so cosmetic restyling does not break it.
    """
    soup = BeautifulSoup(html, "html.parser")
    items: list[dict[str, Any]] = []
    for entry in soup.find_all(id=_DATE_ID_RE):
        date_btn = entry.find("button")
        anchor_id = str(entry.get("id") or "")
        raw_date = (date_btn.get_text(strip=True) if date_btn else "") or anchor_id
        published = _normalize_iso_date(raw_date) or _normalize_iso_date(anchor_id)
        if not published:
            logger.debug("智谱更新日志: 跳过无法解析的日期 %r", raw_date or anchor_id)
            continue

        title_div = date_btn.find_next_sibling("div") if date_btn else None
        title = title_div.get_text(" ", strip=True) if title_div else ""
        if not title:
            continue

        ul = entry.find("ul")
        if ul is not None:
            body = " ".join(li.get_text(" ", strip=True) for li in ul.find_all("li"))
        else:
            body = ""

        anchor = entry.get("id")
        url = f"{base_url}#{anchor}" if anchor else base_url
        items.append(
            {
                "title": title,
                "url": url,
                "summary": body[:300],
                "published_at": published,
                "content_text": body or None,
                "external_id": url,
            }
        )
    return items


class WebChangelogSourceAdapter(SourceAdapter):
    """Source adapter for HTML changelog pages (no RSS available)."""

    source_type = "web"

    def collect(self, config: dict[str, Any], runtime_db: str | Path) -> list[RawItem]:
        items: list[RawItem] = []
        crawled_at = utc_now_iso()

        rss = config.get("acquisition", {}).get("rss", {})
        if not rss.get("enabled", True):
            return items

        for source in rss.get("feeds", []):
            if not source.get("enabled", True) or source.get("type") != "web":
                continue
            try:
                source_items = self._collect_source(source, crawled_at, runtime_db)
                items.extend(source_items)
            except Exception as exc:
                logger.warning("web 采集失败: source=%s error=%s", source["id"], exc)
                record_source_run(runtime_db, source["id"], success=False, error=str(exc))
                items.append(
                    RawItem(
                        source_id=source["id"],
                        source_name=source.get("name", ""),
                        source_type="web",
                        source_tier=source.get("tier", ""),
                        source_role=source.get("source_role", "primary"),
                        lang=source.get("lang", ""),
                        title="",
                        url=source.get("url", ""),
                        summary="",
                        published_at=crawled_at,
                        crawled_at=crawled_at,
                        error=str(exc),
                    )
                )
        return items

    def _collect_source(
        self,
        source: dict[str, Any],
        crawled_at: str,
        runtime_db: str | Path,
    ) -> list[RawItem]:
        base_url = source["url"]
        parser_name = source.get("parser", "zhipu_changelog")
        parser = _PARSERS.get(parser_name)
        if parser is None:
            raise ValueError(f"未知 parser: {parser_name!r} (source={source['id']})")

        html = _fetch_html(base_url)
        parsed = parser(html, source, base_url)
        if not parsed:
            # HTTP 200 but zero entries: treat as parse failure so the source
            # is surfaced rather than silently dropped.
            raise ValueError(
                f"页面可访问但解析到 0 条条目，页面结构可能已变化 (source={source['id']})"
            )

        items: list[RawItem] = []
        for raw in parsed:
            data = {
                "source_id": source["id"],
                "source_name": source.get("name", ""),
                "source_type": "web",
                "source_tier": source.get("tier", ""),
                "source_role": source.get("source_role", "primary"),
                "lang": source.get("lang", ""),
                "crawled_at": crawled_at,
                **raw,
            }
            items.append(RawItem(**RawItem.validate(data)))

        record_source_run(
            runtime_db,
            source["id"],
            success=True,
            crawled_count=len(items),
        )
        return items


register_adapter(WebChangelogSourceAdapter)
