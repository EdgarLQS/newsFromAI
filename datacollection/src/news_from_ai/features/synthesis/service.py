"""SynthesisService - generates information integration packs (v0.15).

This service is the core of the new v0.15 pipeline:
  selected.json -> synthesis_pack.json + topic_index.json + evidence_index.json

It supports:
- Rule-based (no LLM) path for minimum viable pack generation
- LLM path for enriched aggregation and topic merging (future)
- Graceful degradation: LLM failure does not block pack generation
- Full traceability: each fact links back to source_item_id or source_url
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.features.editorial_quality import (
    build_evidence_quality_summary,
    candidate_items_to_storyline_topics,
    cross_topic_insights,
    diagnose_raw_items,
    enhance_topic_evidence,
    recommended_actions,
)
from news_from_ai.features.synthesis.schema import (
    SYNTHESIS_GENERATION_ID_PREFIX,
    SYNTHESIS_STATUS_BUILDING,
    SYNTHESIS_STATUS_FAILED,
    SYNTHESIS_STATUS_NOT_STARTED,
    SYNTHESIS_STATUS_PARTIAL,
    SYNTHESIS_STATUS_READY,
    SYNTHESIS_STATUS_STALE,
    EvidenceIndex,
    FactEntry,
    KeyFact,
    SourceSnapshot,
    SynthesisPack,
    SynthesisState,
    SynthesisTopic,
    TopicEntry,
    TopicIndex,
)
from news_from_ai.models.candidate import CandidateFile, CandidateItem
from news_from_ai.models.selected import SelectedFile
from news_from_ai.storage.json_io import read_json, write_json_atomic
from news_from_ai.storage.paths import DatePaths

logger = logging.getLogger(__name__)


# ─── Constants ──────────────────────────────────────────────

DEFAULT_TOPIC_PRIORITY_MAP: dict[str, str] = {
    "high": "high",
    "medium": "medium",
    "low": "low",
}

# ─── Synthesis Config Defaults ────────────────────────────

SYNTHESIS_DEFAULT_MAX_TOPICS = 10
SYNTHESIS_DEFAULT_FACTS_PER_TOPIC = 5
SYNTHESIS_DEFAULT_SUMMARY_LENGTH = 200
SYNTHESIS_DEFAULT_KEEP_OPEN_QUESTIONS = True
SYNTHESIS_DEFAULT_EVIDENCE_STRICTNESS = "moderate"
SYNTHESIS_DEFAULT_ALLOW_LLM_MERGE = True
SYNTHESIS_DEFAULT_ENABLE_FALLBACK = True


@dataclass
class SynthesisConfig:
    """User-configurable synthesis parameters.

    These are read from user_preferences.json and control the
    synthesis build behavior.
    """

    max_topics: int = SYNTHESIS_DEFAULT_MAX_TOPICS
    facts_per_topic: int = SYNTHESIS_DEFAULT_FACTS_PER_TOPIC
    summary_length: int = SYNTHESIS_DEFAULT_SUMMARY_LENGTH
    keep_open_questions: bool = SYNTHESIS_DEFAULT_KEEP_OPEN_QUESTIONS
    evidence_strictness: str = SYNTHESIS_DEFAULT_EVIDENCE_STRICTNESS
    allow_llm_merge: bool = SYNTHESIS_DEFAULT_ALLOW_LLM_MERGE
    enable_fallback: bool = SYNTHESIS_DEFAULT_ENABLE_FALLBACK

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SynthesisConfig:
        return cls(
            max_topics=int(data.get("max_topics", SYNTHESIS_DEFAULT_MAX_TOPICS)),
            facts_per_topic=int(data.get("facts_per_topic", SYNTHESIS_DEFAULT_FACTS_PER_TOPIC)),
            summary_length=int(data.get("summary_length", SYNTHESIS_DEFAULT_SUMMARY_LENGTH)),
            keep_open_questions=bool(
                data.get("keep_open_questions", SYNTHESIS_DEFAULT_KEEP_OPEN_QUESTIONS)
            ),
            evidence_strictness=str(
                data.get("evidence_strictness", SYNTHESIS_DEFAULT_EVIDENCE_STRICTNESS)
            ),
            allow_llm_merge=bool(data.get("allow_llm_merge", SYNTHESIS_DEFAULT_ALLOW_LLM_MERGE)),
            enable_fallback=bool(data.get("enable_fallback", SYNTHESIS_DEFAULT_ENABLE_FALLBACK)),
        )


def _now_iso() -> str:
    """Return current UTC timestamp in ISO format."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")


