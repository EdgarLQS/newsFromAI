"""Snapshot management for daily integration close/publish (v0.29).

Publishes the current integration items as immutable snapshot files:
  - review_decisions.json
  - selected.json
  - synthesis_pack.json
  - topic_index.json
  - evidence_index.json

Files are written to a temp directory, validated, then atomically
published to output/<date>/snapshots/r<snapshot_no>/.
"""
from __future__ import annotations

import hashlib
import json
import logging
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.storage.json_io import write_json_atomic, write_text_atomic
from news_from_ai.storage.news_store.models import (
    ArtifactSnapshot,
)
from news_from_ai.storage.news_store.repository import NewsRepository
from news_from_ai.storage.paths import DatePaths

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _bundle_sha256(entries: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for entry in sorted(entries, key=lambda item: str(item["name"])):
        digest.update(str(entry["name"]).encode())
        digest.update(b"\0")
        digest.update(str(entry["sha256"]).encode())
        digest.update(b"\n")
    return digest.hexdigest()


def publish_snapshot(
    repo: NewsRepository,
    paths: DatePaths,
    date: str,
) -> dict[str, Any]:
    """Publish the current integration state as an immutable snapshot.

    Steps:
      1. Validate synthesis is ready for the current version
      2. Collect integration items + news_item details from the DB
      3. Build snapshot files (review_decisions.json, selected.json,
         synthesis_pack.json, topic_index.json, evidence_index.json)
      4. Write to a temp directory with complete validation
      5. Atomic rename to output/<date>/snapshots/r<snapshot_no>/
      6. Atomically update the legacy top-level files
      7. Record the snapshot in artifact_snapshots

    Args:
        repo: An initialized NewsRepository.
        paths: DatePaths for the target date.
        date: Business date string (YYYY-MM-DD).

    Returns:
        Dict with 'snapshot_no', 'version', 'sha256', and 'files'.
        Raises ValueError on validation failure.
    """
    di = repo.get_daily_integration(date)
    if di is None:
        raise ValueError(f"No integration data for {date}")

    if di.status == "closed":
        raise ValueError(f"Date {date} is already closed")

    # Validate synthesis is ready for current version
    syn_run = repo.get_synthesis_run(di.id, di.version)
    if syn_run is None or syn_run.status != "ready":
        raise ValueError(
            f"Synthesis for {date} v{di.version} is not ready "
            f"(status: {syn_run.status if syn_run else 'not_started'})",
        )

    # Collect integration items with details
    details = repo.list_integration_items_with_details(di.id)
    added_items = [d for d in details if d["item"].decision == "added"]

    # ── Build snapshot content ──────────────────────────────
    review_decisions = _build_review_decisions(details, date, di.version)
    selected = _build_selected(added_items, date, di.version)
    synthesis_pack = _build_synthesis_pack(added_items, date, di.version)
    topic_index = _build_topic_index(added_items, di.version)
    evidence_index = _build_evidence_index(added_items)

    snapshot_no = di.current_snapshot_no + 1
    snap_dir = paths.output_dir / "snapshots" / f"r{snapshot_no}"

    # ── Write to temp dir ───────────────────────────────────
    tmp_dir = Path(tempfile.mkdtemp(prefix=f"snapshot-{date}-"))
    previous_outputs: dict[Path, str | None] = {}
    published_snapshot = False
    try:
        files = {
            "review_decisions.json": review_decisions,
            "selected.json": selected,
            "synthesis_pack.json": synthesis_pack,
            "topic_index.json": topic_index,
            "evidence_index.json": evidence_index,
        }

        written: list[dict[str, Any]] = []
        for name, content in files.items():
            tmp_path = tmp_dir / name
            tmp_path.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
            written.append({
                "name": name,
                "sha256": _sha256_of(tmp_path),
                "size": tmp_path.stat().st_size,
            })

        # Validate all files are non-empty JSON
        for entry in written:
            if entry["size"] == 0:
                raise ValueError(f"Empty snapshot file: {entry['name']}")

        # Atomic publish: rename temp dir to target
        if snap_dir.exists():
            raise ValueError(f"Snapshot directory already exists: {snap_dir}")
        snap_dir.parent.mkdir(parents=True, exist_ok=True)
        tmp_dir.rename(snap_dir)
        published_snapshot = True

        # Atomically update each top-level compatibility file.
        for name, content in files.items():
            target = paths.output_dir / name
            previous_outputs[target] = (
                target.read_text(encoding="utf-8") if target.exists() else None
            )
            write_json_atomic(target, content)

        # One database row represents the validated multi-file bundle.
        repo.finalize_artifact_snapshot(ArtifactSnapshot(
            integration_id=di.id,
            snapshot_no=snapshot_no,
            source_version=di.version,
            json_path=str(snap_dir.relative_to(paths.root)),
            sha256=_bundle_sha256(written),
        ))

        return {
            "snapshot_no": snapshot_no,
            "version": di.version,
            "date": date,
            "files": written,
        }
    except Exception:
        if published_snapshot and snap_dir.exists():
            shutil.rmtree(snap_dir, ignore_errors=True)
        for target, previous in previous_outputs.items():
            if previous is None:
                target.unlink(missing_ok=True)
            else:
                write_text_atomic(target, previous)
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
        raise


def _build_review_decisions(
    details: list[dict[str, Any]], date: str, version: int,
) -> dict[str, Any]:
    """Build review_decisions.json from integration items."""
    items = []
    for d in details:
        item = d["item"]
        news = d["news"]
        items.append({
            "item_id": item.news_item_id,
            "decision": item.decision,
            "reason": item.reason,
            "tags_feedback": item.tags_feedback,
            "origin": item.origin,
            "decided_at": item.decided_at,
            "title": news.get("title", ""),
            "url": news.get("url", ""),
            "source_name": news.get("source_name", ""),
        })
    return {
        "date": date,
        "version": version,
        "items": items,
        "generated_at": _now_iso(),
    }


def _build_selected(
    added_items: list[dict[str, Any]], date: str, version: int,
) -> dict[str, Any]:
    """Build selected.json from added integration items."""
    items = []
    for d in added_items:
        news = d["news"]
        items.append({
            "id": news["id"],
            "title": news.get("title", ""),
            "url": news.get("url", ""),
            "source_name": news.get("source_name", ""),
            "summary": news.get("summary", ""),
            "published_at": news.get("published_at", ""),
            "tags": news.get("tags", []),
            "authors": news.get("authors", []),
        })
    return {
        "date": date,
        "version": version,
        "items": items,
        "generated_at": _now_iso(),
    }


def _build_synthesis_pack(
    added_items: list[dict[str, Any]], date: str, version: int,
) -> dict[str, Any]:
    """Build synthesis_pack.json from added integration items."""
    topics: dict[str, dict[str, Any]] = {}
    for d in added_items:
        news = d["news"]
        cluster_id = news.get("cluster_id", "_uncategorized")
        if cluster_id not in topics:
            topics[cluster_id] = {
                "topic_id": cluster_id,
                "title": news.get("title", "")[:80],
                "relevance": "high",
                "facts": [],
                "items": [],
            }
        topics[cluster_id]["items"].append({
            "item_id": news["id"],
            "title": news.get("title", ""),
            "url": news.get("url", ""),
            "source_name": news.get("source_name", ""),
            "summary": news.get("summary", ""),
            "published_at": news.get("published_at", ""),
        })

    return {
        "date": date,
        "version": version,
        "generated_at": _now_iso(),
        "topics": list(topics.values()),
        "summary": {
            "topic_count": len(topics),
            "item_count": len(added_items),
        },
    }


def _build_topic_index(
    added_items: list[dict[str, Any]], version: int,
) -> dict[str, Any]:
    """Build topic_index.json from integration items."""
    topics: dict[str, dict[str, Any]] = {}
    for d in added_items:
        news = d["news"]
        cluster_id = news.get("cluster_id", "_uncategorized")
        if cluster_id not in topics:
            topics[cluster_id] = {
                "topic_id": cluster_id,
                "subject": news.get("title", "")[:80],
                "item_ids": [],
                "source_ids": [],
            }
        topics[cluster_id]["item_ids"].append(news["id"])
        sid = news.get("source_id", "")
        if sid and sid not in topics[cluster_id]["source_ids"]:
            topics[cluster_id]["source_ids"].append(sid)

    return {
        "topics": list(topics.values()),
        "version": version,
        "generated_at": _now_iso(),
    }


def _build_evidence_index(
    added_items: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build evidence_index.json from added integration items."""
    entries: list[dict[str, Any]] = []
    for d in added_items:
        news = d["news"]
        entries.append({
            "item_id": news["id"],
            "title": news.get("title", ""),
            "url": news.get("url", ""),
            "source_name": news.get("source_name", ""),
            "summary": news.get("summary", ""),
            "published_at": news.get("published_at", ""),
        })
    return {
        "entries": entries,
        "generated_at": _now_iso(),
    }
