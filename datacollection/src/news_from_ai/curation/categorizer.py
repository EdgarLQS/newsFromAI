from __future__ import annotations

from typing import Any

from news_from_ai.config.defaults import DEFAULT_CATEGORY


def categorize(config: dict[str, Any], title: str, summary: str = "") -> str:
    haystack = f"{title} {summary}".lower()
    best_count = 0
    best_category = DEFAULT_CATEGORY

    for category in sorted(
        config["curation"]["categories"],
        key=lambda item: item.get("order", 0),
    ):
        count = sum(
            1 for keyword in category.get("keywords", [])
            if str(keyword).lower() in haystack
        )
        if count > best_count:
            best_count = count
            best_category = category["id"]

    return best_category

