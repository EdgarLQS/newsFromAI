from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from news_from_ai.cli import main as legacy_main
from news_from_ai.features.candidates import CandidateExportError, build_candidate_export
from news_from_ai.features.validation import (
    ValidationBundleError,
    build_sample_matrix,
    prepare_validation_bundle,
    render_sample_matrix_markdown,
)
from news_from_ai.storage.json_io import write_json_atomic, write_text_atomic
from news_from_ai.storage.paths import date_paths

_NEW_COMMANDS = {"candidates", "validation"}


def main(argv: list[str] | None = None) -> int:
    """Dispatch data-foundation commands before the legacy CLI.

    Existing commands and argument behavior remain owned by ``cli.main``. New
    v0.31 commands stay isolated so the legacy parser does not need a broad
    rewrite while the ChatGPT data contract is being validated.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    command_index = _command_index(args)
    if command_index is None or args[command_index] not in _NEW_COMMANDS:
        return legacy_main(args)

    command = args[command_index]
    global_args = args[:command_index]
    command_args = args[command_index + 1:]
    root = _parse_global_root(global_args, command=command)
    if command == "candidates":
        return _run_candidates(command_args, root=root)
    return _run_validation(command_args, root=root)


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


def _parse_global_root(args: list[str], *, command: str) -> str:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--root", default=".")
    parser.add_argument("--config", default="config.yaml")
    parsed, unknown = parser.parse_known_args(args)
    if unknown:
        raise SystemExit(f"{command} 前存在无法识别的参数: {' '.join(unknown)}")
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
        _print_candidate_error(exc)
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


def _run_validation(args: list[str], *, root: str) -> int:
    parser = argparse.ArgumentParser(prog="news-ai validation")
    subparsers = parser.add_subparsers(dest="validation_command", required=True)

    samples_parser = subparsers.add_parser(
        "samples",
        help="从历史候选数据推荐五类 ChatGPT 验收日期",
    )
    samples_parser.add_argument(
        "--format",
        choices=["json", "markdown"],
        default="json",
    )
    samples_parser.add_argument("--output", default=None, help="输出文件；不传则写到标准输出")

    prepare_parser = subparsers.add_parser(
        "prepare",
        help="生成五类历史样本的候选 JSON、矩阵和验收清单",
    )
    prepare_parser.add_argument("--output-dir", required=True, help="新的验收包输出目录")
    parsed = parser.parse_args(args)

    if parsed.validation_command == "prepare":
        try:
            result = prepare_validation_bundle(root, parsed.output_dir)
        except CandidateExportError as exc:
            _print_candidate_error(exc)
            return 1
        except ValidationBundleError as exc:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
            return 1
        summary = {
            "outputDir": str(Path(parsed.output_dir)),
            "files": list(result.written_files),
            "sampleCount": len(result.manifest["samples"]),
        }
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0

    matrix = build_sample_matrix(root)
    if parsed.format == "markdown":
        content = render_sample_matrix_markdown(matrix)
        if parsed.output:
            output_path = Path(parsed.output)
            write_text_atomic(output_path, content)
            print(str(output_path))
        else:
            print(content, end="")
        return 0

    payload = matrix.to_dict()
    if parsed.output:
        output_path = Path(parsed.output)
        write_json_atomic(output_path, payload)
        print(str(output_path))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


def _print_candidate_error(exc: CandidateExportError) -> None:
    print(
        json.dumps(
            {"error": "候选导出失败", "issues": exc.issues},
            ensure_ascii=False,
            indent=2,
        ),
        file=sys.stderr,
    )
