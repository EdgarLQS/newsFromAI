from __future__ import annotations

import re
import warnings
from datetime import UTC, datetime
from typing import Any

from bs4 import BeautifulSoup, MarkupResemblesLocatorWarning

from news_from_ai.models.raw import RawItem

_HN_META_PATTERNS = re.compile(
    r"(?:"
    r"Article\s*URL:\s*\S+|"
    r"Comments\s*URL:\s*\S+|"
    r"Points?:\s*\d+|"
    r"(?:#\s*)?Comments?:\s*\d+"
    r")",
    re.IGNORECASE,
)

_BARE_URL_PATTERN = re.compile(
    r"(?:https?://|www\.)\S+",
    re.IGNORECASE,
)


def utc_now_iso() -> str:
    return _format_utc(datetime.now(UTC))


def clean_summary_text(text: str, max_len: int = 300) -> str:
    """Clean summary text: remove HN metadata, bare URLs, normalise whitespace, truncate.

    Only meant for the *summary* field; never call on title or url.
    """
    if not text:
        return ""
    # Remove HN metadata lines
    cleaned = _HN_META_PATTERNS.sub("", text)
    # Remove bare URLs
    cleaned = _BARE_URL_PATTERN.sub("", cleaned)
    # Normalise whitespace
    cleaned = " ".join(cleaned.split())
    # Truncate
    if len(cleaned) > max_len:
        # Try sentence boundaries first
        for sep in ("。", ".\n", ". ", ".\n", "\n", " "):
            cutoff = cleaned.rfind(sep, 0, max_len)
            if cutoff != -1:
                cleaned = cleaned[: cutoff + len(sep)].rstrip(" .")
                break
        else:
            cleaned = cleaned[:max_len]
        cleaned = cleaned.rstrip() + "..."
    return cleaned


def _extract_tags(entry: dict[str, Any]) -> list[str]:
    """Extract tag terms from feedparser entry tags section."""
    tags = entry.get("tags", [])
    return [t.get("term", "") for t in tags if isinstance(t, dict) and t.get("term")]


def _extract_authors(entry: dict[str, Any]) -> list[str]:
    """Extract author names from feedparser entry.

    Prefers the 'authors' list (Atom) over the single 'author' string (RSS).
    """
    authors_raw = entry.get("authors")
    if authors_raw and isinstance(authors_raw, list):
        names = [a.get("name", "") for a in authors_raw if isinstance(a, dict) and a.get("name")]
        if names:
            return names
    author = entry.get("author")
    if author and isinstance(author, str) and author.strip():
        return [author.strip()]
    return []


def _extract_content_text(entry: dict[str, Any], summary: str) -> str | None:
    """Extract full content text if available and meaningfully longer than summary.

    Uses feedparser's 'content' field (list of {'value': ...} dicts).
    Returns None when content is absent, too short, or redundant with summary.
    """
    content_list = entry.get("content")
    if not content_list or not isinstance(content_list, list):
        return None
    texts = []
    for c in content_list:
        if isinstance(c, dict):
            val = (c.get("value") or "").strip()
            if val:
                texts.append(_text(val))
    if not texts:
        return None
    full = " ".join(texts)
    if len(full) > len(summary) * 1.5:
        return full
    return None


def _extract_external_links(entry: dict[str, Any]) -> list[str]:
    """Extract external links from entry links section (max 5).

    Only keeps valid http(s) URLs and skips feed-internal links (rel=self, hub, alternate).
    """
    links = entry.get("links", [])
    result: list[str] = []
    for link in links if isinstance(links, list) else []:
        if not isinstance(link, dict):
            continue
        href = link.get("href", "").strip()
        rel = link.get("rel", "").strip()
        if not href:
            continue
        # Skip feed-internal links
        if rel in ("self", "hub", "alternate"):
            continue
        # Only keep valid http(s) URLs
        if href.startswith(("http://", "https://")):
            result.append(href)
    return result[:5]


def _extract_image_candidates(entry: dict[str, Any]) -> list[dict[str, str]]:
    """Extract image candidates from media content, thumbnails, enclosures, and links (max 3).

    Covers: media:content, media:thumbnail, image enclosures, links with image MIME types.
    """
    seen_urls: set[str] = set()
    candidates: list[dict[str, str]] = []

    def _add(url: str, mime: str) -> None:
        if url and url not in seen_urls:
            seen_urls.add(url)
            candidates.append({"url": url, "type": mime or "image/unknown"})

    # media:content (Atom/RSS media extensions)
    media = entry.get("media_content", [])
    for m in media if isinstance(media, list) else []:
        if isinstance(m, dict):
            _add(m.get("url", "").strip(), m.get("type", ""))

    # media:thumbnail (commonly used for cover/featured images)
    thumb = entry.get("media_thumbnail", [])
    for t in thumb if isinstance(thumb, list) else []:
        if isinstance(t, dict):
            _add(t.get("url", "").strip(), "image/thumbnail")

    # enclosures with image MIME types
    for enc in entry.get("enclosures", []) if isinstance(entry.get("enclosures"), list) else []:
        if isinstance(enc, dict):
            url = enc.get("href", "").strip()
            mime = enc.get("type", "").strip()
            if mime.startswith("image/"):
                _add(url, mime)

    # links with image MIME types or image-like rel
    for link in entry.get("links", []) if isinstance(entry.get("links"), list) else []:
        if isinstance(link, dict):
            href = link.get("href", "").strip()
            mime = link.get("type", "").strip()
            rel = link.get("rel", "").strip()
            if mime.startswith("image/") or rel in ("image", "thumbnail", "enclosure"):
                if href.startswith(("http://", "https://")):
                    _add(href, mime or "image/unknown")

    return candidates[:3]


def clean_entry(
    entry: dict[str, Any],
    source: dict[str, Any],
    crawled_at: str | None = None,
) -> RawItem:
    published_at = _published_at(entry)
    summary = clean_summary_text(_text(entry.get("summary") or entry.get("description") or ""))
    title = _text(entry.get("title") or "")
    url = str(entry.get("link") or entry.get("id") or "").strip()
    error = None
    if not title:
        error = "missing_title"
    if not published_at:
        published_at = crawled_at or utc_now_iso()

    # v0.10 material enhancement fields
    tags = _extract_tags(entry)
    authors = _extract_authors(entry)
    content_text = _extract_content_text(entry, summary)
    external_links = _extract_external_links(entry)
    image_candidates = _extract_image_candidates(entry)

    return RawItem(
        source_id=source["id"],
        source_name=source["name"],
        source_type=source["type"],
        source_tier=source["tier"],
        source_role=source.get("source_role", "primary"),
        lang=source.get("lang", ""),
        title=title,
        url=url,
        summary=summary,
        published_at=published_at,
        crawled_at=crawled_at or utc_now_iso(),
        error=error,
        tags=tags,
        authors=authors,
        content_text=content_text,
        external_links=external_links,
        image_candidates=image_candidates,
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
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", MarkupResemblesLocatorWarning)
        text = BeautifulSoup(str(value), "html.parser").get_text(" ", strip=True)
    return " ".join(text.split())


def _format_utc(dt: datetime) -> str:
    return dt.astimezone(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
