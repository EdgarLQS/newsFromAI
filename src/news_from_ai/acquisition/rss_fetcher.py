from __future__ import annotations

from pathlib import Path
from typing import Any

import feedparser
import requests

from news_from_ai.acquisition.cleaner import clean_entry, utc_now_iso
from news_from_ai.acquisition.runtime_status import record_source_run
from news_from_ai.config.loader import enabled_rss_feeds
from news_from_ai.models.raw import RawItem


def collect_rss(config: dict[str, Any], runtime_db: str | Path) -> list[RawItem]:
    items: list[RawItem] = []
    crawled_at = utc_now_iso()
    for source in enabled_rss_feeds(config):
        try:
            response = requests.get(source["url"], timeout=30)
            response.raise_for_status()
            parsed = feedparser.parse(response.content)
            entries = list(parsed.entries)
            for entry in entries:
                items.append(clean_entry(dict(entry), source, crawled_at=crawled_at))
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
            items.append(
                RawItem(
                    source_id=source["id"],
                    source_name=source["name"],
                    source_type=source["type"],
                    source_tier=source["tier"],
                    lang=source.get("lang", ""),
                    title="",
                    url=source["url"],
                    summary="",
                    published_at=crawled_at,
                    crawled_at=crawled_at,
                    error=str(exc),
                )
            )
    return items
