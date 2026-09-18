from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import feedparser
import requests

from news_from_ai.acquisition.adapter import SourceAdapter, register_adapter
from news_from_ai.acquisition.cleaner import clean_entry, utc_now_iso
from news_from_ai.acquisition.runtime_status import record_source_run
from news_from_ai.config.loader import enabled_rss_feeds
from news_from_ai.models.raw import RawItem

logger = logging.getLogger(__name__)

# A feed should not return an arbitrarily large body; cap it well above any
# legitimate RSS feed (~1–2 MB) to protect against runaway/malicious sources.
_MAX_FEED_BYTES = 8_000_000
_DEFAULT_HEADERS = {
    "User-Agent": "news-from-ai/1.0 (+https://github.com/EdgarLQS/newsFromAI)",
    "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
}


def _fetch_feed(url: str, *, timeout: int = 30, max_bytes: int = _MAX_FEED_BYTES) -> bytes:
    """Fetch an RSS/Atom feed body with a size cap and a real User-Agent."""
    resp = requests.get(url, timeout=timeout, headers=_DEFAULT_HEADERS)
    resp.raise_for_status()
    headers = getattr(resp, "headers", {}) or {}
    content_length = headers.get("content-length") or headers.get("Content-Length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                raise ValueError(f"Feed response too large: {content_length} bytes")
        except ValueError as exc:
            if "Feed response too large" in str(exc):
                raise
    content = getattr(resp, "content", None)
    if content is not None and len(content) > max_bytes:
        raise ValueError(f"Feed response too large: {len(content)} bytes")
    return content if content is not None else resp.text.encode("utf-8")


class RssSourceAdapter(SourceAdapter):
    """Source adapter for RSS/Atom feeds."""

    source_type = "rss"

    def _validate_raw_entry(self, entry: dict[str, Any], source_id: str) -> dict[str, Any]:
        """Validate a raw feed entry BEFORE clean_entry() normalizes it."""
        title = entry.get("title")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"条目缺少有效 title，来自 {source_id}")
        link = entry.get("link") or entry.get("id")
        if not isinstance(link, str) or not link.strip():
            raise ValueError(f"条目缺少有效 link/id，来自 {source_id} (title={title!r})")
        return entry

    def _validate_and_build_raw(self, data: dict[str, Any]) -> RawItem:
        """Build a RawItem from a validated dict, applying RawItem.validate()."""
        validated = RawItem.validate(data)
        return RawItem(**validated)

    def collect(self, config: dict[str, Any], runtime_db: str | Path) -> list[RawItem]:
        items: list[RawItem] = []
        crawled_at = utc_now_iso()
        for source in enabled_rss_feeds(config):
            try:
                response = _fetch_feed(source["url"], timeout=30)
                parsed = feedparser.parse(response)
                entries = list(parsed.entries)
                for entry in entries:
                    entry_dict = dict(entry)
                    # Layer 1: reject structurally bad entries BEFORE clean_entry()
                    try:
                        self._validate_raw_entry(entry_dict, source["id"])
                    except ValueError as e:
                        logger.warning("采集入口拒绝: %s", e)
                        continue
                    # Layer 2: clean and build with type-level validation
                    try:
                        raw_item = clean_entry(entry_dict, source, crawled_at=crawled_at)
                        items.append(self._validate_and_build_raw(raw_item.to_dict()))
                    except Exception as e:
                        title_or_id = entry_dict.get("title", entry_dict.get("id", ""))
                        logger.warning(
                            "清洗失败跳过: source=%s title=%r error=%s",
                            source["id"], title_or_id, e,
                        )
                        continue
                error = getattr(parsed, "bozo_exception", None)
                record_source_run(
                    runtime_db,
                    source["id"],
                    success=not bool(error),
                    crawled_count=len(entries),
                    error=str(error) if error else None,
                )
            except Exception as exc:  # pragma: no cover - network failures vary
                record_source_run(runtime_db, source["id"], success=False, error=str(exc))
                raw_item = RawItem(
                    source_id=source["id"],
                    source_name=source["name"],
                    source_type=source["type"],
                    source_tier=source["tier"],
                    source_role=source.get("source_role", "primary"),
                    lang=source.get("lang", ""),
                    title="",
                    url=source["url"],
                    summary="",
                    published_at=crawled_at,
                    crawled_at=crawled_at,
                    error=str(exc),
                )
                items.append(self._validate_and_build_raw(raw_item.to_dict()))
        return items


# -- Register the adapter ------------------------------------------------------
register_adapter(RssSourceAdapter)


# -- Backward-compatible standalone functions ----------------------------------

def collect_rss(config: dict[str, Any], runtime_db: str | Path) -> list[RawItem]:
    """Legacy entry point — delegates to RssSourceAdapter."""
    return RssSourceAdapter().collect(config, runtime_db)


def _validate_raw_entry(entry: dict[str, Any], source_id: str) -> dict[str, Any]:
    """Legacy entry point — delegates to RssSourceAdapter."""
    return RssSourceAdapter()._validate_raw_entry(entry, source_id)


def _validate_and_build_raw(data: dict[str, Any]) -> RawItem:
    """Legacy entry point — delegates to RssSourceAdapter."""
    return RssSourceAdapter()._validate_and_build_raw(data)
