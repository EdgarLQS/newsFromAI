"""Interest matcher plugin interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class InterestMatcher(ABC):
    """Abstract base for interest matching strategies."""

    id: str = ""
    name: str = ""

    @abstractmethod
    def match(self, candidate_item: dict[str, Any], profile: dict[str, Any]) -> dict[str, Any]:
        """Match a candidate item against user interest profile.

        Args:
            candidate_item: A candidate news item dict (title, tags, categories, etc.)
            profile: User interest profile with interest_weights, blocked_tags, etc.

        Returns:
            dict with keys: interest_tags, interest_score, interest_level, interest_reason
        """
        ...
