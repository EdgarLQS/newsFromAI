from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from news_from_ai.curation.normalize import hamming_distance, normalize_title, simhash
from news_from_ai.models.raw import RawItem


@dataclass
class GroupedRaw:
    primary: RawItem
    items: list[RawItem]
    normalized_title: str
    title_hash: int

    @property
    def multi_sources(self) -> list[str]:
        sources = []
        for item in self.items:
            if item.source_id not in sources:
                sources.append(item.source_id)
        return sources


def group_duplicates(
    items: Iterable[RawItem],
    threshold: int = 3,
    exclusions: list[dict[str, Any]] | None = None,
) -> list[GroupedRaw]:
    groups: list[GroupedRaw] = []
    by_normalized: dict[str, GroupedRaw] = {}
    for item in items:
        if item.error or not item.title:
            continue
        normalized = normalize_title(item.title)
        title_hash = simhash(normalized)
        exact = by_normalized.get(normalized)
        if exact:
            exact.items.append(item)
            continue
        matched = None
        for group in groups:
            if hamming_distance(title_hash, group.title_hash) < threshold:
                if exclusions and _is_excluded(item, group, exclusions):
                    continue
                matched = group
                break
        if matched:
            matched.items.append(item)
        else:
            group = GroupedRaw(
                primary=item,
                items=[item],
                normalized_title=normalized,
                title_hash=title_hash,
            )
            groups.append(group)
            by_normalized[normalized] = group
    return groups


def _is_excluded(
    item: RawItem,
    group: GroupedRaw,
    exclusions: list[dict[str, Any]],
) -> bool:
    """Check if the item should NOT be merged into *group* based on exclusion pairs.

    An exclusion pair [A, B] skips the merge when ALL titles in the group-text
    contain A (common topic/company) but only SOME contain B (distinguishing topic).
    """
    item_text = (item.title + " " + item.summary).lower()
    group_texts = [
        (i.title + " " + i.summary).lower() for i in group.items
    ]

    for exclusion in exclusions:
        pair = exclusion.get("pair", [])
        if len(pair) < 2:
            continue
        a, b = pair[0].lower(), pair[1].lower()

        # Both the candidate and the group must contain A
        if a not in item_text:
            continue
        if not any(a in gt for gt in group_texts):
            continue

        # Only ONE side contains B → exclusion applies
        item_has_b = b in item_text
        group_has_b = any(b in gt for gt in group_texts)
        if item_has_b != group_has_b:
            return True

    return False
