from __future__ import annotations

import argparse
import copy
import logging
import sys
from datetime import date
from pathlib import Path
from typing import Any

from news_from_ai.acquisition import (
    hn_fetcher,  # noqa: F401 — ensure adapter registration
    rss_fetcher,  # noqa: F401 — ensure adapter registration
)
from news_from_ai.acquisition.adapter import get_adapter, list_adapters
from news_from_ai.config.loader import load_config, schedule_daily_time
from news_from_ai.curation.auto_select import auto_select as build_auto_selection
from news_from_ai.curation.pipeline import curate_raw_items
from news_from_ai.enrichment import enrich_raw_items
from news_from_ai.localization import localize_candidate_file
from news_from_ai.models.candidate import CandidateCategory, CandidateFile, CandidateItem
from news_from_ai.models.raw import RawItem
from news_from_ai.ppt import export_ppt_project
from news_from_ai.rendering.script import render_script
from news_from_ai.rendering.selection_page import render_selection_page
from news_from_ai.rendering.slides import render_slides
from news_from_ai.scheduling import get_scheduler_backend
from news_from_ai.storage.json_io import read_json, write_json_atomic
from news_from_ai.storage.paths import date_paths

logger = logging.getLogger(__name__)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="news-ai")
    parser.add_argument("--config", default="config.yaml", help="配置文件路径")
    parser.add_argument("--root", default=".", help="项目根目录")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ["collect", "curate", "enrich", "render-selection", "run"]:
        sub = subparsers.add_parser(command)
        sub.add_argument("--date", default=date.today().isoformat(), help="日期，格式 YYYY-MM-DD")

    localize_parser = subparsers.add_parser("localize")
    localize_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )
    localize_parser.add_argument("--force", action="store_true", help="强制重新翻译所有英文条目")
    localize_parser.add_argument("--clear-cache", action="store_true", help="清除翻译缓存")
    localize_parser.add_argument("--stats", action="store_true", help="输出翻译统计信息")

    auto_select_parser = subparsers.add_parser("auto-select")
    auto_select_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )
    auto_select_parser.add_argument("--count", type=int, default=8, help="自动选择条数")

    daily_parser = subparsers.add_parser("daily")
    daily_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )
    daily_parser.add_argument(
        "--mode",
        choices=["manual", "auto"],
        default="manual",
        help="manual 生成筛选页；auto 自动生成完整日报",
    )
    daily_parser.add_argument("--count", type=int, default=8, help="auto 模式自动选择条数")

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

    render_audio_parser = subparsers.add_parser("render-audio")
    render_audio_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )
    render_audio_parser.add_argument(
        "--force",
        action="store_true",
        help="删除已有音频产物，从头生成",
    )
    render_audio_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只检查前置条件并估算时长，不调用 TTS API",
    )

    export_ppt_parser = subparsers.add_parser("export-ppt-project")
    export_ppt_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )
    export_ppt_parser.add_argument(
        "--selected",
        default=None,
        help="selected.json 路径；默认读取 output/YYYY-MM-DD/selected.json",
    )
    export_ppt_parser.add_argument(
        "--project-root",
        default=None,
        help="ppt-master/projects 路径；不传则优先使用配置路径，否则降级到 output/…/ppt-project/",
    )

    schedule_parser = subparsers.add_parser("schedule")
    schedule_subparsers = schedule_parser.add_subparsers(dest="schedule_command", required=True)
    schedule_install_parser = schedule_subparsers.add_parser("install")
    schedule_install_parser.add_argument(
        "--time",
        default=None,
        help="每日运行时间，格式 HH:MM；不传则读取 config.yaml 的 schedule.daily_time",
    )
    schedule_install_parser.add_argument(
        "--mode",
        choices=["manual", "auto"],
        default="auto",
        help="定时任务运行模式",
    )
    schedule_install_parser.add_argument(
        "--count",
        type=int,
        default=8,
        help="auto 模式自动选择条数",
    )
    schedule_subparsers.add_parser("uninstall")
    schedule_subparsers.add_parser("status")

    sources_parser = subparsers.add_parser("sources")
    sources_subparsers = sources_parser.add_subparsers(
        dest="sources_command", required=True
    )
    sources_validate_parser = sources_subparsers.add_parser("validate")
    sources_validate_parser.add_argument(
        "--url",
        default=None,
        help="验证单个 feed URL；不传则验证 config.yaml 中所有启用 RSS 源",
    )
    sources_validate_parser.add_argument(
        "--all",
        action="store_true",
        dest="sources_validate_all",
        help="验证 config.yaml 中所有启用 RSS 源（无参数时的默认行为）",
    )
    sources_validate_parser.add_argument(
        "--timeout",
        type=int,
        default=30,
        help="HTTP 请求超时（秒），默认 30",
    )

    ppt_master_parser = subparsers.add_parser("ppt-master")
    ppt_master_subparsers = ppt_master_parser.add_subparsers(
        dest="ppt_master_command", required=True
    )
    ppt_master_status_parser = ppt_master_subparsers.add_parser("status")
    ppt_master_status_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )

    # v0.26: trend command
    trend_parser = subparsers.add_parser("trend")
    trend_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )

    # v0.28: mcp command (read-only MCP server)
    subparsers.add_parser("mcp")

    # v0.29: storage migration command
    storage_parser = subparsers.add_parser("storage")
    storage_subparsers = storage_parser.add_subparsers(
        dest="storage_command", required=True
    )
    migrate_json_parser = storage_subparsers.add_parser("migrate-json")
    migrate_json_parser.add_argument(
        "--date",
        default=None,
        help="单个日期 YYYY-MM-DD；不传则扫描所有日期",
    )
    migrate_json_parser.add_argument(
        "--all-dates",
        action="store_true",
        help="导入所有日期的旧数据",
    )
    migrate_json_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="只预览，不实际写入数据库",
    )

    # v0.14.6: server status/stop commands
    server_parser = subparsers.add_parser("server")
    server_subparsers = server_parser.add_subparsers(
        dest="server_command", required=True
    )
    server_subparsers.add_parser("status")
    server_stop_parser = server_subparsers.add_parser("stop")
    server_stop_parser.add_argument(
        "--timeout",
        type=int,
        default=10,
        help="等待进程退出的超时时间（秒），默认 10",
    )

    serve_parser = subparsers.add_parser("serve")
    serve_parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="日期，格式 YYYY-MM-DD",
    )
    serve_parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="绑定地址，默认 127.0.0.1",
    )
    serve_parser.add_argument(
        "--port",
        type=int,
        default=4310,
        help="绑定端口，默认 4310",
    )

    # v0.14.6: doctor command
    subparsers.add_parser("doctor")

    args = parser.parse_args(argv)

    # v0.14.6: server status/stop commands don't require config.yaml
    # They can work even if config is broken, so user can stop the server
    if args.command == "server":
        # Only load .env, not config.yaml
        from news_from_ai.config.env_loader import find_and_load_dotenv
        find_and_load_dotenv(args.root)
        if not handle_server_command(args):
            return 1
        return 0

    # v0.5.1: 加载 .env 文件（在 config 和 API key 访问之前）
    from news_from_ai.config.env_loader import find_and_load_dotenv

    find_and_load_dotenv(args.root)

    config = load_config(args.config)
    paths = date_paths(getattr(args, "date", date.today().isoformat()), args.root)

    if args.command == "collect":
        collect(config, paths)
    elif args.command == "enrich":
        enrich(config, paths)
    elif args.command == "curate":
        curate(config, paths)
    elif args.command == "localize":
        localize(
            config,
            paths,
            force=args.force,
            clear_cache=args.clear_cache,
            stats_only=args.stats,
        )
    elif args.command == "render-selection":
        render_selection(config, paths)
    elif args.command == "render-output":
        render_output(config, paths, selected_path=args.selected)
    elif args.command == "export-ppt-project":
        return export_ppt_command(
            config, paths,
            selected_path=args.selected,
            project_root=args.project_root,
        )
    elif args.command == "render-audio":
        return render_audio_command(config, paths, force=args.force, dry_run=args.dry_run)
    elif args.command == "auto-select":
        auto_select(config, paths, count=args.count)
    elif args.command == "daily":
        run_daily(config, paths, mode=args.mode, count=args.count)
    elif args.command == "schedule":
        handle_schedule(args, config)
    elif args.command == "sources":
        if not handle_sources(args, config):
            return 1
    elif args.command == "ppt-master":
        if not handle_ppt_master(args, config, paths):
            return 1
    elif args.command == "doctor":
        handle_doctor(args)
    elif args.command == "storage":
        handle_storage(args, config, paths)
    elif args.command == "trend":
        handle_trend(config, paths)
    elif args.command == "mcp":
        handle_mcp(config, args.root)
    elif args.command == "run":
        collect(config, paths)
        enrich(config, paths)
        curate(config, paths)
        render_selection(config, paths)
        print_next_steps(paths)
    elif args.command == "serve":
        from news_from_ai.serve import run_server
        run_server(config, paths, host=args.host, port=args.port)
    return 0