def _make_generation_id() -> str:
    """Generate a unique generation ID for synthesis."""
    return f"{SYNTHESIS_GENERATION_ID_PREFIX}-{uuid.uuid4().hex[:12]}"


def _make_fact_id(index: int) -> str:
    """Generate a fact ID from index."""
    return f"fact-{index:04d}"


def _get_selection_generation_id(selected_data: dict[str, Any]) -> str:
    """Get selection_generation_id from selected data."""
    return selected_data.get("selection_generation_id", selected_data.get("generation_id", ""))


# ─── SynthesisService ───────────────────────────────────────


class SynthesisService:
    """Service for generating information integration packs.

    The service reads selected items, falls back to localized/candidate data,
    groups them by tags/category, and produces the three synthesis artifacts.
    """

    def __init__(
        self,
        paths: DatePaths,
        llm_service: Any = None,
        config: SynthesisConfig | None = None,
    ) -> None:
        self.paths = paths
        self._llm = llm_service
        self._config = config or self._load_synthesis_config()

    def _load_synthesis_config(self) -> SynthesisConfig:
        """Load synthesis config from user_preferences.json."""
        try:
            from news_from_ai.core.paths import user_preferences_json_path

            prefs_path = user_preferences_json_path(self.paths.root)
            if prefs_path.exists():
                data = read_json(str(prefs_path))
                if isinstance(data, dict):
                    synthesis_prefs = data.get("synthesis", {})
                    if isinstance(synthesis_prefs, dict):
                        return SynthesisConfig.from_dict(synthesis_prefs)
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
            logger.warning("Failed to load synthesis config: %s", e)
        return SynthesisConfig()

    # ─── Public API ─────────────────────────────────────────

    def get_state(self) -> SynthesisState:
        """Get current synthesis state.

        Returns a SynthesisState object, either from the state file or
        inferred from existing artifacts.
        """
        state_path = self.paths.synthesis_state_json
        if state_path and state_path.exists():
            try:
                data = read_json(str(state_path))
                if isinstance(data, dict):
                    return SynthesisState.from_dict(data)
            except (
                FileNotFoundError,
                PermissionError,
                OSError,
                ValueError,
                TypeError,
                KeyError,
                json.JSONDecodeError,
            ) as e:
                logger.warning("Failed to read synthesis state, inferring: %s", e)

        # Infer state from artifacts
        return self._infer_state()

    def build(self) -> SynthesisState:
        """Build or rebuild the synthesis pack from current selected data.

        Returns the final SynthesisState after build attempt.
        """
        # Check preconditions
        if not self.paths.selected_json.exists():
            state = SynthesisState(
                status=SYNTHESIS_STATUS_FAILED,
                message="No selected.json found. Please select items first.",
            )
            self._write_state(state)
            return state

        # Check for stale state
        previous_state = self.get_state()
        current_selection_id = self._read_selection_generation_id()

        if (
            previous_state.status == SYNTHESIS_STATUS_READY
            and previous_state.selection_generation_id == current_selection_id
        ):
            # Already built with same selection version — return as-is
            return previous_state

        # Start build
        generation_id = _make_generation_id()
        building_state = SynthesisState(
            status=SYNTHESIS_STATUS_BUILDING,
            generation_id=generation_id,
            selection_generation_id=current_selection_id,
            started_at=_now_iso(),
        )
        self._write_state(building_state)

        # Perform the build
        try:
            selected = self._read_selected()

            # Build the three artifacts
            pack = self._build_synthesis_pack(selected, generation_id)
            topic_index = self._build_topic_index(selected, pack, generation_id)
            evidence_index = self._build_evidence_index(selected, pack, generation_id)

            # Write artifacts
            self._publish_synthesis_artifacts(pack, topic_index, evidence_index)

            # Mark success
            final_state = SynthesisState(
                status=SYNTHESIS_STATUS_READY,
                generation_id=generation_id,
                selection_generation_id=current_selection_id,
                message=(
                    f"整合包已生成: {len(pack.topics)} 个主题, {len(evidence_index.facts)} 个事实"
                ),
                completed_at=_now_iso(),
            )
            self._write_state(final_state)
            return final_state

        except Exception as e:
            logger.exception("Synthesis build failed")
            failed_state = SynthesisState(
                status=SYNTHESIS_STATUS_FAILED,
                generation_id=generation_id,
                selection_generation_id=current_selection_id,
                error=str(e),
            )
            self._write_state(failed_state)

            if not self._has_existing_synthesis_artifacts():
                try:
                    selected = self._read_selected()
                    pack = self._build_synthesis_pack(selected, generation_id, partial=True)
                    self._write_synthesis_pack(pack)
                    failed_state.status = SYNTHESIS_STATUS_PARTIAL
                    failed_state.message = "部分整合包已生成（降级模式）"
                    self._write_state(failed_state)
                except Exception:
                    logger.exception("Failed to generate partial pack")

            return failed_state

    def get_pack(self) -> SynthesisPack | None:
        """Read the current synthesis pack from disk."""
        if not self.paths.synthesis_pack_json.exists():
            return None
        try:
            data = read_json(str(self.paths.synthesis_pack_json))
            if isinstance(data, dict):
                return SynthesisPack.from_dict(data)
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
            logger.warning("Failed to read synthesis pack: %s", e)
        return None

    def get_topic_index(self) -> TopicIndex | None:
        """Read the current topic index from disk."""
        if not self.paths.topic_index_json.exists():
            return None
        try:
            data = read_json(str(self.paths.topic_index_json))
            if isinstance(data, dict):
                return TopicIndex.from_dict(data)
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
            logger.warning("Failed to read topic index: %s", e)
        return None

    def get_evidence_index(self) -> EvidenceIndex | None:
        """Read the current evidence index from disk."""
        if not self.paths.evidence_index_json.exists():
            return None
        try:
            data = read_json(str(self.paths.evidence_index_json))
            if isinstance(data, dict):
                return EvidenceIndex.from_dict(data)
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
            logger.warning("Failed to read evidence index: %s", e)
        return None

    def mark_stale(self) -> None:
        """Mark the synthesis state as stale (e.g., after selection changed)."""
        current = self.get_state()
        if current.status in (SYNTHESIS_STATUS_READY, SYNTHESIS_STATUS_NOT_STARTED):
            current.status = SYNTHESIS_STATUS_STALE
            self._write_state(current)

    # ─── Internal: Data Reading ─────────────────────────────

    def _read_selection_generation_id(self) -> str:
        """Read selection_generation_id from selected.json."""
        try:
            data = read_json(str(self.paths.selected_json))
            if isinstance(data, dict):
                return _get_selection_generation_id(data)
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ):
            pass
        return ""

    def _read_selected(self) -> SelectedFile:
        """Read and parse selected.json."""
        data = read_json(str(self.paths.selected_json))
        if not isinstance(data, dict):
            raise ValueError("selected.json is not a valid dict")
        return SelectedFile.from_dict(data)

    def _read_localized(self) -> CandidateFile | None:
        """Read localized_candidate.json if available."""
        if not self.paths.localized_candidate_json.exists():
            return None
        try:
            data = read_json(str(self.paths.localized_candidate_json))
            if isinstance(data, dict):
                return CandidateFile.from_dict(data)
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
            logger.warning("Failed to read localized_candidate.json: %s", e)
        return None

    def _read_candidate(self) -> CandidateFile | None:
        """Read candidate.json if available."""
        if not self.paths.candidate_json.exists():
            return None
        try:
            data = read_json(str(self.paths.candidate_json))
            if isinstance(data, dict):
                return CandidateFile.from_dict(data)
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ) as e:
            logger.warning("Failed to read candidate.json: %s", e)
        return None

    def _find_item_in_candidate(
        self,
        item_id: str,
        localized: CandidateFile | None,
        candidate: CandidateFile | None,
    ) -> CandidateItem | None:
        """Find a CandidateItem by ID, checking localized first, then candidate."""
        for source in (localized, candidate):
            if source is None:
                continue
            for cat in source.categories.values():
                for item in cat.items:
                    if item.id == item_id:
                        return item
        return None

    # ─── Internal: State Persistence ────────────────────────

    def _infer_state(self) -> SynthesisState:
        """Infer synthesis state from existing artifacts."""
        if self.paths.synthesis_pack_json.exists():
            if not self.paths.selected_json.exists():
                # Pack exists but no selection data — treat as not_started
                return SynthesisState(status=SYNTHESIS_STATUS_NOT_STARTED, message="无已选信息")
            current_id = self._read_selection_generation_id()
            stored_id = self._read_stored_selection_id()
            # If either ID is empty (corrupted file), can't compare — safe fallback
            if not current_id or not stored_id:
                return SynthesisState(
                    status=SYNTHESIS_STATUS_NOT_STARTED,
                    message="无法读取生成 ID，请重建整合包",
                )
            if current_id != stored_id:
                return SynthesisState(status=SYNTHESIS_STATUS_STALE, message="选题已变更")
            return SynthesisState(
                status=SYNTHESIS_STATUS_READY,
                message="整合包已就绪",
            )
        if self.paths.selected_json.exists():
            return SynthesisState(status=SYNTHESIS_STATUS_NOT_STARTED, message="待生成整合包")
        return SynthesisState(status=SYNTHESIS_STATUS_NOT_STARTED, message="无已选信息")

    def _read_stored_selection_id(self) -> str:
        """Read selection_generation_id from synthesis pack."""
        try:
            data = read_json(str(self.paths.synthesis_pack_json))
            if isinstance(data, dict):
                return data.get("selection_generation_id", "")
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ):
            pass
        return ""

    def _write_state(self, state: SynthesisState) -> None:
        """Write synthesis state to disk."""
        self.paths.ensure_output_dir()
        write_json_atomic(str(self.paths.synthesis_state_json), state.to_dict())

    def _write_synthesis_pack(self, pack: SynthesisPack) -> None:
        """Write synthesis pack to disk atomically."""
        self.paths.ensure_output_dir()
        write_json_atomic(str(self.paths.synthesis_pack_json), pack.to_dict())

    def _write_topic_index(self, index: TopicIndex) -> None:
        """Write topic index to disk atomically."""
        self.paths.ensure_output_dir()
        write_json_atomic(str(self.paths.topic_index_json), index.to_dict())

    def _write_evidence_index(self, index: EvidenceIndex) -> None:
        """Write evidence index to disk atomically."""
        self.paths.ensure_output_dir()
        write_json_atomic(str(self.paths.evidence_index_json), index.to_dict())

    def _publish_synthesis_artifacts(
        self,
        pack: SynthesisPack,
        topic_index: TopicIndex,
        evidence_index: EvidenceIndex,
    ) -> None:
        """Publish the synthesis artifact trio with rollback on failure."""
        pack_path = self.paths.synthesis_pack_json
        topic_path = self.paths.topic_index_json
        evidence_path = self.paths.evidence_index_json
        backups = {
            pack_path: self._backup_existing_file(pack_path),
            topic_path: self._backup_existing_file(topic_path),
            evidence_path: self._backup_existing_file(evidence_path),
        }
        try:
            self._write_synthesis_pack(pack)
            self._write_topic_index(topic_index)
            self._write_evidence_index(evidence_index)
        except BaseException:
            self._restore_or_remove(pack_path, backups[pack_path])
            self._restore_or_remove(topic_path, backups[topic_path])
            self._restore_or_remove(evidence_path, backups[evidence_path])
            raise
        else:
            for backup in backups.values():
                self._cleanup_backup(backup)

    def _has_existing_synthesis_artifacts(self) -> bool:
        return any(
            path.exists()
            for path in (
                self.paths.synthesis_pack_json,
                self.paths.topic_index_json,
                self.paths.evidence_index_json,
            )
        )

    def _backup_existing_file(self, path: Path) -> Path | None:
        if not path.exists():
            return None
        fd, backup_path_str = tempfile.mkstemp(
            dir=path.parent,
            prefix=f".{path.name}.bak.",
            suffix=".tmp",
        )
        os.close(fd)
        backup_path = Path(backup_path_str)
        shutil.copy2(path, backup_path)
        return backup_path

    def _restore_or_remove(self, path: Path, backup: Path | None) -> None:
        if backup is None:
            path.unlink(missing_ok=True)
            return
        os.replace(backup, path)

    def _cleanup_backup(self, backup: Path | None) -> None:
        if backup is None:
            return
        backup.unlink(missing_ok=True)

    # ─── Internal: Build Logic ──────────────────────────────

    def _build_synthesis_pack(
        self,
        selected: SelectedFile,
        generation_id: str,
        partial: bool = False,
    ) -> SynthesisPack:
        """Build the synthesis pack from selected items."""
        if partial:
            # In partial mode, generate a minimal pack with only items
            partial_topics = [
                SynthesisTopic(
                    topic_id="uncategorized",
                    title="未分类",
                    summary="降级模式：部分整合包",
                    items=[item.id for item in selected.items],
                    key_facts=[],
                    open_questions=[],
                    recommended_use=[],
                )
            ]
            return SynthesisPack(
                date=selected.date,
                generation_id=generation_id,
                selection_generation_id=_get_selection_generation_id(
                    self._read_selection_generation_id_as_dict()
                ),
                created_at=_now_iso(),
                topics=partial_topics,
                summary={
                    "topic_count": 1,
                    "item_count": len(selected.items),
                    "fact_count": 0,
                    "open_question_count": 0,
                },
            )

        # Prefer localized candidate content while preserving selected item identity.
        localized = self._read_localized()
        candidate = self._read_candidate()
        resolved_items = [
            self._find_item_in_candidate(item.id, localized, candidate) or item
            for item in selected.items
        ]
        topics = candidate_items_to_storyline_topics(
            resolved_items,
            facts_per_topic=self._config.facts_per_topic,
        )[: self._config.max_topics]

        if not topics:
            topics.append(
                SynthesisTopic(
                    topic_id="uncategorized",
                    title="全部已选信息",
                    summary=f"聚合了 {len(selected.items)} 条已选信息。",
                    items=[i.id for i in selected.items],
                    key_facts=[],
                    open_questions=[],
                    recommended_use=["daily_brief"],
                )
            )

        # v0.27: enhance each topic with evidence quality metrics
        source_by_item: dict[str, str] = {
            item.id: item.source_name for item in selected.items
        }
        item_metadata: dict[str, dict[str, Any]] = {
            item.id: {
                "source_name": item.source_name,
                "source_tier": item.source_tier,
                "tags": item.tags,
            }
            for item in selected.items
        }
        topics = [
            enhance_topic_evidence(t, source_by_item, item_metadata)
            for t in topics
        ]

        fact_count = sum(len(topic.key_facts) for topic in topics)
        open_question_count = sum(len(t.open_questions) for t in topics)
        created_at = _now_iso()
        source_snapshot = self._build_source_snapshot(
            root_path=self.paths.root,
            raw_json_path=self.paths.raw_json,
            now_iso=created_at,
        )

        pack = SynthesisPack(
            date=selected.date,
            generation_id=generation_id,
            selection_generation_id=_get_selection_generation_id(
                self._read_selection_generation_id_as_dict()
            ),
            created_at=created_at,
            source_snapshot=source_snapshot,
            topics=topics,
            summary={
                "topic_count": len(topics),
                "item_count": len(selected.items),
                "fact_count": fact_count,
                "open_question_count": open_question_count,
                "storyline_count": len(topics),
            },
            cross_topic_insights=cross_topic_insights(topics),
            recommended_actions=recommended_actions(topics),
            quality=self._build_quality_summary(selected, candidate, topics),
        )
        return pack

    def _build_quality_summary(
        self,
        selected: SelectedFile,
        candidate: CandidateFile | None,
        topics: list[SynthesisTopic],
    ) -> dict[str, Any]:
        candidate_count = (
            sum(len(category.items) for category in candidate.categories.values())
            if candidate is not None
            else len(selected.items)
        )
        raw_count = len(selected.items)
        duplicate_group_count = 0
        try:
            raw_data = read_json(str(self.paths.raw_json))
            if isinstance(raw_data, dict) and isinstance(raw_data.get("items"), list):
                diagnostics = diagnose_raw_items(raw_data["items"])
                raw_count = diagnostics["raw_item_count"]
                duplicate_group_count = diagnostics["duplicate_group_count"]
        except (FileNotFoundError, PermissionError, OSError, ValueError, TypeError):
            pass

        source_by_item = {item.id: item.source_name for item in selected.items}
        single_source_count = sum(
            1
            for topic in topics
            if len(
                {source_by_item[item_id] for item_id in topic.items if item_id in source_by_item}
            )
            <= 1
        )
        # v0.27: evidence quality metrics
        evidence_quality = build_evidence_quality_summary(
            topics, source_by_item
        )
        return {
            "raw_item_count": raw_count,
            "candidate_item_count": candidate_count,
            "duplicate_group_count": duplicate_group_count,
            "selected_item_count": len(selected.items),
            "storyline_count": len(topics),
            "single_source_storyline_count": single_source_count,
            "evidence_coverage": evidence_quality["evidence_coverage"],
            "evidence_coverage_by_topic": evidence_quality.get(
                "evidence_coverage_by_topic", {}
            ),
            "mean_independent_sources": evidence_quality[
                "mean_independent_sources"
            ],
            "independent_sources_by_topic": evidence_quality.get(
                "independent_sources_by_topic", {}
            ),
            "topics_with_conflicts": evidence_quality["topics_with_conflicts"],
            "total_conflicts": evidence_quality["total_conflicts"],
            "conflicts_by_topic": evidence_quality.get(
                "conflicts_by_topic", {}
            ),
        }

    def _build_topic_index(
        self,
        selected: SelectedFile,
        pack: SynthesisPack,
        generation_id: str,
    ) -> TopicIndex:
        """Build the topic index from the synthesis pack."""
        topics: list[TopicEntry] = []
        for syn_topic in pack.topics:
            # Count unique sources
            source_names: set[str] = set()
            tags: set[str] = set()
            for item_id in syn_topic.items:
                for sel_item in selected.items:
                    if sel_item.id == item_id:
                        source_names.add(sel_item.source_name)
                        tags.update(sel_item.tags)
                        break

            # Determine priority based on key_facts count and item count
            priority = self._determine_topic_priority(syn_topic)

            topics.append(
                TopicEntry(
                    topic_id=syn_topic.topic_id,
                    title=syn_topic.title,
                    item_ids=syn_topic.items,
                    tags=sorted(tags),
                    source_count=len(source_names),
                    priority=priority,
                )
            )

        return TopicIndex(
            date=selected.date,
            generation_id=generation_id,
            selection_generation_id=_get_selection_generation_id(
                self._read_selection_generation_id_as_dict()
            ),
            topics=topics,
        )

    def _build_evidence_index(
        self,
        selected: SelectedFile,
        pack: SynthesisPack,
        generation_id: str,
    ) -> EvidenceIndex:
        """Build evidence entries from the authoritative facts in the pack."""
        facts: list[FactEntry] = []
        item_map = {item.id: item for item in selected.items}
        for topic in pack.topics:
            for key_fact in topic.key_facts:
                item = item_map.get(key_fact.source_item_id)
                if item is None:
                    continue
                excerpt = item.display_summary or item.summary or ""
                facts.append(
                    FactEntry(
                        fact_id=key_fact.fact_id,
                        fact=key_fact.fact,
                        item_id=item.id,
                        source_name=item.source_name,
                        source_url=key_fact.source_url or item.url,
                        excerpt=excerpt[:200],
                        published_at=item.published_at,
                        confidence=key_fact.confidence,
                    )
                )

        return EvidenceIndex(
            date=selected.date,
            generation_id=generation_id,
            selection_generation_id=_get_selection_generation_id(
                self._read_selection_generation_id_as_dict()
            ),
            facts=facts,
        )

    # ─── Internal: Helpers ──────────────────────────────────

    def _read_selection_generation_id_as_dict(self) -> dict[str, Any]:
        """Read selected.json and return as dict for generation ID extraction."""
        try:
            data = read_json(str(self.paths.selected_json))
            if isinstance(data, dict):
                return data
        except (
            FileNotFoundError,
            PermissionError,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            json.JSONDecodeError,
        ):
            pass
        return {}

    @staticmethod
    def _make_topic_id(tag: str, counter: int) -> str:
        """Generate a stable topic ID from a tag."""
        safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in tag.lower())
        safe = safe.strip("-")
        return f"{safe}-{counter}"

    @staticmethod
    def _topic_title_from_tag(tag: str) -> str:
        """Convert a tag to a readable topic title."""
        return tag.capitalize()

    @staticmethod
    def _make_fact_text(item: CandidateItem) -> str:
        """Extract a concise fact statement from a candidate item."""
        title = item.display_title or item.title or ""
        summary = item.display_summary or item.summary or ""
        if summary:
            return f"{title}: {summary[:150]}"
        return title

    @staticmethod
    def _extract_key_facts(
        items: list[CandidateItem],
        all_facts: list[KeyFact],
        limit: int = 5,
    ) -> list[KeyFact]:
        """Extract key facts from a list of items, up to limit."""
        facts: list[KeyFact] = []
        for _idx, item in enumerate(items):
            if len(facts) >= limit:
                break
            fact_text = SynthesisService._make_fact_text(item)
            if not fact_text:
                continue
            fact = KeyFact(
                fact_id=_make_fact_id(len(all_facts) + len(facts) + 1),
                fact=fact_text[:200],
                source_item_id=item.id,
                source_url=item.url,
                confidence="medium",
            )
            facts.append(fact)
            all_facts.append(fact)
        return facts

    @staticmethod
    def _build_source_snapshot(
        root_path: Path | None = None,
        raw_json_path: Path | None = None,
        now_iso: str | None = None,
    ) -> SourceSnapshot:
        """Build a SourceSnapshot from config and raw.json.

        Reads enabled source IDs from config.yaml and collected_at from raw.json.
        Gracefully handles missing files — returns an empty snapshot gracefully.
        """
        enabled_sources: list[str] = []
        collected_at = now_iso or _now_iso()

        # Load config for enabled source IDs
        if root_path is not None:
            try:
                from news_from_ai.config.loader import load_config

                config_path = root_path / "config.yaml"
                if config_path.exists():
                    config = load_config(str(config_path))
                    rss = config.get("acquisition", {}).get("rss", {})
                    if rss.get("enabled", True):
                        feeds = rss.get("feeds", [])
                        if isinstance(feeds, list):
                            enabled_sources = [
                                f["id"]
                                for f in feeds
                                if isinstance(f, dict)
                                and f.get("enabled", True)
                                and f.get("type") == "rss"
                            ]
            except Exception:
                logger.warning("Failed to load config for source snapshot", exc_info=True)

        # Try to extract collected_at from raw.json
        if raw_json_path is not None and raw_json_path.exists():
            try:
                raw_data = read_json(str(raw_json_path))
                if isinstance(raw_data, dict):
                    items = raw_data.get("items", [])
                    if isinstance(items, list) and items:
                        first = items[0]
                        if isinstance(first, dict):
                            raw_crawled = first.get("crawled_at", "")
                            if raw_crawled:
                                collected_at = raw_crawled
            except Exception:
                logger.warning("Failed to read raw.json for collected_at", exc_info=True)

        return SourceSnapshot(
            enabled_sources=enabled_sources,
            collected_at=collected_at,
            source_health={},
        )

    @staticmethod
    def _determine_topic_priority(topic: SynthesisTopic) -> str:
        """Determine topic priority based on content richness."""
        key_fact_count = len(topic.key_facts)
        item_count = len(topic.items)
        if key_fact_count >= 5 or item_count >= 3:
            return "high"
        if key_fact_count >= 2 or item_count >= 2:
            return "medium"
        return "low"
