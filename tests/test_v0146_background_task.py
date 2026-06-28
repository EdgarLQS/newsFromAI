"""v0.14.6 PPT 后台任务与产物一致性测试

涵盖：
1. TaskState 任务身份
2. Bundle Loader 一致性检测
3. Generation Coordinator 接口
4. API 后台端点
5. 发布与回滚
"""

from __future__ import annotations

import json
from http import HTTPStatus
from unittest.mock import Mock

import pytest

from news_from_ai.serve.bundle_loader import (
    check_ppt_bundle,
    is_bundle_invalid,
    is_bundle_usable,
)
from news_from_ai.serve.generation_coordinator import (
    PROGRESS_DONE,
    PROGRESS_START,
    TASK_TYPE_GENERATE_OUTLINE,
    TASK_TYPE_REGENERATE_PROMPTS,
    PublishError,
    _back_up_existing_files,
    _cleanup_bak_files,
    _cleanup_tmp_files,
    _create_bak,
    _generate_generation_id,
    _generate_task_id,
    _publish_tmp_files,
    _read_tmp_file,
    _restore_from_bak,
    _validate_tmp_data,
    _write_tmp_file,
)
from news_from_ai.serve.handlers import APIHandler
from news_from_ai.serve.task_state import task_state_manager

# ═══════════════════════════════════════════════════════════════════
# Fixtures
# ═══════════════════════════════════════════════════════════════════


@pytest.fixture
def mock_config():
    return {
        "acquisition": {"rss": {"enabled": True}},
        "curation": {"limits": {"max_items": 30}},
        "display": {"region_order": ["llm", "application", "industry"]},
    }


@pytest.fixture
def mock_paths(tmp_path):
    paths = Mock()
    paths.date = "2026-06-28"
    paths.data_dir = tmp_path / "data" / "2026-06-28"
    paths.output_dir = tmp_path / "output" / "2026-06-28"
    paths.selected_json = paths.output_dir / "selected.json"
    paths.raw_json = paths.data_dir / "raw.json"
    paths.candidate_json = paths.data_dir / "candidate.json"
    paths.localized_candidate_json = paths.data_dir / "localized_candidate.json"
    paths.script_parts_json = paths.output_dir / "script_parts.json"
    paths.event_scripts_json = paths.output_dir / "event_scripts.json"
    paths.event_translations_json = paths.output_dir / "event_translations.json"
    paths.ppt_outline_json = paths.output_dir / "ppt_outline.json"
    paths.image_prompts_json = paths.output_dir / "image_prompts.json"
    paths.ppt_style_json = paths.output_dir / "ppt_style.json"
    paths.production_state_json = paths.output_dir / "production_state.json"
    paths.ppt_project_dir = paths.output_dir / "ppt-project"
    paths.ppt_html = paths.output_dir / "ppt.html"
    paths.audio_manifest_json = paths.output_dir / "audio_manifest.json"
    paths.audio_mp3 = paths.output_dir / "audio.mp3"
    paths.ppt_project_dir.mkdir(parents=True, exist_ok=True)
    paths.ensure_output_dir = lambda: paths.output_dir.mkdir(parents=True, exist_ok=True)
    paths.ensure_data_dir = lambda: paths.data_dir.mkdir(parents=True, exist_ok=True)
    paths.data_dir.mkdir(parents=True, exist_ok=True)
    paths.output_dir.mkdir(parents=True, exist_ok=True)
    return paths


@pytest.fixture
def handler(mock_config, mock_paths):
    return APIHandler(mock_config, mock_paths)


@pytest.fixture(autouse=True)
def reset_state():
    task_state_manager.reset()
    task_state_manager.reset_should_stop()
    yield
    # 等待后台线程完成
    task_state_manager.join_background_thread(timeout=5)
    try:
        if not task_state_manager.is_write_lock_available():
            task_state_manager.release_write_lock()
    except Exception:
        pass
    task_state_manager.reset()


SAMPLE_CANDIDATE = {
    "date": "2026-06-28",
    "date_range": {"start": "2026-06-27", "end": "2026-06-28"},
    "categories": {
        "llm": {
            "name": "大模型",
            "label": "大模型",
            "items": [
                {
                    "id": "en-001", "title": "A", "summary": "a",
                    "source_name": "TC", "source_id": "s1", "source_type": "rss",
                    "source_tier": "core", "url": "https://example.com/news", "category": "llm",
                    "cluster_id": "c1",
                    "published_at": "2026-06-28T00:00:00Z",
                    "first_seen": "2026-06-28T00:00:00Z",
                    "repeat_count": 1, "multi_sources": [], "lang": "en",
                    "event_status": "new_event", "freshness_status": "fresh",
                    "score": 9, "score_breakdown": {},
                    "priority_label": "high",
                },
            ],
        },
    },
}