def collect(config: dict[str, Any], paths: Any) -> None:
    from datetime import UTC, datetime

    from news_from_ai.storage.news_store.dedup import make_dedup_key
    from news_from_ai.storage.news_store.models import (
        CollectionRun,
        CollectionSourceResult,
        NewsItem,
        NewsObservation,
    )
    from news_from_ai.storage.news_store.repository import NewsRepositoryError
    from news_from_ai.storage.news_store.sqlite import SQLiteNewsRepository

    paths.ensure_data_dir()
    raw_items: list[RawItem] = []
    adapter_types = list_adapters()

    # Initialize repository
    repo = SQLiteNewsRepository(paths.news_store_db)
    repo.initialize()

    # Create collection run
    now_iso = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    run = repo.add_collection_run(CollectionRun(
        date=paths.date,
        started_at=now_iso,
        status="running",
    ))

    for stype in adapter_types:
        try:
            adapter_cls = get_adapter(stype)
            adapter = adapter_cls()
            items = adapter.collect(config, paths.runtime_db)
            # Record source results per source_id
            source_items: dict[str, list[RawItem]] = {}
            for item in items:
                source_items.setdefault(item.source_id, []).append(item)
            for src_id, src_items in source_items.items():
                try:
                    # Ensure source record exists
                    if repo.get_source(src_id) is None:
                        from news_from_ai.storage.news_store.models import Source
                        first = src_items[0]
                        repo.add_source(Source(
                            id=src_id,
                            name=first.source_name,
                            type=first.source_type,
                            tier=first.source_tier,
                            lang=first.lang,
                        ))
                    for raw_item in src_items:
                        # Compute dedup key and store in DB
                        dedup_key = make_dedup_key(
                            source_id=raw_item.source_id,
                            title=raw_item.title,
                            publish_date=raw_item.published_at or paths.date,
                            url=raw_item.url,
                            external_id=raw_item.external_id,
                        )
                        existing = repo.find_news_item_by_dedup_key(dedup_key)
                        if existing is None:
                            ni = NewsItem.from_dict({
                                "dedup_key": dedup_key,
                                "source_id": raw_item.source_id,
                                "source_name": raw_item.source_name,
                                "source_type": raw_item.source_type,
                                "source_tier": raw_item.source_tier,
                                "lang": raw_item.lang,
                                "title": raw_item.title,
                                "url": raw_item.url,
                                "summary": raw_item.summary,
                                "published_at": raw_item.published_at or "",
                                "crawled_at": raw_item.crawled_at,
                                "authors": raw_item.authors,
                                "tags": raw_item.tags,
                                "content_text": raw_item.content_text or "",
                                "external_links": raw_item.external_links,
                                "image_candidates": raw_item.image_candidates,
                                "source_rank": raw_item.source_rank,
                                "source_heat": raw_item.source_heat,
                                "observed_at": raw_item.observed_at or "",
                            })
                            ni = repo.add_news_item(ni)
                        else:
                            ni = existing
                        # Record observation
                        repo.add_news_observation(NewsObservation(
                            run_id=run.id,
                            news_item_id=ni.id,
                            observed_at=raw_item.observed_at or raw_item.crawled_at,
                            source_rank=raw_item.source_rank,
                            source_heat=raw_item.source_heat,
                        ))
                    # Record source result
                    repo.add_collection_source_result(CollectionSourceResult(
                        run_id=run.id,
                        source_id=src_id,
                        item_count=len(src_items),
                        completed_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    ))
                except NewsRepositoryError as e:
                    logger.warning("来源存储失败 %s: %s", src_id, e)
                    continue
            raw_items.extend(items)
        except Exception as exc:
            logger.warning("适配器采集失败 %s: %s", stype, exc)
            continue

    # Mark collection run completed
    repo.update_collection_run(CollectionRun(
        id=run.id,
        date=paths.date,
        started_at=run.started_at,
        completed_at=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        status="completed" if raw_items else "completed",
    ))

    # Write raw.json for compatibility
    write_json_atomic(paths.raw_json, [item.to_dict() for item in raw_items])
    repo.close()

    if raw_items:
        type_counts = ", ".join(
            f"{stype}={sum(1 for i in raw_items if i.source_type == stype)}"
            for stype in sorted(set(i.source_type for i in raw_items))
        )
        print(f"采集完成: {paths.raw_json} ({len(raw_items)} 条, {type_counts})")
    else:
        print(f"采集完成: {paths.raw_json} (0 条)")


