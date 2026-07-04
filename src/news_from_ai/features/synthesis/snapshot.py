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

from news_from_ai.features.selection.models import ReviewDecision, ReviewDecisionsFile
from news_from_ai.features.synthesis.schema import (
    EvidenceIndex,
    FactEntry,
    KeyFact,
    SourceSnapshot,
    SynthesisPack,
    SynthesisTopic,
    TopicEntry,
    TopicIndex,
)
from news_from_ai.models.candidate import CandidateItem
from news_from_ai.models.selected import SelectedFile
from news_from_ai.storage.json_io import read_json, write_json_atomic, write_text_atomic
from news_from_ai.storage.news_store.models import ArtifactSnapshot
from news_from_ai.storage.news_store.repository import NewsRepository
from news_from_ai.storage.paths import DatePaths

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_json_file(path: Path) -> None:
    """Validate that a snapshot file is non-empty and decodes as JSON."""
    if path.stat().st_size == 0:
        raise ValueError(f"Empty snapshot file: {path.name}")
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON snapshot file: {path.name}") from exc


def _load_json_dict(path: Path) -> dict[str, Any]:
    try:
        data = read_json(str(path))
    except (
        FileNotFoundError,
        PermissionError,
        OSError,
        ValueError,
        TypeError,
        json.JSONDecodeError,
    ):
        return {}
    return data if isinstance(data, dict) else {}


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
    selected_at, selection_generation_id = _selection_metadata(paths, date)
    generation_id = syn_run.generation_id or f"syn-{date}-v{di.version}"
    created_at = syn_run.completed_at or _now_iso()
    source_snapshot = _build_source_snapshot(added_items, selected_at)

    # ── Build snapshot content ──────────────────────────────
    review_decisions = _build_review_decisions(
        details,
        date,
        selection_generation_id,
        str(_load_json_dict(paths.review_decisions_json).get("candidate_revision") or ""),
        created_at,
    )
    selected = _build_selected(added_items, date, selected_at)
    selected_content = selected.to_dict() | {
        "selection_generation_id": selection_generation_id,
    }
    synthesis_pack = _build_synthesis_pack(
        added_items,
        date,
        generation_id,
        selection_generation_id,
        created_at,
        source_snapshot,
    )
    topic_index = _build_topic_index(
        added_items,
        date,
        generation_id,
        selection_generation_id,
    )
    evidence_index = _build_evidence_index(
        added_items,
        date,
        generation_id,
        selection_generation_id,
    )

    _validate_snapshot_models(
        review_decisions,
        selected_content,
        synthesis_pack,
        topic_index,
        evidence_index,
    )

    snapshot_no = di.current_snapshot_no + 1
    snapshots_parent = paths.output_dir / "snapshots"
    snap_dir = snapshots_parent / f"r{snapshot_no}"

    # ── Write to temp dir ───────────────────────────────────
    snapshots_parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix=f".snapshot-{date}-", dir=snapshots_parent))
    previous_outputs: dict[Path, str | None] = {}
    published_snapshot = False
    try:
        files = {
            "review_decisions.json": review_decisions.to_dict(),
            "selected.json": selected_content,
            "synthesis_pack.json": synthesis_pack.to_dict(),
            "topic_index.json": topic_index.to_dict(),
            "evidence_index.json": evidence_index.to_dict(),
        }

        written: list[dict[str, Any]] = []
        for name, content in files.items():
            tmp_path = tmp_dir / name
            tmp_path.write_text(
                json.dumps(content, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            _validate_json_file(tmp_path)
            written.append({
                "name": name,
                "sha256": _sha256_of(tmp_path),
                "size": tmp_path.stat().st_size,
            })

        bundle_sha = _bundle_sha256(written)

        # Atomic publish: rename temp dir to target on the same filesystem.
        if snap_dir.exists():
            raise ValueError(f"Snapshot directory already exists: {snap_dir}")
        tmp_dir.rename(snap_dir)
        published_snapshot = True

        # Atomically update each top-level compatibility file.
        for name, content in files.items():
            target = paths.output_dir / name
            previous_outputs[target] = (
                target.read_text(encoding="utf-8") if target.exists() else None
            )
            write_json_atomic(target, content)
            _validate_json_file(target)

        # One database row represents the validated multi-file bundle.
        repo.finalize_artifact_snapshot(ArtifactSnapshot(
            integration_id=di.id,
            snapshot_no=snapshot_no,
            source_version=di.version,
            json_path=str(snap_dir.relative_to(paths.root)),
            sha256=bundle_sha,
        ))

        return {
            "snapshot_no": snapshot_no,
            "version": di.version,
            "date": date,
            "sha256": bundle_sha,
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
    details: list[dict[str, Any]],
    date: str,
    selection_generation_id: str,
    candidate_revision: str,
    decided_at: str,
) -> ReviewDecisionsFile:
    """Build review_decisions.json from integration items."""
    items: list[ReviewDecision] = []
    for d in details:
        item = d["item"]
        news = d["news"]
        item_decided_at = item.decided_at or decided_at
        items.append(ReviewDecision(
            item_id=item.news_item_id,
            cluster_id=str(news.get("cluster_id") or item.news_item_id),
            source_hash=_source_hash(news),
            decision=item.decision,
            origin=item.origin,
            reason=item.reason,
            tags_feedback=list(item.tags_feedback or []),
            decided_at=item_decided_at,
        ))
    return ReviewDecisionsFile(
        date=date,
        candidate_revision=candidate_revision,
        selection_generation_id=selection_generation_id,
        items=items,
    )


def _build_selected(
    added_items: list[dict[str, Any]],
    date: str,
    selected_at: str,
) -> SelectedFile:
    """Build selected.json from added integration items."""
    items: list[CandidateItem] = []
    for d in added_items:
        news = d["news"]
        item = CandidateItem(
            id=str(news["id"]),
            cluster_id=str(news.get("cluster_id") or news["id"]),
            category=str(news.get("cluster_subject") or news.get("cluster_id") or "uncategorized"),
            title=str(news.get("title", "")),
            summary=str(news.get("summary", "")),
            source_id=str(news.get("source_id", "unknown")),
            source_name=str(news.get("source_name", news.get("source_id", "unknown"))),
            source_type=str(news.get("source_type", "unknown")),
            source_tier=str(news.get("source_tier", "secondary")),
            url=str(news.get("url") or news["id"]),
            published_at=str(news.get("published_at") or selected_at),
            first_seen=str(news.get("published_at") or selected_at),
            repeat_count=1,
            multi_sources=[str(news.get("source_name", news.get("source_id", "unknown")))],
            event_status="new",
            freshness_status="fresh",
            score=0,
            score_breakdown={"content_quality": 0, "trend": 0, "interest": 0},
            priority_label="medium",
            lang=str(news.get("lang", "en") or "en"),
            tags=list(news.get("tags") or []),
            authors=list(news.get("authors") or []),
            has_materials=bool(news.get("summary") or news.get("tags") or news.get("authors")),
            content_excerpt=str(news.get("summary", "")) or None,
            external_links=[str(news.get("url"))] if news.get("url") else [],
            image_candidates=[],
        )
        items.append(item)
    return SelectedFile(
        date=date,
        selected_at=selected_at,
        items=items,
    )


def _build_synthesis_pack(
    added_items: list[dict[str, Any]],
    date: str,
    generation_id: str,
    selection_generation_id: str,
    created_at: str,
    source_snapshot: SourceSnapshot,
) -> SynthesisPack:
    """Build synthesis_pack.json from added integration items."""
    topics_by_cluster = _group_items_by_cluster(added_items)
    topics: list[SynthesisTopic] = []
    fact_count = 0
    for cluster_id, cluster_items in topics_by_cluster.items():
        first_news = cluster_items[0]["news"]
        key_facts: list[KeyFact] = []
        item_ids: list[str] = []
        for index, entry in enumerate(cluster_items, start=1):
            news = entry["news"]
            item_id = str(news["id"])
            item_ids.append(item_id)
            fact_text = str(news.get("summary") or news.get("title") or item_id)
            key_fact = KeyFact(
                fact_id=f"fact-{fact_count + index:04d}",
                fact=fact_text,
                source_item_id=item_id,
                source_url=str(news.get("url") or item_id),
            )
            key_facts.append(key_fact)
        fact_count += len(key_facts)
        topics.append(SynthesisTopic(
            topic_id=cluster_id,
            title=str(first_news.get("cluster_subject") or first_news.get("title") or cluster_id),
            summary=str(first_news.get("summary") or ""),
            items=item_ids,
            key_facts=key_facts,
            recommended_use=["daily_brief"],
        ))

    return SynthesisPack(
        date=date,
        generation_id=generation_id,
        selection_generation_id=selection_generation_id,
        created_at=created_at,
        source_snapshot=source_snapshot,
        summary={
            "topic_count": len(topics),
            "item_count": len(added_items),
            "fact_count": fact_count,
            "open_question_count": 0,
        },
        topics=topics,
        cross_topic_insights=[],
        recommended_actions=[],
        quality={},
    )


def _build_topic_index(
    added_items: list[dict[str, Any]],
    date: str,
    generation_id: str,
    selection_generation_id: str,
) -> TopicIndex:
    """Build topic_index.json from integration items."""
    topics: list[TopicEntry] = []
    for cluster_id, cluster_items in _group_items_by_cluster(added_items).items():
        first_news = cluster_items[0]["news"]
        source_ids = sorted({
            str(entry["news"].get("source_id", ""))
            for entry in cluster_items
            if entry["news"].get("source_id")
        })
        topics.append(TopicEntry(
            topic_id=cluster_id,
            title=str(first_news.get("cluster_subject") or first_news.get("title") or cluster_id),
            item_ids=[str(entry["news"]["id"]) for entry in cluster_items],
            tags=sorted({
                tag
                for entry in cluster_items
                for tag in entry["news"].get("tags", [])
                if isinstance(tag, str)
            }),
            source_count=len(source_ids),
            priority="medium",
        ))
    return TopicIndex(
        date=date,
        generation_id=generation_id,
        selection_generation_id=selection_generation_id,
        topics=topics,
    )


def _build_evidence_index(
    added_items: list[dict[str, Any]],
    date: str,
    generation_id: str,
    selection_generation_id: str,
) -> EvidenceIndex:
    """Build evidence_index.json from added integration items."""
    facts: list[FactEntry] = []
    for topic_index, cluster_items in enumerate(
        _group_items_by_cluster(added_items).values(),
        start=1,
    ):
        for item_index, entry in enumerate(cluster_items, start=1):
            news = entry["news"]
            item_id = str(news["id"])
            facts.append(FactEntry(
                fact_id=f"fact-{topic_index:02d}-{item_index:02d}",
                fact=str(news.get("summary") or news.get("title") or item_id),
                item_id=item_id,
                source_name=str(news.get("source_name", news.get("source_id", "unknown"))),
                source_url=str(news.get("url") or item_id),
                excerpt=str(news.get("summary", ""))[:200],
                published_at=str(news.get("published_at", "")),
            ))
    return EvidenceIndex(
        date=date,
        generation_id=generation_id,
        selection_generation_id=selection_generation_id,
        facts=facts,
    )


def _selection_metadata(paths: DatePaths, date: str) -> tuple[str, str]:
    selected_data = _load_json_dict(paths.selected_json)
    selected_at = str(selected_data.get("selected_at") or _now_iso())
    selection_generation_id = str(
        selected_data.get("selection_generation_id")
        or selected_data.get("generation_id")
        or f"selection-{date}-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
    )
    return selected_at, selection_generation_id


def _build_source_snapshot(
    added_items: list[dict[str, Any]],
    collected_at: str,
) -> SourceSnapshot:
    enabled_sources = sorted({
        str(entry["news"].get("source_id", ""))
        for entry in added_items
        if entry["news"].get("source_id")
    })
    source_health = {
        str(entry["news"].get("source_id", "unknown")): "ok"
        for entry in added_items
        if entry["news"].get("source_id")
    }
    return SourceSnapshot(
        enabled_sources=enabled_sources,
        collected_at=collected_at,
        source_health=source_health,
    )


def _group_items_by_cluster(
    added_items: list[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for entry in added_items:
        news = entry["news"]
        cluster_id = str(news.get("cluster_id") or news["id"])
        grouped.setdefault(cluster_id, []).append(entry)
    return grouped


def _source_hash(news: dict[str, Any]) -> str:
    return hashlib.md5(
        json.dumps(news, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()[:12]


def _validate_snapshot_models(
    review_decisions: ReviewDecisionsFile,
    selected: dict[str, Any],
    synthesis_pack: SynthesisPack,
    topic_index: TopicIndex,
    evidence_index: EvidenceIndex,
) -> None:
    ReviewDecisionsFile.from_dict(review_decisions.to_dict())
    SelectedFile.from_dict(selected)
    SynthesisPack.from_dict(synthesis_pack.to_dict())
    TopicIndex.from_dict(topic_index.to_dict())
    EvidenceIndex.from_dict(evidence_index.to_dict())
