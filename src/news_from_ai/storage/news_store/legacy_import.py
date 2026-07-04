"""Idempotent import of legacy JSON and SQLite data into the unified news_store.

Each file is recorded in the legacy_imports table with its SHA-256.
Same hash = skip (already imported). Different hash = stop with guidance.
Each date is an independent transaction.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.storage.json_io import read_json
from news_from_ai.storage.news_store.dedup import make_dedup_key
from news_from_ai.storage.news_store.models import (
    ArtifactSnapshot,
    DailyIntegration,
    IntegrationItem,
    LegacyImport,
    NewsItem,
    Source,
    SynthesisRun,
)
from news_from_ai.storage.news_store.repository import NewsRepository, NewsRepositoryError
from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository
from news_from_ai.storage.paths import DatePaths, date_paths

logger = logging.getLogger(__name__)


class _ImportRollback(Exception):
    def __init__(self, result: dict[str, Any]) -> None:
        self.result = result


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


# ─── Importers per file type ──────────────────────────────


def _import_raw_json(
    repo: NewsRepository,
    paths: DatePaths,
    date: str,
) -> int:
    """Import raw.json into news_items and news_observations.

    Returns number of items imported.
    """
    if not paths.raw_json.exists():
        return 0
    data = read_json(paths.raw_json)
    if not isinstance(data, list):
        logger.warning("raw.json is not a list, skipping")
        return 0

    count = 0
    for item_data in data:
        if not isinstance(item_data, dict):
            continue
        dedup_key = make_dedup_key(
            source_id=item_data.get("source_id", "unknown"),
            title=item_data.get("title", ""),
            publish_date=item_data.get("published_at", date),
            url=item_data.get("url"),
            external_id=item_data.get("external_id"),
        )
        existing = repo.find_news_item_by_dedup_key(dedup_key)
        if existing is None:
            ni = NewsItem.from_dict({
                "dedup_key": dedup_key,
                "source_id": item_data.get("source_id", "unknown"),
                "source_name": item_data.get("source_name", ""),
                "source_type": item_data.get("source_type", ""),
                "source_tier": item_data.get("source_tier", "secondary"),
                "lang": item_data.get("lang", "en"),
                "title": item_data.get("title", ""),
                "url": item_data.get("url", ""),
                "summary": item_data.get("summary", ""),
                "published_at": item_data.get("published_at", ""),
                "crawled_at": item_data.get("crawled_at", ""),
                "authors": item_data.get("authors", []),
                "tags": item_data.get("tags", []),
                "content_text": item_data.get("content_text", ""),
                "external_links": item_data.get("external_links", []),
                "image_candidates": item_data.get("image_candidates", []),
                "source_rank": item_data.get("source_rank"),
                "source_heat": item_data.get("source_heat"),
                "observed_at": item_data.get("observed_at", ""),
            })
            try:
                repo.add_news_item(ni)
                count += 1
            except NewsRepositoryError:
                pass

    # Ensure sources exist
    source_ids = set()
    for item_data in data:
        if isinstance(item_data, dict):
            sid = item_data.get("source_id", "")
            if sid and sid not in source_ids:
                source_ids.add(sid)
                try:
                    repo.add_source(Source(
                        id=sid,
                        name=str(item_data.get("source_name", sid)),
                        type=item_data.get("source_type", "unknown"),
                        tier=item_data.get("source_tier", "secondary"),
                        lang=item_data.get("lang", "en"),
                    ))
                except NewsRepositoryError:
                    pass  # Already exists

    return count


def _import_decision_files(
    repo: NewsRepository,
    paths: DatePaths,
    date: str,
) -> int:
    """Import review_decisions.json and selected.json into integration_items.

    Returns number of decisions imported.
    """
    if not paths.review_decisions_json.exists():
        # Try selected.json
        if not paths.selected_json.exists():
            return 0
        data = read_json(paths.selected_json)
        if not isinstance(data, dict):
            return 0
        items = data.get("items", [])
        if not isinstance(items, list):
            return 0
        # Create daily integration if needed
        di = repo.get_daily_integration(date)
        if di is None:
            repo.add_or_update_daily_integration(DailyIntegration(
                business_date=date, status="closed", version=1,
            ))
            di = repo.get_daily_integration(date)
        assert di is not None
        count = 0
        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = item.get("id", "")
            if not item_id:
                continue
            existing_news = _resolve_legacy_news_item(repo, paths, date, item_id)
            if existing_news is None:
                logger.warning("Selected item references unknown news_item %s, skipping", item_id)
                continue
            try:
                repo.add_integration_item(IntegrationItem(
                    integration_id=di.id,
                    news_item_id=existing_news.id,
                    decision="added",
                    origin="legacy_import",
                ))
                count += 1
            except NewsRepositoryError:
                pass
        return count

    data = read_json(paths.review_decisions_json)
    if not isinstance(data, dict):
        return 0
    items = data.get("items", [])
    if not isinstance(items, list):
        return 0

    di = repo.get_daily_integration(date)
    if di is None:
        # Legacy data with decisions is considered closed (historical)
        repo.add_or_update_daily_integration(DailyIntegration(
            business_date=date, status="closed",
            version=1,
        ))
        di = repo.get_daily_integration(date)
    assert di is not None, f"Failed to create integration for {date}"

    count = 0
    for decision_item in items:
        if not isinstance(decision_item, dict):
            continue
        item_id = decision_item.get("item_id", "")
        if not item_id:
            continue
        # Check if the referenced news_item exists
        existing_news = _resolve_legacy_news_item(repo, paths, date, item_id)
        if existing_news is None:
            logger.warning("Legacy decision references unknown news_item %s, skipping", item_id)
            continue
        try:
            repo.add_integration_item(IntegrationItem(
                integration_id=di.id,
                news_item_id=existing_news.id,
                decision=decision_item.get("decision", "added"),
                reason=decision_item.get("reason", ""),
                tags_feedback=decision_item.get("tags_feedback", []),
                origin=decision_item.get("origin", "legacy_import"),
                decided_at=decision_item.get("decided_at", ""),
            ))
            count += 1
        except NewsRepositoryError:
            pass
    return count


def _resolve_legacy_news_item(
    repo: NewsRepository,
    paths: DatePaths,
    date: str,
    item_id: str,
) -> NewsItem | None:
    direct = repo.get_news_item(item_id)
    if direct is not None:
        return direct
    for candidate_path in (paths.candidate_json, paths.localized_candidate_json):
        if not candidate_path.exists():
            continue
        data = read_json(candidate_path)
        categories = data.get("categories", {}) if isinstance(data, dict) else {}
        for category in categories.values():
            if not isinstance(category, dict):
                continue
            for item in category.get("items", []):
                if not isinstance(item, dict) or item.get("id") != item_id:
                    continue
                key = make_dedup_key(
                    source_id=str(item.get("source_id", "unknown")),
                    title=str(item.get("title", "")),
                    publish_date=str(item.get("published_at", date)),
                    url=item.get("url"),
                    external_id=item.get("external_id"),
                )
                return repo.find_news_item_by_dedup_key(key)
    return None


def _import_synthesis_files(
    repo: NewsRepository,
    paths: DatePaths,
    date: str,
) -> bool:
    """Import synthesis_pack.json, topic_index.json, evidence_index.json as snapshots.

    Returns True if at least one file was imported.
    """
    if not paths.synthesis_pack_json.exists():
        return False

    # Check/create daily integration
    di = repo.get_daily_integration(date)
    if di is None:
        repo.add_or_update_daily_integration(DailyIntegration(
            business_date=date, status="closed", version=1,
        ))
        di = repo.get_daily_integration(date)
    assert di is not None, f"Failed to create integration for {date}"

    # Create synthesis run for current version
    generation_id = f"legacy-import-{date}"
    repo.add_or_update_synthesis_run(SynthesisRun(
        integration_id=di.id,
        source_version=di.version,
        status="ready",
        generation_id=generation_id,
        completed_at=_now_iso(),
    ))

    # Create artifact snapshot
    files_to_snapshot = [
        ("synthesis_pack.json", paths.synthesis_pack_json),
        ("topic_index.json", paths.topic_index_json),
        ("evidence_index.json", paths.evidence_index_json),
    ]
    for name, file_path in files_to_snapshot:
        if file_path.exists():
            rel_path = str(
                file_path.relative_to(paths.root)
            ) if file_path.is_relative_to(paths.root) else str(file_path)
            try:
                sha256 = _file_sha256(file_path)
                idx = files_to_snapshot.index((name, file_path))
                snapshot_no = 1 + sum(1 for f_name, _ in files_to_snapshot[:idx])
                repo.add_artifact_snapshot(ArtifactSnapshot(
                    integration_id=di.id,
                    snapshot_no=snapshot_no,
                    source_version=di.version,
                    json_path=rel_path,
                    sha256=sha256,
                ))
            except NewsRepositoryError:
                pass

    return True


def _import_date(
    repo: NewsRepository | None,
    date: str,
    root: str | Path,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Import all legacy files for a single date.

    Returns a dict with import results.
    """
    root_path = Path(root)
    paths = date_paths(date, root_path)
    result: dict[str, Any] = {
        "date": date,
        "raw_items": 0,
        "decisions": 0,
        "synthesis": False,
        "errors": [],
    }

    if dry_run:
        # Just check if files exist
        result["raw_items"] = 1 if paths.raw_json.exists() else 0
        result["decisions"] = (
            1 if paths.review_decisions_json.exists() or paths.selected_json.exists() else 0
        )
        result["synthesis"] = paths.synthesis_pack_json.exists()
        return result
    assert repo is not None

    try:
        result["raw_items"] = _import_raw_json(repo, paths, date)
    except Exception as e:
        logger.exception("Failed to import raw.json for %s: %s", date, e)
        result["errors"].append(f"raw.json: {e}")

    try:
        result["decisions"] = _import_decision_files(repo, paths, date)
    except Exception as e:
        logger.exception("Failed to import decisions for %s: %s", date, e)
        result["errors"].append(f"decisions: {e}")

    try:
        result["synthesis"] = _import_synthesis_files(repo, paths, date)
    except Exception as e:
        logger.exception("Failed to import synthesis for %s: %s", date, e)
        result["errors"].append(f"synthesis: {e}")

    return result