def enrich(config: dict[str, Any], paths: Any) -> None:
    """Enrich raw items by fetching article content for each URL."""
    from news_from_ai.storage.json_io import read_json, write_json_atomic

    raw_data = read_json(paths.raw_json)
    if not raw_data:
        print(f"无数据: {paths.raw_json} 为空")
        return

    items_to_fetch = sum(1 for item in raw_data if item.get("url") and not item.get("content_text"))
    if items_to_fetch == 0:
        print(f"所有 {len(raw_data)} 条已包含文章内容，跳过")
        return

    print(f"正在抓取 {items_to_fetch}/{len(raw_data)} 篇文章的内容...")
    enrich_raw_items(raw_data, config=config)
    write_json_atomic(paths.raw_json, raw_data)

    with_content = sum(1 for item in raw_data if item.get("content_text"))
    with_images = sum(1 for item in raw_data if item.get("image_candidates"))
    with_authors = sum(1 for item in raw_data if item.get("authors"))
    print(f"内容增强完成: {paths.raw_json}")
    print(f"  含正文: {with_content}/{len(raw_data)} 条")
    print(f"  含图片: {with_images}/{len(raw_data)} 条")
    print(f"  含作者: {with_authors}/{len(raw_data)} 条")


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
    write_json_atomic(paths.candidate_json, candidate.to_dict())
    print(f"整理完成: {paths.candidate_json} ({candidate.stats['selected_pool']} 条候选)")


