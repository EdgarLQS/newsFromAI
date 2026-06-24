from __future__ import annotations

import re
from typing import Any

from news_from_ai.models.raw import RawItem

_PROMOTIONAL_PATTERNS = re.compile(
    r"(?:save\s+up\s+to|save\s+\$|coupon|promo\b|"
    r"free\s+ticket|register\s+now|sign\s+up\s+now|buy\s+now|"
    r"limited[\s-]time\s+offer|early[\s-]bird|days?\s+left\s+to)",
    re.IGNORECASE,
)


def is_promotional(item: RawItem) -> bool:
    """Check if content appears to be promotional / advertising."""
    combined = f"{item.title} {item.summary}"
    return bool(_PROMOTIONAL_PATTERNS.search(combined))


def has_keyword_match(config: dict[str, Any], item: RawItem) -> bool:
    """Check if item matches at least one keyword across all categories."""
    haystack = f"{item.title} {item.summary}".lower()
    for category in config.get("curation", {}).get("categories", []):
        for keyword in category.get("keywords", []):
            if str(keyword).lower() in haystack:
                return True
    return False


def filter_relevant_items(
    config: dict[str, Any],
    items: list[RawItem],
) -> tuple[list[RawItem], dict[str, int]]:
    """Filter out non-relevant and promotional items.

    Returns (kept_items, stats) where stats has counts of rejected items.
    """
    kept: list[RawItem] = []
    rejected_no_keyword = 0
    rejected_promotional = 0

    for item in items:
        if is_promotional(item):
            rejected_promotional += 1
            continue
        if not has_keyword_match(config, item):
            rejected_no_keyword += 1
            continue
        kept.append(item)

    stats = {
        "rejected_no_keyword": rejected_no_keyword,
        "rejected_promotional": rejected_promotional,
    }
    return kept, stats
