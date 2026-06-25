"""Tests for ppt/ppt_master.py — path resolution and status checking.

v0.8: Tests the ppt_master.root path resolution priority and
ppt-master status checking logic.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from news_from_ai.ppt.ppt_master import (
    STATUS_MISSING_PPT_MASTER,
    STATUS_MISSING_PROJECT,
    STATUS_PPTX_READY,
    STATUS_READY_FOR_GENERATION,
    check_ppt_master_status,
    get_project_path,
    resolve_ppt_master_root,
    status_display_name,
)


class TestResolvePptMasterRoot:
    """Tests for resolve_ppt_master_root() — path resolution priority."""

    def test_env_var_takes_priority(self, tmp_path: Path) -> None:
        """Environment variable should take priority over config."""
        env_path = tmp_path / "env-ppt-master"
        env_path.mkdir(parents=True, exist_ok=True)

        config = {
            "ppt_master": {"root": str(tmp_path / "config-ppt-master")},
        }
        os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"] = str(env_path)
        try:
            resolved, exists, warning = resolve_ppt_master_root(config)
            assert resolved == env_path.resolve()
            assert exists is True
            assert warning is None
        finally:
            del os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"]

    def test_config_takes_priority_over_default(self, tmp_path: Path) -> None:
        """Config root should be used when no env var is set."""
        config_path = tmp_path / "config-ppt-master"
        config_path.mkdir(parents=True, exist_ok=True)

        config = {"ppt_master": {"root": str(config_path)}}
        resolved, exists, warning = resolve_ppt_master_root(config)
        assert resolved == config_path.resolve()
        assert exists is True
        assert warning is None

    def test_env_var_nonexistent_path(self, tmp_path: Path) -> None:
        """Non-existent env var path should still resolve, but exists=False."""
        config = {}
        os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"] = str(tmp_path / "nonexistent")
        try:
            resolved, exists, warning = resolve_ppt_master_root(config)
            assert exists is False
            assert warning is None
        finally:
            del os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"]

    def test_config_with_trailing_space(self, tmp_path: Path) -> None:
        """Trailing space in path should NOT be stripped, but warning issued."""
        # Create a dir whose name ends with a space (valid on macOS/Unix)
        trailing_dir = tmp_path / "ppt-master "
        trailing_dir.mkdir(parents=True, exist_ok=True)

        config = {"ppt_master": {"root": str(trailing_dir)}}
        resolved, exists, warning = resolve_ppt_master_root(config)
        # The resolved path should have the trailing space
        assert str(resolved).endswith(" ")
        assert exists is True
        assert warning is not None
        assert "尾随空格" in warning

    def test_config_nonexistent_falls_to_default_probe(self, tmp_path: Path) -> None:
        """Config path that doesn't exist should fall through to default probe (P2 fix)."""
        # Set up config with a non-existent path
        config = {"ppt_master": {"root": str(tmp_path / "nonexistent")}}
        # Provide probe paths — one of which exists
        probe_existing = tmp_path / "probe-ppt-master"
        probe_existing.mkdir(parents=True, exist_ok=True)

        # Isolate from any env-var override that might be set in the environment
        saved_env = os.environ.pop("NEWS_FROM_AI_PPT_MASTER_ROOT", None)
        try:
            resolved, exists, warning = resolve_ppt_master_root(
                config, _default_probe_paths=[str(probe_existing)]
            )
        finally:
            if saved_env is not None:
                os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"] = saved_env

        # Should find the probe path, not the config path
        assert resolved == probe_existing.resolve()
        assert exists is True
        assert warning is None

    def test_no_env_no_config_no_default(self) -> None:
        """When no source is configured and no default path exists, raise FileNotFoundError."""
        config = {}
        saved_env = os.environ.pop("NEWS_FROM_AI_PPT_MASTER_ROOT", None)
        try:
            with pytest.raises(FileNotFoundError, match="ppt-master 根目录未找到"):
                resolve_ppt_master_root(config, _default_probe_paths=[])
        finally:
            if saved_env is not None:
                os.environ["NEWS_FROM_AI_PPT_MASTER_ROOT"] = saved_env