def localize(
    config: dict[str, Any],
    paths: Any,
    force: bool = False,
    clear_cache: bool = False,
    stats_only: bool = False,
) -> None:
    """Localize candidate file: translate English items to Chinese."""
    # Check if candidate.json exists
    if not paths.candidate_json.exists():
        print(f"错误: {paths.candidate_json} 不存在，请先运行 curate")
        return

    # Handle --stats: show statistics from localized_candidate.json
    if stats_only:
        if not paths.localized_candidate_json.exists():
            print(f"错误: {paths.localized_candidate_json} 不存在，请先运行 localize")
            return
        localized_data = read_json(paths.localized_candidate_json)
        candidate = CandidateFile.from_dict(localized_data)
        _print_localization_stats(candidate)
        return

    # Load candidate file for localization
    # v0.3: In non-force mode, prefer localized_candidate.json for incremental processing
    # This preserves translation_status from previous runs
    if not force and paths.localized_candidate_json.exists():
        # Incremental mode: load existing localized file
        candidate_data = read_json(paths.localized_candidate_json)
        candidate = CandidateFile.from_dict(candidate_data)
        # Check if candidate.json has new items not in localized version
        new_candidate_data = read_json(paths.candidate_json)
        new_candidate = CandidateFile.from_dict(new_candidate_data)
        candidate = _merge_candidate_items(candidate, new_candidate)
    else:
        # Force mode or first run: load from candidate.json
        candidate_data = read_json(paths.candidate_json)
        candidate = CandidateFile.from_dict(candidate_data)

    # Handle --clear-cache
    if clear_cache:
        from news_from_ai.localization.cache import TranslationCache
        cache = TranslationCache(paths.translation_cache_db)
        deleted = cache.clear_all()
        print(f"翻译缓存已清除（删除 {deleted} 条记录）")

    # Handle --force: reset all English items to pending
    if force:
        for category in candidate.categories.values():
            for item in category.items:
                if item.lang == "en":
                    item.translation_status = "pending"
                    item.display_title = None
                    item.display_summary = None
        print("已重置所有英文条目的翻译状态")

    # Run localization
    localized_candidate, stats = localize_candidate_file(
        config, candidate, paths.translation_cache_db
    )

    # Save localization stats into the candidate file
    localized_candidate.localization_stats = stats

    # Save localized candidate
    write_json_atomic(paths.localized_candidate_json, localized_candidate.to_dict())

    # Print statistics
    print(f"本地化完成: {paths.localized_candidate_json}")
    print(f"  英文条目总数: {stats['total_en']}")
    print(f"  本次需要翻译: {stats['to_translate']}")
    print(f"  翻译成功: {stats['success']}")
    print(f"  部分翻译: {stats['partial']}")
    print(f"  翻译失败: {stats['failed']}")
    print(f"  保留待重试: {stats['pending']}")
    print(f"  API 调用次数: {stats['api_calls']}")
    print(f"  缓存命中次数: {stats['cache_hits']}")


