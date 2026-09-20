from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from typing import Any

from news_from_ai.acquisition import hn_fetcher, rss_fetcher, web_fetcher  # noqa: F401
from news_from_ai.acquisition.adapter import get_adapter, list_adapters
from news_from_ai.curation.clusters import assign_cluster
from news_from_ai.curation.deduper import group_duplicates
from news_from_ai.enrichment import enrich_raw_items
from news_from_ai.models.candidate import CandidateCategory, CandidateFile, CandidateItem
from news_from_ai.models.raw import RawItem
from news_from_ai.storage.json_io import read_json, write_json_atomic
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    CollectionRun,
    CollectionSourceResult,
    NewsItem,
    NewsObservation,
    Source,
)
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import DatePaths

logger = logging.getLogger(__name__)


def build_candidate_pool(config: dict[str, Any], paths: DatePaths) -> None:
    """Collect, enrich, persist, and deterministically deduplicate one day."""
    raw_items = _collect(config, paths)
    raw_items = _recent_editorial_items(raw_items, config, paths.date)
    raw_payload = [item.to_dict() for item in raw_items]
    enrich_raw_items(raw_payload, config=config)
    write_json_atomic(paths.raw_json, raw_payload)
    _curate(paths)


def _recent_editorial_items(
    items: list[RawItem],
    config: dict[str, Any],
    business_date: str,
) -> list[RawItem]:
    rss = config.get("acquisition", {}).get("rss", {})
    default_days = _positive_days(rss.get("freshness_filter", {}).get("max_age_days"), 2)
    source_days = {
        str(feed.get("id")): _positive_days(feed.get("max_age_days"), default_days)
        for feed in rss.get("feeds", [])
        if isinstance(feed, dict)
    }
    end = date.fromisoformat(business_date) + timedelta(days=1)
    recent = [
        item for item in items
        if _is_in_window(item, end, source_days.get(item.source_id, default_days))
    ]
    logger.info("freshness: retained %d/%d recent items", len(recent), len(items))
    return recent


def _is_in_window(item: RawItem, end: date, max_age_days: int) -> bool:
    try:
        published = datetime.fromisoformat(
            str(item.published_at or "").replace("Z", "+00:00")
        ).date()
    except ValueError:
        return False
    start = end - timedelta(days=max_age_days)
    return start <= published < end


def _positive_days(value: Any, default: int) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else default


def _collect(config: dict[str, Any], paths: DatePaths) -> list[RawItem]:
    paths.ensure_data_dir()
    repo = SQLiteNewsRepository(paths.news_store_db)
    repo.initialize()
    run = repo.add_collection_run(CollectionRun(
        date=paths.date,
        started_at=_now(),
        status="running",
    ))
    items: list[RawItem] = []
    errors: list[str] = []
    failed_source_ids: set[str] = set()
    try:
        for source_type in list_adapters():
            valid, adapter_errors, adapter_failed_ids = _collect_adapter(
                config, paths, repo, run, source_type
            )
            items.extend(valid)
            errors.extend(adapter_errors)
            failed_source_ids.update(adapter_failed_ids)
        all_sources_failed = not items and bool(errors)
        core_source_ids = _enabled_source_ids(config, tier="core")
        all_core_sources_failed = bool(core_source_ids) and core_source_ids <= failed_source_ids
        repo.update_collection_run(CollectionRun(
            id=run.id,
            date=run.date,
            started_at=run.started_at,
            completed_at=_now(),
            status=(
                "failed"
                if all_sources_failed or all_core_sources_failed or not items
                else "completed"
            ),
        ))
    finally:
        repo.close()
    if not items and errors:
        detail = "; ".join(errors[:3])
        raise ValueError(
            f"所有启用来源均采集失败：{detail}。请检查网络和 config.yaml 中的来源地址后重试。"
        )
    if all_core_sources_failed:
        detail = "; ".join(errors[:3]) or "未提供来源错误详情"
        raise ValueError(
            f"所有核心来源均采集失败：{detail}。请检查网络和 config.yaml 中的来源地址后重试。"
        )
    write_json_atomic(paths.raw_json, [item.to_dict() for item in items])
    return items


def _collect_adapter(
    config: dict[str, Any],
    paths: DatePaths,
    repo: SQLiteNewsRepository,
    run: CollectionRun,
    source_type: str,
) -> tuple[list[RawItem], list[str], set[str]]:
    try:
        items = get_adapter(source_type)().collect(config, str(paths.runtime_db))
    except Exception as exc:
        logger.warning("采集适配器失败 %s: %s", source_type, exc)
        return [], [f"{source_type}: {exc}"], _enabled_source_ids(
            config, source_type=source_type
        )
    grouped: dict[str, list[RawItem]] = {}
    for item in items:
        if item.title and item.url:
            grouped.setdefault(item.source_id, []).append(item)
    for source_items in grouped.values():
        _persist_source_items(repo, run, source_items)
    valid = [item for item in items if item.title and item.url and not item.error]
    errors = [f"{item.source_id}: {item.error}" for item in items if item.error]
    failed_source_ids = {item.source_id for item in items if item.error}
    return valid, errors, failed_source_ids


