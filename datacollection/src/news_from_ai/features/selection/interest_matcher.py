from __future__ import annotations

from typing import Any

from news_from_ai.models.candidate import _expect_list_of_str

# Interest level thresholds (inclusive on lower bound, exclusive on upper).
# These constants serve as the canonical mapping so both match() and
# the service layer can reference them without duplication.
_INTEREST_THRESHOLDS: list[tuple[int, str]] = [
    (80, "very_interested"),
    (50, "interested"),
    (20, "somewhat_interested"),
    (0, "not_interested"),
]


def _interest_level_from_score(score: int) -> str:
    """Map a raw interest score (0-100) to a human-readable level string."""
    if score < 0:
        score = 0
    if score > 100:
        score = 100
    for threshold, label in _INTEREST_THRESHOLDS:
        if score >= threshold:
            return label
    return "not_interested"


def _calculate_score(
    candidate_tags: list[str],
    candidate_categories: list[str],
    weights: dict[str, float],
) -> tuple[int, list[str]]:
    """Calculate a weighted interest score and collect matched tags.

    Args:
        candidate_tags: Tags extracted from the candidate item.
        candidate_categories: Categories assigned to the candidate item.
        weights: Mapping of tag/category name to weight (0.0 - 1.0).

    Returns:
        Tuple of (normalized_score 0-100, list of matched interest tags).
    """
    if not weights:
        return 0, []

    # Lowercase everything for case-insensitive matching
    candidate_lower = {t.lower() for t in candidate_tags if isinstance(t, str)} | {
        c.lower() for c in candidate_categories if isinstance(c, str)
    }

    matched_tags: list[str] = []
    raw_score_total = 0.0
    max_possible = 0.0

    for tag, weight in weights.items():
        weight = float(weight)
        max_possible += weight
        if tag.lower() in candidate_lower:
            raw_score_total += weight
            matched_tags.append(tag)

    if max_possible <= 0:
        return 0, []

    normalized = int(round((raw_score_total / max_possible) * 100))
    if normalized > 100:
        normalized = 100
    return normalized, matched_tags


class RuleBasedInterestMatcher:
    """Rule-based interest matcher that cross-references candidate metadata
    against a user interest profile.

    The profile is expected to contain an ``interest_weights`` dict mapping
    tag/category names to floating-point weights (0.0 - 1.0).  Higher weights
    indicate stronger user interest.
    """

    def __init__(self, profile: dict[str, Any]) -> None:
        self.profile = profile

    def match(self, candidate_item: dict[str, Any]) -> dict[str, Any]:
        """Evaluate a candidate item against the user interest profile.

        Args:
            candidate_item: A dictionary representing a candidate news item.
                Expected keys: ``tags`` (list[str]), ``category`` (str).

        Returns:
            A dict with keys:
                - interest_tags (list[str]): Tags from the profile that matched.
                - interest_score (int): Normalized score 0-100.
                - interest_level (str): Human-readable level.
                - interest_reason (str): Summary explanation.
        """
        weights = self.profile.get("interest_weights", {})
        if not isinstance(weights, dict):
            weights = {}

        # Extract tags and categories from the candidate
        candidate_tags: list[str] = _expect_list_of_str(candidate_item.get("tags", []), "tags")
        raw_category = candidate_item.get("category", "")
        candidate_categories: list[str] = [str(raw_category)] if raw_category else []

        score, matched_tags = _calculate_score(candidate_tags, candidate_categories, weights)
        level = _interest_level_from_score(score)

        # Build a human-readable reason
        if not matched_tags:
            reason = "No interest profile tags matched this item."
        else:
            tag_list = ", ".join(sorted(matched_tags))
            reason = (
                f"Matched {len(matched_tags)} interest tag(s): {tag_list}. "
                f"Score: {score}/100 ({level})."
            )

        return {
            "interest_tags": matched_tags,
            "interest_score": score,
            "interest_level": level,
            "interest_reason": reason,
        }