def _print_localization_stats(candidate: CandidateFile) -> None:
    """Print localization statistics for candidate file."""
    # Use saved localization_stats if available (includes api_calls, cache_hits)
    if candidate.localization_stats:
        stats = candidate.localization_stats
        print("翻译统计:")
        print(f"  英文条目总数: {stats.get('total_en', 0)}")
        print(f"  本次需要翻译: {stats.get('to_translate', 0)}")
        print(f"  翻译成功: {stats.get('success', 0)}")
        print(f"  部分翻译: {stats.get('partial', 0)}")
        print(f"  翻译失败: {stats.get('failed', 0)}")
        print(f"  保留待重试: {stats.get('pending', 0)}")
        print(f"  API 调用次数: {stats.get('api_calls', 0)}")
        print(f"  缓存命中次数: {stats.get('cache_hits', 0)}")
        return

    # Fallback: compute from items (no api_calls/cache_hits available)
    total_en = 0
    success = 0
    partial = 0
    failed = 0
    pending = 0
    translating = 0
    skipped = 0

    for category in candidate.categories.values():
        for item in category.items:
            if item.lang == "en":
                total_en += 1
                if item.translation_status == "success":
                    success += 1
                elif item.translation_status == "partial":
                    partial += 1
                elif item.translation_status == "failed":
                    failed += 1
                elif item.translation_status == "pending":
                    pending += 1
                elif item.translation_status == "translating":
                    translating += 1
            elif item.lang == "zh":
                skipped += 1

    print("翻译统计:")
    print(f"  英文条目总数: {total_en}")
    print(f"  翻译成功: {success}")
    print(f"  部分翻译: {partial}")
    print(f"  翻译失败: {failed}")
    print(f"  待翻译: {pending}")
    if translating > 0:
        print(f"  翻译中（中断恢复）: {translating}")
    print(f"  中文条目（跳过）: {skipped}")
    print("  API 调用次数: (未记录)")
    print("  缓存命中次数: (未记录)")


def render_selection(config: dict[str, Any], paths: Any) -> None:
    # v0.3: prefer localized_candidate.json if available and valid
    candidate_data = _load_candidate_for_rendering(paths)
    render_selection_page(candidate_data, paths.selection_html)
    print(f"筛选页已生成: {paths.selection_html}")


def _load_candidate_for_rendering(paths: Any) -> dict[str, Any]:
    """Load candidate data for rendering, with partial fallback logic.

    v0.3: Always use localized_candidate.json if available, applying partial fallback.
    - English items with success/partial: keep display_title/display_summary
    - English items with failed/pending: fallback to original title/summary
    - Only fallback to candidate.json when localized_candidate.json doesn't exist
    """
    if paths.localized_candidate_json.exists():
        localized_data = read_json(paths.localized_candidate_json)
        # Apply partial fallback: for failed/pending items, use original text
        return _apply_partial_fallback(localized_data)

    # No localized file, fallback to original candidate
    return read_json(paths.candidate_json)


def _apply_partial_fallback(candidate_data: dict[str, Any]) -> dict[str, Any]:
    """Apply partial fallback for items with failed/pending translation.

    For English items:
    - success/partial: keep display_title/display_summary
    - failed/pending: fallback to original title/summary
    For Chinese items:
    - always use title/summary (which equals display_title/display_summary)
    """
    if "categories" not in candidate_data:
        return candidate_data

    for _category_id, category in candidate_data["categories"].items():
        if "items" not in category:
            continue
        for item in category["items"]:
            if item.get("lang") == "en":
                status = item.get("translation_status", "pending")
                if status in ("success", "partial"):
                    # Keep display_title/display_summary
                    pass
                else:
                    # Fallback to original title/summary
                    item["display_title"] = item.get("title")
                    item["display_summary"] = item.get("summary")
            elif item.get("lang") == "zh":
                # Chinese items: display_title/summary should equal title/summary
                item["display_title"] = item.get("title")
                item["display_summary"] = item.get("summary")

    return candidate_data


def _merge_candidate_items(
    existing: CandidateFile, new: CandidateFile
) -> CandidateFile:
    """Merge items from new candidate into existing localized candidate.

    For incremental localization:
    - Match by stable identity (cluster_id/url), not by generated item id
    - Keep existing localization state when the same story reappears
    - Use the newest candidate metadata for score/category/title/url fields
    """
    # Build stable identity -> item map from existing localized data.
    # Candidate ids are regenerated during curation, so we avoid using them here.
    existing_items_by_key: dict[tuple[str, str], CandidateItem] = {}
    for category in existing.categories.values():
        for item in category.items:
            for key in _candidate_identity_keys(item):
                existing_items_by_key.setdefault(key, item)

    merged_categories: dict[str, CandidateCategory] = {}
    for cat_id, category in new.categories.items():
        merged_items: list[CandidateItem] = []
        for item in category.items:
            existing_item = _find_existing_candidate_item(existing_items_by_key, item)
            if existing_item is None:
                merged_items.append(item)
            else:
                merged_items.append(_merge_candidate_item(existing_item, item))
        merged_categories[cat_id] = CandidateCategory(
            name=category.name,
            description=category.description,
            order=category.order,
            items=merged_items,
        )

    return CandidateFile(
        date=new.date,
        generated_at=new.generated_at,
        stats=new.stats,
        categories=merged_categories,
        localization_stats=existing.localization_stats,
    )


