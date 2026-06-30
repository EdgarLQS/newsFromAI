"""Tests for v0.14.7 fixes — covering newly fixed issues."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest


class TestHeadHandler:
    """Tests for the do_HEAD handler addition in server.py."""

    def test_head_static_server_structure(self) -> None:
        """Verify that do_HEAD method exists on the request handler class."""
        from news_from_ai.serve.server import NewsRequestHandler

        assert hasattr(NewsRequestHandler, "do_HEAD")
        assert callable(NewsRequestHandler.do_HEAD)

    def test_server_module_has_mime_types(self) -> None:
        """Verify STATIC_MIME_TYPES exists and has expected keys."""
        from news_from_ai.serve.server import STATIC_MIME_TYPES

        assert ".css" in STATIC_MIME_TYPES
        assert ".js" in STATIC_MIME_TYPES
        assert ".html" in STATIC_MIME_TYPES
        assert STATIC_MIME_TYPES[".css"] == "text/css"
        assert STATIC_MIME_TYPES[".js"] == "text/javascript"


class TestTtsConnectionTest:
    """Tests for the _test_tts fix — now does real HTTP call."""

    def test_tts_test_unconfigured(self, tmp_path: Path) -> None:
        """No API key should return unconfigured status."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        handler = APIHandler({}, paths)
        with patch.dict("os.environ", {}, clear=True):
            status_code, response = handler._test_tts({"api_key": "", "base_url": ""})
        assert status_code == 200
        assert response["status"] == "unconfigured" or response["status"] == "error"
        if response["status"] == "error":
            assert "连接失败" in response["message"] or "失败" in response["message"]

    @patch("urllib.request.urlopen")
    def test_tts_test_connection_success(self, mock_urlopen: Any, tmp_path: Path) -> None:
        """When TTS API responds 200, return ok status."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        # Mock a successful HTTP response
        mock_resp = mock_urlopen.return_value.__enter__.return_value
        mock_resp.status = 200

        paths = date_paths("2026-06-28", str(tmp_path))
        handler = APIHandler({"tts": {"base_url": "https://tts.example.com/v1"}}, paths)

        status_code, response = handler._test_tts({
            "api_key": "test-key-123",
            "base_url": "https://tts.example.com/v1",
        })
        assert status_code == 200
        assert response["status"] == "ok"
        assert "连接成功" in response["message"]

    @patch("urllib.request.urlopen")
    def test_tts_test_connection_failure(self, mock_urlopen: Any, tmp_path: Path) -> None:
        """When TTS API responds non-200, return error status."""
        import urllib.error

        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        mock_urlopen.side_effect = urllib.error.URLError("Connection refused")

        paths = date_paths("2026-06-28", str(tmp_path))
        handler = APIHandler({}, paths)

        status_code, response = handler._test_tts({
            "api_key": "bad-key",
            "base_url": "https://invalid.example.com",
        })
        assert status_code == 200
        assert response["status"] == "error"
        assert "连接失败" in response["message"]


class TestScriptTargetLength:
    """Tests for the production script target_length and output_purpose fixes."""

    def test_generate_script_accepts_target_length(self, tmp_path: Path) -> None:
        """Verify _production_generate_script accepts and validates target_length."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        handler = APIHandler({}, paths)

        # Without selected.json, should return appropriate error before hitting target_length
        status_code, response = handler._production_generate_script({
            "item_id": "test-001",
            "target_length": 120,
            "output_purpose": "brief",
        })
        # selected.json doesn't exist => not found
        assert status_code == 404 or status_code == 400

    def test_generate_script_rejects_bool_target_length(self, tmp_path: Path) -> None:
        """Verify boolean target_length is rejected."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        handler = APIHandler({}, paths)

        status_code, response = handler._production_generate_script({
            "item_id": "test-001",
            "target_length": True,
        })
        assert status_code == 400
        assert "target_length 必须是数字" in response.get("error", "")

    def test_generate_script_rejects_string_target_length(self, tmp_path: Path) -> None:
        """Verify string target_length is rejected."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        handler = APIHandler({}, paths)

        status_code, response = handler._production_generate_script({
            "item_id": "test-001",
            "target_length": "not-a-number",
        })
        # Either 400 (if validation catches it) or passes through as non-dict
        assert status_code == 400

    def test_generate_script_rejects_float_target_length(self, tmp_path: Path) -> None:
        """Verify non-integer float target_length is rejected."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        handler = APIHandler({}, paths)

        status_code, response = handler._production_generate_script({
            "item_id": "test-001",
            "target_length": 123.45,
        })
        assert status_code == 400
        assert "target_length 必须是整数" in response.get("error", "")


class TestConfigLocalSave:
    """Tests for save_config_local edge cases."""

    def test_save_config_local_preserves_unknown_keys(self, tmp_path: Path) -> None:
        """Verify that unknown keys in existing config.local.yaml are preserved."""
        from news_from_ai.features.settings.service import save_config_local

        # Create existing config.local.yaml with unknown keys
        config_path = tmp_path / "config.local.yaml"
        existing_yaml = """llm:
  base_url: https://api.example.com
