"""Article content extraction and enrichment for news items.

Two layers:
1. HTML meta extraction (BeautifulSoup) — guaranteed, always available.
2. Full-text article extraction (trafilatura) — best-effort, degrades gracefully.

Usage:
    from news_from_ai.enrichment import enrich_raw_items
    enriched = enrich_raw_items(raw_items, config)
"""

from __future__ import annotations

import logging
import re
from typing import Any

import requests
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

# ── Default request headers ──────────────────────────────────────────────────

_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

# ── Public API ───────────────────────────────────────────────────────────────


def extract_article(
    url: str,
    timeout: int = 30,
    max_size_bytes: int = 5 * 1024 * 1024,
) -> dict[str, Any]:
    """Fetch *url* and extract article text + HTML metadata.

    Returns a dict with keys matching the ``RawItem`` enrichment fields:

    * ``content_text`` — full article body text (``str | None``)
    * ``image_candidates`` — list of ``{"url": …, "type": …}`` dicts
    * ``authors`` — list of author names
    * ``tags`` — list of tag/keyword strings
    * ``meta_description`` — ``og:description`` or ``meta[name=description]``
    * ``published_at`` — ``article:published_time`` or ``meta[name=date]``

    On any error (timeout, non-HTML, connection failure) the returned dict
    contains ``None`` / ``[]`` values — the caller is expected to merge
    results into an existing ``RawItem`` without overwriting non-None fields.
    """
    result: dict[str, Any] = {
        "content_text": None,
        "image_candidates": [],
        "authors": [],
        "tags": [],
        "meta_description": None,
        "published_at": None,
    }

    if not url or not url.startswith(("http://", "https://")):
        return result

    try:
        response = _fetch(url, timeout, max_size_bytes)
    except Exception as exc:
        logger.debug("fetch failed for %s: %s", url, exc)
        return result

    if response is None:
        return result

    html = response
    soup = BeautifulSoup(html, "html.parser")

    # 1. Meta tags (always available, deterministic)
    meta = _extract_meta(soup)
    result["image_candidates"] = meta["image_candidates"]
    result["authors"] = meta["authors"]
    result["tags"] = meta["tags"]
    result["meta_description"] = meta["meta_description"]
    result["published_at"] = meta["published_at"]

    # 2. Full-text extraction via trafilatura (best-effort)
    try:
        import trafilatura
        text = trafilatura.extract(
            html,
            output_format="txt",
            include_comments=False,
            include_tables=False,
            favor_precision=True,  # prefer quality over quantity
            no_fallback=False,
        )
        if text and isinstance(text, str):
            cleaned = text.strip()
            if len(cleaned) > 50:
                result["content_text"] = cleaned
    except Exception as exc:
        logger.debug("trafilatura extraction failed for %s: %s", url, exc)

    return result


