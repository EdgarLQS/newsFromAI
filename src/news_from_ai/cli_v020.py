"""v0.21 command wrapper for handoff and materials tools."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from typing import Any

from news_from_ai.cli import main as legacy_main
from news_from_ai.features.materials_manifest import (
    export_materials_manifest,
    validate_materials_bundle,
)
from news_from_ai.features.materials_manifest import (
    result_to_human_text as materials_result_to_human_text,
)
from news_from_ai.features.presentation.handoff_contract import (
    result_to_human_text as handoff_result_to_human_text,
)
from news_from_ai.features.presentation.handoff_contract import (
    validate_handoff_bundle,
)
from news_from_ai.storage.paths import date_paths


def main(argv: list[str] | None = None) -> int:
    """Route v0.20+ standalone commands while preserving legacy CLI behavior."""
    args_list = list(argv) if argv is not None else sys.argv[1:]
    if _is_standalone_command(args_list):
        return _handle_standalone_command(args_list)
    return legacy_main(argv)


def _is_standalone_command(args: list[str]) -> bool:
    command_index = _first_non_option_index(args)
    return command_index is not None and args[command_index] in {"handoff", "materials"}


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


def _handle_standalone_command(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="news-ai")
    parser.add_argument("--config", default="config.yaml", help="Compatibility option")
    parser.add_argument("--root", default=".", help="Project root")
    subparsers = parser.add_subparsers(dest="command", required=True)

    _add_handoff_parser(subparsers)
    _add_materials_parser(subparsers)

    args = parser.parse_args(argv)
    if args.command == "handoff" and args.handoff_command == "validate":
        paths = date_paths(args.date, args.root)
        handoff_result = validate_handoff_bundle(paths, revision=args.revision)
        if args.json:
            print(json.dumps(handoff_result.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(handoff_result_to_human_text(handoff_result))
        return 0 if handoff_result.is_valid else 1

    if args.command == "materials":
        paths = date_paths(args.date, args.root)
        if args.materials_command == "validate":
            materials_result = validate_materials_bundle(paths, revision=args.revision)
        elif args.materials_command == "export":
            materials_result = export_materials_manifest(paths, revision=args.revision)
        else:
            return 1

        if args.json:
            print(json.dumps(materials_result.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(materials_result_to_human_text(materials_result))
        return 0 if materials_result.is_valid else 1

    return 1


def _add_handoff_parser(subparsers: Any) -> None:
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


def _add_materials_parser(subparsers: Any) -> None:
    materials_parser = subparsers.add_parser("materials")
    materials_subparsers = materials_parser.add_subparsers(
        dest="materials_command",
        required=True,
    )
    for command in ["validate", "export"]:
        command_parser = materials_subparsers.add_parser(command)
        command_parser.add_argument(
            "--date",
            default=date.today().isoformat(),
            help="Date in YYYY-MM-DD format",
        )
        command_parser.add_argument(
            "--revision",
            type=int,
            default=None,
            help="Materials revision",
        )
        command_parser.add_argument("--json", action="store_true", help="Print JSON output")
