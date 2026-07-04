"""Tests for v0.14.8 script options resolution."""

from __future__ import annotations

from pathlib import Path

from news_from_ai.features.production.script_options import (
    ALLOWED_PURPOSES,
    DEFAULT_OUTPUT_PURPOSE,
    DEFAULT_TARGET_LENGTH,
    load_user_preferences_for_script,
    resolve_script_options,
)


class TestResolveScriptOptions:
    """Test the priority chain: request > previous(regen) > user > project > default."""

    def test_request_value_highest_priority(self) -> None:
        """Explicit request values are highest priority."""
        result = resolve_script_options(
            request_target_length=500,
            request_output_purpose="detailed",
            previous_target_length=200,
            previous_output_purpose="daily_briefing",
            user_preferences={
                "script_generation": {"default_target_length": 300, "default_purpose": "brief"}
            },
            project_config={"script_generation": {"default_target_length": 400}},
            is_regen=True,
        )
        assert result["target_length"] == 500
        assert result["output_purpose"] == "detailed"

    def test_previous_value_regen(self) -> None:
        """Previous item value applies for re-generation when request doesn't override."""
        result = resolve_script_options(
            request_target_length=None,
            request_output_purpose=None,
            previous_target_length=350,
            previous_output_purpose="brief",
            user_preferences={
                "script_generation": {
                    "default_target_length": 200,
                    "default_purpose": "daily_briefing",
                }
            },
            is_regen=True,
        )
        assert result["target_length"] == 350
        assert result["output_purpose"] == "brief"

    def test_previous_value_not_applied_for_first_gen(self) -> None:
        """Previous values don't apply for first-time generation (is_regen=False)."""
        result = resolve_script_options(
            request_target_length=None,
            request_output_purpose=None,
            previous_target_length=350,
            previous_output_purpose="brief",
            user_preferences={
                "script_generation": {
                    "default_target_length": 200,
                    "default_purpose": "daily_briefing",
                }
            },
            is_regen=False,
        )
        assert result["target_length"] == 200  # user pref, not previous
        assert result["output_purpose"] == "daily_briefing"

    def test_user_preference_third_priority(self) -> None:
        """User preferences apply when no request or previous value."""
        result = resolve_script_options(
            user_preferences={
                "script_generation": {"default_target_length": 350, "default_purpose": "detailed"}
            },
            is_regen=False,
        )
        assert result["target_length"] == 350
        assert result["output_purpose"] == "detailed"

    def test_project_config_fourth_priority(self) -> None:
        """Project config applies when no user preference."""
        result = resolve_script_options(
            user_preferences=None,
            project_config={
                "script_generation": {
                    "default_target_length": 800,
                    "default_purpose": "article_material",
                }
            },
            is_regen=False,
        )
        assert result["target_length"] == 800
        assert result["output_purpose"] == "article_material"

    def test_default_values_lowest_priority(self) -> None:
        """Compatible defaults apply when nothing else is available."""
        result = resolve_script_options(
            is_regen=False,
        )
        assert result["target_length"] == DEFAULT_TARGET_LENGTH
        assert result["output_purpose"] == DEFAULT_OUTPUT_PURPOSE

    def test_clamp_target_length(self) -> None:
        """target_length is clamped to [50, 2000]."""
        result = resolve_script_options(
            request_target_length=5000,
        )
        assert result["target_length"] == 2000

        result = resolve_script_options(
            request_target_length=10,
        )
        assert result["target_length"] == 50

    def test_invalid_purpose_defaults(self) -> None:
        """Invalid output_purpose falls back to default."""
        result = resolve_script_options(
            request_output_purpose="invalid_purpose_xyz",
        )
        assert result["output_purpose"] == DEFAULT_OUTPUT_PURPOSE

    def test_all_allowed_purposes(self) -> None:
        """All allowed purposes are accepted."""
        for purpose in ALLOWED_PURPOSES:
            result = resolve_script_options(
                request_output_purpose=purpose,
            )
            assert result["output_purpose"] == purpose, f"Failed for purpose: {purpose}"

    def test_user_pref_invalid_value_falls_through(self) -> None:
        """Invalid user preference value falls through to next priority."""
        result = resolve_script_options(
            user_preferences={"script_generation": {"default_target_length": "notanint"}},
            project_config={"script_generation": {"default_target_length": 400}},
            is_regen=False,
        )
        assert result["target_length"] == 400

    def test_save_script_prefs_does_not_clear_interests(self) -> None:
        """Simulates saveScriptPrefs() only sending script_generation -
        this tests the backend merge logic via save_user_preferences behavior.
        The test verifies that when only script_generation is submitted,
        existing interest_weights are preserved.
        """
        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        # Start with all sections populated
        save_user_preferences(
            "/tmp/test_prefs_save_script",
            {
                "interest_weights": {"AI": 8, "Claude": 9},
                "blocked_tags": ["广告"],
                "script_generation": {"default_purpose": "brief", "default_target_length": 120},
            },
        )

        # Save only script_generation (like saveScriptPrefs does)
        save_user_preferences(
            "/tmp/test_prefs_save_script",
            {
                "script_generation": {
                    "default_purpose": "daily_briefing",
                    "default_target_length": 200,
                },
            },
        )

        loaded = load_user_preferences("/tmp/test_prefs_save_script")
        assert loaded["interest_weights"] == {"AI": 8, "Claude": 9}
        assert loaded["blocked_tags"] == ["广告"]
        assert loaded["script_generation"]["default_purpose"] == "daily_briefing"
        assert loaded["script_generation"]["default_target_length"] == 200

    def test_explicit_clear_interest(self) -> None:
        """Explicit empty dict clears interests intentionally."""
        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        save_user_preferences(
            "/tmp/test_prefs_explicit_clear",
            {
                "interest_weights": {"AI": 8, "Claude": 9},
                "blocked_tags": ["广告"],
                "script_generation": {"default_purpose": "brief", "default_target_length": 120},
            },
        )

        # Explicitly clear interests
        save_user_preferences(
            "/tmp/test_prefs_explicit_clear",
            {
                "interest_weights": {},
            },
        )

        loaded = load_user_preferences("/tmp/test_prefs_explicit_clear")
        assert loaded["interest_weights"] == {}
        assert loaded["blocked_tags"] == ["广告"]  # preserved
        assert loaded["script_generation"]["default_purpose"] == "brief"  # preserved


