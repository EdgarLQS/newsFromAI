from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from news_from_ai.cli import main as legacy_main
from news_from_ai.features.candidates import CandidateExportError, build_candidate_export
from news_from_ai.features.observation import (
    build_production_observation,
    compare_candidate_replays,
    read_source_run_metrics,
    summarize_production_observations,
    validate_mcp_acceptance,
    validate_production_observation,
)
from news_from_ai.features.validation import (
    ValidationBundleError,
    build_sample_matrix,
    compare_validation_results,
    prepare_validation_bundle,
    render_sample_matrix_markdown,
    summarize_validation_bundle,
    validate_result_against_candidates,
)
from news_from_ai.storage.json_io import read_json, write_json_atomic, write_text_atomic
from news_from_ai.storage.paths import date_paths

_NEW_COMMANDS = {"candidates", "validation", "observation"}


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
    if command == "validation":
        return _run_validation(command_args, root=root)
    return _run_observation(command_args, root=root)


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

    check_parser = subparsers.add_parser(
        "check-result",
        help="校验单个结构化内容验收结果及候选引用",
    )
    check_parser.add_argument("--result", required=True, help="结构化验收结果 JSON")
    check_parser.add_argument(
        "--candidate-file",
        default=None,
        help="候选 JSON；不传时从结果 input.candidateFile 推断同目录文件",
    )
    check_parser.add_argument("--output", default=None, help="校验报告输出文件")

    summary_parser = subparsers.add_parser(
        "summarize",
        help="汇总五场景内容验收并计算阶段 1 门禁",
    )
    summary_parser.add_argument("--bundle-dir", required=True, help="验收包目录")
    summary_parser.add_argument("--output", default=None, help="汇总报告输出文件")

    compare_parser = subparsers.add_parser(
        "compare",
        help="比较同一场景的两次内容验收结果",
    )
    compare_parser.add_argument("--first", required=True, help="第一次验收结果 JSON")
    compare_parser.add_argument("--second", required=True, help="第二次验收结果 JSON")
    compare_parser.add_argument("--output", default=None, help="差异报告输出文件")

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

    if parsed.validation_command == "check-result":
        result_path = Path(parsed.result)
        result_payload, load_issue = _load_json_object(result_path, label="validation result")
        if load_issue is not None:
            report = {"valid": False, "issues": [load_issue]}
            _write_or_print_json(report, parsed.output)
            return 1
        candidate_path = _candidate_path_for_result(
            result_path,
            result_payload,
            explicit=parsed.candidate_file,
        )
        candidate_payload, candidate_issue = _load_json_object(
            candidate_path,
            label="candidate file",
        )
        issues = [candidate_issue] if candidate_issue is not None else validate_result_against_candidates(
            result_payload,
            candidate_payload,
        )
        report = {
            "valid": not issues,
            "resultFile": result_path.name,
            "candidateFile": candidate_path.name,
            "issues": issues,
        }
        _write_or_print_json(report, parsed.output)
        return 0 if not issues else 1

    if parsed.validation_command == "summarize":
        summary = summarize_validation_bundle(parsed.bundle_dir)
        _write_or_print_json(summary.payload, parsed.output)
        return 0 if summary.ready else 1

    if parsed.validation_command == "compare":
        first, first_issue = _load_json_object(Path(parsed.first), label="first result")
        second, second_issue = _load_json_object(Path(parsed.second), label="second result")
        if first_issue is not None or second_issue is not None:
            issues = [issue for issue in (first_issue, second_issue) if issue is not None]
            _write_or_print_json({"validInputs": False, "issues": issues}, parsed.output)
            return 1
        comparison = compare_validation_results(first, second)
        _write_or_print_json(comparison, parsed.output)
        input_issues = comparison["inputIssues"]
        valid_inputs = bool(comparison["sameInput"]) and not input_issues["first"] and not input_issues["second"]
        return 0 if valid_inputs else 1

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


