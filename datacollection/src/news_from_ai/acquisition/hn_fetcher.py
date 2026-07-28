"""Hacker News API Source Adapter.

Collects items from the Hacker News Firebase API (v0).
Uses the SourceAdapter pattern and registers itself as type "api".

Configuration (in config.yaml under acquisition.api.sources):

.. code-block:: yaml

    acquisition:
      api:
        enabled: true
        sources:
          - id: "hacker-news-api"
            name: "Hacker News API"
            type: "api"
            tier: "core"
            enabled: true
            lang: "en"
            max_items: 30        # optional, default 30
            domain_pattern: ~    # optional regex filter on URL domain
            url_override: ~      # optional override for the Firebase API base URL
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests

from news_from_ai.acquisition.adapter import SourceAdapter, register_adapter
from news_from_ai.acquisition.runtime_status import record_source_run
from news_from_ai.models.raw import RawItem

logger = logging.getLogger(__name__)

_HN_API_BASE = "https://hacker-news.firebaseio.com/v0"
_DEFAULT_MAX_ITEMS = 30
_MAX_RESPONSE_BYTES = 1_000_000


class HnSourceAdapter(SourceAdapter):
    """Source adapter for Hacker News Firebase API."""

    source_type = "api"

    def collect(self, config: dict[str, Any], runtime_db: str | Path) -> list[RawItem]:
        items: list[RawItem] = []
        crawled_at = _utc_now_iso()

        api_config = config.get("acquisition", {}).get("api", {})
        if not api_config or not api_config.get("enabled", False):
            return items

        sources = api_config.get("sources", [])
        if not sources:
            return items

        for source in sources:
            if not source.get("enabled", True):
                continue
            if source.get("type") != "api":
                continue

            try:
                source_items = self._collect_source(source, crawled_at, runtime_db)
                items.extend(source_items)
            except Exception as exc:
                logger.warning(
                    "HN API 采集失败: source=%s error=%s",
                    source["id"], exc,
                )
                record_source_run(runtime_db, source["id"], success=False, error=str(exc))
                raw_item = RawItem(
                    source_id=source["id"],
                    source_name=source.get("name", ""),
                    source_type=source.get("type", "api"),
                    source_tier=source.get("tier", ""),
                    source_role=source.get("source_role", "primary"),
                    lang=source.get("lang", ""),
                    title="",
                    url=source.get("url_override", _HN_API_BASE),
                    summary="",
                    published_at=crawled_at,
                    crawled_at=crawled_at,
                    error=str(exc),
                )
                items.append(raw_item)

        return items

    def _collect_source(
        self,
        source: dict[str, Any],
        crawled_at: str,
        runtime_db: str | Path,
    ) -> list[RawItem]:
        base_url = source.get("url_override", _HN_API_BASE)
        max_items = _coerce_max_items(source.get("max_items", _DEFAULT_MAX_ITEMS))
        domain_pattern = source.get("domain_pattern")
        domain_re: re.Pattern[str] | None = None
        if domain_pattern:
            try:
                domain_re = re.compile(domain_pattern, re.IGNORECASE)
            except re.error:
                logger.warning(
                    "HN API 无效域名匹配模式: source=%s pattern=%r",
                    source["id"], domain_pattern,
                )

        items: list[RawItem] = []

        # Fetch top story IDs
        top_url = f"{base_url}/topstories.json"
        top_ids = _get_json_limited(top_url)

        if not isinstance(top_ids, list):
            logger.warning("HN API 返回非列表数据: source=%s", source["id"])
            record_source_run(
                runtime_db, source["id"], success=False,
                error="Unexpected response format (not a list)",
            )
            return items

        # Limit to max_items
        top_ids = top_ids[:max_items]

        # Fetch each story
        for rank, story_id in enumerate(top_ids):
            # Guard: story_id must be an integer-like value for valid URL
            if not isinstance(story_id, int):
                logger.warning(
                    "HN API 跳过非整数 story_id: source=%s value=%r",
                    source["id"], story_id,
                )
                continue
            try:
                story_url = f"{base_url}/item/{story_id}.json"
                story_data = _get_json_limited(story_url)

                if not isinstance(story_data, dict) or not story_data.get("title"):
                    continue
                if story_data.get("type") != "story":
                    continue

                raw_item = self._build_raw_item(
                    story_data, source, rank, crawled_at, domain_re,
                )
                if raw_item is not None:
                    items.append(raw_item)
            except Exception as exc:
                logger.warning(
                    "HN API 条目获取失败: source=%s id=%s error=%s",
                    source["id"], story_id, exc,
                )
                continue

        record_source_run(
            runtime_db,
            source["id"],
            success=True,
            crawled_count=len(items),
        )
        return items

    def _build_raw_item(
        self,
        story_data: dict[str, Any],
        source: dict[str, Any],
        rank: int,
        crawled_at: str,
        domain_re: re.Pattern[str] | None,
    ) -> RawItem | None:
        title = _text(story_data.get("title", ""))
        story_url = story_data.get("url")
        story_id = story_data.get("id")
        item_id = str(story_id) if story_id is not None else ""

        # Fallback to HN discussion link if no external URL
        if not story_url or not isinstance(story_url, str) or not story_url.strip():
            story_url = f"https://news.ycombinator.com/item?id={item_id}"

        # Apply domain constraint to the URL host only, not to path/query text.
        if domain_re is not None and not _url_domain_matches(story_url, domain_re):
            return None

        # Build summary
        score = story_data.get("score", 0)
        descendants = story_data.get("descendants", 0)
        by = story_data.get("by", "anonymous")
        text = story_data.get("text", "")
        if text and isinstance(text, str) and text.strip():
            summary = _clean_summary_text(text)
        else:
            summary = f"Points: {score} | Comments: {descendants} | By: {by}"

        # Published timestamp
        published_at = None
        story_time = story_data.get("time")
        if story_time and isinstance(story_time, (int, float)):
            published_at = _format_utc_timestamp(story_time)

        return RawItem(
            source_id=source["id"],
            source_name=source.get("name", ""),
            source_type=source.get("type", "api"),
            source_tier=source.get("tier", ""),
            source_role=source.get("source_role", "primary"),
            lang=source.get("lang", ""),
            title=title,
            url=story_url,
            summary=summary,
            published_at=published_at,
            crawled_at=crawled_at,
            source_rank=rank,
            source_heat=score if isinstance(score, (int, float)) else None,
            observed_at=crawled_at,
        )


def _get_json_limited(url: str, timeout: int = 30, max_bytes: int = _MAX_RESPONSE_BYTES) -> Any:
    """Fetch JSON while enforcing a bounded response size.

    The HN adapter is allowed to call a public API, but a source should not be
    able to return arbitrarily large bodies.  The helper checks Content-Length
    when present and also checks the decoded JSON size so test doubles without a
    ``content`` attribute are still covered.
    """
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()

    headers = getattr(resp, "headers", {}) or {}
    content_length = headers.get("content-length") or headers.get("Content-Length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                raise ValueError(f"Response too large: {content_length} bytes")
        except ValueError as exc:
            if "Response too large" in str(exc):
                raise

    content = getattr(resp, "content", None)
    if content is not None and len(content) > max_bytes:
        raise ValueError(f"Response too large: {len(content)} bytes")

    data = resp.json()
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > max_bytes:
        raise ValueError(f"Response JSON too large: {len(encoded)} bytes")
    return data


def _coerce_max_items(value: Any) -> int:
    """Return a safe positive max_items value."""
    try:
        max_items = int(value)
    except (TypeError, ValueError):
        return _DEFAULT_MAX_ITEMS
    return max(0, min(max_items, _DEFAULT_MAX_ITEMS))


def _url_domain_matches(url: str, domain_re: re.Pattern[str]) -> bool:
    """Match a source domain regex against the parsed hostname only."""
    hostname = urlparse(url).hostname or ""
    return bool(hostname and domain_re.search(hostname))


def _text(value: str) -> str:
    """Strip HTML tags and normalize whitespace."""
    if not value:
        return ""
    # Simple tag stripping (no BeautifulSoup dependency for API adapter)
    cleaned = _TAG_RE.sub("", value)
    return " ".join(cleaned.split())


_TAG_RE = re.compile(r"<[^>]+>")


def _clean_summary_text(text: str, max_len: int = 300) -> str:
    """Clean and truncate summary text."""
    if not text:
        return ""
    cleaned = _TAG_RE.sub("", text)
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > max_len:
        for sep in ("。", ".\n", ". ", ".\n", "\n", " "):
            cutoff = cleaned.rfind(sep, 0, max_len)
            if cutoff != -1:
                cleaned = cleaned[: cutoff + len(sep)].rstrip(" .")
                break
        else:
            cleaned = cleaned[:max_len]
        cleaned = cleaned.rstrip() + "..."
    return cleaned


def _utc_now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _format_utc_timestamp(ts: int | float) -> str:
    dt = datetime.fromtimestamp(ts, tz=UTC).replace(microsecond=0)
    return dt.isoformat().replace("+00:00", "Z")


# -- Register the adapter ------------------------------------------------------
register_adapter(HnSourceAdapter)
