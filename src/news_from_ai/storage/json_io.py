from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def read_json(path: str | Path) -> Any:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: str | Path, data: Any) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def write_text_atomic(path: str | Path, content: str) -> None:
    """原子写入文本文件。"""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_path_str = tempfile.mkstemp(
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_path_str)

    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())

        os.replace(tmp_path, target)
    except BaseException:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def write_json_atomic(path: str | Path, data: Any) -> None:
    """原子写入 JSON 文件

    通过临时文件 + os.replace 实现原子写入，避免进程崩溃导致文件截断。

    实现原理：
    1. 在目标文件同目录创建临时文件
    2. 写入 JSON 内容到临时文件
    3. flush + fsync 后调用 os.replace 原子替换原文件

    优点：
    - 同目录的 replace 在绝大多数文件系统上具备原子性
    - 进程崩溃时，原文件不会被截断（最坏情况是临时文件残留）

    注意：
    - os.replace 在同文件系统内是原子的
    - 跨文件系统时可能退化为非原子操作
    - fsync 在某些网络文件系统（NFS、SMB）上可能无效

    Args:
        path: 目标文件路径
        data: 要写入的数据
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    # 在同目录创建临时文件
    tmp_path = None
    fd, tmp_path_str = tempfile.mkstemp(
        dir=target.parent,
        prefix=f".{target.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_path_str)

    try:
        # 写入 JSON 内容（os.fdopen 会接管 fd 的生命周期）
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
        # fd 在 with 块结束时自动关闭

        # 原子替换原文件
        os.replace(tmp_path, target)
        # 替换成功后，tmp_path 指向的文件已被移动到 target 位置
        # 不需要清理
    except BaseException:
        # 写入或替换失败，清理临时文件
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