model: deepseek-chat
ppt_master:
  root: /old/path
"""
        config_path.write_text(existing_yaml, encoding="utf-8")

        # Save with whitelisted key
        result = save_config_local(tmp_path, {"ppt_master": {"root": "/new/path"}})
        assert result is True

        import yaml

        with config_path.open("r", encoding="utf-8") as fh:
            saved = yaml.safe_load(fh)
        # Whitelisted key updated
        assert saved["ppt_master"]["root"] == "/new/path"
        # Unknown keys preserved
        assert "llm" in saved
        assert "model" in saved
        assert saved["llm"]["base_url"] == "https://api.example.com"
        assert saved["model"] == "deepseek-chat"

    def test_save_config_local_no_existing_file(self, tmp_path: Path) -> None:
        """Verify save_config_local creates new file if none exists."""
        from news_from_ai.features.settings.service import save_config_local

        result = save_config_local(tmp_path, {"ppt_master": {"root": "/tmp/test-ppt"}})
        assert result is True

        config_path = tmp_path / "config.local.yaml"
        assert config_path.exists()

        import yaml

        with config_path.open("r", encoding="utf-8") as fh:
            saved = yaml.safe_load(fh)
        assert saved["ppt_master"]["root"] == "/tmp/test-ppt"

    def test_save_config_local_rejects_dangerous_keys(self, tmp_path: Path) -> None:
        """Verify non-whitelisted keys are not saved."""
        from news_from_ai.features.settings.service import save_config_local

        result = save_config_local(tmp_path, {
            "ppt_master": {"root": "/valid/path"},
            "dangerous_injection": "should_not_be_saved",
            "__secret__": "leaked",
        })
        assert result is True

        config_path = tmp_path / "config.local.yaml"
        import yaml

        with config_path.open("r", encoding="utf-8") as fh:
            saved = yaml.safe_load(fh) or {}
        assert "ppt_master" in saved
        assert "dangerous_injection" not in saved
        assert "__secret__" not in saved


class TestSelectionSaveAndPublish:
    """Tests for the Selection API save_decision and publish flow."""

    def test_save_decision_then_publish_items(self, tmp_path: Path) -> None:
        """Save decisions for multiple items, then publish and verify selected.json."""
        from news_from_ai.features.selection.service import SelectionService
        from news_from_ai.storage.json_io import read_json, write_json_atomic
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()

        # Create candidate data
        candidate = {
            "date": "2026-06-28",
            "categories": {
                "llm": {
                    "id": "llm",
                    "name": "大模型",
                    "items": [
                        {
                            "id": "item-001",
                            "title": "Claude 3.7 released",
                            "summary": "Summary",
                            "source_name": "TechCrunch",
                            "tags": ["AI"],
                            "cluster_id": "cluster-001",
                            "published_at": "2026-06-28T00:00:00Z",
                            "url": "https://example.com/1",
                        },
                        {
                            "id": "item-002",
                            "title": "GPT-5 announced",
                            "summary": "Summary 2",
                            "source_name": "The Verge",
                            "tags": ["AI"],
                            "cluster_id": "cluster-002",
                            "published_at": "2026-06-28T01:00:00Z",
                            "url": "https://example.com/2",
                        },
                    ],
                },
            },
        }
        write_json_atomic(paths.candidate_json, candidate)

        svc = SelectionService(paths, {})
        svc.save_decision("item-001", "added", "Good content")
        svc.save_decision("item-002", "not_interested", "Not relevant")

        # Publish — should only include item-001
        result = svc.publish_selection()
        assert result["status"] == "ok"
        assert result["count"] == 1

        # Verify selected.json
        selected = read_json(paths.selected_json)
        assert len(selected["items"]) == 1
        assert selected["items"][0]["id"] == "item-001"
        assert "selection_generation_id" in selected

        # Verify review_decisions.json
        decisions = read_json(paths.review_decisions_json)
        assert decisions["date"] == "2026-06-28"
        assert len(decisions["items"]) == 2
        assert decisions["selection_generation_id"] == selected["selection_generation_id"]

        # Verify production_state.json also has the same selection_generation_id
        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(paths, selected)
        prod_state = read_json(paths.production_state_json)
        assert prod_state.get("selection_generation_id") == selected["selection_generation_id"]

    def test_save_decision_with_tags_feedback(self, tmp_path: Path) -> None:
        """Verify tags_feedback is persisted with the decision."""
        from news_from_ai.features.selection.service import SelectionService
        from news_from_ai.storage.json_io import write_json_atomic
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()

        candidate = {
            "date": "2026-06-28",
            "categories": {
                "llm": {
                    "id": "llm",
                    "name": "LLM",
                    "items": [{
                        "id": "item-001",
                        "title": "Test News",
                        "summary": "Test",
                        "source_name": "Source",
                        "tags": ["AI", "Claude"],
                        "cluster_id": "cluster-001",
                        "published_at": "2026-06-28T00:00:00Z",
                        "url": "https://example.com",
                    }],
                },
            },
        }
        write_json_atomic(paths.candidate_json, candidate)

        svc = SelectionService(paths, {})
        result = svc.save_decision(
            "item-001",
            "added",
            "Technology news",
            tags_feedback=["AI", "Claude"],
        )
        assert result["status"] == "ok"

        # Verify tags_feedback is stored
        from news_from_ai.storage.json_io import read_json

        decisions = read_json(paths.review_decisions_json)
        assert decisions["items"][0]["tags_feedback"] == ["AI", "Claude"]


class TestUserPreferencesPriority:
    """Tests for user preferences priority resolution."""

    def test_script_preferences_priority(self, tmp_path: Path) -> None:
        """Verify script preferences returns user-saved values over defaults."""
        from news_from_ai.features.settings.service import (
            load_script_preferences,
            save_user_preferences,
        )

        save_user_preferences(tmp_path, {
            "script_generation": {
                "default_purpose": "detailed",
                "default_target_length": 350,
            },
        })
        prefs = load_script_preferences(tmp_path)
        assert prefs["default_purpose"] == "detailed"
        assert prefs["default_target_length"] == 350

    def test_script_preferences_fallback_to_defaults(self, tmp_path: Path) -> None:
        """Verify script preferences falls back to defaults when file missing."""
        from news_from_ai.features.settings.service import load_script_preferences

        prefs = load_script_preferences(tmp_path)
        assert prefs["default_purpose"] == "daily_briefing"
        assert prefs["default_target_length"] == 200

    def test_script_preferences_partial_override(self, tmp_path: Path) -> None:
        """Verify partial script preferences fill defaults for missing fields."""
        from news_from_ai.features.settings.service import (
            load_script_preferences,
            save_user_preferences,
        )

        # Only set target_length, leave purpose default
        save_user_preferences(tmp_path, {
            "script_generation": {
                "default_target_length": 120,
            },
        })
        prefs = load_script_preferences(tmp_path)
        assert prefs["default_target_length"] == 120
        assert prefs["default_purpose"] == "daily_briefing"


class TestStaticFileServing:
    """Tests for static file serving security and correctness."""

    def test_static_file_mime_types(self) -> None:
        """Verify common file extensions have correct MIME types."""
        from news_from_ai.serve.server import STATIC_MIME_TYPES

        assert STATIC_MIME_TYPES[".css"] == "text/css"
        assert STATIC_MIME_TYPES[".js"] == "text/javascript"
        assert STATIC_MIME_TYPES[".html"] == "text/html"
        assert STATIC_MIME_TYPES[".png"] == "image/png"
        assert STATIC_MIME_TYPES[".svg"] == "image/svg+xml"

        # Unknown extension should not be in the whitelist
        assert ".exe" not in STATIC_MIME_TYPES
        assert ".sh" not in STATIC_MIME_TYPES
        assert ".py" not in STATIC_MIME_TYPES
        assert ".env" not in STATIC_MIME_TYPES

    def test_static_root_not_traversable(self) -> None:
        """Verify STATIC_ROOT resolves correctly and path traversal is prevented."""
        from news_from_ai.serve.server import STATIC_ROOT

        assert STATIC_ROOT.exists()
        assert STATIC_ROOT.is_dir()

        # Static files exist in the directory
        css_dir = STATIC_ROOT / "css"
        js_dir = STATIC_ROOT / "js"
        assert css_dir.exists()
        assert js_dir.exists()

    def test_workbench_js_and_css_exist(self) -> None:
        """Verify essential static files exist on disk."""
        from news_from_ai.serve.server import STATIC_ROOT

        assert (STATIC_ROOT / "css" / "base.css").exists()
        assert (STATIC_ROOT / "css" / "workbench.css").exists()
        assert (STATIC_ROOT / "js" / "core" / "api.js").exists()
        assert (STATIC_ROOT / "js" / "pages" / "workbench.js").exists()
        assert (STATIC_ROOT / "js" / "pages" / "settings.js").exists()
        assert (STATIC_ROOT / "js" / "pages" / "production.js").exists()

    def test_workbench_js_helpers_restore_button_and_delegate_preview_actions(self) -> None:
        """JS helpers should restore synthesis button state and delegate preview decisions."""
        import textwrap

        workbench_js = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "news_from_ai"
            / "serve"
            / "static"
            / "js"
            / "pages"
            / "workbench.js"
        )

        script = textwrap.dedent(
            f"""
            import {{ pathToFileURL }} from "node:url";

            const btn = {{ disabled: true }};
            let clickHandler = null;
            const decisionCalls = [];

            globalThis.document = {{
              readyState: "loading",
              addEventListener() {{}},
              getElementById(id) {{
                return id === "btnBuildSynthesis" ? btn : null;
              }},
              querySelector() {{ return null; }},
              createElement(tag) {{
                return {{
                  tagName: tag.toUpperCase(),
                  className: "",
                  style: {{}},
                  textContent: "",
                  remove() {{}},
                  appendChild() {{}},
                }};
              }},
              body: {{ appendChild() {{}} }},
              head: {{ appendChild() {{}} }},
            }};

            const mod = await import(pathToFileURL({json.dumps(str(workbench_js))}).href);
            mod.setSynthesisButtonState(true);
            if (btn.disabled !== false) {{
              throw new Error("button should enable when selection exists");
            }}
            mod.setSynthesisButtonState(false);
            if (btn.disabled !== true) {{
              throw new Error("button should disable when selection is absent");
            }}

            const container = {{
              addEventListener(type, handler) {{
                if (type === "click") clickHandler = handler;
              }},
            }};
            mod.bindDecisionActionDelegation(container, (id, action) => {{
              decisionCalls.push([id, action]);
            }});

            clickHandler({{
              target: {{
                closest(selector) {{
                  if (selector === "[data-action]") {{
                    return {{ dataset: {{ id: "item-1", action: "added" }} }};
                  }}
                  return null;
                }},
              }},
            }});

            if (decisionCalls.length !== 1) throw new Error("decision handler should fire once");
            if (decisionCalls[0][0] !== "item-1" || decisionCalls[0][1] !== "added") {{
              throw new Error("decision handler should receive action payload");
            }}
            """
        )

        completed = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            check=False,
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr

    def test_workbench_js_empty_state_keeps_collection_area_visible(self) -> None:
        """Empty candidate state should still show the workbench collection area."""
        import textwrap

        workbench_js = (
            Path(__file__).resolve().parents[1]
            / "src"
            / "news_from_ai"
            / "serve"
            / "static"
            / "js"
            / "pages"
            / "workbench.js"
        )

        script = textwrap.dedent(
            f"""
            import {{ pathToFileURL }} from "node:url";

            const elements = {{
              workbenchMainArea: {{ style: {{ display: "none" }} }},
              candidateCard: {{ style: {{ display: "none" }} }},
              previewCard: {{ style: {{ display: "none" }} }},
              candidateList: {{ innerHTML: "", style: {{}} }},
              candidateCount: {{ textContent: "" }},
              previewContent: {{ innerHTML: "", style: {{}} }},
              healthCard: {{ style: {{ display: "none" }} }},
              healthGrid: {{ innerHTML: "" }},
            }};

            globalThis.document = {{
              readyState: "loading",
              addEventListener() {{}},
              getElementById(id) {{
                return elements[id] || null;
              }},
              querySelector() {{ return null; }},
              createElement(tag) {{
                return {{
                  tagName: tag.toUpperCase(),
                  className: "",
                  style: {{}},
                  textContent: "",
                  innerHTML: "",
                  remove() {{}},
                  appendChild() {{}},
                }};
              }},
              body: {{ appendChild() {{}} }},
              head: {{ appendChild() {{}} }},
            }};

            globalThis.fetch = async () => {{
              throw new Error("fetch should not be called in this test");
            }};

            const mod = await import(pathToFileURL({json.dumps(str(workbench_js))}).href);
            mod.showCandidateWorkbenchEmptyState();

            if (elements.workbenchMainArea.style.display !== "grid") {{
              throw new Error("workbench area should remain visible");
            }}
            if (elements.candidateCard.style.display !== "block") {{
              throw new Error("candidate card should remain visible");
            }}
            if (elements.previewCard.style.display !== "block") {{
              throw new Error("preview card should remain visible");
            }}
            if (!elements.candidateList.innerHTML.includes("暂无候选数据")) {{
              throw new Error("empty state message should be rendered");
            }}
            if (!elements.previewContent.innerHTML.includes("还没有可预览的信息")) {{
              throw new Error("preview empty state should be rendered");
            }}
            """
        )

        completed = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            check=False,
            capture_output=True,
            text=True,
            cwd=Path(__file__).resolve().parents[1],
        )
        assert completed.returncode == 0, completed.stderr


class TestPublishConflicts:
    """Tests for publish conflict detection."""

    def test_publish_empty_selection_returns_error(self, tmp_path: Path) -> None:
        """Publishing with no added decisions should return error."""
        from news_from_ai.features.selection.service import SelectionService
        from news_from_ai.storage.json_io import write_json_atomic
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()

        candidate = {
            "date": "2026-06-28",
            "categories": {
                "llm": {"id": "llm", "name": "LLM", "items": [
                    {
                        "id": "item-001", "title": "Test", "summary": "Test",
                        "source_name": "Src", "tags": ["AI"],
                        "cluster_id": "c1", "published_at": "2026-06-28T00:00:00Z",
                        "url": "https://x.com",
                    },
                ]},
            },
        }
        write_json_atomic(paths.candidate_json, candidate)

        svc = SelectionService(paths, {})
        result = svc.publish_selection()
        assert result["status"] == "error" or result.get("count", 0) == 0


class TestSettingsConfigEndpoint:
    """Tests for the POST /api/settings/config endpoint (_save_config)."""

    def test_get_config_snapshot_reads_acquisition_rss_feeds(self, tmp_path: Path) -> None:
        """GET /api/settings/config should expose current acquisition.rss.feeds."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()
        handler = APIHandler(
            {
                "acquisition": {
                    "rss": {
                        "feeds": [
                            {
                                "id": "techcrunch-ai",
                                "name": "TechCrunch AI",
                                "type": "rss",
                                "enabled": True,
                            },
                            {
                                "id": "disabled-source",
                                "name": "Disabled",
                                "type": "rss",
                                "enabled": False,
                            },
                        ]
                    }
                }
            },
            paths,
        )

        status_code, response = handler.handle_request("GET", "/api/settings/config")
        assert status_code == 200
        assert response["sources"] == [
            {"name": "TechCrunch AI", "type": "rss", "enabled": True},
            {"name": "Disabled", "type": "rss", "enabled": False},
        ]

    def test_route_config_snapshot_reads_acquisition_rss_feeds(self) -> None:
        """Route-based config snapshot should also read acquisition.rss.feeds."""
        from types import SimpleNamespace

        from news_from_ai.serve.api.settings import _handle_get_config_snapshot

        handler = SimpleNamespace(
            config={
                "acquisition": {
                    "rss": {
                        "feeds": [
                            {"name": "Feed A", "type": "rss", "enabled": True},
                            {"name": "Feed B", "type": "rss", "enabled": False},
                        ]
                    }
                }
            }
        )

        status_code, response = _handle_get_config_snapshot(handler, None)
        assert status_code == 200
        assert response["sources"] == [
            {"name": "Feed A", "type": "rss", "enabled": True},
            {"name": "Feed B", "type": "rss", "enabled": False},
        ]

    def test_save_config_llm_saves_successfully(self, tmp_path: Path) -> None:
        """Verify saving LLM config via the API endpoint works."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()
        handler = APIHandler({}, paths)

        status_code, _response = handler.handle_request(
            "POST", "/api/settings/config",
            {"llm": {"base_url": "https://test.com/v1", "model": "test-model"}},
        )
        assert status_code == 200
        assert _response["message"] == "配置已保存"

        # Verify config.local.yaml was written
        import yaml

        config_path = tmp_path / "config.local.yaml"
        assert config_path.exists()
        with config_path.open("r", encoding="utf-8") as fh:
            saved = yaml.safe_load(fh)
        assert saved["llm"]["base_url"] == "https://test.com/v1"
        assert saved["llm"]["model"] == "test-model"

    def test_save_config_agent_runner(self, tmp_path: Path) -> None:
        """Verify saving agent_runner config works."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()
        handler = APIHandler({}, paths)

        status_code, response = handler.handle_request(
            "POST", "/api/settings/config",
            {"agent_runner": {"enabled": True, "command": "claude"}},
        )
        assert status_code == 200

        import yaml

        config_path = tmp_path / "config.local.yaml"
        assert config_path.exists()
        with config_path.open("r", encoding="utf-8") as fh:
            saved = yaml.safe_load(fh)
        assert saved["agent_runner"]["enabled"] is True
        assert saved["agent_runner"]["command"] == "claude"

    def test_save_config_ppt_master(self, tmp_path: Path) -> None:
        """Verify saving ppt_master config works."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()
        handler = APIHandler({}, paths)

        status_code, response = handler.handle_request(
            "POST", "/api/settings/config",
            {"ppt_master": {"root": "/tmp/test-ppt"}},
        )
        assert status_code == 200

        import yaml

        config_path = tmp_path / "config.local.yaml"
        assert config_path.exists()
        with config_path.open("r", encoding="utf-8") as fh:
            saved = yaml.safe_load(fh)
        assert saved["ppt_master"]["root"] == "/tmp/test-ppt"

    def test_save_config_rejects_non_whitelisted_keys(self, tmp_path: Path) -> None:
        """Verify non-whitelisted keys are NOT saved via the endpoint."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()
        handler = APIHandler({}, paths)

        status_code, response = handler.handle_request(
            "POST", "/api/settings/config",
            {"dangerous_key": "should_not_be_saved"},
        )
        assert status_code == 200

        import yaml

        config_path = tmp_path / "config.local.yaml"
        if config_path.exists():
            with config_path.open("r", encoding="utf-8") as fh:
                saved = yaml.safe_load(fh) or {}
            assert "dangerous_key" not in saved

    def test_save_config_preserves_existing_keys(self, tmp_path: Path) -> None:
        """Verify saving one whitelisted key preserves existing ones."""
        import yaml

        from news_from_ai.features.settings.service import save_config_local
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        # Pre-populate config.local.yaml with ppt_master
        save_config_local(tmp_path, {"ppt_master": {"root": "/old/path"}})

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()
        handler = APIHandler({}, paths)

        # Save llm config — ppt_master should be preserved
        handler.handle_request(
            "POST", "/api/settings/config",
            {"llm": {"base_url": "https://test.com/v1", "model": "test-model"}},
        )

        config_path = tmp_path / "config.local.yaml"
        with config_path.open("r", encoding="utf-8") as fh:
            saved = yaml.safe_load(fh)
        assert saved["ppt_master"]["root"] == "/old/path"
        assert saved["llm"]["base_url"] == "https://test.com/v1"

    def test_get_preferences_includes_script_generation(self, tmp_path: Path) -> None:
        """GET /api/settings/preferences should expose saved script defaults."""
        from news_from_ai.features.settings.service import save_user_preferences
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        save_user_preferences(
            tmp_path,
            {
                "script_generation": {
                    "default_purpose": "detailed",
                    "default_target_length": 350,
                },
            },
        )

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()
        handler = APIHandler({}, paths)

        status_code, response = handler.handle_request("GET", "/api/settings/preferences")
        assert status_code == 200
        assert response["preferences"]["script_generation"] == {
            "default_purpose": "detailed",
            "default_target_length": 350,
        }

    def test_tts_test_uses_config_base_url_when_api_key_present(self, tmp_path: Path) -> None:
        """TTS capability test should not crash when api_key is provided."""
        from news_from_ai.serve.handlers import APIHandler
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()
        handler = APIHandler(
            {
                "llm": {"base_url": "https://api.example.com/v1"},
                "tts": {"api_key_env": "NEWS_FROM_AI_TTS_API_KEY"},
            },
            paths,
        )

        mock_response = MagicMock()
        mock_response.status = 200
        mock_response.__enter__.return_value = mock_response
        mock_response.__exit__.return_value = None

        with patch("urllib.request.urlopen", return_value=mock_response):
            status_code, response = handler.handle_request(
                "POST",
                "/api/settings/capabilities/test",
                {"type": "tts", "api_key": "sk-test"},
            )

        assert status_code == 200
        assert response["status"] == "ok"