class TestCheckPptMasterStatus:
    """Tests for check_ppt_master_status()."""

    def test_missing_ppt_master_root(self, tmp_path: Path) -> None:
        """When ppt-master root doesn't exist, return missing_ppt_master."""
        root = tmp_path / "not-exists"
        project = root / "projects" / "ai_news_daily_ppt169_20260624"
        status, latest_pptx = check_ppt_master_status(root, project)
        assert status == STATUS_MISSING_PPT_MASTER
        assert latest_pptx is None

    def test_missing_skill_md(self, tmp_path: Path) -> None:
        """When SKILL.md is missing, return missing_ppt_master."""
        root = tmp_path / "ppt-master"
        root.mkdir(parents=True, exist_ok=True)
        project = root / "projects" / "ai_news_daily_ppt169_20260624"
        status, _latest = check_ppt_master_status(root, project)
        assert status == STATUS_MISSING_PPT_MASTER

    def test_missing_project(self, tmp_path: Path) -> None:
        """When project doesn't exist, return missing_project."""
        root = tmp_path / "ppt-master"
        (root / "skills" / "ppt-master").mkdir(parents=True, exist_ok=True)
        (root / "skills" / "ppt-master" / "SKILL.md").write_text("skill", encoding="utf-8")
        project = root / "projects" / "ai_news_daily_ppt169_20260624"

        status, _latest = check_ppt_master_status(root, project)
        assert status == STATUS_MISSING_PROJECT

    def test_ready_for_generation(self, tmp_path: Path) -> None:
        """When project exists but no PPTX, return ready_for_generation."""
        root = tmp_path / "ppt-master"
        (root / "skills" / "ppt-master").mkdir(parents=True, exist_ok=True)
        (root / "skills" / "ppt-master" / "SKILL.md").write_text("skill", encoding="utf-8")
        project = root / "projects" / "ai_news_daily_ppt169_20260624"
        project.mkdir(parents=True, exist_ok=True)

        status, _latest = check_ppt_master_status(root, project)
        assert status == STATUS_READY_FOR_GENERATION

    def test_pptx_ready(self, tmp_path: Path) -> None:
        """When PPTX files exist, return pptx_ready with latest path."""
        root = tmp_path / "ppt-master"
        (root / "skills" / "ppt-master").mkdir(parents=True, exist_ok=True)
        (root / "skills" / "ppt-master" / "SKILL.md").write_text("skill", encoding="utf-8")
        project = root / "projects" / "ai_news_daily_ppt169_20260624"
        exports = project / "exports"
        exports.mkdir(parents=True, exist_ok=True)

        # Create v1 first, then v2 with explicitly different mtimes
        (exports / "output_v1.pptx").write_text("pptx1", encoding="utf-8")
        (exports / "output_v2.pptx").write_text("pptx2", encoding="utf-8")
        # Ensure v2 has a higher mtime than v1
        v2_mtime = time.time() + 10
        os.utime(str(exports / "output_v2.pptx"), (v2_mtime, v2_mtime))

        status, latest_pptx = check_ppt_master_status(root, project)
        assert status == STATUS_PPTX_READY
        assert latest_pptx is not None
        assert latest_pptx.endswith("output_v2.pptx")

    def test_pptx_ready_single(self, tmp_path: Path) -> None:
        """Single PPTX file is detected correctly."""
        root = tmp_path / "ppt-master"
        (root / "skills" / "ppt-master").mkdir(parents=True, exist_ok=True)
        (root / "skills" / "ppt-master" / "SKILL.md").write_text("skill", encoding="utf-8")
        project = root / "projects" / "ai_news_daily_ppt169_20260624"
        exports = project / "exports"
        exports.mkdir(parents=True, exist_ok=True)

        (exports / "output.pptx").write_text("pptx", encoding="utf-8")

        status, latest_pptx = check_ppt_master_status(root, project)
        assert status == STATUS_PPTX_READY
        assert latest_pptx is not None
        assert latest_pptx.endswith("output.pptx")


class TestStatusDisplayName:
    """Tests for status_display_name()."""

    def test_all_statuses_have_labels(self) -> None:
        """All status values should have a Chinese label."""
        for status in [STATUS_MISSING_PROJECT, STATUS_MISSING_PPT_MASTER,
                       STATUS_READY_FOR_GENERATION, STATUS_PPTX_READY]:
            label = status_display_name(status)
            assert label
            assert not label.startswith("STATUS_")


class TestGetProjectPath:
    """Tests for get_project_path()."""

    def test_project_path_format(self, tmp_path: Path) -> None:
        """Project path should follow naming convention."""
        root = tmp_path / "ppt-master"
        project = get_project_path(root, "2026-06-24")
        assert project.name == "ai_news_daily_ppt169_20260624"
        assert project.parent == root / "projects"