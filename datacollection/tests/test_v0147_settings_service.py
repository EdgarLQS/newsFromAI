"""Tests for v0.14.7 settings service."""

from __future__ import annotations

import json
from pathlib import Path

from news_from_ai.features.settings.service import (
    _normalize_preferences,
    _validate_preferences,
    load_interest_profile,
    load_script_preferences,
    load_user_preferences,
    save_user_preferences,
)


class TestUserPreferences:
    def test_load_defaults_when_no_file(self, tmp_path: Path) -> None:
        prefs = load_user_preferences(tmp_path)
        assert prefs["schema_version"] == 1
        assert prefs["interest_weights"] == {}
        assert prefs["blocked_tags"] == []
        assert prefs["script_generation"]["default_purpose"] == "daily_briefing"
        assert prefs["script_generation"]["default_target_length"] == 200

    def test_save_and_load(self, tmp_path: Path) -> None:
        prefs = {
            "schema_version": 1,
            "interest_weights": {"Claude": 9, "Agent": 8, "融资": -3},
            "blocked_tags": ["纯广告"],
            "script_generation": {
                "default_purpose": "daily_briefing",
                "default_target_length": 200,
            },
        }
        save_user_preferences(tmp_path, prefs)
        loaded = load_user_preferences(tmp_path)
        assert loaded["interest_weights"]["Claude"] == 9
        assert loaded["interest_weights"]["Agent"] == 8
        assert loaded["interest_weights"]["融资"] == -3
        assert loaded["blocked_tags"] == ["纯广告"]
        assert loaded["script_generation"]["default_target_length"] == 200

    def test_corrupted_file_returns_defaults(self, tmp_path: Path) -> None:
        prefs_path = tmp_path / "output" / "datacollection" / "user_preferences.json"
        prefs_path.parent.mkdir(parents=True, exist_ok=True)
        prefs_path.write_text("invalid json content", encoding="utf-8")
        prefs = load_user_preferences(tmp_path)
        assert prefs["schema_version"] == 1
        assert prefs["interest_weights"] == {}

    def test_interest_profile(self, tmp_path: Path) -> None:
        save_user_preferences(tmp_path, {
            "interest_weights": {"Claude": 9, "融资": -3},
            "blocked_tags": ["广告"],
        })
        profile = load_interest_profile(tmp_path)
        assert profile["interest_weights"]["Claude"] == 9
        assert profile["interest_weights"]["融资"] == -3
        assert profile["blocked_tags"] == ["广告"]

    def test_script_preferences(self, tmp_path: Path) -> None:
        save_user_preferences(tmp_path, {
            "script_generation": {
                "default_purpose": "detailed",
                "default_target_length": 350,
            },
        })
        script_prefs = load_script_preferences(tmp_path)
        assert script_prefs["default_purpose"] == "detailed"
        assert script_prefs["default_target_length"] == 350

    def test_script_preferences_defaults(self, tmp_path: Path) -> None:
        script_prefs = load_script_preferences(tmp_path)
        assert script_prefs["default_purpose"] == "daily_briefing"
        assert script_prefs["default_target_length"] == 200

    def test_validate_preferences(self) -> None:
        validated = _validate_preferences({
            "interest_weights": {"Tag1": 5, "Tag2": -2},
            "blocked_tags": ["广告", "推广"],
            "script_generation": {
                "default_purpose": "brief",
                "default_target_length": 120,
            },
        })
        assert validated["interest_weights"]["Tag1"] == 5
        assert validated["blocked_tags"] == ["广告", "推广"]
        assert validated["script_generation"]["default_purpose"] == "brief"
        assert validated["script_generation"]["default_target_length"] == 120

    def test_validate_clamps_values(self) -> None:
        validated = _validate_preferences({
            "interest_weights": {"Tag1": 100, "Tag2": -100},
            "script_generation": {
                "default_target_length": 5000,
            },
        })
        # Clamp to [-10, 10]
        assert validated["interest_weights"]["Tag1"] == 10
        assert validated["interest_weights"]["Tag2"] == -10
        # Clamp to [50, 2000]
        assert validated["script_generation"]["default_target_length"] == 2000

    def test_validate_min_target_length(self) -> None:
        validated = _validate_preferences({
            "script_generation": {
                "default_target_length": 10,
            },
        })
        assert validated["script_generation"]["default_target_length"] == 50

    def test_normalize_missing_keys(self) -> None:
        prefs = _normalize_preferences({})
        assert prefs["schema_version"] == 1
        assert prefs["interest_weights"] == {}
        assert prefs["blocked_tags"] == []
        assert prefs["script_generation"]["default_purpose"] == "daily_briefing"

    def test_validate_strips_invalid_types(self) -> None:
        validated = _validate_preferences({
            "interest_weights": "not_a_dict",
            "blocked_tags": "not_a_list",
        })
        assert validated["interest_weights"] == {}
        assert validated["blocked_tags"] == []

    def test_atomic_write_preserves_integrity(self, tmp_path: Path) -> None:
        """Test that the atomic write doesn't corrupt data."""
        prefs = {
            "interest_weights": {"Claude": 9, "MCP": 8},
        }
        save_user_preferences(tmp_path, prefs)

        prefs_path = tmp_path / "output" / "datacollection" / "user_preferences.json"
        assert prefs_path.exists()

        # Read raw JSON to verify format
        raw = prefs_path.read_text(encoding="utf-8")
        data = json.loads(raw)
        assert data["interest_weights"]["Claude"] == 9

    def test_partial_save_preserves_existing_sections(self, tmp_path: Path) -> None:
        """Saving one section should not wipe the others."""
        original = {
            "interest_weights": {"Claude": 9, "Agent": 8},
            "blocked_tags": ["广告"],
            "script_generation": {
                "default_purpose": "daily_briefing",
                "default_target_length": 200,
            },
        }
        save_user_preferences(tmp_path, original)

        save_user_preferences(tmp_path, {
            "script_generation": {
                "default_purpose": "detailed",
                "default_target_length": 350,
            },
        })

        loaded = load_user_preferences(tmp_path)
        assert loaded["interest_weights"] == {"Claude": 9, "Agent": 8}
        assert loaded["blocked_tags"] == ["广告"]
        assert loaded["script_generation"]["default_purpose"] == "detailed"
        assert loaded["script_generation"]["default_target_length"] == 350


class TestSaveConfigLocal:
    def test_whitelist_only(self, tmp_path: Path) -> None:
        """Only whitelisted keys should be writable."""
        from news_from_ai.features.settings.service import save_config_local

        config = {
            "ppt_master": {"root": "/tmp/test-ppt-master"},
            "dangerous_key": "should_not_be_saved",
        }
        result = save_config_local(tmp_path, config)
        assert result is True

        config_path = tmp_path / "config.local.yaml"
        assert config_path.exists()

        import yaml

        with config_path.open("r", encoding="utf-8") as fh:
            saved = yaml.safe_load(fh) or {}
        assert "ppt_master" in saved
        assert saved["ppt_master"]["root"] == "/tmp/test-ppt-master"
        assert "dangerous_key" not in saved