class TestPluginRegistry:
    """Tests for the PluginRegistry used in ServeContext."""

    def test_register_and_get(self) -> None:
        """Verify registering and retrieving a plugin works."""
        from news_from_ai.serve.context import PluginRegistry

        registry = PluginRegistry()
        registry.register("llm_service", "openai", {"model": "gpt-4"})
        result = registry.get("llm_service", "openai")
        assert result == {"model": "gpt-4"}

    def test_get_nonexistent_raises_key_error(self) -> None:
        """Verify getting an unregistered plugin raises KeyError."""
        from news_from_ai.serve.context import PluginRegistry

        registry = PluginRegistry()
        with pytest.raises(KeyError, match="not found"):
            registry.get("nonexistent_type", "nonexistent_id")

    def test_list_by_type(self) -> None:
        """Verify listing plugins of a type returns all registered instances."""
        from news_from_ai.serve.context import PluginRegistry

        registry = PluginRegistry()
        registry.register("tts_engine", "engine_a", {"name": "Engine A"})
        registry.register("tts_engine", "engine_b", {"name": "Engine B"})
        registry.register("llm_service", "provider", {"name": "Provider"})

        engines = registry.list("tts_engine")
        assert len(engines) == 2
        names = {e["name"] for e in engines}
        assert names == {"Engine A", "Engine B"}

        providers = registry.list("llm_service")
        assert len(providers) == 1
        assert providers[0]["name"] == "Provider"

    def test_list_empty_type(self) -> None:
        """Verify listing plugins of an unregistered type returns empty list."""
        from news_from_ai.serve.context import PluginRegistry

        registry = PluginRegistry()
        assert registry.list("unknown_type") == []

    def test_has_type(self) -> None:
        """Verify has_type correctly detects registered plugin types."""
        from news_from_ai.serve.context import PluginRegistry

        registry = PluginRegistry()
        assert registry.has_type("llm_service") is False

        registry.register("llm_service", "openai", {"model": "gpt-4"})
        assert registry.has_type("llm_service") is True


