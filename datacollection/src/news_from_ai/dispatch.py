from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from news_from_ai.config.loader import ConfigError, load_config
from news_from_ai.features.candidates import CandidateExportError
from news_from_ai.features.editorial import prepare_editorial_pack
from news_from_ai.storage.paths import date_paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="news-ai")
    parser.add_argument("--config", default="config.yaml", help="来源配置路径")
    parser.add_argument("--root", default=".", help="项目根目录")
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare = subparsers.add_parser("prepare", help="生成今日 AI 资讯编辑包")
    prepare.add_argument("--date", required=True, help="日期，格式 YYYY-MM-DD")
    prepare.add_argument(
        "--refresh",
        action="store_true",
        help="忽略当日候选缓存并重新采集",
    )
    args = parser.parse_args(argv)

    if args.command != "prepare":
        parser.error("未知命令")
    return _prepare(args.root, args.config, args.date, refresh=args.refresh)


def _prepare(
    root: str,
    config_path: str,
    business_date: str,
    *,
    refresh: bool = False,
) -> int:
    paths = date_paths(business_date, root)
    resolved_config = _resolve_config(root, config_path)
    try:
        config = load_config(resolved_config)
    except ConfigError as exc:
        message = str(exc).replace(str(resolved_config), resolved_config.name)
        error = f"{message}。请检查 --config 指向的 YAML 文件后重试。"
        print(json.dumps({"error": error}, ensure_ascii=False), file=sys.stderr)
        return 1
    try:
        result = prepare_editorial_pack(paths, config, refresh=refresh)
    except (CandidateExportError, ValueError) as exc:
        issues = getattr(exc, "issues", None)
        payload = {"error": str(exc)}
        if issues is not None:
            payload["issues"] = issues
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    print(json.dumps({
        "outputDir": str(Path("output") / "editorial" / business_date),
        "candidateCount": result.candidate_count,
    }, ensure_ascii=False))
    return 0


def _resolve_config(root: str, config_path: str) -> Path:
    path = Path(config_path)
    if path.is_absolute() or path.is_file():
        return path
    candidate = Path(root) / "datacollection" / path
    return candidate if candidate.is_file() else path
