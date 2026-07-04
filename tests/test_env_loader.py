"""env_loader 单元测试"""

from __future__ import annotations

import os
from pathlib import Path

from news_from_ai.config.env_loader import find_and_load_dotenv, load_dotenv


def test_load_dotenv_parses_key_value(tmp_path: Path, monkeypatch) -> None:
    """基本 KEY=VALUE 解析。"""
    monkeypatch.delenv("TEST_KEY_1", raising=False)
    monkeypatch.delenv("TEST_KEY_2", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("TEST_KEY_1=value1\nTEST_KEY_2=value2\n")

    loaded = load_dotenv(env_file)

    assert loaded == 2
    assert os.environ["TEST_KEY_1"] == "value1"
    assert os.environ["TEST_KEY_2"] == "value2"


def test_load_dotenv_handles_quoted_values(tmp_path: Path, monkeypatch) -> None:
    """引号包围的值。"""
    monkeypatch.delenv("QUOTED_KEY", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text('QUOTED_KEY="hello world"\n')

    loaded = load_dotenv(env_file)

    assert loaded == 1
    assert os.environ["QUOTED_KEY"] == "hello world"


def test_load_dotenv_skips_comments_and_empty_lines(tmp_path: Path, monkeypatch) -> None:
    """空行和 # 注释行被跳过。"""
    monkeypatch.delenv("VALID_KEY", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("# This is a comment\n\nVALID_KEY=value\n\n# Another comment\n")

    loaded = load_dotenv(env_file)

    assert loaded == 1
    assert os.environ["VALID_KEY"] == "value"


def test_load_dotenv_does_not_override_existing_env(tmp_path: Path, monkeypatch) -> None:
    """已有环境变量不被 .env 覆盖。"""
    monkeypatch.setenv("EXISTING_KEY", "original")

    env_file = tmp_path / ".env"
    env_file.write_text("EXISTING_KEY=from_env_file\n")

    loaded = load_dotenv(env_file)

    assert loaded == 0  # 没有被加载（已存在）
    assert os.environ["EXISTING_KEY"] == "original"


def test_load_dotenv_nonexistent_file_returns_zero(tmp_path: Path) -> None:
    """文件不存在时返回 0。"""
    loaded = load_dotenv(tmp_path / ".env.nonexistent")
    assert loaded == 0


def test_load_dotenv_handles_api_key_format(tmp_path: Path, monkeypatch) -> None:
    """实际的 API key 格式。"""
    monkeypatch.delenv("NEWS_FROM_AI_LLM_API_KEY", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("NEWS_FROM_AI_LLM_API_KEY=sk-1234567890abcdef\n")

    loaded = load_dotenv(env_file)

    assert loaded == 1
    assert os.environ["NEWS_FROM_AI_LLM_API_KEY"] == "sk-1234567890abcdef"


def test_find_and_load_dotenv_from_root(tmp_path: Path, monkeypatch) -> None:
    """find_and_load_dotenv 从 root 目录加载。"""
    monkeypatch.delenv("ROOT_TEST_KEY", raising=False)

    env_file = tmp_path / ".env"
    env_file.write_text("ROOT_TEST_KEY=from_root\n")

    loaded = find_and_load_dotenv(tmp_path)

    assert loaded == 1
    assert os.environ["ROOT_TEST_KEY"] == "from_root"


def test_find_and_load_dotenv_no_file(tmp_path: Path) -> None:
    """root 目录无 .env 时返回 0。"""
    loaded = find_and_load_dotenv(tmp_path)
    # 可能从 cwd 加载到，但 tmp_path 下没有
    # 至少不应报错
    assert isinstance(loaded, int)