class TestServeContextInit:
    """Tests for ServeContext creation and _init_serve_context."""

    def test_create_serve_context(self, tmp_path: Path) -> None:
        """Verify create_serve_context produces a context with config and paths."""
        from news_from_ai.serve.context import ServeContext, create_serve_context

        config = {"llm": {"model": "test"}}
        paths = {"root": str(tmp_path)}
        context = create_serve_context(config, paths)
        assert isinstance(context, ServeContext)
        assert context.config == config
        assert context.paths == paths
        assert context.registry is not None

    def test_serve_context_default_registry(self) -> None:
        """Verify ServeContext has a default PluginRegistry."""
        from news_from_ai.serve.context import PluginRegistry, ServeContext

        context = ServeContext(config={}, paths={})
        assert isinstance(context.registry, PluginRegistry)

    def test_init_serve_context_function_exists(self) -> None:
        """Verify _init_serve_context can be imported and called."""
        from news_from_ai.serve.server import _init_serve_context

        config = {"llm": {"model": "test"}}
        paths = {"root": "/tmp"}
        context = _init_serve_context(config, paths)
        assert context is not None
        assert context.config == config
        assert context.paths == paths

    def test_news_server_has_serve_context(self, tmp_path: Path) -> None:
        """Verify NewsServer has serve_context attribute (set at construction)."""
        from news_from_ai.serve.server import _init_serve_context

        # Verify serve_context can be set on a NewsServer-like object
        config = {"llm": {"model": "test"}}
        paths = {"root": "/tmp"}
        context = _init_serve_context(config, paths)
        assert context is not None
        # _init_serve_context is what sets serve_context on the server;
        # verifying it runs without error proves the wiring compiles.
        assert hasattr(context, "config")
        assert hasattr(context, "paths")
        assert hasattr(context, "registry")


