"""v0.20 command wrapper for read-only handoff consumer tools."""
from __future__ import annotations

import argparse
import json
from datetime import date

from news_from_ai.cli import main as legacy_main
from news_from_ai.features.presentation.handoff_contract import (
    result_to_human_text,
    validate_handoff_bundle,
)
from news_from_ai.storage.paths import date_paths


def main(argv: list[str] | None = None) -> int:
    """Route v0.20 handoff commands while preserving legacy CLI behavior."""
    args_list = list(argv) if argv is not None else None
    if args_list is None:
        import sys

        args_list = sys.argv[1:]

    if _is_handoff_command(args_list):
        return _handle_handoff(args_list)
    return legacy_main(argv)


def _is_handoff_command(args: list[str]) -> bool:
    command_index = _first_non_option_index(args)
    return command_index is not None and args[command_index] == "handoff"


def _first_non_option_index(args: list[str]) -> int | None:
    index = 0
    options_with_values = {"--config", "--root"}
    while index < len(args):
        arg = args[index]
        if arg in options_with_values:
            index += 2
            continue
        if any(arg.startswith(option + "=") for option in options_with_values):
            index += 1
            continue
        if arg.startswith("-"):
            index += 1
            continue
        return index
    return None


def _handle_handoff(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="news-ai")
    parser.add_argument(
        "--config",
        default="config.yaml",
        help="Compatibility option; handoff validate does not read config.",
    )
    parser.add_argument("--root", default=".", help="Project root")
    subparsers = parser.add_subparsers(dest="command", required=True)

    handoff_parser = subparsers.add_parser("handoff")
    handoff_subparsers = handoff_parser.add_subparsers(
        dest="handoff_command",
        required=True,
    )
    validate_parser = handoff_subparsers.add_parser("validate")
    validate_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="Date in YYYY-MM-DD format",
    )
    validate_parser.add_argument(
        "--revision",
        type=int,
        default=None,
        help="Handoff revision",
    )
    validate_parser.add_argument("--json", action="store_true", help="Print JSON output")

    args = parser.parse_args(argv)
    if args.command == "handoff" and args.handoff_command == "validate":
        paths = date_paths(args.date, args.root)
        result = validate_handoff_bundle(paths, revision=args.revision)
        if args.json:
            print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(result_to_human_text(result))
        return 0 if result.is_valid else 1
    return 1
