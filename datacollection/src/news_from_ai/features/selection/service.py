"""Selection service - candidate management, decisions, publishing."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from news_from_ai.core.json_io import read_json, write_json_atomic
from news_from_ai.core.paths import user_preferences_json_path
from news_from_ai.features.selection.models import ReviewDecision, ReviewDecisionsFile
from news_from_ai.plugins.interest.rule_based import RuleBasedInterestMatcher
from news_from_ai.storage.paths import DatePaths

logger = logging.getLogger(__name__)

LOWERCASE_EXPECTED = object()  # sentinel


def _compute_candidate_revision(candidate_data: dict[str, Any]) -> str:
    """Compute a stable SHA-256 revision from normalized candidate JSON."""
    raw = json.dumps(candidate_data, sort_keys=True, ensure_ascii=False)
    return "sha256:" + hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _generate_selection_id(date: str) -> str:
    """Generate a unique selection generation ID."""
    now = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    return f"selection-{date}-{now}"


def _load_user_preferences(root: str | Path) -> dict[str, Any]:
    """Load user preferences from data/user_preferences.json."""
    pref_path = user_preferences_json_path(root)
    if not pref_path.exists():
        return {"schema_version": 1, "interest_weights": {}, "script_generation": {}}
    try:
        return read_json(pref_path)
    except (FileNotFoundError, ValueError) as e:
        logger.warning("Failed to load user preferences: %s", e)
        return {"schema_version": 1, "interest_weights": {}, "script_generation": {}}


def _load_candidate_data(paths: DatePaths) -> dict[str, Any] | None:
    """Load candidate data, preferring localized version."""
    if paths.localized_candidate_json.exists():
        try:
            return read_json(paths.localized_candidate_json)
        except (FileNotFoundError, ValueError) as e:
            logger.warning("Failed to load localized_candidate: %s", e)

    if paths.candidate_json.exists():
        try:
            return read_json(paths.candidate_json)
        except (FileNotFoundError, ValueError) as e:
            logger.warning("Failed to load candidate: %s", e)

    return None


def _enrich_with_interest(
    candidate_data: dict[str, Any],
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Enrich candidate data with interest matching information."""
    matcher = RuleBasedInterestMatcher()
    interest_weights = profile.get("interest_weights", {})
    blocked_tags = profile.get("blocked_tags", [])

    enriched_profile = {
        "interest_weights": interest_weights,
        "blocked_tags": blocked_tags,
    }

    categories = candidate_data.get("categories", {})
    if isinstance(categories, dict):
        for _cat_id, cat_data in categories.items():
            if not isinstance(cat_data, dict):
                continue
            items = cat_data.get("items", [])
            if not isinstance(items, list):
                continue
            for item in items:
                if not isinstance(item, dict):
                    continue
                interest_result = matcher.match(item, enriched_profile)
                item["interest_tags"] = interest_result["interest_tags"]
                item["interest_score"] = interest_result["interest_score"]
                item["interest_level"] = interest_result["interest_level"]
                item["interest_reason"] = interest_result["interest_reason"]

    return candidate_data


