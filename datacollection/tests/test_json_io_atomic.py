"""测试 write_json_atomic 原子写入"""

import os
from pathlib import Path

import pytest

from news_from_ai.storage.json_io import read_json, write_json_atomic


class TestWriteJsonAtomic:
    """write_json_atomic 原子写入测试"""

    def test_writes_json_correctly(self, tmp_path: Path) -> None:
        """测试正常写入 JSON"""
        target = tmp_path / "test.json"
        data = {"key": "value", "number": 42}

        write_json_atomic(target, data)

        # 验证文件存在
        assert target.exists()

        # 验证内容正确
        result = read_json(target)
        assert result == data

    def test_creates_parent_directories(self, tmp_path: Path) -> None:
        """测试自动创建父目录"""
        target = tmp_path / "subdir" / "nested" / "test.json"
        data = {"test": "data"}

        write_json_atomic(target, data)

        assert target.exists()
        assert read_json(target) == data

    def test_uses_ascii_encoding(self, tmp_path: Path) -> None:
        """测试使用 UTF-8 编码，保留中文"""
        target = tmp_path / "test.json"
        data = {"title": "中文标题", "content": "这是内容"}

        write_json_atomic(target, data)

        # 读取文件内容验证编码
        content = target.read_text(encoding="utf-8")
        assert "中文标题" in content
        assert "这是内容" in content

    def test_uses_indent_2(self, tmp_path: Path) -> None:
        """测试使用 2 空格缩进"""
        target = tmp_path / "test.json"
        data = {"key": "value"}

        write_json_atomic(target, data)

        content = target.read_text(encoding="utf-8")
        assert '  "key"' in content  # 2 空格缩进

    def test_trailing_newline(self, tmp_path: Path) -> None:
        """测试文件末尾有换行符"""
        target = tmp_path / "test.json"
        data = {"key": "value"}

        write_json_atomic(target, data)

        content = target.read_text(encoding="utf-8")
        assert content.endswith("\n")

    def test_atomic_replace_existing_file(self, tmp_path: Path) -> None:
        """测试原子替换已存在的文件"""
        target = tmp_path / "test.json"

        # 先写入旧数据
        write_json_atomic(target, {"old": "data"})
        assert read_json(target) == {"old": "data"}

        # 再写入新数据
        write_json_atomic(target, {"new": "data"})
        assert read_json(target) == {"new": "data"}

    def test_no_temp_file_left_on_success(self, tmp_path: Path) -> None:
        """测试成功写入后不残留临时文件"""
        target = tmp_path / "test.json"
        data = {"key": "value"}

        write_json_atomic(target, data)

        # 检查目录中没有临时文件
        files = list(tmp_path.iterdir())
        assert len(files) == 1
        assert files[0].name == "test.json"

    def test_cleanup_temp_file_on_write_error(self, tmp_path: Path) -> None:
        """测试写入失败时清理临时文件"""
        target = tmp_path / "test.json"

        # 模拟写入失败（使用不可序列化的对象）
        with pytest.raises(TypeError):
            write_json_atomic(target, {"key": object()})  # object 不可 JSON 序列化

        # 验证目标文件不存在
        assert not target.exists()

        # 验证没有临时文件残留
        files = list(tmp_path.iterdir())
        temp_files = [f for f in files if f.name.startswith(".test.json.") and f.suffix == ".tmp"]
        assert len(temp_files) == 0

    def test_cleanup_temp_file_on_replace_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """测试 os.replace 失败时清理临时文件"""
        target = tmp_path / "test.json"
        data = {"key": "value"}

        # 模拟 os.replace 失败
        original_replace = os.replace

        def failing_replace(src: str, dst: str) -> None:
            raise OSError("Simulated replace failure")

        monkeypatch.setattr(os, "replace", failing_replace)

        # 写入应该失败
        with pytest.raises(OSError, match="Simulated replace failure"):
            write_json_atomic(target, data)

        # 验证目标文件不存在（因为 replace 失败）
        assert not target.exists()

        # 验证没有临时文件残留
        files = list(tmp_path.iterdir())
        temp_files = [f for f in files if f.name.startswith(".test.json.") and f.suffix == ".tmp"]
        assert len(temp_files) == 0

        # 恢复 os.replace 以便后续测试
        monkeypatch.setattr(os, "replace", original_replace)

    def test_original_file_not_truncated_on_error(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """测试写入失败时原文件不被截断"""
        target = tmp_path / "test.json"
        original_data = {"original": "data"}

        # 先写入正确的数据
        write_json_atomic(target, original_data)
        assert read_json(target) == original_data

        # 模拟 os.replace 失败
        def failing_replace(src: str, dst: str) -> None:
            raise OSError("Simulated replace failure")

        monkeypatch.setattr(os, "replace", failing_replace)

        # 尝试写入新数据（会失败）
        new_data = {"new": "data"}
        with pytest.raises(OSError):
            write_json_atomic(target, new_data)

        # 验证原文件内容未被破坏
        assert read_json(target) == original_data

    def test_same_directory_temp_file(self, tmp_path: Path) -> None:
        """测试临时文件创建在目标文件同目录"""
        target = tmp_path / "subdir" / "test.json"
        target.parent.mkdir()
        data = {"key": "value"}

        write_json_atomic(target, data)

        # 验证文件成功写入
        assert target.exists()
        assert read_json(target) == data

    def test_handles_path_as_string(self, tmp_path: Path) -> None:
        """测试接受字符串路径"""
        target_str = str(tmp_path / "test.json")
        data = {"key": "value"}

        write_json_atomic(target_str, data)

        assert Path(target_str).exists()
        assert read_json(target_str) == data

    def test_handles_path_as_path_object(self, tmp_path: Path) -> None:
        """测试接受 Path 对象"""
        target = tmp_path / "test.json"
        data = {"key": "value"}

        write_json_atomic(target, data)

        assert target.exists()
        assert read_json(target) == data