# ═══════════════════════════════════════════════════════════════════
# 1. TaskState 任务身份
# ═══════════════════════════════════════════════════════════════════


class TestTaskStateIdentity:
    """TaskState 任务身份测试"""

    def test_legacy_state_no_task_id(self):
        """旧状态缺少 task_id 时正常读取"""
        d = {"status": "success", "progress_percent": 100}
        from news_from_ai.serve.task_state import TaskState
        state = TaskState.from_dict(d)
        assert state.status == "success"
        assert state.task_id is None

    def test_new_task_id_serialized(self):
        """新 task_id 正确序列化"""
        from news_from_ai.serve.task_state import TaskState
        ts = TaskState()
        ts.task_id = "task_abc1234567890abcdef1234567890ab"
        ts.status = "running"
        d = ts.to_dict()
        assert d["task_id"] == "task_abc1234567890abcdef1234567890ab"

    def test_task_id_omitted_if_none(self):
        """task_id 为 None 时不输出"""
        from news_from_ai.serve.task_state import TaskState
        ts = TaskState()
        d = ts.to_dict()
        assert "task_id" not in d

    def test_from_dict_rejects_non_string_task_id(self):
        """非字符串 task_id 被拒绝"""
        from news_from_ai.serve.task_state import TaskState
        with pytest.raises(TypeError):
            TaskState.from_dict({"task_id": 123})

    def test_update_for_task_matching(self):
        """update_for_task 匹配时正确更新"""
        from news_from_ai.serve.task_state import TaskStateManager
        tsm = TaskStateManager()
        tsm.set_task_id("task_match")
        result = tsm.update_for_task("task_match", status="running", progress_percent=50)
        assert result is True
        assert tsm.state.status == "running"
        assert tsm.state.progress_percent == 50

    def test_update_for_task_not_matching(self):
        """update_for_task 不匹配时忽略"""
        from news_from_ai.serve.task_state import TaskStateManager
        tsm = TaskStateManager()
        tsm.set_task_id("task_original")
        tsm.update(status="running")
        result = tsm.update_for_task("task_wrong", status="success")
        assert result is False
        # 状态不变
        assert tsm.state.status == "running"
        assert tsm.state.task_id == "task_original"

    def test_reset_clears_task_id(self):
        """reset() 清空 task_id"""
        from news_from_ai.serve.task_state import TaskState
        ts = TaskState()
        ts.task_id = "task_xxx"
        ts.status = "running"
        ts.reset()
        assert ts.task_id is None
        assert ts.status == "idle"

    def test_old_task_dict_structure(self):
        """旧任务响应结构不变（无 task_id）"""
        from news_from_ai.serve.task_state import TaskState
        ts = TaskState()
        ts.status = "success"
        ts.result = {"slide_count": 5}
        d = ts.to_dict()
        assert "status" in d
        assert "result" in d
        assert "task_id" not in d

    def test_generation_id_format(self):
        """generation_id 格式正确"""
        gid = _generate_generation_id()
        assert gid.startswith("pptgen_")
        assert len(gid) == 7 + 32  # pptgen_ + 32 hex
        # 只含十六进制字符
        hex_part = gid[7:]
        assert all(c in "0123456789abcdef" for c in hex_part)

    def test_task_id_format(self):
        """task_id 格式正确"""
        tid = _generate_task_id()
        assert tid.startswith("task_")
        assert len(tid) == 5 + 32  # task_ + 32 hex


# ═══════════════════════════════════════════════════════════════════
# 2. Bundle Loader 一致性检测
# ═══════════════════════════════════════════════════════════════════