def migrate_all_dates(
    root: str | Path = ".",
    date_list: list[str] | None = None,
    dry_run: bool = False,
) -> list[dict[str, Any]]:
    """Import legacy data for all dates (or specified dates).

    Each date is independently imported. A file is skipped if its
    SHA-256 matches an existing legacy_imports record.

    Args:
        root: Project root directory.
        date_list: List of date strings (YYYY-MM-DD). If None, scan data/.
        dry_run: If True, only report what would be imported.

    Returns:
        List of per-date import result dicts.
    """
    root_path = Path(root).resolve()
    if date_list is None:
        data_dir = root_path / "data"
        date_list = sorted(
            d.name for d in data_dir.iterdir()
            if d.is_dir() and d.name.count("-") == 2
        ) if data_dir.exists() else []
    if dry_run:
        return [
            _import_date(None, date, root_path, dry_run=True)
            for date in date_list
        ]

    repo = SQLiteNewsRepository(root_path / "news_store.db")
    repo.initialize()
    results: list[dict[str, Any]] = []

    try:
        for date in date_list:
            paths = date_paths(date, root_path)
            source_files = _legacy_source_files(paths)
            if not dry_run and _all_files_already_imported(repo, source_files, root_path):
                results.append({"date": date, "skipped": True})
                continue
            try:
                with repo.transaction():
                    result = _import_date(repo, date, root_path)
                    if result.get("errors"):
                        raise _ImportRollback(result)
                    for path in source_files:
                        source_path = str(path.relative_to(root_path))
                        if repo.get_legacy_import(source_path) is None:
                            repo.add_legacy_import(LegacyImport(
                                source_path=source_path,
                                sha256=_file_sha256(path),
                                date=date,
                            ))
                results.append(result)
            except _ImportRollback as exc:
                results.append(exc.result)

    finally:
        repo.close()

    return results


def _legacy_source_files(paths: DatePaths) -> list[Path]:
    candidates = [
        paths.raw_json,
        paths.candidate_json,
        paths.localized_candidate_json,
        paths.review_decisions_json,
        paths.selected_json,
        paths.synthesis_pack_json,
        paths.topic_index_json,
        paths.evidence_index_json,
        paths.trend_index_json,
    ]
    return [path for path in candidates if path.exists()]


def _all_files_already_imported(
    repo: NewsRepository,
    source_files: list[Path],
    root: Path,
) -> bool:
    if not source_files:
        return False
    imported = 0
    for path in source_files:
        source_path = str(path.relative_to(root))
        existing = repo.get_legacy_import(source_path)
        if existing is None:
            continue
        if existing.sha256 != _file_sha256(path):
            raise NewsRepositoryError(
                f"旧数据文件已变更，拒绝覆盖已导入记录: {source_path}",
            )
        imported += 1
    return imported == len(source_files)