class SelectionService:
    """Service for candidate listing, decision tracking, and selection publishing."""

    def __init__(self, paths: DatePaths, config: dict[str, Any]) -> None:
        self.paths = paths
        self.config = config
        self.root = Path(paths.root)

    def list_candidates(self) -> dict[str, Any]:
        """List candidates with interest matching and existing decisions."""
        candidate_data = _load_candidate_data(self.paths)
        if candidate_data is None:
            return {"status": "not_found", "candidate_revision": "", "categories": {}, "items": []}

        revision = _compute_candidate_revision(candidate_data)
        profile = _load_user_preferences(self.root)

        # Enrich with interest data
        enriched = _enrich_with_interest(candidate_data, profile)

        # Load existing decisions
        decisions_file = self._load_decisions()
        decisions_map: dict[str, ReviewDecision] = {}
        if decisions_file and decisions_file.candidate_revision == revision:
            for d in decisions_file.items:
                decisions_map[d.item_id] = d

        # Attach decision state to each item
        categories = enriched.get("categories", {})
        all_items: list[dict[str, Any]] = []
        if isinstance(categories, dict):
            for cat_data in categories.values():
                if not isinstance(cat_data, dict):
                    continue
                for item in cat_data.get("items", []):
                    if not isinstance(item, dict):
                        continue
                    item_id = item.get("id", "")
                    if item_id in decisions_map:
                        d = decisions_map[item_id]
                        item["decision"] = d.decision
                        item["decision_origin"] = d.origin
                    else:
                        item["decision"] = None
                    all_items.append(item)

        return {
            "status": "ok",
            "candidate_revision": revision,
            "categories": categories,
            "items": all_items,
        }

    def list_decisions(self) -> ReviewDecisionsFile | None:
        """Load the current review_decisions.json."""
        return self._load_decisions()

    def _load_decisions(self) -> ReviewDecisionsFile | None:
        """Load review_decisions.json if it exists."""
        if not self.paths.review_decisions_json.exists():
            return None
        try:
            data = read_json(self.paths.review_decisions_json)
            return ReviewDecisionsFile.from_dict(data)
        except (FileNotFoundError, ValueError, TypeError) as e:
            logger.warning("Failed to load review_decisions: %s", e)
            return None

    def save_decision(
        self,
        item_id: str,
        decision: str,
        reason: str = "",
        tags_feedback: list[str] | None = None,
    ) -> dict[str, Any]:
        """Save a review decision for one item and auto-publish if 'added'."""
        candidate_data = _load_candidate_data(self.paths)
        if candidate_data is None:
            return {"status": "error", "error": "候选数据不存在"}

        revision = _compute_candidate_revision(candidate_data)

        # Find item in candidate data
        item_info = self._find_item_in_candidate(candidate_data, item_id)
        if item_info is None:
            return {"status": "error", "error": f"未找到条目: {item_id}"}

        # Load existing decisions
        decisions_file = self._load_decisions()
        if decisions_file is None:
            decisions_file = ReviewDecisionsFile(
                date=self.paths.date,
                candidate_revision=revision,
            )

        # Check if decision is stale
        if decisions_file.candidate_revision and decisions_file.candidate_revision != revision:
            return {"status": "conflict", "error": "候选数据已变更，请刷新后重试"}

        # Create decision entry
        now = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        new_decision = ReviewDecision(
            item_id=item_id,
            cluster_id=item_info["cluster_id"],
            source_hash=item_info["source_hash"],
            decision=decision,
            origin="selection_workbench",
            reason=reason,
            tags_feedback=tags_feedback or [],
            decided_at=now,
        )

        # Upsert: replace existing decision for same item_id
        existing_indices = [
            i for i, d in enumerate(decisions_file.items) if d.item_id == item_id
        ]
        if existing_indices:
            decisions_file.items[existing_indices[0]] = new_decision
        else:
            decisions_file.items.append(new_decision)

        decisions_file.candidate_revision = revision

        # Write decisions file atomically
        self.paths.ensure_output_dir()
        write_json_atomic(self.paths.review_decisions_json, decisions_file.to_dict())

        # If 'added', also publish selection
        publish_result: dict[str, Any] = {}
        if decision == "added":
            publish_result = self.publish_selection()

        return {
            "status": "ok",
            "decision": new_decision.to_dict(),
            "publish": publish_result,
        }

    def publish_selection(self) -> dict[str, Any]:
        """Publish added decisions to selected.json."""
        decisions_file = self._load_decisions()
        if decisions_file is None:
            return {"status": "error", "error": "没有决定记录"}

        added_ids = {d.item_id for d in decisions_file.items if d.decision == "added"}
        if not added_ids:
            return {"status": "error", "error": "没有已添加的条目"}

        candidate_data = _load_candidate_data(self.paths)
        if candidate_data is None:
            return {"status": "error", "error": "候选数据不存在"}

        # Collect added items from candidate
        selected_items: list[dict[str, Any]] = []
        categories = candidate_data.get("categories", {})
        if isinstance(categories, dict):
            for cat_data in categories.values():
                if not isinstance(cat_data, dict):
                    continue
                for item in cat_data.get("items", []):
                    if not isinstance(item, dict):
                        continue
                    if item.get("id") in added_ids:
                        selected_items.append(item)

        # Generate selection_generation_id
        gen_id = decisions_file.selection_generation_id or _generate_selection_id(self.paths.date)

        # Build selected.json
        selected_at = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        selected_data: dict[str, Any] = {
            "date": self.paths.date,
            "selected_at": selected_at,
            "selection_generation_id": gen_id,
            "items": selected_items,
        }

        self.paths.ensure_output_dir()
        write_json_atomic(self.paths.selected_json, selected_data)

        # Update decisions file with generation ID
        decisions_file.selection_generation_id = gen_id
        write_json_atomic(self.paths.review_decisions_json, decisions_file.to_dict())

        logger.info("Published selection: %d items to selected.json", len(selected_items))

        return {
            "status": "ok",
            "count": len(selected_items),
            "selection_generation_id": gen_id,
        }

    def _find_item_in_candidate(
        self,
        candidate_data: dict[str, Any],
        item_id: str,
    ) -> dict[str, Any] | None:
        """Find an item in candidate data and return its metadata."""
        categories = candidate_data.get("categories", {})
        if not isinstance(categories, dict):
            return None

        for cat_data in categories.values():
            if not isinstance(cat_data, dict):
                continue
            for item in cat_data.get("items", []):
                if not isinstance(item, dict):
                    continue
                if item.get("id") == item_id:
                    tags = item.get("tags", [])
                    if not isinstance(tags, list):
                        tags = []
                    return {
                        "item_id": item_id,
                        "cluster_id": item.get("cluster_id", ""),
                        "source_hash": hashlib.md5(
                            json.dumps(item, sort_keys=True).encode("utf-8")
                        ).hexdigest()[:12],
                    }
        return None

    def migrate_legacy_selection(self) -> dict[str, Any]:
        """Migrate a legacy selected.json (without review_decisions) to the new system."""
        if not self.paths.selected_json.exists():
            return {"status": "error", "error": "没有已有的 selected.json"}

        try:
            selected_data = read_json(self.paths.selected_json)
        except (FileNotFoundError, ValueError):
            return {"status": "error", "error": "读取 selected.json 失败"}

        if not isinstance(selected_data, dict):
            return {"status": "error", "error": "selected.json 结构异常"}

        items = selected_data.get("items", [])
        if not isinstance(items, list) or not items:
            return {"status": "error", "error": "selected.json 没有条目"}

        # Check if already migrated
        existing_decisions = self._load_decisions()
        if existing_decisions and existing_decisions.items:
            return {"status": "already_migrated"}

        # Create added decisions for existing selected items
        now = datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        decisions = ReviewDecisionsFile(
            date=self.paths.date,
            candidate_revision="",
        )

        for item in items:
            if not isinstance(item, dict):
                continue
            item_id = item.get("id", "")
            if not item_id:
                continue
            tags = item.get("tags", [])
            if not isinstance(tags, list):
                tags = []
            cluster_id = item.get("cluster_id", "") or item.get("id", "")
            source_hash = hashlib.md5(
                json.dumps(item, sort_keys=True).encode("utf-8")
            ).hexdigest()[:12]

            decisions.items.append(ReviewDecision(
                item_id=item_id,
                cluster_id=cluster_id,
                source_hash=source_hash,
                decision="added",
                origin="legacy_selected",
                reason="从旧版本选择迁移",
                tags_feedback=tags,
                decided_at=now,
            ))

        self.paths.ensure_output_dir()
        write_json_atomic(self.paths.review_decisions_json, decisions.to_dict())
        logger.info("Migrated %d legacy selection items", len(decisions.items))

        return {"status": "ok", "count": len(decisions.items)}