def _candidate_identity_keys(item: CandidateItem) -> list[tuple[str, str]]:
    """Return stable keys that can identify the same story across reruns."""
    keys: list[tuple[str, str]] = []
    if item.cluster_id:
        keys.append(("cluster_id", item.cluster_id))
    if item.url:
        keys.append(("url", item.url))
    return keys


def _find_existing_candidate_item(
    existing_items_by_key: dict[tuple[str, str], CandidateItem],
    new_item: CandidateItem,
) -> CandidateItem | None:
    """Find a matching existing item by stable identity."""
    for key in _candidate_identity_keys(new_item):
        existing_item = existing_items_by_key.get(key)
        if existing_item is not None:
            return existing_item
    return None


def _merge_candidate_item(existing_item: CandidateItem, new_item: CandidateItem) -> CandidateItem:
    """Use new metadata but preserve localization state from the existing item."""
    merged = copy.deepcopy(new_item)
    merged.lang = existing_item.lang
    merged.display_title = existing_item.display_title
    merged.display_summary = existing_item.display_summary
    merged.translation_status = existing_item.translation_status
    return merged


def render_output(
    config: dict[str, Any],
    paths: Any,
    selected_path: str | None = None,
) -> None:
    selected_data = read_json(selected_path or paths.selected_json)
    render_slides(selected_data, config, paths.ppt_html)
    render_script(selected_data, paths.script_md, paths.script_parts_json)
    print(f"播报产物已生成: {paths.output_dir}")


def export_ppt_command(
    config: dict[str, Any],
    paths: Any,
    selected_path: str | None = None,
    project_root: str | None = None,
) -> int:
    try:
        result = export_ppt_project(
            config=config,
            paths=paths,
            selected_path=selected_path,
            project_root=project_root,
        )
        print("✅ PPT 项目包导出完成")
        print(f"  项目路径: {result.project_path}")
        if result.fallback_used:
            print("  ⚠️  使用降级路径（--project-root 不存在或未指定）")
        print(f"  页数: {result.page_count} ({result.event_count} 个事件)")
        print(f"  增强模式: {result.enrichment_mode}")
        if result.handoff_path:
            print(f"  交接说明: {result.handoff_path}")
        if result.prompt_path:
            print(f"  Agent 提示: {result.prompt_path}")
        if result.manifest_path:
            print(f"  状态文件: {result.manifest_path}")
        if result.ppt_master_status:
            from news_from_ai.ppt.ppt_master import status_display_name
            print(f"  ppt-master 状态: {status_display_name(result.ppt_master_status)}")
        return 0
    except ValueError as e:
        print(f"❌ {e}")
        return 1


def render_audio_command(
    config: dict[str, Any],
    paths: Any,
    force: bool = False,
    dry_run: bool = False,
) -> int:
    """Render audio for a given date."""
    from news_from_ai.tts.render_audio import render_audio_for_date

    result = render_audio_for_date(config, paths, force=force, dry_run=dry_run)

    status = result["overall_status"]
    if status == "failed":
        print(f"❌ 音频生成失败: {result['error']}")
        return 1
    elif status == "dry_run":
        print("🔍 预检通过")
        print(f"  分段数: {result['segment_count']}")
        print(f"  预估时长: {result['estimated_total_s']} 秒")
        print(f"  script_parts_hash: {result['script_parts_hash'][:16]}...")
        return 0
    elif status == "partial":
        print(f"⚠️ 音频部分生成: {result.get('error', '')}")
        print(f"  成功: {result.get('success_count', 0)}, 失败: {result.get('failed_count', 0)}")
        print(f"  Manifest: {paths.audio_manifest_json}")
        return 0
    else:
        print("✅ 音频生成完成")
        print(f"  分段数: {result['segment_count']}")
        print(f"  预估时长: {result['estimated_total_s']} 秒")
        print(f"  音频文件: {paths.audio_mp3}")
        return 0


def auto_select(config: dict[str, Any], paths: Any, count: int = 8) -> None:
    # v0.3: Use localized candidate if available, with partial fallback
    candidate_data = _load_candidate_for_rendering(paths)
    selected = build_auto_selection(candidate_data, count=count, config=config)
    write_json_atomic(paths.selected_json, selected.to_dict())
    print(f"自动筛选完成: {paths.selected_json} ({len(selected.items)} 条)")