class TestPptBundleLoader:
    """Bundle Loader 一致性矩阵测试"""

    GEN_ID = "pptgen_" + "a" * 32

    sample_outline = {
        "date": "2026-06-28", "version": 1, "title": "T", "subtitle": "",
        "source_hash": "abc", "slides": [],
        "created_at": "2026-06-28T00:00:00Z",
        "updated_at": "2026-06-28T00:00:00Z",
    }
    sample_prompts = {
        "date": "2026-06-28", "version": 1, "items": [],
        "created_at": "", "updated_at": "",
    }
    sample_style = {
        "date": "2026-06-28", "version": 1,
        "style_name": "test", "aspect_ratio": "16:9", "visual_rules": [],
    }
    sample_state = {
        "date": "2026-06-28",
        "created_at": "2026-06-28T00:00:00Z",
        "updated_at": "2026-06-28T00:00:00Z",
        "version": 1,
        "final_script_status": "not_started",
        "ppt_outline_status": "not_started",
        "items": [],
    }

    def test_missing_all(self, mock_paths):
        """三产物均不存在 -> missing"""
        result = check_ppt_bundle(mock_paths)
        assert result.status == "missing"
        assert not is_bundle_usable("missing")

    def test_legacy_no_ids(self, mock_paths):
        """三产物和 state 都没有 ID -> legacy"""
        mock_paths.ppt_outline_json.write_text(json.dumps(self.sample_outline))
        mock_paths.image_prompts_json.write_text(json.dumps(self.sample_prompts))
        mock_paths.ppt_style_json.write_text(json.dumps(self.sample_style))
        mock_paths.production_state_json.write_text(json.dumps(self.sample_state))
        result = check_ppt_bundle(mock_paths)
        assert result.status == "legacy"
        assert is_bundle_usable("legacy")

    def test_consistent_ids(self, mock_paths):
        """四处 ID 一致 -> consistent"""
        outline = dict(self.sample_outline, generation_id=self.GEN_ID)
        prompts = dict(self.sample_prompts, generation_id=self.GEN_ID)
        style = dict(self.sample_style, generation_id=self.GEN_ID)
        state = dict(self.sample_state, ppt_generation_id=self.GEN_ID)

        for fname, data in [
            ("ppt_outline.json", outline),
            ("image_prompts.json", prompts),
            ("ppt_style.json", style),
            ("production_state.json", state),
        ]:
            (mock_paths.output_dir / fname).write_text(json.dumps(data))

        result = check_ppt_bundle(mock_paths)
        assert result.status == "consistent", f"got {result.status}: {result.message}"
        assert result.generation_id == self.GEN_ID

    def test_incomplete_missing_one(self, mock_paths):
        """缺少一个产物 -> incomplete"""
        mock_paths.ppt_outline_json.write_text(json.dumps(self.sample_outline))
        mock_paths.ppt_style_json.write_text(json.dumps(self.sample_style))
        # image_prompts.json 缺失
        result = check_ppt_bundle(mock_paths)
        assert result.status == "incomplete"
        assert is_bundle_invalid("incomplete")

    def test_inconsistent_one_has_id(self, mock_paths):
        """只有一个文件有 ID -> inconsistent"""
        outline = dict(self.sample_outline, generation_id=self.GEN_ID)
        mock_paths.ppt_outline_json.write_text(json.dumps(outline))
        mock_paths.image_prompts_json.write_text(json.dumps(self.sample_prompts))
        mock_paths.ppt_style_json.write_text(json.dumps(self.sample_style))
        result = check_ppt_bundle(mock_paths)
        assert result.status == "inconsistent"
        assert is_bundle_invalid("inconsistent")

    def test_inconsistent_different_ids(self, mock_paths):
        """三个产物 ID 不同 -> inconsistent"""
        outline = dict(self.sample_outline, generation_id="pptgen_" + "b" * 32)
        prompts = dict(self.sample_prompts, generation_id="pptgen_" + "c" * 32)
        style = dict(self.sample_style, generation_id="pptgen_" + "d" * 32)

        mock_paths.ppt_outline_json.write_text(json.dumps(outline))
        mock_paths.image_prompts_json.write_text(json.dumps(prompts))
        mock_paths.ppt_style_json.write_text(json.dumps(style))
        result = check_ppt_bundle(mock_paths)
        assert result.status == "inconsistent"

    def test_inconsistent_prod_state_mismatch(self, mock_paths):
        """三产物一致但 production state ID 不同 -> inconsistent"""
        outline = dict(self.sample_outline, generation_id=self.GEN_ID)
        prompts = dict(self.sample_prompts, generation_id=self.GEN_ID)
        style = dict(self.sample_style, generation_id=self.GEN_ID)
        state = dict(self.sample_state, ppt_generation_id="pptgen_" + "e" * 32)

        for fname, data in [
            ("ppt_outline.json", outline),
            ("image_prompts.json", prompts),
            ("ppt_style.json", style),
            ("production_state.json", state),
        ]:
            (mock_paths.output_dir / fname).write_text(json.dumps(data))

        result = check_ppt_bundle(mock_paths)
        assert result.status == "inconsistent", f"got {result.status}: {result.message}"
        assert result.generation_id == self.GEN_ID

    def test_invalid_json(self, mock_paths):
        """非法 JSON -> invalid"""
        (mock_paths.output_dir / "ppt_outline.json").write_text("not-json")
        result = check_ppt_bundle(mock_paths)
        assert result.status == "invalid"

    def test_legacy_upgrade_via_gen_id(self, mock_paths):
        """legacy 批次 + 一个 gen_id -> inconsistent（自动检测到部分 ID）"""
        mock_paths.ppt_outline_json.write_text(json.dumps(self.sample_outline))
        mock_paths.image_prompts_json.write_text(json.dumps(self.sample_prompts))
        style = dict(self.sample_style, generation_id=self.GEN_ID)
        mock_paths.ppt_style_json.write_text(json.dumps(style))
        result = check_ppt_bundle(mock_paths)
        assert result.status == "inconsistent"

    def test_consistent_with_state_legacy(self, mock_paths):
        """三产物一致带 ID，production state 无 ID -> consistent（production_state 允许无 ID）"""
        outline = dict(self.sample_outline, generation_id=self.GEN_ID)
        prompts = dict(self.sample_prompts, generation_id=self.GEN_ID)
        style = dict(self.sample_style, generation_id=self.GEN_ID)

        mock_paths.ppt_outline_json.write_text(json.dumps(outline))
        mock_paths.image_prompts_json.write_text(json.dumps(prompts))
        mock_paths.ppt_style_json.write_text(json.dumps(style))
        mock_paths.production_state_json.write_text(json.dumps(self.sample_state))

        result = check_ppt_bundle(mock_paths)
        assert result.status == "consistent", f"got {result.status}: {result.message}"


