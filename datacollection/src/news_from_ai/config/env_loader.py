"""从 .env 文件加载环境变量。

简单的 KEY=VALUE 解析器，不引入 python-dotenv 依赖。
支持：
- 空行和 # 注释行被跳过
- KEY=VALUE（值可以是引号包围或裸值）
- 已有环境变量不会被覆盖（环境变量优先于 .env 文件）
"""

from __future__ import annotations

import os
import re
from pathlib import Path

_LINE_RE = re.compile(
    r"""
    ^\s*
    (?P<key>[A-Za-z_][A-Za-z0-9_]*)  # 变量名
    \s*=\s*
    (?P<value>.*?)                     # 值
    \s*$
    """,
    re.VERBOSE,
)


def _parse_value(raw: str) -> str:
    """去掉引号和转义。"""
    if not raw:
        return raw
    # 双引号包围
    if raw.startswith('"') and raw.endswith('"'):
        return raw[1:-1]
    # 单引号包围
    if raw.startswith("'") and raw.endswith("'"):
        return raw[1:-1]
    return raw


def load_dotenv(env_path: str | Path = ".env") -> int:
    """从 .env 文件加载环境变量。

    Args:
        env_path: .env 文件路径，默认当前目录的 .env

    Returns:
        成功加载的变量数量（已存在的不覆盖，不计数）
    """
    path = Path(env_path)
    if not path.exists():
        return 0

    loaded = 0
    with path.open("r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            # 跳过空行和注释
            if not line or line.startswith("#"):
                continue
            match = _LINE_RE.match(line)
            if not match:
                continue
            key = match.group("key")
            value = _parse_value(match.group("value"))
            # 已有环境变量不被覆盖（真实环境变量优先）
            if key not in os.environ:
                os.environ[key] = value
                loaded += 1
    return loaded


def find_and_load_dotenv(root: str | Path = ".") -> int:
    """在项目根目录查找 .env 文件并加载。

    搜索顺序：
    1. root/.env
    2. 当前工作目录/.env

    Returns:
        成功加载的变量数量
    """
    root_path = Path(root).resolve()
    env_file = root_path / ".env"
    if env_file.exists():
        return load_dotenv(env_file)

    # 回退到当前目录
    cwd_env = Path.cwd() / ".env"
    if cwd_env.exists():
        return load_dotenv(cwd_env)

    return 0