def run_daily(config: dict[str, Any], paths: Any, mode: str, count: int = 8) -> None:
    collect(config, paths)
    enrich(config, paths)
    curate(config, paths)
    localize(config, paths)  # v0.3: add localization step
    if mode == "manual":
        render_selection(config, paths)
        print_next_steps(paths)
        return
    auto_select(config, paths, count=count)
    render_output(config, paths)


def handle_sources(args: argparse.Namespace, config: dict[str, Any]) -> bool:
    """处理 sources 子命令。返回 True 表示成功。"""
    if args.sources_command == "validate":
        return handle_sources_validate(args, config)
    return True


def handle_sources_validate(args: argparse.Namespace, config: dict[str, Any]) -> bool:
    """验证 RSS feed 的可访问性和结构完整性。返回 True 表示全部通过。"""
    from news_from_ai.acquisition.feed_validator import (
        FeedValidationResult,
        validate_feed,
        validate_feeds_from_config,
    )

    timeout: int = args.timeout
    results: list[tuple[dict[str, Any], FeedValidationResult]] = []

    if args.url:
        # 验证单个 URL
        result = validate_feed(args.url, timeout=timeout)
        # 构造一个伪 source dict 用于显示
        source = {"id": "(manual)", "name": args.url, "url": args.url}
        results.append((source, result))
    else:
        # 验证 config.yaml 中所有启用 RSS 源
        results = validate_feeds_from_config(config, timeout=timeout)

    # 输出结果
    all_ok = True
    for _source, result in results:
        for line in result.summary_lines():
            print(line)
        if not result.ok:
            all_ok = False
        print()  # 空行分隔

    if not all_ok:
        print("部分 feed 验证失败，请检查上方输出。")
    else:
        print(f"全部 {len(results)} 个 feed 验证通过。")

    return all_ok


def handle_ppt_master(
    args: argparse.Namespace,
    config: dict[str, Any],
    paths: Any,
) -> bool:
    """处理 ppt-master 子命令。返回 True 表示成功。"""
    from news_from_ai.ppt.ppt_master import (
        check_ppt_master_status,
        get_project_path,
        resolve_ppt_master_root,
        status_display_name,
    )

    if args.ppt_master_command == "status":
        try:
            ppt_master_root, root_exists, trailing_space_warning = resolve_ppt_master_root(config)
        except FileNotFoundError as e:
            print(f"❌ {e}")
            return False

        print(f"ppt-master 根目录: {ppt_master_root}")
        if trailing_space_warning:
            print(f"  ⚠️  {trailing_space_warning}")
        if not root_exists:
            print("  ⚠️  目录不存在")
            print("  ppt-master 状态: 未就绪")
            return True

        project_path = get_project_path(ppt_master_root, args.date)
        status_code, latest_pptx = check_ppt_master_status(ppt_master_root, project_path)
        label = status_display_name(status_code)
        print(f"  项目路径: {project_path}")
        print(f"  ppt-master 状态: {label}")
        if status_code == "pptx_ready" and latest_pptx:
            print(f"  最新 PPTX: {latest_pptx}")
        return True

    return True


def handle_server_command(args: argparse.Namespace) -> bool:
    """处理 server 子命令。返回 True 表示成功。"""
    from news_from_ai.serve.server_status import check_server_status, stop_server

    root = getattr(args, "root", ".")

    if args.server_command == "status":
        status = check_server_status(root)

        if not status["status_file_exists"]:
            print("服务状态: 未运行 (无状态文件)")
            return True

        print("服务状态文件: 存在")
        print(f"  PID: {status['pid']}")
        print(f"  地址: {status['host']}:{status['port']}")
        print(f"  日期: {status['date']}")
        print(f"  启动时间: {status['started_at']}")
        print(f"  进程存活: {'是' if status['process_alive'] else '否'}")
        print(f"  进程归属: {'本项目' if status['process_ours'] else '其他'}")

        if status["stale"]:
            print(f"  ⚠️  状态过期: {status['error']}")
        elif status["running"]:
            print("  HTTP 健康检查: 通过")
            print("  服务状态: 运行中")
        else:
            print(f"  HTTP 健康检查: 失败 ({status['error']})")

        return True

    elif args.server_command == "stop":
        timeout = getattr(args, "timeout", 10)
        result = stop_server(root, timeout=timeout)

        if result["success"]:
            print(f"✓ {result['action']}")
            return True
        else:
            print(f"✗ {result['action']}")
            if result["error"]:
                print(f"  错误: {result['error']}")
            return False

    return True