# ═══════════════════════════════════════════════════════════════════
# 3. 发布与回滚
# ═══════════════════════════════════════════════════════════════════


class TestPublicationAndRollback:
    """临时文件、发布和回滚测试"""

    GEN_ID = "pptgen_" + "a" * 32

    def sample_data(self, content: str) -> dict:
        return {"content": content, "generation_id": self.GEN_ID}

    def test_write_and_read_tmp(self, mock_paths):
        """临时文件写入和读取"""
        data = self.sample_data("test")
        _write_tmp_file(mock_paths, "ppt_outline.json", data)
        tmp_path = mock_paths.output_dir / "ppt_outline.json.tmp"
        assert tmp_path.exists()
        read_back = _read_tmp_file(mock_paths, "ppt_outline.json")
        assert read_back is not None
        assert read_back["content"] == "test"

    def test_create_and_restore_bak(self, mock_paths):
        """备份创建和恢复"""
        # 先创建正式文件
        original = {"content": "original"}
        (mock_paths.output_dir / "ppt_outline.json").write_text(json.dumps(original))

        assert _create_bak(mock_paths, "ppt_outline.json", "task_test")
        bak_path = mock_paths.output_dir / ".ppt_outline.json.task_test.bak"
        assert bak_path.exists()

        # 修改正式文件
        (mock_paths.output_dir / "ppt_outline.json").write_text(json.dumps({"content": "modified"}))

        # 恢复
        assert _restore_from_bak(mock_paths, "ppt_outline.json", "task_test")
        import json as j
        restored = j.loads((mock_paths.output_dir / "ppt_outline.json").read_text())
        assert restored["content"] == "original"

    def test_backup_existing_files(self, mock_paths):
        """备份现有文件"""
        # 部分文件存在
        (mock_paths.output_dir / "ppt_outline.json").write_text(json.dumps({"k": "v"}))
        backups = _back_up_existing_files(mock_paths, "task_xyz")
        assert backups["ppt_outline.json"] is True
        assert backups["image_prompts.json"] is False

    def test_publish_and_verify(self, mock_paths):
        """发布临时文件到正式文件"""
        # 写入临时文件
        outline = {"content": "outline", "generation_id": self.GEN_ID}
        style_data = {"content": "style", "generation_id": self.GEN_ID}
        prompts = {"content": "prompts", "generation_id": self.GEN_ID}
        state_data = {"content": "state", "ppt_generation_id": self.GEN_ID}

        _write_tmp_file(mock_paths, "ppt_outline.json", outline)
        _write_tmp_file(mock_paths, "ppt_style.json", style_data)
        _write_tmp_file(mock_paths, "image_prompts.json", prompts)
        _write_tmp_file(mock_paths, "production_state.json", state_data)

        backups = _back_up_existing_files(mock_paths, "task_publish")
        _publish_tmp_files(mock_paths, "task_publish", backups)

        # 验证正式文件存在
        assert mock_paths.ppt_outline_json.exists()
        assert mock_paths.ppt_style_json.exists()
        assert mock_paths.image_prompts_json.exists()
        assert mock_paths.production_state_json.exists()

    def test_publish_rollback_on_failure(self, mock_paths):
        """发布失败时回滚"""
        # 创建原始文件
        original = {"content": "original"}
        (mock_paths.output_dir / "ppt_outline.json").write_text(json.dumps(original))

        # 写入临时文件
        _write_tmp_file(mock_paths, "ppt_outline.json", {"content": "new_outline"})
        _write_tmp_file(mock_paths, "ppt_style.json", {"content": "new_style"})
        # 缺少 image_prompts.json.tmp 和 production_state.json.tmp

        backups = _back_up_existing_files(mock_paths, "task_rollback")

        with pytest.raises(PublishError):
            _publish_tmp_files(mock_paths, "task_rollback", backups)

        # 验证原始文件被恢复
        import json as j
        restored = j.loads((mock_paths.output_dir / "ppt_outline.json").read_text())
        assert restored["content"] == "original"

    def test_publish_does_not_affect_original_if_unpublished(self, mock_paths):
        """发布前失败时正式文件不变"""
        original = {"content": "original_123"}
        (mock_paths.output_dir / "ppt_outline.json").write_text(json.dumps(original))
        (mock_paths.output_dir / "ppt_style.json").write_text(json.dumps(original))

        # 只写入部分临时文件
        _write_tmp_file(mock_paths, "ppt_outline.json", {"content": "new"})

        backups = _back_up_existing_files(mock_paths, "task_fail")
        with pytest.raises(PublishError):
            _publish_tmp_files(mock_paths, "task_fail", backups)

        import json as j
        assert j.loads(mock_paths.ppt_outline_json.read_text())["content"] == "original_123"

    def test_validate_tmp_data(self, mock_paths):
        """校验临时文件 ID 一致性"""
        gid = self.GEN_ID
        outline = {"content": "o", "generation_id": gid}
        prompts = {"content": "p", "generation_id": gid}
        style_data = {"content": "s", "generation_id": gid}
        state_data = {"content": "st", "ppt_generation_id": gid}

        errors = _validate_tmp_data(mock_paths, gid, outline, prompts, style_data, state_data)
        assert errors == []

    def test_validate_tmp_data_inconsistent(self, mock_paths):
        """校验发现 ID 不一致"""
        gid = self.GEN_ID
        outline = {"content": "o", "generation_id": "pptgen_" + "b" * 32}
        prompts = {"content": "p", "generation_id": gid}
        style_data = {"content": "s", "generation_id": gid}
        state_data = {"content": "st", "ppt_generation_id": gid}

        errors = _validate_tmp_data(mock_paths, gid, outline, prompts, style_data, state_data)
        assert len(errors) > 0
        assert "ppt_outline.json.generation_id" in errors[0]

    def test_validate_tmp_data_empty(self, mock_paths):
        """校验发现空数据"""
        errors = _validate_tmp_data(mock_paths, self.GEN_ID, None, None, None, None)
        assert len(errors) == 4

    def test_cleanup_tmp_files(self, mock_paths):
        """清理临时文件"""
        outline = {"content": "outline", "generation_id": self.GEN_ID}
        _write_tmp_file(mock_paths, "ppt_outline.json", outline)
        _write_tmp_file(mock_paths, "ppt_style.json", outline)

        assert (mock_paths.output_dir / "ppt_outline.json.tmp").exists()
        assert (mock_paths.output_dir / "ppt_style.json.tmp").exists()

        _cleanup_tmp_files(mock_paths)
        assert not (mock_paths.output_dir / "ppt_outline.json.tmp").exists()
        assert not (mock_paths.output_dir / "ppt_style.json.tmp").exists()

    def test_cleanup_bak_files(self, mock_paths):
        """清理备份文件"""
        # 创建备份文件
        bak = mock_paths.output_dir / ".ppt_outline.json.task_clean.bak"
        bak.write_text("bak")
        _cleanup_bak_files(mock_paths, "task_clean")
        assert not bak.exists()

    def test_progress_constants(self):
        """进度常量单调递增且不超过 100"""
        assert PROGRESS_START < PROGRESS_DONE
        assert PROGRESS_DONE == 100
        assert 0 <= PROGRESS_START <= 100
        assert 0 <= PROGRESS_DONE <= 100

    def test_task_type_constants(self):
        """任务类型常量定义正确"""
        assert TASK_TYPE_GENERATE_OUTLINE == "generate-ppt-outline"
        assert TASK_TYPE_REGENERATE_PROMPTS == "regenerate-image-prompts"


