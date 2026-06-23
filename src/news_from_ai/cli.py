from __future__ import annotations

import argparse
from datetime import date
from typing import Any

from news_from_ai.acquisition.rss_fetcher import collect_rss
from news_from_ai.config.loader import load_config
from news_from_ai.curation.pipeline import curate_raw_items
from news_from_ai.models.raw import RawItem
from news_from_ai.rendering.script import render_script
from news_from_ai.rendering.selection_page import render_selection_page
from news_from_ai.rendering.slides import render_slides
from news_from_ai.storage.json_io import read_json, write_json
from news_from_ai.storage.paths import date_paths


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="news-ai")
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--root", default=".", help="项目根目录")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ["collect", "curate", "render-selection", "run"]:
        sub = subparsers.add_parser(command)
        sub.add_argument("--date", default=date.today().isoformat(), help="日期，格式 YYYY-MM-DD")
    render_output_parser = subparsers.add_parser("render-output")
    render_output_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )
    render_output_parser.add_argument(
        "--selected",
        help="selected.json 路径；默认读取 output/YYYY-MM-DD/selected.json",
    )
    args = parser.parse_args(argv)

    config = load_config(args.config)
    paths = date_paths(args.date, args.root)

    if args.command == "collect":
        collect(config, paths)
    elif args.command == "curate":
        curate(config, paths)
    elif args.command == "render-selection":
        render_selection(config, paths)
    elif args.command == "render-output":
        render_output(config, paths, selected_path=args.selected)
    elif args.command == "run":
        collect(config, paths)
        curate(config, paths)
        render_selection(config, paths)
        print_next_steps(paths)
    return 0


def collect(config: dict[str, Any], paths: Any) -> None:
    paths.ensure_data_dir()
    raw_items = collect_rss(config, paths.runtime_db)
    write_json(paths.raw_json, [item.to_dict() for item in raw_items])
    print(f"采集完成: {paths.raw_json} ({len(raw_items)} 条)")


def curate(config: dict[str, Any], paths: Any) -> None:
    raw_data = read_json(paths.raw_json)
    raw_items = [RawItem.from_dict(item) for item in raw_data]
    candidate = curate_raw_items(
        config,
        raw_items,
        paths.date,
        seen_db=paths.seen_titles_db,
        clusters_db=paths.story_clusters_db,
    )
    write_json(paths.candidate_json, candidate.to_dict())
    print(f"整理完成: {paths.candidate_json} ({candidate.stats['selected_pool']} 条候选)")


def render_selection(config: dict[str, Any], paths: Any) -> None:
    candidate_data = read_json(paths.candidate_json)
    render_selection_page(candidate_data, paths.selection_html)
    print(f"筛选页已生成: {paths.selection_html}")


def render_output(
    config: dict[str, Any],
    paths: Any,
    selected_path: str | None = None,
) -> None:
    selected_data = read_json(selected_path or paths.selected_json)
    render_slides(selected_data, config, paths.ppt_html)
    render_script(selected_data, paths.script_md, paths.script_parts_json)
    print(f"播报产物已生成: {paths.output_dir}")


def print_next_steps(paths: Any) -> None:
    print("")
    print("下一步:")
    print(f"1. 打开筛选页: {paths.selection_html}")
    print("2. 勾选 3-8 条新闻并点击“导出 selected.json”")
    print(f"3. 将 selected.json 放到: {paths.selected_json}")
    print(f"4. 运行: news-ai --root {paths.root} render-output --date {paths.date}")
    print("   如果 selected.json 在下载目录，可加 --selected /path/to/selected.json")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