def _run_observation(args: list[str], *, root: str) -> int:
    parser = argparse.ArgumentParser(prog="news-ai observation")
    subparsers = parser.add_subparsers(dest="observation_command", required=True)

    collect_parser = subparsers.add_parser(
        "collect",
        help="从候选、内容验收和运行状态生成只读生产观察记录",
    )
    collect_parser.add_argument("--date", required=True, help="业务日期，格式 YYYY-MM-DD")
    collect_parser.add_argument("--candidate-file", default=None, help="候选导出 JSON")
    collect_parser.add_argument("--validation-result", default=None, help="内容验收结果 JSON")
    collect_parser.add_argument("--runtime-db", default=None, help="runtime_status.db；默认使用项目路径")
    collect_parser.add_argument(
        "--outcome",
        choices=["success", "degraded", "external_failure", "product_failure"],
        default="success",
    )
    collect_parser.add_argument("--external-reason", default=None, help="外部失败的安全说明")
    collect_parser.add_argument("--warning", action="append", default=[], help="追加导出 warning")
    collect_parser.add_argument("--output", required=True, help="观察记录输出 JSON")

    replay_parser = subparsers.add_parser(
        "replay",
        help="比较两个候选导出的语义与字节稳定性",
    )
    replay_parser.add_argument("--first", required=True, help="第一次候选导出 JSON")
    replay_parser.add_argument("--second", required=True, help="第二次候选导出 JSON")
    replay_parser.add_argument("--output", default=None, help="重放比较报告")

    summary_parser = subparsers.add_parser(
        "summarize",
        help="汇总生产观察记录并计算阶段 2 观察窗口门禁",
    )
    summary_parser.add_argument(
        "--record",
        action="append",
        required=True,
        help="观察记录 JSON，可重复传入",
    )
    summary_parser.add_argument("--output", default=None, help="观察汇总报告")

    mcp_parser = subparsers.add_parser(
        "check-mcp",
        help="校验真实 ChatGPT MCP 对话验收记录",
    )
    mcp_parser.add_argument("--record", required=True, help="MCP 对话验收 JSON")
    mcp_parser.add_argument("--output", default=None, help="验收检查报告")

    parsed = parser.parse_args(args)

    if parsed.observation_command == "collect":
        candidate_payload: dict[str, Any] | None = None
        if parsed.candidate_file:
            candidate_payload, issue = _load_json_object(
                Path(parsed.candidate_file),
                label="candidate file",
            )
            if issue is not None:
                _write_or_print_json({"valid": False, "issues": [issue]}, None)
                return 1
        elif parsed.outcome != "external_failure":
            _write_or_print_json({
                "valid": False,
                "issues": [{
                    "field": "candidateFile",
                    "message": "candidate file is required unless outcome is external_failure",
                }],
            }, None)
            return 1

        validation_result: dict[str, Any] | None = None
        if parsed.validation_result:
            validation_result, issue = _load_json_object(
                Path(parsed.validation_result),
                label="validation result",
            )
            if issue is not None:
                _write_or_print_json({"valid": False, "issues": [issue]}, None)
                return 1
            if candidate_payload is None:
                _write_or_print_json({
                    "valid": False,
                    "issues": [{
                        "field": "candidateFile",
                        "message": "candidate file is required with validation result",
                    }],
                }, None)
                return 1
            result_issues = validate_result_against_candidates(
                validation_result,
                candidate_payload,
            )
            if result_issues:
                _write_or_print_json({"valid": False, "issues": result_issues}, None)
                return 1

        runtime_db = Path(parsed.runtime_db) if parsed.runtime_db else date_paths(
            parsed.date, root
        ).runtime_db
        sources, source_warnings = read_source_run_metrics(runtime_db, parsed.date)
        warnings = [*parsed.warning, *source_warnings]
        record = build_production_observation(
            parsed.date,
            candidate_payload=candidate_payload,
            validation_result=validation_result,
            sources=sources,
            warnings=warnings,
            outcome=parsed.outcome,
            external_reason=parsed.external_reason,
        )
        issues = validate_production_observation(record)
        if issues:
            _write_or_print_json({"valid": False, "issues": issues}, None)
            return 1
        write_json_atomic(Path(parsed.output), record)
        print(str(Path(parsed.output)))
        return 0

    if parsed.observation_command == "replay":
        first_path = Path(parsed.first)
        second_path = Path(parsed.second)
        first, first_issue = _load_json_object(first_path, label="first candidate export")
        second, second_issue = _load_json_object(second_path, label="second candidate export")
        if first_issue is not None or second_issue is not None:
            issues = [issue for issue in (first_issue, second_issue) if issue is not None]
            _write_or_print_json({"validInputs": False, "issues": issues}, parsed.output)
            return 1
        try:
            first_bytes = first_path.read_bytes()
            second_bytes = second_path.read_bytes()
        except OSError as exc:
            _write_or_print_json({
                "validInputs": False,
                "issues": [{
                    "field": "$",
                    "message": f"candidate bytes cannot be read: {type(exc).__name__}",
                }],
            }, parsed.output)
            return 1
        comparison = compare_candidate_replays(
            first,
            second,
            first_bytes=first_bytes,
            second_bytes=second_bytes,
        )
        _write_or_print_json(comparison, parsed.output)
        return 0 if comparison["passed"] else 1

    if parsed.observation_command == "summarize":
        records: list[dict[str, Any]] = []
        load_issues: list[dict[str, str]] = []
        for raw_path in parsed.record:
            record, issue = _load_json_object(Path(raw_path), label="observation record")
            if issue is not None:
                load_issues.append(issue)
            else:
                records.append(record)
        if load_issues:
            _write_or_print_json({"validInputs": False, "issues": load_issues}, parsed.output)
            return 1
        summary = summarize_production_observations(records)
        _write_or_print_json(summary, parsed.output)
        return 0 if summary["ready"] else 1

    record, issue = _load_json_object(Path(parsed.record), label="MCP acceptance record")
    issues = [issue] if issue is not None else validate_mcp_acceptance(record)
    report = {"valid": not issues, "issues": issues}
    _write_or_print_json(report, parsed.output)
    return 0 if not issues else 1


def _candidate_path_for_result(
    result_path: Path,
    payload: dict[str, Any],
    *,
    explicit: str | None,
) -> Path:
    if explicit:
        return Path(explicit)
    input_data = payload.get("input")
    filename = input_data.get("candidateFile") if isinstance(input_data, dict) else ""
    return result_path.parent / str(filename or "missing-candidate-file.json")


def _load_json_object(
    path: Path,
    *,
    label: str,
) -> tuple[dict[str, Any], dict[str, str] | None]:
    try:
        payload = read_json(path)
    except (OSError, ValueError) as exc:
        return {}, {
            "field": "$",
            "message": f"{label} cannot be read: {type(exc).__name__}",
        }
    if not isinstance(payload, dict):
        return {}, {"field": "$", "message": f"{label} must be an object"}
    return payload, None


def _write_or_print_json(payload: dict[str, Any], output: str | None) -> None:
    if output:
        output_path = Path(output)
        write_json_atomic(output_path, payload)
        print(str(output_path))
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2))


def _print_candidate_error(exc: CandidateExportError) -> None:
    print(
        json.dumps(
            {"error": "候选导出失败", "issues": exc.issues},
            ensure_ascii=False,
            indent=2,
        ),
        file=sys.stderr,
    )