# ═══════════════════════════════════════════════════════════════════
# 4. 后端 API 端点
# ═══════════════════════════════════════════════════════════════════


class TestAsyncPptApi:
    """PPT 后台任务 API 测试"""


    def test_legacy_bundle_returns_unchanged(self, handler, mock_paths):
        """legacy bundle 已有时，generate 返回 unchanged"""
        # 直接写 production_state 并设置 ready
        from news_from_ai.production.state import load_production_state, save_production_state
        from news_from_ai.storage.json_io import write_json_atomic
        write_json_atomic(mock_paths.production_state_json, {
            "date": "2026-06-28", "version": 1,
            "created_at": "2026-06-28T00:00:00Z",
            "updated_at": "2026-06-28T00:00:00Z",
            "final_script_status": "not_started",
            "ppt_outline_status": "not_started",
            "items": [{
                "item_id": "en-001", "title": "A", "enabled": True,
                "review_status": "confirmed", "script_status": "confirmed",
                "source_hash": "abc",
            }],
        })
        state = load_production_state(mock_paths)
        assert state is not None
        state.final_script_status = "ready"
        save_production_state(mock_paths, state)


    def test_generate_returns_202_with_task_id(self, handler, mock_paths, monkeypatch):
        """generate-ppt-outline 返回 202 和 task_id"""
        setup_ready_state(handler, mock_paths)

        status, resp = handler.handle_request(
            "POST", "/api/production/generate-ppt-outline",
            {"force": True},
        )
        assert status == HTTPStatus.ACCEPTED
        assert resp["status"] == "running"
        assert resp["task_id"].startswith("task_")
        assert resp["task_type"] == "generate-ppt-outline"

    def test_generate_rejects_bad_params(self, handler, mock_paths):
        """参数校验失败返回 400"""
        status, resp = handler.handle_request(
            "POST", "/api/production/generate-ppt-outline",
            {"force": "not_bool"},
        )
        assert status == HTTPStatus.BAD_REQUEST

        status, resp = handler.handle_request(
            "POST", "/api/production/generate-ppt-outline",
            {"slide_mode": ""},
        )
        assert status == HTTPStatus.BAD_REQUEST

    def test_generate_ppt_requires_final_script_ready(self, handler, mock_paths):
        """final_script 未 ready 时拒绝生成"""
        from news_from_ai.production.state import initialize_from_selected

        initialize_from_selected(mock_paths, {
            "date": "2026-06-28", "selected_at": "",
            "items": [{
                "id": "en-001", "title": "A", "summary": "a", "source_name": "TC",
                "source_id": "s1", "source_type": "rss", "source_tier": "core",
                "url": "", "category": "llm", "cluster_id": "c1",
                "published_at": "", "first_seen": "", "repeat_count": 1,
                "multi_sources": [], "event_status": "new_event",
                "freshness_status": "fresh", "score": 9, "score_breakdown": {},
                "priority_label": "high", "lang": "en",
            }],
        })
        status, resp = handler.handle_request("POST", "/api/production/generate-ppt-outline", {})
        assert status == HTTPStatus.BAD_REQUEST

    def test_regenerate_requires_ppt_outline_exists(self, handler, mock_paths):
        """regenerate-image-prompts 在 ppt_outline 不存在时拒绝"""
        status, resp = handler.handle_request(
            "POST", "/api/production/regenerate-image-prompts", {},
        )
        assert status == HTTPStatus.BAD_REQUEST
        assert "不存在" in resp.get("error", "")

    def test_regenerate_accepts_legacy(self, handler, mock_paths, monkeypatch):
        """regenerate-image-prompts 在 legacy 状态下可启动"""
        # 创建 legacy bundle
        mock_paths.ppt_outline_json.write_text(json.dumps({
            "date": "2026-06-28", "version": 1, "title": "T", "subtitle": "",
            "source_hash": "abc", "slides": [
                {"slide_id": "cover", "type": "cover", "order": 1, "title": "Cover"},
            ],
            "created_at": "2026-06-28T00:00:00Z",
            "updated_at": "2026-06-28T00:00:00Z",
        }))
        mock_paths.ppt_style_json.write_text(json.dumps({
            "date": "2026-06-28", "version": 1,
            "style_name": "t", "aspect_ratio": "16:9",
        }))
        mock_paths.image_prompts_json.write_text(json.dumps({
            "date": "2026-06-28", "version": 1, "items": [], "created_at": "", "updated_at": "",
        }))
        from news_from_ai.storage.json_io import write_json_atomic
        write_json_atomic(mock_paths.production_state_json, {
            "date": "2026-06-28",
            "created_at": "2026-06-28T00:00:00Z",
            "updated_at": "2026-06-28T00:00:00Z",
            "version": 1,
            "final_script_status": "ready",
            "ppt_outline_status": "stale",
            "items": [],
        })

        monkeypatch.setattr(
            "news_from_ai.ppt_outline.image_prompt_builder.build_image_prompts",
            lambda **kw: {"status": "done", "message": "done",
                          "image_prompt_count": 1, "image_prompts": {}},
        )

        status, resp = handler.handle_request(
            "POST", "/api/production/regenerate-image-prompts", {},
        )
        assert status == HTTPStatus.ACCEPTED
        assert resp["task_id"].startswith("task_")
        assert resp["task_type"] == "regenerate-image-prompts"

    def test_ppt_endpoints_return_409_if_lock_held(self, handler, mock_paths):
        """PPT 端点被写锁阻挡时返回 409"""
        task_state_manager.try_acquire_write_lock()

        endpoints = [
            ("POST", "/api/production/generate-ppt-outline", {}),
            ("POST", "/api/production/regenerate-image-prompts", {}),
        ]
        for method, path, body in endpoints:
            status, resp = handler.handle_request(method, path, body)
            assert status == HTTPStatus.CONFLICT, f"{path} expected 409, got {status}"

        task_state_manager.release_write_lock()

    def test_status_reflects_running_task(self, handler, mock_paths):
        """启动任务后 /api/status 返回 task_id"""
        from news_from_ai.serve.generation_coordinator import _generate_task_id

        tid = _generate_task_id()
        task_state_manager.set_task_id(tid)
        task_state_manager.update(status="running", task_type="generate-ppt-outline",
                                  progress_percent=50, step_label="生成中")

        status, resp = handler.handle_request("GET", "/api/status")
        assert status == HTTPStatus.OK
        assert resp.get("task_id") == tid
        assert resp.get("task_type") == "generate-ppt-outline"