def handle_doctor(args: argparse.Namespace) -> None:
    """处理 doctor 命令。"""
    from news_from_ai.doctor import print_doctor_report, run_doctor

    root = getattr(args, "root", ".")
    config_path = getattr(args, "config", None)

    checks = run_doctor(root, config_path)
    print_doctor_report(checks)


def handle_schedule(args: argparse.Namespace, config: dict[str, Any]) -> None:
    if args.schedule_command == "status":
        scheduler = get_scheduler_backend()
        print(scheduler.status())
        return
    if args.schedule_command == "uninstall":
        scheduler = get_scheduler_backend()
        removed = scheduler.uninstall()
        print(f"定时任务已卸载: {removed}")
        return

    root = Path(args.root).resolve()
    # 没显式传时间时，就从 config.yaml 读取，这样只改一个地方就能生效。
    schedule_time = args.time or schedule_daily_time(config)
    scheduler = get_scheduler_backend()
    hour, minute = scheduler.parse_time(schedule_time)
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = (root / config_path).resolve()
    installed = scheduler.install(
        scheduler.DailySchedule(
            hour=hour,
            minute=minute,
            mode=args.mode,
            count=args.count,
            root=root,
            config=config_path,
        )
    )
    print(f"定时任务已安装: {installed}")
    print(f"每日 {hour:02d}:{minute:02d} 运行，模式: {args.mode}")


def handle_mcp(_config: dict[str, Any], root: str) -> None:
    """Run the read-only MCP server (stdio transport)."""
    from news_from_ai.mcp.server import run_mcp_server

    print("启动 MCP 服务器（stdio），等待 MCP 客户端连接...", file=sys.stderr)
    run_mcp_server(root=str(Path(root).resolve()))



def handle_storage(args: argparse.Namespace, config: dict[str, Any], paths: Any) -> None:
    """Handle storage subcommands (v0.29)."""
    if args.storage_command == "migrate-json":
        from news_from_ai.storage.news_store.legacy_import import migrate_all_dates

        date_list: list[str] | None = None
        if args.date:
            date_list = [args.date]
        elif not args.all_dates:
            print("请指定 --date YYYY-MM-DD 或 --all-dates")
            return

        results = migrate_all_dates(root=paths.root, date_list=date_list, dry_run=args.dry_run)

        for r in results:
            if r.get("skipped"):
                print(f"  {r['date']}: 已跳过（已导入）")
            elif args.dry_run:
                raw = r.get("raw_items", 0)
                dec = r.get("decisions", 0)
                syn = "✓" if r.get("synthesis") else "✗"
                print(f"  {r['date']}: raw={raw} 决定={dec} 整合={syn}")
            else:
                raw = r.get("raw_items", 0)
                dec = r.get("decisions", 0)
                syn = "✓" if r.get("synthesis") else "✗"
                err = r.get("errors", [])
                status = "❌ 有错误" if err else "✓"
                print(f"  {r['date']}: {status} raw={raw} 决定={dec} 整合={syn}")
                for e in err:
                    print(f"    错误: {e}")

        print(f"共处理 {len(results)} 个日期")



def handle_trend(config: dict[str, Any], paths: Any) -> None:
    """Compute trend index for a given date."""
    from news_from_ai.storage.json_io import write_json_atomic
    from news_from_ai.trend.compute import compute_trend_index

    paths.ensure_output_dir()
    trend_index = compute_trend_index(
        date=paths.date,
        clusters_db=paths.story_clusters_db,
        seen_db=paths.seen_titles_db,
    )
    write_json_atomic(paths.trend_index_json, trend_index.to_dict())
    s = trend_index.summary
    print(f"趋势分析完成: {paths.trend_index_json}")
    print(f"  共 {s['total']} 个集群:")
    print(f"    新兴: {s.get('emerging', 0)}")
    print(f"    升温: {s.get('rising', 0)}")
    print(f"    稳定: {s.get('steady', 0)}")
    print(f"    降温: {s.get('cooling', 0)}")


def print_next_steps(paths: Any) -> None:
    print("")
    print("下一步:")
    print(f"1. 打开筛选页: {paths.selection_html}")
    print("2. 勾选 3-8 条新闻并点击'导出 selected.json'")
    print(f"3. 将 selected.json 放到: {paths.selected_json}")
    print(f"4. 运行: news-ai --root {paths.root} render-output --date {paths.date}")
    print("   如果 selected.json 在其他位置，可加 --selected 完整路径")
    print("   Windows 示例: --selected %USERPROFILE%\\Downloads\\selected.json")
    print("   macOS/Linux 示例: --selected ~/Downloads/selected.json")


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