class TestScriptOptionsEdgeCases:
    """Edge case tests for script_options module."""

    def test_none_project_config(self) -> None:
        """None project_config doesn't crash."""
        result = resolve_script_options(
            user_preferences=None,
            project_config=None,
            is_regen=False,
        )
        assert result["target_length"] == DEFAULT_TARGET_LENGTH
        assert result["output_purpose"] == DEFAULT_OUTPUT_PURPOSE

    def test_empty_dict_user_prefs(self) -> None:
        """Empty user_preferences dict doesn't crash."""
        result = resolve_script_options(
            user_preferences={},
            project_config={},
            is_regen=False,
        )
        assert result["target_length"] == DEFAULT_TARGET_LENGTH
        assert result["output_purpose"] == DEFAULT_OUTPUT_PURPOSE

    def test_target_length_float(self) -> None:
        """Float target_length is converted to int."""
        result = resolve_script_options(
            request_target_length=350.7,
        )
        assert result["target_length"] == 350

    def test_output_purpose_case_matters(self) -> None:
        """Output purpose is case-sensitive."""
        result = resolve_script_options(
            request_output_purpose="Daily_Briefing",
        )
        # Falls to default since it's not in ALLOWED_PURPOSES
        assert result["output_purpose"] == DEFAULT_OUTPUT_PURPOSE

    def test_load_user_preferences_for_script(self, tmp_path: Path) -> None:
        """load_user_preferences_for_script returns None for missing file."""
        result = load_user_preferences_for_script(tmp_path)
        assert result is not None  # returns default prefs even for missing file

    def test_load_user_preferences_for_script_empty_dir(self, tmp_path: Path) -> None:
        """load_user_preferences_for_script works with empty dir."""
        from news_from_ai.features.settings.service import save_user_preferences

        save_user_preferences(
            tmp_path,
            {
                "interest_weights": {"AI": 8},
                "script_generation": {"default_purpose": "detailed", "default_target_length": 350},
            },
        )
        result = load_user_preferences_for_script(tmp_path)
        assert result is not None
        assert result["interest_weights"]["AI"] == 8

    def test_target_length_zero_clamped(self) -> None:
        """target_length=0 is clamped to [50, 2000]."""
        result = resolve_script_options(
            request_target_length=0,
        )
        assert result["target_length"] == 50

    def test_target_length_negative_clamped(self) -> None:
        """Negative target_length is clamped to [50, 2000]."""
        result = resolve_script_options(
            request_target_length=-5,
        )
        assert result["target_length"] == 50

    def test_previous_target_length_zero_on_regen(self) -> None:
        """Previous target_length of 0 on regen is clamped to 50."""
        result = resolve_script_options(
            previous_target_length=0,
            previous_output_purpose="daily_briefing",
            is_regen=True,
        )
        assert result["target_length"] == 50
        assert result["output_purpose"] == "daily_briefing"

    def test_non_dict_script_generation_user_pref(self) -> None:
        """Invalid script_generation type in user_prefs falls through."""
        result = resolve_script_options(
            user_preferences={"script_generation": "not_a_dict"},
            is_regen=False,
        )
        assert result["target_length"] > 0
        assert result["output_purpose"] in ALLOWED_PURPOSES

    def test_non_dict_script_generation_project_config(self) -> None:
        """Invalid script_generation type in project_config falls through."""
        result = resolve_script_options(
            project_config={"script_generation": ["list_not_dict"]},
            is_regen=False,
        )
        assert result["target_length"] > 0
        assert result["output_purpose"] in ALLOWED_PURPOSES

    def test_user_pref_wins_over_project_config(self) -> None:
        """User preference takes priority over project config."""
        result = resolve_script_options(
            user_preferences={
                "script_generation": {"default_target_length": 120, "default_purpose": "brief"},
            },
            project_config={
                "script_generation": {
                    "default_target_length": 800, "default_purpose": "article_material"
                },
            },
            is_regen=False,
        )
        assert result["target_length"] == 120
        assert result["output_purpose"] == "brief"

    def test_regen_no_prev_no_request_uses_prefs(self) -> None:
        """Regen without previous value or request uses user prefs."""
        result = resolve_script_options(
            user_preferences={
                "script_generation": {"default_target_length": 350, "default_purpose": "detailed"},
            },
            is_regen=True,
            previous_target_length=None,
            previous_output_purpose=None,
        )
        assert result["target_length"] == 350
        assert result["output_purpose"] == "detailed"

    def test_empty_string_output_purpose(self) -> None:
        """Empty string output purpose falls back to default."""
        result = resolve_script_options(
            request_output_purpose="",
        )
        assert result["output_purpose"] == DEFAULT_OUTPUT_PURPOSE

    def test_previous_value_without_regen_ignored(self) -> None:
        """Previous values are ignored for first-generation (is_regen=False)."""
        result = resolve_script_options(
            previous_target_length=800,
            previous_output_purpose="article_material",
            is_regen=False,
            user_preferences={
                "script_generation": {
                    "default_target_length": 200, "default_purpose": "daily_briefing"
                },
            },
        )
        # Without regen, previous is ignored; uses user prefs
        assert result["target_length"] == 200
        assert result["output_purpose"] == "daily_briefing"