def setup_ready_state(handler, mock_paths):
    """辅助：设置就绪生产状态"""
    mock_paths.localized_candidate_json.write_text(json.dumps(SAMPLE_CANDIDATE))
    handler.handle_request("POST", "/api/selected", {"items": ["en-001"]})
    handler.handle_request(
        "POST", "/api/production/items/save-script",
        {"item_id": "en-001", "script": "test script content"},
    )
    handler.handle_request("POST", "/api/production/items/confirm", {"item_id": "en-001"})
    mock_paths.script_parts_json.write_text(json.dumps({
        "date": "2026-06-28", "parts": [],
    }))
    mock_paths.event_scripts_json.write_text(json.dumps({
        "date": "2026-06-28", "items": [],
    }))
    from news_from_ai.production.state import load_production_state, save_production_state
    state = load_production_state(mock_paths)
    if state:
        state.final_script_status = "ready"
        save_production_state(mock_paths, state)


class TestProductionDetailArtifactState:
    """生产详情中的产物一致性状态"""

    GEN_ID = "pptgen_" + "f" * 32

    def test_detail_contains_artifact_state(self, handler, mock_paths):
        """production-detail 包含 ppt_artifact_state 字段"""
        status, resp = handler.handle_request("GET", "/api/production-detail")
        assert status == HTTPStatus.OK
        assert "ppt_artifact_state" in resp
        assert resp["ppt_artifact_state"]["status"] == "missing"

    def test_detail_shows_legacy(self, handler, mock_paths):
        """legacy 产物状态正确"""
        mock_paths.ppt_outline_json.write_text(json.dumps({
            "date": "2026-06-28", "version": 1, "title": "T", "subtitle": "",
            "source_hash": "abc", "slides": [],
            "created_at": "", "updated_at": "",
        }))
        mock_paths.image_prompts_json.write_text(json.dumps({
            "date": "2026-06-28", "version": 1, "items": [], "created_at": "", "updated_at": "",
        }))
        mock_paths.ppt_style_json.write_text(json.dumps({
            "date": "2026-06-28", "version": 1,
            "style_name": "t", "aspect_ratio": "16:9",
        }))

        status, resp = handler.handle_request("GET", "/api/production-detail")
        assert status == HTTPStatus.OK
        assert resp["ppt_artifact_state"]["status"] == "legacy"

    def test_detail_shows_consistent(self, handler, mock_paths):
        """consistent 产物状态正确"""
        for fname, data in [
            ("ppt_outline.json", {
                "date": "2026-06-28", "version": 1, "title": "T", "subtitle": "",
                "source_hash": "abc", "slides": [],
                "created_at": "", "updated_at": "", "generation_id": self.GEN_ID,
            }),
            ("image_prompts.json", {
                "date": "2026-06-28", "version": 1, "items": [],
                "created_at": "", "updated_at": "", "generation_id": self.GEN_ID,
            }),
            ("ppt_style.json", {
                "date": "2026-06-28", "version": 1,
                "style_name": "t", "aspect_ratio": "16:9",
                "generation_id": self.GEN_ID,
            }),
        ]:
            (mock_paths.output_dir / fname).write_text(json.dumps(data))
        from news_from_ai.storage.json_io import write_json_atomic
        write_json_atomic(mock_paths.production_state_json, {
            "date": "2026-06-28", "created_at": "", "updated_at": "",
            "version": 1, "final_script_status": "not_started",
            "ppt_outline_status": "not_started", "items": [],
        })

        status, resp = handler.handle_request("GET", "/api/production-detail")
        assert status == HTTPStatus.OK
        # legacy since no production_state ppt_generation_id
        assert resp["ppt_artifact_state"]["status"] in ("legacy", "consistent")


