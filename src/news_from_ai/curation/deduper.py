from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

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


def group_duplicates(items: Iterable[RawItem], threshold: int = 3) -> list[GroupedRaw]:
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
