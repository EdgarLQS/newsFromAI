"""Rule-based interest matcher plugin."""

from __future__ import annotations

import logging
from typing import Any

from news_from_ai.plugins.interest.base import InterestMatcher

logger = logging.getLogger(__name__)


def _interest_level_from_score(score: int) -> str:
    """Convert numeric score to interest level string."""
    if score >= 7:
        return "high"
    if score >= 4:
        return "medium"
    if score >= 1:
        return "low"
    return "not_interested"


class RuleBasedInterestMatcher(InterestMatcher):
    """Rule-based interest matcher using tag weights from user profile."""

    id = "rule_based"
    name = "Rule-Based Interest Matcher"

    def match(self, candidate_item: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(profile, dict):
            profile = {}

        interest_weights = profile.get("interest_weights", {})
        if not isinstance(interest_weights, dict):
            interest_weights = {}

        blocked_tags = profile.get("blocked_tags", [])
        if not isinstance(blocked_tags, list):
            blocked_tags = []

        if not isinstance(candidate_item, dict):
            return {
                "interest_tags": [],
                "interest_score": 0,
                "interest_level": "not_interested",
                "interest_reason": "无效的候选条目",
            }

        # Collect tags from candidate
        tags: list[str] = []
        raw_tags = candidate_item.get("tags", [])
        if isinstance(raw_tags, list):
            tags.extend(t for t in raw_tags if isinstance(t, str))

        # Also check classifiers (categories)
        classifiers = candidate_item.get("classifiers", [])
        if isinstance(classifiers, list):
            tags.extend(c for c in classifiers if isinstance(c, str))

        tags = list(set(tags))

        # Calculate score
        matched_tags: list[str] = []
        total_score = 0
        for tag in tags:
            tag_lower = tag.lower().strip()
            # Check blocked tags first
            if any(bt.lower().strip() == tag_lower for bt in blocked_tags):
                total_score -= 5
                continue
            # Look up weight (case-insensitive)
            found = False
            for profile_tag, weight in interest_weights.items():
                if profile_tag.lower().strip() == tag_lower:
                    total_score += weight
                    matched_tags.append(tag)
                    found = True
                    break
            if not found:
                # Neutral tag
                total_score += 0

        # Clamp score to [0, 10]
        score = max(0, min(10, total_score))

        # Build reason
        if matched_tags:
            tags_str = "、".join(matched_tags[:5])
            reason = f"命中标签：{tags_str}"
        else:
            reason = "通用新闻"

        return {
            "interest_tags": matched_tags,
            "interest_score": score,
            "interest_level": _interest_level_from_score(score),
            "interest_reason": reason,
        }