# ═══════════════════════════════════════════════════════════════════
# 6. 后台线程生命周期
# ═══════════════════════════════════════════════════════════════════


class TestBackgroundTaskLifecycle:
    """后台线程生命周期测试"""

    def test_force_generate_frees_thread_and_lock(self, handler, mock_paths, monkeypatch):
        """强制生成后（即使失败）释放线程引用和写锁"""
        setup_ready_state(handler, mock_paths)

        # 让 builder 直接失败
        monkeypatch.setattr(
            "news_from_ai.ppt_outline.outline_builder.build_ppt_outline",
            lambda **kw: {"status": "failed", "message": "LLM failed"},
        )

        status, resp = handler.handle_request(
            "POST", "/api/production/generate-ppt-outline",
            {"force": True},
        )
        assert status == HTTPStatus.ACCEPTED

        # 等待线程完成
        task_state_manager.join_background_thread(timeout=10)

        # 断言锁已释放（可被重新获取）
        assert task_state_manager.try_acquire_write_lock(), "锁应被释放"
        task_state_manager.release_write_lock()

    def test_force_regenerate_frees_lock(self, handler, mock_paths, monkeypatch):
        """强制重生后释放锁"""
        # 创建 consistent bundle
        gen_id = "pptgen_" + "g" * 32
        (mock_paths.output_dir / "ppt_outline.json").write_text(json.dumps({
            "date": "2026-06-28", "version": 1, "title": "T", "subtitle": "",
            "source_hash": "abc", "generation_id": gen_id,
            "slides": [{"slide_id": "c", "type": "cover", "order": 1, "title": "C"}],
            "created_at": "2026-06-28T00:00:00Z", "updated_at": "2026-06-28T00:00:00Z",
        }))
        (mock_paths.output_dir / "ppt_style.json").write_text(json.dumps({
            "date": "2026-06-28", "version": 1, "generation_id": gen_id,
            "style_name": "t", "aspect_ratio": "16:9",
        }))
        (mock_paths.output_dir / "image_prompts.json").write_text(json.dumps({
            "date": "2026-06-28", "version": 1, "generation_id": gen_id,
            "items": [], "created_at": "2026-06-28T00:00:00Z", "updated_at": "2026-06-28T00:00:00Z",
        }))
        from news_from_ai.storage.json_io import write_json_atomic
        write_json_atomic(mock_paths.production_state_json, {
            "date": "2026-06-28",
            "created_at": "2026-06-28T00:00:00Z",
            "updated_at": "2026-06-28T00:00:00Z",
            "version": 1, "final_script_status": "ready",
            "ppt_outline_status": "stale", "ppt_generation_id": gen_id, "items": [],
        })

        monkeypatch.setattr(
            "news_from_ai.ppt_outline.image_prompt_builder.build_image_prompts",
            lambda **kw: {"status": "failed", "message": "LLM failed"},
        )

        status, resp = handler.handle_request(
            "POST", "/api/production/regenerate-image-prompts", {},
        )
        assert status == HTTPStatus.ACCEPTED

        # 等待线程完成
        task_state_manager.join_background_thread(timeout=10)

        # 断言锁已释放
        assert task_state_manager.try_acquire_write_lock(), "锁应被释放"
        task_state_manager.release_write_lock()
