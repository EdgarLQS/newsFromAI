from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.config.defaults import DEFAULT_CATEGORY
from news_from_ai.curation.categorizer import categorize
from news_from_ai.curation.clusters import assign_cluster
from news_from_ai.curation.deduper import group_duplicates
from news_from_ai.curation.relevance_filter import filter_relevant_items
from news_from_ai.curation.scorer import freshness_status, score_item
from news_from_ai.models.candidate import CandidateCategory, CandidateFile, CandidateItem
from news_from_ai.models.raw import RawItem


def _content_excerpt(content_text: str | None, max_len: int = 150) -> str | None:
    """Extract a short excerpt from content_text (first ~max_len chars at sentence boundary)."""
    if not content_text:
        return None
    if len(content_text) <= max_len:
        return content_text
    for sep in ("。", ".\n", ". ", "\n", " "):
        cutoff = content_text.rfind(sep, 0, max_len)
        if cutoff != -1:
            return content_text[: cutoff + len(sep)].rstrip()
    return content_text[:max_len].rstrip() + "..."


def curate_raw_items(
    config: dict[str, Any],
    raw_items: list[RawItem],
    run_date: str,
    seen_db: str | Path,
    clusters_db: str | Path,
) -> CandidateFile:
    categories = {
        category["id"]: CandidateCategory(
            name=category["name"],
            description=category.get("description", ""),
            order=int(category.get("order", 0)),
        )
        for category in sorted(
            config["curation"]["categories"],
            key=lambda item: item.get("order", 0),
        )
    }
    limits = config.get("curation", {}).get("limits", {})
    max_per_category = int(limits.get("max_items_per_category", 8))
    max_total = int(limits.get("max_total_items", 30))
    exclusions = config.get("curation", {}).get("cluster_exclusions")

    total_crawled = len(raw_items)
    raw_items, relevance_stats = filter_relevant_items(config, raw_items)
    grouped = group_duplicates(raw_items, exclusions=exclusions)
    candidates: list[CandidateItem] = []
    for group in grouped:
        cluster_id, first_seen, event_status, repeat_count = assign_cluster(
            group, run_date, seen_db=seen_db, clusters_db=clusters_db
        )
        primary = group.primary
        freshness = freshness_status(primary.published_at or primary.crawled_at, primary.crawled_at)
        category_id = categorize(config, primary.title, primary.summary)
        multi_sources = group.multi_sources
        score, breakdown, label = score_item(
            config,
            source_tier=primary.source_tier,
            event_status=event_status,
            freshness=freshness,
            multi_sources=multi_sources,
            summary=primary.summary,
            # v0.26: basic trend/interest from cluster metadata
            trend_score=_compute_trend_score(event_status, repeat_count),
            interest_score=_compute_interest_score(repeat_count, len(multi_sources)),
        )
        candidates.append(
            CandidateItem(
                id="",
                cluster_id=cluster_id,
                category=category_id,
                title=primary.title,
                summary=primary.summary,
                source_id=primary.source_id,
                source_name=primary.source_name,
                source_type=primary.source_type,
                source_tier=primary.source_tier,
                url=primary.url,
                published_at=primary.published_at or primary.crawled_at,
                first_seen=first_seen,
                repeat_count=repeat_count,
                multi_sources=multi_sources,
                event_status=event_status,
                freshness_status=freshness,
                score=score,
                score_breakdown=breakdown,
                priority_label=label,
                # v0.10 material enhancement fields from primary item
                tags=primary.tags[:] if hasattr(primary, 'tags') else [],
                authors=primary.authors[:] if hasattr(primary, 'authors') else [],
                has_materials=bool(
                    (hasattr(primary, 'tags') and primary.tags)
                    or (hasattr(primary, 'authors') and primary.authors)
                    or (hasattr(primary, 'content_text') and primary.content_text)
                    or (hasattr(primary, 'external_links') and primary.external_links)
                    or (hasattr(primary, 'image_candidates') and primary.image_candidates)
                ),
                content_excerpt=_content_excerpt(
                    primary.content_text if hasattr(primary, 'content_text') else None,
                ),
                external_links=(
                    primary.external_links[:] if hasattr(primary, 'external_links') else []
                ),
                image_candidates=(
                    primary.image_candidates[:] if hasattr(primary, 'image_candidates') else []
                ),
            )
        )

    candidates.sort(key=_candidate_sort_key)
    selected_count = 0
    category_counts = {category_id: 0 for category_id in categories}
    # Ensure DEFAULT_CATEGORY key exists even if not in config's category list
    if DEFAULT_CATEGORY not in categories:
        categories[DEFAULT_CATEGORY] = CandidateCategory(
            name=DEFAULT_CATEGORY,
            description="Default category for unclassified items",
            order=999,
        )
    if DEFAULT_CATEGORY not in category_counts:
        category_counts[DEFAULT_CATEGORY] = 0
    selected_items: list[CandidateItem] = []
    for item in candidates:
        if selected_count >= max_total:
            break
        if item.category not in categories:
            item.category = DEFAULT_CATEGORY
        if category_counts[item.category] >= max_per_category:
            continue
        category_counts[item.category] += 1
        selected_count += 1
        item.id = f"{item.category}-{category_counts[item.category]:03d}"
        categories[item.category].items.append(item)
        selected_items.append(item)

    # v0.5.1: 候选池诊断分布
    source_distribution: dict[str, int] = {}
    source_name_distribution: dict[str, int] = {}
    event_status_distribution: dict[str, int] = {}
    category_distribution: dict[str, int] = {}
    for item in selected_items:
        source_distribution[item.source_id] = source_distribution.get(item.source_id, 0) + 1
        source_name_distribution[item.source_name] = (
            source_name_distribution.get(item.source_name, 0) + 1
        )
        event_status_distribution[item.event_status] = (
            event_status_distribution.get(item.event_status, 0) + 1
        )
        category_distribution[item.category] = category_distribution.get(item.category, 0) + 1

    stats: dict[str, Any] = {
        "total_crawled": total_crawled,
        "rejected_no_keyword": relevance_stats["rejected_no_keyword"],
        "rejected_promotional": relevance_stats["rejected_promotional"],
        "new_items": sum(1 for item in candidates if item.event_status == "new_event"),
        "repeated_items": sum(1 for item in candidates if item.event_status == "repeated"),
        "expired_items": sum(
            1 for item in candidates if item.freshness_status in {"yesterday", "older"}
        ),
        "selected_pool": selected_count,
        # v0.5.1: 分布统计
        "source_distribution": source_distribution,
        "source_name_distribution": source_name_distribution,
        "event_status_distribution": event_status_distribution,
        "category_distribution": category_distribution,
    }
    return CandidateFile(
        date=run_date,
        generated_at=datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        stats=stats,
        categories=categories,
    )


def _candidate_sort_key(item: CandidateItem) -> tuple:
    return (
        -item.score,
        item.event_status != "new_event",
        -_published_timestamp(item.published_at),
    )


def _published_timestamp(value: str) -> float:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.timestamp()


def _compute_trend_score(event_status: str, repeat_count: int) -> int:
    """Compute a basic trend score from available cluster metadata at curation time.

    New events get a small boost; repeated/ongoing events with high mention
    counts get a larger boost. Range: 0-5.
    """
    if event_status == "new_event":
        return 1
    if event_status == "ongoing_update":
        return 2 + min(3, repeat_count)
    if event_status == "repeated":
        return 1 + min(2, repeat_count)
    return 0


def _compute_interest_score(repeat_count: int, source_count: int) -> int:
    """Compute a basic interest score from available metadata.

    Higher repeat counts and more sources = more interesting. Range: 0-5.
    """
    return min(5, repeat_count + source_count)