def _enabled_source_ids(
    config: dict[str, Any],
    *,
    source_type: str | None = None,
    tier: str | None = None,
) -> set[str]:
    """Return enabled, registered source IDs matching the requested filters."""
    acquisition = config.get("acquisition", {})
    sections = (("rss", "feeds", True), ("api", "sources", False))
    registered_types = set(list_adapters())
    source_ids: set[str] = set()
    for section_name, entries_key, default_enabled in sections:
        section = acquisition.get(section_name, {})
        if not isinstance(section, dict) or not section.get("enabled", default_enabled):
            continue
        entries = section.get(entries_key, [])
        if not isinstance(entries, list):
            continue
        for source in entries:
            if not isinstance(source, dict) or not source.get("enabled", True):
                continue
            if source.get("type") not in registered_types:
                continue
            if source_type is not None and source.get("type") != source_type:
                continue
            if tier is not None and source.get("tier") != tier:
                continue
            source_id = source.get("id")
            if isinstance(source_id, str) and source_id:
                source_ids.add(source_id)
    return source_ids


def _persist_source_items(
    repo: SQLiteNewsRepository,
    run: CollectionRun,
    items: list[RawItem],
) -> None:
    first = items[0]
    # Wrap the whole batch in one transaction: each repo.add_* method calls
    # _commit(), which is a no-op while a transaction is active, so we get a
    # single BEGIN IMMEDIATE/COMMIT per source instead of one commit per row.
    with repo.transaction():
        if repo.get_source(first.source_id) is None:
            repo.add_source(Source(
                id=first.source_id,
                name=first.source_name,
                type=first.source_type,
                tier=first.source_tier,
                lang=first.lang,
            ))
        for raw_item in items:
            news_item = _get_or_add_news_item(repo, raw_item, run.date)
            repo.add_news_observation(NewsObservation(
                run_id=run.id,
                news_item_id=news_item.id,
                observed_at=raw_item.observed_at or raw_item.crawled_at,
                source_rank=raw_item.source_rank,
                source_heat=raw_item.source_heat,
            ))
        repo.add_collection_source_result(CollectionSourceResult(
            run_id=run.id,
            source_id=first.source_id,
            item_count=len(items),
            completed_at=_now(),
        ))


def _get_or_add_news_item(
    repo: SQLiteNewsRepository,
    item: RawItem,
    business_date: str,
) -> NewsItem:
    dedup_key = make_dedup_key(
        source_id=item.source_id,
        title=item.title,
        publish_date=item.published_at or business_date,
        url=item.url,
        external_id=item.external_id,
    )
    existing = repo.find_news_item_by_dedup_key(dedup_key)
    if existing is not None:
        return existing
    payload = item.to_dict()
    payload["dedup_key"] = dedup_key
    return repo.add_news_item(NewsItem.from_dict(payload))


def _curate(paths: DatePaths) -> None:
    raw_items = [RawItem.from_dict(item) for item in read_json(paths.raw_json)]
    candidate = _build_unranked_candidates(raw_items, paths)
    write_json_atomic(paths.candidate_json, candidate.to_dict())


def _build_unranked_candidates(
    raw_items: list[RawItem],
    paths: DatePaths,
) -> CandidateFile:
    category = CandidateCategory(
        name="待编辑候选",
        description="仅做确定性去重，未进行价值筛选、评分或截断",
        order=1,
    )
    for index, group in enumerate(group_duplicates(raw_items), start=1):
        category.items.append(_candidate_from_group(group, paths, index))
    return CandidateFile(
        date=paths.date,
        generated_at=_now(),
        stats={"total_crawled": len(raw_items), "deduplicated_candidates": len(category.items)},
        categories={"inbox": category},
    )


def _candidate_from_group(group: Any, paths: DatePaths, index: int) -> CandidateItem:
    cluster_id, first_seen, event_status, repeat_count = assign_cluster(
        group,
        paths.date,
        seen_db=paths.seen_titles_db,
        clusters_db=paths.story_clusters_db,
    )
    item = group.primary
    return CandidateItem(
        id=f"inbox-{index:03d}",
        cluster_id=cluster_id,
        category="inbox",
        title=item.title,
        summary=item.summary,
        source_id=item.source_id,
        source_name=item.source_name,
        source_type=item.source_type,
        source_tier=item.source_tier,
        source_role=item.source_role,
        url=item.url,
        published_at=item.published_at or item.crawled_at,
        first_seen=first_seen,
        repeat_count=repeat_count,
        multi_sources=group.multi_sources,
        event_status=event_status,
        freshness_status="unreviewed",
        score=0,
        score_breakdown={},
        priority_label="unreviewed",
        lang=item.lang,
        tags=item.tags[:],
        authors=item.authors[:],
        has_materials=bool(item.content_text or item.external_links or item.image_candidates),
        content_excerpt=_excerpt(item.content_text),
        external_links=item.external_links[:],
        image_candidates=item.image_candidates[:],
    )


def _excerpt(content: str | None, limit: int = 6000) -> str | None:
    if not content:
        return None
    return content[:limit]


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
