"""URL normalization and dedup key generation.

Dedup key order of precedence:
1. Source external ID (if available)
2. Normalized URL (with tracking params removed)
3. SHA-256 of source_id + normalized title + publish date
"""
from __future__ import annotations

import hashlib
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from news_from_ai.curation.normalize import normalize_title

# Tracking parameters to strip from URLs
TRACKING_PARAMS = frozenset({
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "gclsrc", "dclid", "msclkid", "twclid",
    "igshid", "mc_eid", "ysclid",
})

# Default ports to remove
DEFAULT_PORTS = {"http": 80, "https": 443}


def remove_tracking_params(url: str) -> str:
    """Remove known tracking parameters from a URL query string."""
    parsed = urlparse(url)
    if not parsed.query:
        return url
    params = parse_qs(parsed.query, keep_blank_values=True)
    filtered = {k: v for k, v in params.items() if k.lower() not in TRACKING_PARAMS}
    new_query = urlencode(filtered, doseq=True) if filtered else ""
    return urlunparse(parsed._replace(query=new_query))


def normalize_url(url: str) -> str:
    """Normalize a URL for dedup comparison.

    - Lowercase hostname
    - Remove fragment
    - Remove default ports (80 for http, 443 for https)
    - Remove trailing slash from path
    - Remove tracking parameters

    Raises ValueError if the URL has no recognizable hostname.
    """
    url = remove_tracking_params(url)
    parsed = urlparse(url)
    # Lowercase scheme and hostname
    scheme = parsed.scheme.lower()
    if parsed.hostname is None:
        raise ValueError(f"URL has no hostname: {url}")
    hostname = parsed.hostname.lower()
    # Remove default port
    port = parsed.port
    if port and DEFAULT_PORTS.get(scheme) == port:
        port = None
    # Rebuild netloc
    netloc = hostname
    if port is not None:
        netloc = f"{hostname}:{port}"
    # Remove trailing slash from path (except root "/")
    path = parsed.path.rstrip("/") if parsed.path != "/" else parsed.path
    # Rebuild without fragment
    cleaned = urlunparse((
        scheme,
        netloc,
        path,
        parsed.params,
        parsed.query,
        "",  # fragment removed
    ))
    return cleaned


def make_dedup_key(
    source_id: str,
    title: str,
    publish_date: str,
    url: str | None = None,
    external_id: str | None = None,
) -> str:
    """Generate a deterministic dedup key for a news item.

    Order of precedence:
    1. source external ID, scoped by source_id
    2. normalized URL, scoped by source_id and publish_date
    3. normalized title, scoped by source_id and publish_date
    """
    if external_id and external_id.strip():
        raw = f"{source_id}|external|{external_id.strip()}"
    elif url:
        try:
            normalized_url = normalize_url(url)
        except ValueError:
            normalized_url = None
        if normalized_url:
            raw = f"{source_id}|{normalized_url}|{publish_date}"
        else:
            normalized_title = normalize_title(title)
            raw = f"{source_id}|{normalized_title}|{publish_date}"
    else:
        normalized_title = normalize_title(title)
        raw = f"{source_id}|{normalized_title}|{publish_date}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
