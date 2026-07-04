"""Tests for v0.14.7 interest matcher plugin."""

from __future__ import annotations

from news_from_ai.plugins.interest.rule_based import RuleBasedInterestMatcher


class TestRuleBasedInterestMatcher:
    def test_match_high_interest(self) -> None:
        matcher = RuleBasedInterestMatcher()
        profile = {
            "interest_weights": {"Claude": 9, "Agent": 8, "MCP": 7},
            "blocked_tags": [],
        }
        candidate = {
            "id": "test-001",
            "title": "Claude 3.7 new features",
            "tags": ["Claude", "Agent", "AI"],
            "classifiers": ["llm", "agent"],
        }
        result = matcher.match(candidate, profile)
        assert result["interest_score"] >= 7
        assert result["interest_level"] == "high"
        assert "Claude" in result["interest_tags"]
        assert "Agent" in result["interest_tags"]

    def test_match_medium_interest(self) -> None:
        matcher = RuleBasedInterestMatcher()
        profile = {
            "interest_weights": {"Gemini": 2, "Google": 2, "AI": 1},
            "blocked_tags": [],
        }
        candidate = {
            "id": "test-002",
            "title": "Google Gemini updates",
            "tags": ["Gemini", "Google", "AI"],
            "classifiers": ["llm"],
        }
        result = matcher.match(candidate, profile)
        assert 4 <= result["interest_score"] <= 6
        assert result["interest_level"] == "medium"

    def test_match_low_interest(self) -> None:
        matcher = RuleBasedInterestMatcher()
        profile = {
            "interest_weights": {"Claude": 9, "Agent": 8},
            "blocked_tags": [],
        }
        candidate = {
            "id": "test-003",
            "title": "New JavaScript framework",
            "tags": ["JavaScript", "Web"],
            "classifiers": [],
        }
        result = matcher.match(candidate, profile)
        assert result["interest_score"] == 0
        assert result["interest_level"] == "not_interested"

    def test_match_blocked_tags(self) -> None:
        matcher = RuleBasedInterestMatcher()
        profile = {
            "interest_weights": {"Claude": 9},
            "blocked_tags": ["广告", "推广"],
        }
        candidate = {
            "id": "test-004",
            "title": "广告推广",
            "tags": ["广告", "推广"],
            "classifiers": [],
        }
        result = matcher.match(candidate, profile)
        assert result["interest_score"] == 0
        assert result["interest_level"] == "not_interested"

    def test_case_insensitive_matching(self) -> None:
        matcher = RuleBasedInterestMatcher()
        profile = {
            "interest_weights": {"claude": 9, "agent": 8},
            "blocked_tags": [],
        }
        candidate = {
            "id": "test-005",
            "title": "Claude and Agents",
            "tags": ["Claude", "Agent"],
            "classifiers": [],
        }
        result = matcher.match(candidate, profile)
        assert result["interest_score"] >= 7
        assert result["interest_level"] == "high"

    def test_empty_profile(self) -> None:
        matcher = RuleBasedInterestMatcher()
        candidate = {
            "id": "test-006",
            "title": "News item",
            "tags": ["Tech"],
            "classifiers": [],
        }
        result = matcher.match(candidate, {})
        assert result["interest_score"] == 0
        assert result["interest_level"] == "not_interested"

    def test_reason_includes_matched_tags(self) -> None:
        matcher = RuleBasedInterestMatcher()
        profile = {
            "interest_weights": {"Claude": 9, "Agent": 8, "OpenAI": 7},
            "blocked_tags": [],
        }
        candidate = {
            "id": "test-007",
            "title": "Claude vs ChatGPT",
            "tags": ["Claude", "OpenAI"],
            "classifiers": ["llm"],
        }
        result = matcher.match(candidate, profile)
        assert "Claude" in result["interest_reason"]
        assert "OpenAI" in result["interest_reason"]

    def test_classifiers_as_tags(self) -> None:
        matcher = RuleBasedInterestMatcher()
        profile = {
            "interest_weights": {"llm": 6, "agent": 7},
            "blocked_tags": [],
        }
        candidate = {
            "id": "test-008",
            "title": "AI model release",
            "tags": ["GPT-5"],
            "classifiers": ["llm", "ai_coding"],
        }
        result = matcher.match(candidate, profile)
        assert result["interest_score"] >= 4
        assert "llm" in result["interest_tags"]