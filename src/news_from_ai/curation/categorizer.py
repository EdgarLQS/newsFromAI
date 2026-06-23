from __future__ import annotations

from typing import Any

from news_from_ai.config.defaults import DEFAULT_CATEGORY


def categorize(config: dict[str, Any], title: str, summary: str = "") -> str:
    haystack = f"{title} {summary}".lower()
    for category in sorted(config["curation"]["categories"], key=lambda item: item.get("order", 0)):
        for keyword in category.get("keywords", []):
            if str(keyword).lower() in haystack:
                return category["id"]
    return DEFAULT_CATEGORY

