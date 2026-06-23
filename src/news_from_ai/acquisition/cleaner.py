from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from bs4 import BeautifulSoup

from news_from_ai.models.raw import RawItem


def utc_now_iso() -> str:
    return _format_utc(datetime.now(UTC))


def clean_entry(
    entry: dict[str, Any],
    source: dict[str, Any],
    crawled_at: str | None = None,
) -> RawItem:
    published_at = _published_at(entry)
    summary = _text(entry.get("summary") or entry.get("description") or "")
    title = _text(entry.get("title") or "")
    url = str(entry.get("link") or entry.get("id") or "").strip()
    error = None
    if not title:
        error = "missing_title"
    if not published_at:
        published_at = crawled_at or utc_now_iso()
    return RawItem(
        source_id=source["id"],
        source_name=source["name"],
        source_type=source["type"],
        source_tier=source["tier"],
        lang=source.get("lang", ""),
        title=title,
        url=url,
        summary=summary,
        published_at=published_at,
        crawled_at=crawled_at or utc_now_iso(),
        error=error,
    )


def _published_at(entry: dict[str, Any]) -> str | None:
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        dt = datetime(
            int(parsed[0]),
            int(parsed[1]),
            int(parsed[2]),
            int(parsed[3]),
            int(parsed[4]),
            int(parsed[5]),
            tzinfo=UTC,
        )
        return _format_utc(dt)
    raw = entry.get("published") or entry.get("updated")
    return str(raw).strip() if raw else None


def _text(value: str) -> str:
    if not value:
        return ""
    text = BeautifulSoup(str(value), "html.parser").get_text(" ", strip=True)
    return " ".join(text.split())


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
