"""Tests for v0.14.8 EventScript target_length/output_purpose fields."""

from __future__ import annotations

from pathlib import Path

from news_from_ai.production.models import EventScript, EventScriptFile


class TestEventScriptBackwardCompat:
    """Test that EventScript handles missing target_length/output_purpose gracefully."""

    def test_old_data_without_new_fields(self) -> None:
        """Historical data without target_length/output_purpose uses defaults."""
        old_data = {
            "item_id": "news_001",
            "script": "今日新闻内容...",
            "word_count": 150,
            "style": "news_anchor",
            "source_hash": "abc123",
            "updated_at": "2026-06-25T10:00:00",
        }
        event = EventScript.from_dict(old_data)
        assert event.item_id == "news_001"
        assert event.script == "今日新闻内容..."
        assert event.word_count == 150
        assert event.target_length == 200  # default
        assert event.output_purpose == "daily_briefing"  # default

    def test_new_data_with_fields(self) -> None:
        """New data correctly reads target_length and output_purpose."""
        data = {
            "item_id": "news_001",
            "script": "今日新闻内容...",
            "word_count": 350,
            "style": "news_anchor",
            "source_hash": "abc123",
            "updated_at": "2026-06-28T10:00:00",
            "target_length": 350,
            "output_purpose": "detailed",
        }
        event = EventScript.from_dict(data)
        assert event.target_length == 350
        assert event.output_purpose == "detailed"

    def test_to_dict_includes_new_fields(self) -> None:
        """to_dict should include target_length and output_purpose."""
        event = EventScript(
            item_id="news_001",
            script="内容...",
            word_count=200,
            style="news_anchor",
            source_hash="def456",
            updated_at="2026-06-28T10:00:00",
            target_length=200,
            output_purpose="daily_briefing",
        )
        d = event.to_dict()
        assert d["target_length"] == 200
        assert d["output_purpose"] == "daily_briefing"

    def test_round_trip_preserves_new_fields(self) -> None:
        """Round-trip through dict preserves target_length and output_purpose."""
        original = EventScript(
            item_id="news_001",
            script="内容...",
            word_count=500,
            style="news_anchor",
            source_hash="ghi789",
            updated_at="2026-06-28T10:00:00",
            target_length=500,
            output_purpose="article_material",
        )
        d = original.to_dict()
        restored = EventScript.from_dict(d)
        assert restored.target_length == 500
        assert restored.output_purpose == "article_material"
        assert restored.item_id == original.item_id
        assert restored.script == original.script

    def test_file_round_trip(self) -> None:
        """EventScriptFile round-trip preserves new fields."""
        items = [
            EventScript(
                item_id="a", script="s1", target_length=200, output_purpose="daily_briefing"
            ),
            EventScript(item_id="b", script="s2", target_length=500, output_purpose="detailed"),
        ]
        file = EventScriptFile(date="2026-06-28", items=items)
        d = file.to_dict()
        restored = EventScriptFile.from_dict(d)
        assert restored.items[0].target_length == 200
        assert restored.items[0].output_purpose == "daily_briefing"
        assert restored.items[1].target_length == 500
        assert restored.items[1].output_purpose == "detailed"

    def test_partially_missing_fields(self) -> None:
        """Some items have fields, others don't - backward compat."""
        data = {
            "date": "2026-06-28",
            "items": [
                {
                    "item_id": "a",
                    "script": "s1",
                    "word_count": 100,
                    "style": "news_anchor",
                    "source_hash": "",
                    "updated_at": "",
                },
                {
                    "item_id": "b",
                    "script": "s2",
                    "word_count": 200,
                    "style": "news_anchor",
                    "source_hash": "",
                    "updated_at": "",
                    "target_length": 350,
                    "output_purpose": "detailed",
                },
            ],
        }
        file = EventScriptFile.from_dict(data)
        assert file.items[0].target_length == 200  # default
        assert file.items[0].output_purpose == "daily_briefing"  # default
        assert file.items[1].target_length == 350
        assert file.items[1].output_purpose == "detailed"

    def test_invalid_target_length_clamped(self) -> None:
        """Invalid target_length values are clamped on deserialization."""
        data = {
            "item_id": "news_001",
            "script": "内容",
            "word_count": 100,
            "style": "news_anchor",
            "source_hash": "",
            "updated_at": "",
            "target_length": 9999,
        }
        event = EventScript.from_dict(data)
        assert event.target_length == 2000

        data["target_length"] = -1
        event = EventScript.from_dict(data)
        assert event.target_length == 50


class TestSaveScriptWithFields:
    """Test that save_script accepts and persists target_length/output_purpose."""

    def test_save_script_persists_fields(self, tmp_path: Path) -> None:
        """save_script stores target_length and output_purpose."""
        from news_from_ai.production.state import load_scripts, save_script
        from news_from_ai.storage.paths import DatePaths

        paths = DatePaths(date="2026-06-28", root=tmp_path)
        paths.ensure_output_dir()

        save_script(
            paths,
            "news_001",
            "今天新闻内容",
            source_hash="abc",
            target_length=500,
            output_purpose="detailed",
        )

        scripts = load_scripts(paths)
        assert scripts is not None
        item = scripts.items[0]
        assert item.target_length == 500
        assert item.output_purpose == "detailed"

    def test_save_script_updates_fields(self, tmp_path: Path) -> None:
        """save_script updates target_length/output_purpose on re-save."""
        from news_from_ai.production.state import load_scripts, save_script
        from news_from_ai.storage.paths import DatePaths

        paths = DatePaths(date="2026-06-28", root=tmp_path)
        paths.ensure_output_dir()

        save_script(paths, "news_001", "旧内容", target_length=200, output_purpose="daily_briefing")
        save_script(
            paths, "news_001", "新内容", target_length=800, output_purpose="article_material"
        )

        scripts = load_scripts(paths)
        assert scripts is not None
        item = scripts.items[0]
        assert item.target_length == 800
        assert item.output_purpose == "article_material"
        assert item.script == "新内容"

    def test_save_script_defaults(self, tmp_path: Path) -> None:
        """save_script uses defaults when not explicitly passed."""
        from news_from_ai.production.state import load_scripts, save_script
        from news_from_ai.storage.paths import DatePaths

        paths = DatePaths(date="2026-06-28", root=tmp_path)
        paths.ensure_output_dir()

        save_script(paths, "news_001", "内容")

        scripts = load_scripts(paths)
        assert scripts is not None
        item = scripts.items[0]
        assert item.target_length == 200
        assert item.output_purpose == "daily_briefing"