class TestPreferencesServiceSafeInt:
    """Tests for _safe_int resilience in settings/service.py."""

    def test_non_numeric_interest_weight_skipped(self) -> None:
        """Non-numeric interest weight value does not crash validation."""
        import tempfile

        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        with tempfile.TemporaryDirectory() as tmp:
            save_user_preferences(
                tmp,
                {
                    "interest_weights": {"AI": "notanumber", "ML": 8},
                },
            )
            loaded = load_user_preferences(tmp)
            # "notanumber" -> _safe_int returns 0 -> clamped to 0
            assert loaded["interest_weights"].get("AI") == 0
            assert loaded["interest_weights"].get("ML") == 8

    def test_interest_weight_none_value_defaults(self) -> None:
        """None value in interest_weights is converted safely."""
        import tempfile

        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        with tempfile.TemporaryDirectory() as tmp:
            save_user_preferences(
                tmp,
                {"interest_weights": {"ML": None}},
            )
            loaded = load_user_preferences(tmp)
            assert loaded["interest_weights"].get("ML") == 0

    def test_non_numeric_target_length_defaults(self) -> None:
        """Non-numeric default_target_length does not crash."""
        import tempfile

        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        with tempfile.TemporaryDirectory() as tmp:
            save_user_preferences(
                tmp,
                {
                    "script_generation": {
                        "default_target_length": "notanumber",
                        "default_purpose": "brief",
                    },
                },
            )
            loaded = load_user_preferences(tmp)
            # _safe_int("notanumber") returns 200 (default), then clamped to [50, 2000]
            assert loaded["script_generation"]["default_target_length"] == 200
            assert loaded["script_generation"]["default_purpose"] == "brief"

    def test_non_numeric_schema_version_defaults(self) -> None:
        """Non-numeric schema_version does not crash."""
        import tempfile

        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        with tempfile.TemporaryDirectory() as tmp:
            save_user_preferences(tmp, {"schema_version": "abc"})
            loaded = load_user_preferences(tmp)
            assert loaded["schema_version"] >= 1

    def test_list_interest_value_defaults_to_zero(self) -> None:
        """list value in interest_weights is safely converted."""
        import tempfile

        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        with tempfile.TemporaryDirectory() as tmp:
            save_user_preferences(tmp, {"interest_weights": {"ML": [1, 2, 3]}})
            loaded = load_user_preferences(tmp)
            assert loaded["interest_weights"].get("ML") == 0

    def test_ffffloat_target_length_truncated(self) -> None:
        """Float target_length is truncated, not crashed."""
        import tempfile

        from news_from_ai.features.settings.service import (
            load_user_preferences,
            save_user_preferences,
        )

        with tempfile.TemporaryDirectory() as tmp:
            save_user_preferences(
                tmp,
                {"script_generation": {"default_target_length": 350.7}},
            )
            loaded = load_user_preferences(tmp)
            assert loaded["script_generation"]["default_target_length"] == 350
