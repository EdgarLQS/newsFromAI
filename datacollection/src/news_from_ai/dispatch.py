from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from news_from_ai.cli import main as legacy_main
from news_from_ai.features.candidates import CandidateExportError, build_candidate_export
from news_from_ai.storage.json_io import write_json_atomic
from news_from_ai.storage.paths import date_paths


def main(argv: list[str] | None = None) -> int:
    """Dispatch new data-foundation commands before the legacy CLI.

    Existing commands and argument behavior remain owned by ``cli.main``.
    This wrapper keeps the first v0.31 command isolated so the legacy parser
    does not need a broad rewrite during the contract-validation phase.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    command_index = _command_index(args)
    if command_index is None or args[command_index] != "candidates":
        return legacy_main(args)

    global_args = args[:command_index]
    candidate_args = args[command_index + 1:]
    root = _parse_global_root(global_args)
    return _run_candidates(candidate_args, root=root)


def _command_index(args: list[str]) -> int | None:
    """Return the first command token after known global options."""
    index = 0
    while index < len(args):
        token = args[index]
        if token in {"--root", "--config"}:
            index += 2
            continue
        if token.startswith("--root=") or token.startswith("--config="):
            index += 1
            continue
        return index
    return None


def _parse_global_root(args: list[str]) -> str:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--root", default=".")
    parser.add_argument("--config", default="config.yaml")
    parsed, unknown = parser.parse_known_args(args)
    if unknown:
        raise SystemExit(f"candidates 前存在无法识别的参数: {' '.join(unknown)}")
    return str(parsed.root)


def _run_candidates(args: list[str], *, root: str) -> int:
    parser = argparse.ArgumentParser(prog="news-ai candidates")
    subparsers = parser.add_subparsers(dest="candidates_command", required=True)
    export_parser = subparsers.add_parser("export", help="导出 ChatGPT 候选新闻 JSON")
    export_parser.add_argument("--date", required=True, help="日期，格式 YYYY-MM-DD")
    export_parser.add_argument("--format", choices=["json"], default="json")
    export_parser.add_argument("--output", default=None, help="输出文件；不传则写到标准输出")
    parsed = parser.parse_args(args)

    if parsed.candidates_command != "export":
        parser.error("未知 candidates 子命令")

    try:
        result = build_candidate_export(date_paths(parsed.date, root))
    except CandidateExportError as exc:
        print(
            json.dumps(
                {"error": "候选导出失败", "issues": exc.issues},
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 1

    for warning in result.warnings:
        print(f"警告: {warning}", file=sys.stderr)

    if parsed.output:
        output_path = Path(parsed.output)
        write_json_atomic(output_path, result.payload)
        print(str(output_path))
    else:
        print(json.dumps(result.payload, ensure_ascii=False, indent=2))
    return 0