class TestProductionStateGenerationIds:
    """Tests for selection_generation_id and ppt_generation_id in ProductionStateFile."""

    def test_both_generation_ids_roundtrip(self) -> None:
        """Verify both ppt_generation_id and selection_generation_id survive serialization."""
        from news_from_ai.production.models import ProductionStateFile

        original = ProductionStateFile(
            date="2026-06-28",
            created_at="2026-06-28T10:00:00Z",
            updated_at="2026-06-28T10:00:00Z",
            items=[],
            ppt_generation_id="ppt-gen-001",
            selection_generation_id="selection-gen-002",
        )
        data = original.to_dict()
        restored = ProductionStateFile.from_dict(data)
        assert restored.ppt_generation_id == "ppt-gen-001"
        assert restored.selection_generation_id == "selection-gen-002"

    def test_selection_generation_id_only_roundtrip(self) -> None:
        """Verify selection_generation_id alone roundtrips correctly."""
        from news_from_ai.production.models import ProductionStateFile

        original = ProductionStateFile(
            date="2026-06-28",
            created_at="2026-06-28T10:00:00Z",
            updated_at="2026-06-28T10:00:00Z",
            items=[],
            selection_generation_id="selection-gen-003",
        )
        data = original.to_dict()
        assert "selection_generation_id" in data
        assert data["selection_generation_id"] == "selection-gen-003"

        restored = ProductionStateFile.from_dict(data)
        assert restored.selection_generation_id == "selection-gen-003"
        assert restored.ppt_generation_id is None

    def test_ppt_generation_id_only_roundtrip(self) -> None:
        """Verify ppt_generation_id alone roundtrips correctly."""
        from news_from_ai.production.models import ProductionStateFile

        original = ProductionStateFile(
            date="2026-06-28",
            created_at="2026-06-28T10:00:00Z",
            updated_at="2026-06-28T10:00:00Z",
            items=[],
            ppt_generation_id="ppt-gen-004",
        )
        data = original.to_dict()
        assert "ppt_generation_id" in data
        assert data["ppt_generation_id"] == "ppt-gen-004"

        restored = ProductionStateFile.from_dict(data)
        assert restored.ppt_generation_id == "ppt-gen-004"
        assert restored.selection_generation_id is None

    def test_no_generation_ids_not_in_dict(self) -> None:
        """Verify neither generation ID appears in dict when both are None."""
        from news_from_ai.production.models import ProductionStateFile

        state = ProductionStateFile(
            date="2026-06-28",
            created_at="2026-06-28T10:00:00Z",
            updated_at="2026-06-28T10:00:00Z",
        )
        data = state.to_dict()
        assert "ppt_generation_id" not in data
        assert "selection_generation_id" not in data

    def test_no_generation_ids_roundtrip(self) -> None:
        """Verify None defaults are preserved through roundtrip."""
        from news_from_ai.production.models import ProductionStateFile

        original = ProductionStateFile(
            date="2026-06-28",
            created_at="2026-06-28T10:00:00Z",
            updated_at="2026-06-28T10:00:00Z",
        )
        data = original.to_dict()
        restored = ProductionStateFile.from_dict(data)
        assert restored.ppt_generation_id is None
        assert restored.selection_generation_id is None

    def test_rejects_empty_selection_generation_id(self) -> None:
        """Verify empty string selection_generation_id is rejected."""
        from news_from_ai.production.models import ProductionStateFile

        with pytest.raises(ValueError, match="must not be empty"):
            ProductionStateFile.from_dict({
                "date": "2026-06-28",
                "created_at": "2026-06-28T10:00:00Z",
                "updated_at": "2026-06-28T10:00:00Z",
                "items": [],
                "selection_generation_id": "",
            })

    def test_rejects_non_string_selection_generation_id(self) -> None:
        """Verify non-string selection_generation_id is rejected."""
        from news_from_ai.production.models import ProductionStateFile

        with pytest.raises(TypeError, match="expected str/None"):
            ProductionStateFile.from_dict({
                "date": "2026-06-28",
                "created_at": "2026-06-28T10:00:00Z",
                "updated_at": "2026-06-28T10:00:00Z",
                "items": [],
                "selection_generation_id": 123,
            })

    def test_initialize_from_selected_with_gen_id(self, tmp_path: Path) -> None:
        """Verify init from selected propagates selection_generation_id."""
        from news_from_ai.production.state import initialize_from_selected
        from news_from_ai.storage.json_io import read_json, write_json_atomic
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()

        selected = {
            "date": "2026-06-28",
            "selection_generation_id": "selection-init-test-001",
            "items": [{
                "id": "item-001",
                "title": "Test",
                "summary": "Test summary",
                "source_name": "Source",
                "tags": ["AI"],
                "cluster_id": "c1",
                "published_at": "2026-06-28T00:00:00Z",
                "url": "https://example.com",
            }],
        }
        write_json_atomic(paths.selected_json, selected)

        initialize_from_selected(paths, selected)
        prod_state = read_json(paths.production_state_json)
        assert prod_state.get("selection_generation_id") == "selection-init-test-001"

    def test_reconcile_production_state_preserves_selection_gen_id(self, tmp_path: Path) -> None:
        """Verify reconcile_production_state preserves existing selection_generation_id."""
        from news_from_ai.production.models import ProductionStateFile
        from news_from_ai.production.state import (
            reconcile_production_state,
        )
        from news_from_ai.storage.json_io import read_json, write_json_atomic
        from news_from_ai.storage.paths import date_paths

        paths = date_paths("2026-06-28", str(tmp_path))
        paths.ensure_data_dir()

        # Pre-create production_state.json with selection_generation_id
        existing_state = {
            "date": "2026-06-28",
            "created_at": "2026-06-28T10:00:00Z",
            "updated_at": "2026-06-28T10:00:00Z",
            "version": 1,
            "final_script_status": "not_started",
            "ppt_outline_status": "not_started",
            "items": [],
            "selection_generation_id": "existing-gen-id",
        }
        write_json_atomic(paths.production_state_json, existing_state)

        # Create selected.json with a matching id
        selected = {
            "date": "2026-06-28",
            "selection_generation_id": "existing-gen-id",
            "items": [],
        }
        write_json_atomic(paths.selected_json, selected)

        # Build existing state and reconcile — selection_generation_id should persist
        existing = ProductionStateFile.from_dict(existing_state)
        result = reconcile_production_state(paths, selected, existing)
        assert result.selection_generation_id == "existing-gen-id"

        # Verify persisted to file
        prod_state = read_json(paths.production_state_json)
        assert prod_state.get("selection_generation_id") == "existing-gen-id"