def enrich_raw_items(
    raw_items: list[dict[str, Any]],
    config: dict[str, Any] | None = None,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    """Enrich *raw_items* (list of ``RawItem`` dicts) in-place by fetching
    article content for each item.

    Items with an existing ``content_text`` are skipped.  Items whose URL
    failed to fetch or returned no article text are left unchanged.

    Returns the same list (modified in-place) for convenience.
    """
    enrich_config = _enrichment_config(config)
    timeout = enrich_config.get("timeout", timeout)

    # Collect items to enrich
    to_enrich = [
        i for i, item in enumerate(raw_items)
        if item.get("url") and not item.get("content_text")
    ]

    if not to_enrich:
        logger.info("enrichment: all %d items already have content_text", len(raw_items))
        return raw_items

    logger.info(
        "enrichment: %d/%d items need article fetching",
        len(to_enrich), len(raw_items),
    )

    # Sequential fetch (simple, predictable)
    for idx in to_enrich:
        item = raw_items[idx]
        url = item["url"]
        logger.debug("enriching [%d/%d]: %s", idx + 1, len(raw_items), url)

        extracted = extract_article(url, timeout=timeout)

        _merge_into_item(item, extracted)

        if item.get("content_text"):
            logger.debug(
                "  → content_text: %d chars, %d images, %d authors",
                len(item["content_text"]),
                len(item.get("image_candidates", [])),
                len(item.get("authors", [])),
            )
        else:
            logger.debug("  → no content extracted")

    success_count = sum(
        1 for item in raw_items if item.get("content_text")
    )
    logger.info(
        "enrichment: %d/%d items have content_text after fetch",
        success_count, len(raw_items),
    )

    return raw_items


# ── Internal helpers ─────────────────────────────────────────────────────────


def _fetch(url: str, timeout: int, max_size: int) -> str | None:
    """HTTP GET with size limit and content-type check.

    Returns the response text, or ``None`` on failure.
    """
    try:
        resp = requests.get(
            url,
            headers=_DEFAULT_HEADERS,
            timeout=timeout,
            stream=True,
            allow_redirects=True,
        )
        resp.raise_for_status()

        # Content-type check: skip non-HTML responses
        ct = (resp.headers.get("content-type", "") or "").lower()
        if "text/html" not in ct and "application/xhtml" not in ct:
            logger.debug("skipped %s: content-type=%s", url, ct)
            return None

        # Size-limited read
        chunks: list[str] = []
        size = 0
        for chunk in resp.iter_content(chunk_size=65536, decode_unicode=True):
            if chunk:
                chunk_str = (
                    chunk
                    if isinstance(chunk, str)
                    else chunk.decode("utf-8", errors="replace")
                )
                chunk_len = len(chunk_str)
                size += chunk_len
                if size > max_size:
                    logger.debug("truncated %s at %d bytes", url, max_size)
                    break
                chunks.append(chunk_str)
        return "".join(chunks)

    except requests.exceptions.Timeout:
        logger.debug("timeout fetching %s", url)
        return None
    except requests.exceptions.RequestException as exc:
        logger.debug("request failed for %s: %s", url, exc)
        return None


_META_IMAGE_ATTRS = (
    ("property", "og:image"),
    ("property", "og:image:url"),
    ("name", "twitter:image"),
    ("name", "thumbnail"),
)

_META_DESC_ATTRS = (
    ("property", "og:description"),
    ("name", "description"),
    ("property", "twitter:description"),
)

_META_AUTHOR_ATTRS = (
    ("name", "author"),
    ("property", "article:author"),
    ("name", "twitter:creator"),
    ("name", "citation_author"),
)

_META_TAG_ATTRS = (
    ("name", "keywords"),
    ("property", "article:tag"),
    ("name", "news_keywords"),
)

_META_DATE_ATTRS = (
    ("property", "article:published_time"),
    ("name", "date"),
    ("name", "citation_publication_date"),
    ("property", "article:modified_time"),
)


def _collect_meta_values(
    soup: BeautifulSoup,
    attrs_list: tuple[tuple[str, str], ...],
    *,
    split_tags: bool = False,
) -> list[str]:
    """Collect all non-empty, deduplicated meta tag values for *attrs_list*.

    Each entry in *attrs_list* is a ``(attr_name, attr_value)`` pair used
    to match ``<meta>`` tags.  Returns values in document order, duplicates
    skipped.
    """
    seen: set[str] = set()
    values: list[str] = []
    for attr, value in attrs_list:
        tag = soup.find("meta", {attr: value})
        if tag:
            raw = tag.get("content")
            if isinstance(raw, str):
                content = raw.strip()
                if content:
                    if split_tags:
                        for token in re.split(r"[,\s/]+", content):
                            token = token.strip()
                            if token and len(token) > 1 and token not in seen:
                                seen.add(token)
                                values.append(token)
                    elif content not in seen:
                        seen.add(content)
                        values.append(content)
    return values


def _first_meta_value(
    soup: BeautifulSoup,
    attrs_list: tuple[tuple[str, str], ...],
) -> str | None:
    """Return the first non-empty ``content`` value matching *attrs_list*."""
    for attr, value in attrs_list:
        tag = soup.find("meta", {attr: value})
        if tag:
            raw = tag.get("content")
            if isinstance(raw, str) and raw.strip():
                return raw.strip()
    return None


def _extract_meta(soup: BeautifulSoup) -> dict[str, Any]:
    """Extract HTML meta tags from *soup*.

    Returns the same shape as ``extract_article()`` but without ``content_text``.
    """
    result: dict[str, Any] = {
        "image_candidates": [],
        "authors": [],
        "tags": [],
        "meta_description": None,
        "published_at": None,
    }

    # Image candidates from <meta> tags
    seen_urls: set[str] = set()
    for img_url in _collect_meta_values(soup, _META_IMAGE_ATTRS):
        seen_urls.add(img_url)
        result["image_candidates"].append(
            {"url": img_url, "type": "image/og"}
        )

    # Also look for <link rel="image_src">
    link_tag = soup.find("link", rel="image_src")
    if link_tag:
        link_href = link_tag.get("href")
        if isinstance(link_href, str) and link_href.strip() and link_href.strip() not in seen_urls:
            href = link_href.strip()
            result["image_candidates"].append(
                {"url": href, "type": "image/unknown"}
            )

    # Meta description
    result["meta_description"] = _first_meta_value(soup, _META_DESC_ATTRS)

    # Authors
    result["authors"] = _collect_meta_values(soup, _META_AUTHOR_ATTRS)

    # Tags / keywords (comma-separated)
    result["tags"] = _collect_meta_values(soup, _META_TAG_ATTRS, split_tags=True)

    # Published date
    result["published_at"] = _first_meta_value(soup, _META_DATE_ATTRS)

    return result


def _merge_into_item(item: dict[str, Any], extracted: dict[str, Any]) -> None:
    """Merge *extracted* fields into *item*, preserving existing non-None values.

    Only overwrites fields that are ``None`` or empty in the original item.
    """
    # content_text — only set if currently empty and we got a meaningful body
    if not item.get("content_text") and extracted.get("content_text"):
        item["content_text"] = extracted["content_text"]

    # image_candidates — merge (avoid duplicates by URL)
    if extracted.get("image_candidates"):
        existing_urls = {
            c.get("url") for c in (item.get("image_candidates") or []) if c.get("url")
        }
        for cand in extracted["image_candidates"]:
            if cand.get("url") and cand["url"] not in existing_urls:
                item.setdefault("image_candidates", []).append(cand)
                existing_urls.add(cand["url"])

    # authors — merge (avoid duplicates)
    if extracted.get("authors"):
        existing_authors = set(item.get("authors") or [])
        for author in extracted["authors"]:
            if author and author not in existing_authors:
                item.setdefault("authors", []).append(author)
                existing_authors.add(author)

    # tags — merge (avoid duplicates)
    if extracted.get("tags"):
        existing_tags = set(item.get("tags") or [])
        for tag in extracted["tags"]:
            if tag and tag not in existing_tags:
                item.setdefault("tags", []).append(tag)
                existing_tags.add(tag)

    # meta_description — only if item has no summary or very short summary
    if extracted.get("meta_description"):
        summary = item.get("summary") or ""
        if len(summary) < 50:
            item["meta_description"] = extracted["meta_description"]

    # published_at — only if item has no published_at
    if not item.get("published_at") and extracted.get("published_at"):
        item["published_at"] = extracted["published_at"]


def _enrichment_config(config: dict[str, Any] | None) -> dict[str, Any]:
    """Read enrichment config from the main config dict."""
    if not config:
        return {}
    enrich = config.get("enrichment", {})
    if not isinstance(enrich, dict):
        enrich = {}
    return enrich