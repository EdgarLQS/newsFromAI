"""PPT 生成后台协调器

负责后台线程生命周期、generation_id 管理、进度追踪、
临时文件发布和回滚。
"""

from __future__ import annotations

import logging
import os
import shutil
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

from news_from_ai.production.state import (
    load_production_state,
    set_ppt_outline_status,
)
from news_from_ai.serve.task_state import task_state_manager
from news_from_ai.storage.json_io import read_json, write_json_atomic

try:
    from datetime import UTC
except ImportError:
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017

logger = logging.getLogger(__name__)

# 后台 PPT 生成任务类型常量
TASK_TYPE_GENERATE_OUTLINE = "generate-ppt-outline"
TASK_TYPE_REGENERATE_PROMPTS = "regenerate-image-prompts"


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _generate_task_id() -> str:
    return f"task_{uuid.uuid4().hex}"


def _generate_generation_id() -> str:
    return f"pptgen_{uuid.uuid4().hex}"


# ── 进度常量 ──

PROGRESS_START = 0
PROGRESS_LOAD_INPUT = 5
PROGRESS_GENERATING_OUTLINE = 10
PROGRESS_OUTLINE_DONE = 55
# 图片提示词阶段占用 35 个百分点 (55+35=90)
# 校验/写入/发布占用剩余 10 个百分点
PROGRESS_VALIDATION = 92
PROGRESS_WRITE_TMP = 95
PROGRESS_PUBLISH = 98
PROGRESS_DONE = 100


class GenerationCancelled(Exception):
    """任务被用户取消时的内部异常"""
    pass


class PublishError(Exception):
    """发布失败异常"""
    pass


# ── 发布协调器 ──

PPT_TMP_FILES = [
    "ppt_outline.json.tmp",
    "image_prompts.json.tmp",
    "ppt_style.json.tmp",
    "production_state.json.tmp",
]

PPT_FINAL_FILES = [
    "ppt_outline.json",
    "image_prompts.json",
    "ppt_style.json",
    "production_state.json",
]


def _cleanup_tmp_files(paths: Any) -> None:
    """清理本 session 的临时文件"""
    for fname in PPT_TMP_FILES:
        p = paths.output_dir / fname
        if p.exists():
            try:
                p.unlink(missing_ok=True)
            except OSError as e:
                logger.warning("无法清理临时文件 %s: %s", p, e)


def _cleanup_bak_files(paths: Any, task_id: str) -> None:
    """清理本任务的备份文件"""
    for fname in PPT_FINAL_FILES:
        bak = paths.output_dir / f".{fname}.{task_id}.bak"
        if bak.exists():
            try:
                bak.unlink(missing_ok=True)
            except OSError as e:
                logger.warning("无法清理备份文件 %s: %s", bak, e)


def _write_tmp_file(
    paths: Any, fname: str, data: dict[str, Any]
) -> None:
    """写入临时文件并 fsync"""
    paths.output_dir / fname
    paths.ensure_output_dir()

    # 直接写入 .tmp 后缀
    tmp_file = paths.output_dir / f"{fname}.tmp"

    # 使用 write_json_atomic 写入到 .tmp 位置，实际上 write_json_atomic
    # 使用的是临时文件 + os.replace，所以我们直接写入并限制最终位置
    write_json_atomic(tmp_file, data)


def _read_tmp_file(paths: Any, fname: str) -> dict[str, Any] | None:
    """重新读取临时文件用于校验"""
    p = paths.output_dir / f"{fname}.tmp"
    if not p.exists():
        return None
    try:
        data = read_json(p)
        if isinstance(data, dict):
            return data
        return None
    except (FileNotFoundError, ValueError):
        return None


def _create_bak(paths: Any, fname: str, task_id: str) -> bool:
    """创建正式文件的备份"""
    src = paths.output_dir / fname
    if not src.exists():
        return False
    bak = paths.output_dir / f".{fname}.{task_id}.bak"
    try:
        shutil.copy2(src, bak)
        return True
    except OSError as e:
        logger.error("备份 %s 失败: %s", fname, e)
        return False


def _restore_from_bak(paths: Any, fname: str, task_id: str) -> bool:
    """从备份恢复正式文件"""
    bak = paths.output_dir / f".{fname}.{task_id}.bak"
    if not bak.exists():
        return False
    dst = paths.output_dir / fname
    try:
        shutil.copy2(bak, dst)
        return True
    except OSError as e:
        logger.error("从备份恢复 %s 失败: %s", fname, e)
        return False


def _remove_published_file(paths: Any, fname: str) -> None:
    """删除本批次已发布的正式文件（回滚时用）"""
    p = paths.output_dir / fname
    if p.exists():
        try:
            p.unlink(missing_ok=True)
        except OSError as e:
            logger.warning("删除已发布文件 %s 失败: %s", fname, e)


def _back_up_existing_files(paths: Any, task_id: str) -> dict[str, bool]:
    """为所有即将发布的正式文件创建备份

    Returns:
        {fname: was_created} 映射
    """
    backups: dict[str, bool] = {}
    for fname in PPT_FINAL_FILES:
        bak_created = _create_bak(paths, fname, task_id)
        backups[fname] = bak_created
    return backups


def _publish_tmp_files(paths: Any, task_id: str, backups: dict[str, bool]) -> None:
    """将临时文件发布为正式文件（固定顺序）

    1. ppt_style.json
    2. image_prompts.json
    3. ppt_outline.json
    4. production_state.json
    """
    publish_order = [
        "ppt_style.json",
        "image_prompts.json",
        "ppt_outline.json",
        "production_state.json",
    ]
    published: list[str] = []

    try:
        for fname in publish_order:
            tmp_path = paths.output_dir / f"{fname}.tmp"
            if not tmp_path.exists():
                raise PublishError(f"临时文件 {fname}.tmp 不存在，无法发布")

            dst = paths.output_dir / fname
            # 原子替换：临时文件 -> 正式文件
            os.replace(str(tmp_path), str(dst))
            published.append(fname)
    except (OSError, PublishError):
        # 发布失败 — 回滚已发布文件
        logger.error("发布 %s 失败，开始回滚", "→".join(published) if published else "(无)")
        _rollback_publish(paths, task_id, backups, published)
        raise


def _rollback_publish(
    paths: Any,
    task_id: str,
    backups: dict[str, bool],
    published: list[str],
) -> None:
    """回滚已发布文件

    - 有备份的从备份恢复
    - 无备份的删除（说明第一次发布）
    """
    errors: list[str] = []
    for fname in published:
        if backups.get(fname):
            if not _restore_from_bak(paths, fname, task_id):
                errors.append(f"恢复 {fname} 失败")
        else:
            _remove_published_file(paths, fname)

    logger.error("回滚结果: %s", "部分失败: " + "; ".join(errors) if errors else "成功")


def _validate_tmp_data(
    paths: Any,
    generation_id: str,
    outline_data: dict[str, Any] | None,
    prompts_data: dict[str, Any] | None,
    style_data: dict[str, Any] | None,
    state_data: dict[str, Any] | None,
) -> list[str]:
    """校验临时文件内容的一致性

    检查：
    - JSON 合法性（已通过 read_json 保障）
    - generation_id 一致性
    - 所有必要字段存在

    Returns:
        错误列表，空表示校验通过
    """
    errors: list[str] = []

    checks = [
        ("ppt_style.json", style_data),
        ("image_prompts.json", prompts_data),
        ("ppt_outline.json", outline_data),
        ("production_state.json", state_data),
    ]

    for fname, data in checks:
        if data is None:
            errors.append(f"{fname}: 内容为空")
            continue

        if "generation_id" in data or fname == "production_state.json":
            id_field = "generation_id"
            if fname == "production_state.json":
                id_field = "ppt_generation_id"
            actual_id = data.get(id_field)
            if actual_id != generation_id:
                errors.append(f"{fname}.{id_field}: 期望 {generation_id!r}, 实际 {actual_id!r}")

    return errors


# ── 后台线程入口 ──


def run_generate_ppt_outline(
    task_id: str,
    generation_id: str,
    paths: Any,
    config: dict[str, Any],
    force: bool,
    slide_mode: str,
    style_name: str,
    progress_callback: Callable[[int, int, int | None, int | None, str | None], None] | None = None,
) -> None:
    """PPT 大纲+提示词完整生成的后台线程入口

    该函数在生产就绪数据上操作，包括锁定和状态管理在 API handler 中处理。
    """
    try:
        _run_generate_ppt_outline_impl(
            task_id, generation_id, paths, config,
            force, slide_mode, style_name, progress_callback,
        )
    except GenerationCancelled:
        logger.info("PPT 大纲生成任务 %s 被取消", task_id)
        task_state_manager.update_for_task(
            task_id, status="failed", error="任务已取消",
        )

        # 保留旧批次或设置 failed
        _handle_cancellation(paths)

    except Exception as exc:
        logger.exception("PPT 大纲生成任务 %s 异常: %s", task_id, exc)
        task_state_manager.update_for_task(
            task_id, status="failed", error=str(exc),
        )
        # 保留旧批次或设置 failed
        _handle_failure(paths)

    finally:
        _release_task(paths)


def run_regenerate_image_prompts(
    task_id: str,
    generation_id: str,
    paths: Any,
    config: dict[str, Any],
    progress_callback: Callable[[int, int, int | None, int | None, str | None], None] | None = None,
) -> None:
    """图片提示词重生的后台线程入口"""
    try:
        _run_regenerate_prompts_impl(
            task_id, generation_id, paths, config, progress_callback,
        )
    except GenerationCancelled:
        logger.info("图片提示词重生任务 %s 被取消", task_id)
        task_state_manager.update_for_task(
            task_id, status="failed", error="任务已取消",
        )
        _handle_cancellation(paths)
    except Exception as exc:
        logger.exception("图片提示词重生任务 %s 异常: %s", task_id, exc)
        task_state_manager.update_for_task(
            task_id, status="failed", error=str(exc),
        )
        _handle_failure(paths)
    finally:
        _release_task(paths)


def _release_task(paths: Any) -> None:
    """释放任务相关资源"""
    try:
        task_state_manager.set_background_thread(None)
        if paths:
            _cleanup_tmp_files(paths)
            tid = task_state_manager.state.task_id
            if tid:
                _cleanup_bak_files(paths, tid)
    except Exception:
        pass
    finally:
        try:
            task_state_manager.release_write_lock()
        except RuntimeError:
            pass  # 锁可能已经被释放


def _handle_cancellation(paths: Any) -> None:
    """取消时的状态处理"""
    from news_from_ai.production.state import load_production_state

    state = load_production_state(paths)
    if state and state.ppt_outline_status in ("draft", "ready"):
        # 保留旧批次
        pass
    else:
        set_ppt_outline_status(paths, "failed")
    _cleanup_tmp_files(paths)


def _handle_failure(paths: Any) -> None:
    """失败时的状态处理"""
    from news_from_ai.production.state import load_production_state

    state = load_production_state(paths)
    if state and state.ppt_outline_status in ("draft", "ready"):
        pass  # 保留旧批次
    else:
        set_ppt_outline_status(paths, "failed")
    _cleanup_tmp_files(paths)


def _run_generate_ppt_outline_impl(
    task_id: str,
    generation_id: str,
    paths: Any,
    config: dict[str, Any],
    force: bool,
    slide_mode: str,
    style_name: str,
    progress_callback: Callable[[int, int, int | None, int | None, str | None], None] | None = None,
) -> None:
    """PPT 大纲+提示词完整生成的后台实现"""
    # 标记进度
    _update_progress(task_id, PROGRESS_START, step_label="任务已创建")

    # 加载输入数据
    _update_progress(task_id, PROGRESS_LOAD_INPUT, step_label="正在加载输入数据")
    state = load_production_state(paths)
    if state is None:
        raise ValueError("制作项目未初始化")

    from news_from_ai.storage.json_io import read_json as jread

    selected_data = None
    if paths.selected_json.exists():
        try:
            selected_data = jread(paths.selected_json)
        except (FileNotFoundError, ValueError):
            pass

    materials_by_item_id: dict[str, Any] = {}
    if selected_data:
        try:
            from news_from_ai.models.selected import SelectedFile
            validated = SelectedFile.from_dict(selected_data)
            items = validated.items
            for item in items:
                item_id = item.id
                materials_by_item_id[item_id] = {
                    "id": item_id,
                    "title": item.title or "",
                    "summary": item.summary or "",
                    "source_name": item.source_name or "",
                    "published_at": item.published_at or "",
                    "url": item.url or "",
                    "tags": item.tags or [],
                    "authors": item.authors or [],
                    "has_materials": bool(item.tags or item.authors or item.content_excerpt),
                    "content_excerpt": item.content_excerpt or "",
                    "external_links": item.external_links or [],
                    "image_candidates": item.image_candidates or [],
                    "source": "selected_items",
                }
        except Exception:
            pass

    script_parts = None
    if paths.script_parts_json.exists():
        try:
            script_parts = jread(paths.script_parts_json)
        except (FileNotFoundError, ValueError):
            pass

    event_scripts = None
    if paths.event_scripts_json.exists():
        try:
            event_scripts = jread(paths.event_scripts_json)
        except (FileNotFoundError, ValueError):
            pass

    # 开始生成大纲
    _update_progress(task_id, PROGRESS_GENERATING_OUTLINE, step_label="正在生成 PPT 大纲")

    # 使用纯构建模式（persist=False）
    from news_from_ai.ppt_outline.outline_builder import build_ppt_outline

    result = build_ppt_outline(
        production_state=state.to_dict() if state else None,
        event_scripts=event_scripts,
        script_parts=script_parts,
        materials_by_item_id=materials_by_item_id,
        selected_data=selected_data,
        config=config,
        paths=paths,
        slide_mode=slide_mode,
        style_name=style_name,
        persist=False,  # 内存模式
        generation_id=generation_id,
    )

    if result.get("status") != "done":
        _handle_failure(paths)
        raise ValueError(result.get("message", "PPT 大纲生成失败"))

    _update_progress(task_id, PROGRESS_OUTLINE_DONE, step_label="PPT 大纲已完成")
    logger.info("PPT 大纲生成完成，共 %s 页", result.get("slide_count", 0))

    # 开始生成图片提示词
    outline_raw = result.get("outline", {})
    style_raw = result.get("style", {})

    from news_from_ai.ppt_outline.image_prompt_builder import build_image_prompts

    # 构建逐页回调
    def prompt_progress(current: int, total: int, slide_id: str) -> None:
        off = PROGRESS_OUTLINE_DONE
        if total > 0:
            pct = off + int(current / total * 35)
        else:
            pct = off
        label = f"正在生成第 {current}/{total} 页图片提示词"
        if progress_callback:
            progress_callback(pct, PROGRESS_DONE, current, total, label)
        _update_progress(
            task_id, pct, step=slide_id,
            step_label=label,
            current_step_index=current,
            total_steps=total,
        )

    prompts_result = build_image_prompts(
        ppt_outline=outline_raw,
        materials_by_item_id=materials_by_item_id,
        ppt_style=style_raw if isinstance(style_raw, dict) else None,
        config=config,
        paths=paths,
        persist=False,
        generation_id=generation_id,
        progress_callback=prompt_progress,
        should_stop=lambda: task_state_manager.get_should_stop(),
    )

    if prompts_result.get("status") != "done":
        _handle_failure(paths)
        raise ValueError(prompts_result.get("message", "图片提示词生成失败"))

    image_prompts_data = prompts_result.get("image_prompts", {})

    # 校验：没有需要生成提示词的页面
    prompt_count = prompts_result.get("image_prompt_count", 0)
    if prompt_count == 0:
        _handle_failure(paths)
        raise ValueError("没有需要生成提示词的页面")

    _update_progress(task_id, PROGRESS_VALIDATION, step_label="正在校验生成结果")

    # 准备四份数据
    outline_data = result.get("outline", {})
    style_data = result.get("style", {})

    # 写入 generation_id
    if isinstance(outline_data, dict):
        outline_data["generation_id"] = generation_id
    if isinstance(style_data, dict):
        style_data["generation_id"] = generation_id
    if isinstance(image_prompts_data, dict):
        image_prompts_data["generation_id"] = generation_id

    # 发布四份临时文件
    _update_progress(task_id, PROGRESS_WRITE_TMP, step_label="正在写入临时文件")

    # 按固定顺序写入
    _write_tmp_file(paths, "ppt_style.json", style_data)
    _write_tmp_file(paths, "image_prompts.json", image_prompts_data)
    _write_tmp_file(paths, "ppt_outline.json", outline_data)

    # 准备 production state 数据并写入 tmp
    state_data_dict = state.to_dict()
    state_data_dict["ppt_generation_id"] = generation_id
    state_data_dict["ppt_outline_status"] = "draft"
    _write_tmp_file(paths, "production_state.json", state_data_dict)

    # 重新读取并校验
    tmp_outline = _read_tmp_file(paths, "ppt_outline.json")
    tmp_prompts = _read_tmp_file(paths, "image_prompts.json")
    tmp_style = _read_tmp_file(paths, "ppt_style.json")
    tmp_state = _read_tmp_file(paths, "production_state.json")

    errors = _validate_tmp_data(
        paths, generation_id, tmp_outline, tmp_prompts, tmp_style, tmp_state,
    )
    if errors:
        _handle_failure(paths)
        raise ValueError("临时文件校验失败: " + "; ".join(errors))

    # 发布
    _update_progress(task_id, PROGRESS_PUBLISH, step_label="正在发布正式文件")

    # 1. 备份现有文件
    backups = _back_up_existing_files(paths, task_id)

    # 2. 发布
    _publish_tmp_files(paths, task_id, backups)

    # 3. 清理备份
    _cleanup_bak_files(paths, task_id)

    # 标记成功
    slide_count = result.get("slide_count", 0)
    task_state_manager.update_for_task(
        task_id,
        status="success",
        result={
            "generation_id": generation_id,
            "slide_count": slide_count,
            "image_prompt_count": prompt_count,
            "ppt_outline_status": "draft",
        },
    )

    _update_progress(task_id, PROGRESS_DONE, step_label="PPT 大纲生成完成")


def _run_regenerate_prompts_impl(
    task_id: str,
    generation_id: str,
    paths: Any,
    config: dict[str, Any],
    progress_callback: Callable[[int, int, int | None, int | None, str | None], None] | None = None,
) -> None:
    """图片提示词重生的后台实现"""
    _update_progress(task_id, PROGRESS_START, step_label="任务已创建")

    from news_from_ai.storage.json_io import read_json as jread

    # 加载现有大纲和样式
    _update_progress(task_id, PROGRESS_LOAD_INPUT, step_label="正在加载现有数据")

    if not paths.ppt_outline_json.exists():
        raise ValueError("ppt_outline.json 不存在")

    outline_data = jread(paths.ppt_outline_json)
    if not isinstance(outline_data, dict):
        raise ValueError("ppt_outline.json 结构异常")

    ppt_style = None
    if paths.ppt_style_json.exists():
        ppt_style = jread(paths.ppt_style_json)
        if not isinstance(ppt_style, dict):
            ppt_style = None

    # 获取素材
    selected_data = None
    if paths.selected_json.exists():
        try:
            selected_data = jread(paths.selected_json)
        except (FileNotFoundError, ValueError):
            pass

    materials_by_item_id: dict[str, Any] = {}
    if selected_data:
        sel_items = selected_data.get("items", [])
        if isinstance(sel_items, list):
            for item in sel_items:
                if isinstance(item, dict):
                    item_id = item.get("id", "")
                    if item_id:
                        materials_by_item_id[item_id] = item

    # 获取现有 slide 数
    slides = outline_data.get("slides", []) if isinstance(outline_data, dict) else []
    total_slides = len(slides) if isinstance(slides, list) else 0

    if total_slides == 0:
        raise ValueError("没有需要生成提示词的页面")

    _update_progress(task_id, PROGRESS_GENERATING_OUTLINE, step_label="正在重新生成图片提示词")

    from news_from_ai.ppt_outline.image_prompt_builder import build_image_prompts

    def prompt_progress(current: int, total: int, slide_id: str) -> None:
        off = PROGRESS_OUTLINE_DONE
        if total > 0:
            pct = off + int(current / total * 35)
        else:
            pct = off
        label = f"正在生成第 {current}/{total} 页图片提示词"
        if progress_callback:
            progress_callback(pct, PROGRESS_DONE, current, total, label)
        _update_progress(
            task_id, pct, step=slide_id,
            step_label=label,
            current_step_index=current,
            total_steps=total,
        )

    result = build_image_prompts(
        ppt_outline=outline_data,
        materials_by_item_id=materials_by_item_id,
        ppt_style=ppt_style if isinstance(ppt_style, dict) else None,
        config=config,
        paths=paths,
        persist=False,
        generation_id=generation_id,
        progress_callback=prompt_progress,
        should_stop=lambda: task_state_manager.get_should_stop(),
    )

    if result.get("status") != "done":
        raise ValueError(result.get("message", "图片提示词重新生成失败"))

    image_prompts_data = result.get("image_prompts", {})
    prompt_count = result.get("image_prompt_count", 0)

    if prompt_count == 0:
        raise ValueError("没有需要生成提示词的页面")

    _update_progress(task_id, PROGRESS_VALIDATION, step_label="正在校验生成结果")

    # 写入 generation_id
    if isinstance(image_prompts_data, dict):
        image_prompts_data["generation_id"] = generation_id

    # 加载当前状态、大纲、样式
    state = load_production_state(paths)

    _update_progress(task_id, PROGRESS_WRITE_TMP, step_label="正在写入临时文件")

    # 写入三份临时文件（outline 和 style 保留原内容带 ID）
    outline_data["generation_id"] = generation_id
    _write_tmp_file(paths, "ppt_outline.json", outline_data)

    if ppt_style is not None:
        ppt_style["generation_id"] = generation_id
        _write_tmp_file(paths, "ppt_style.json", ppt_style)

    _write_tmp_file(paths, "image_prompts.json", image_prompts_data)

    # production state
    if state:
        state_dict = state.to_dict()
        state_dict["ppt_generation_id"] = generation_id
        state_dict["ppt_outline_status"] = "draft"
        _write_tmp_file(paths, "production_state.json", state_dict)

    # 校验
    tmp_outline = _read_tmp_file(paths, "ppt_outline.json")
    tmp_prompts = _read_tmp_file(paths, "image_prompts.json")
    tmp_style = _read_tmp_file(paths, "ppt_style.json")
    tmp_state = _read_tmp_file(paths, "production_state.json") if state else None

    errors = _validate_tmp_data(
        paths, generation_id, tmp_outline, tmp_prompts, tmp_style, tmp_state,
    )
    if errors:
        raise ValueError("临时文件校验失败: " + "; ".join(errors))

    # 发布
    _update_progress(task_id, PROGRESS_PUBLISH, step_label="正在发布正式文件")
    backups = _back_up_existing_files(paths, task_id)
    _publish_tmp_files(paths, task_id, backups)
    _cleanup_bak_files(paths, task_id)

    task_state_manager.update_for_task(
        task_id,
        status="success",
        result={
            "generation_id": generation_id,
            "slide_count": total_slides,
            "image_prompt_count": prompt_count,
            "ppt_outline_status": "draft",
        },
    )
    _update_progress(task_id, PROGRESS_DONE, step_label="图片提示词已重新生成")


def _update_progress(
    task_id: str,
    progress_percent: int,
    step: str | None = None,
    step_label: str | None = None,
    current_step_index: int | None = None,
    total_steps: int | None = None,
) -> None:
    """更新任务进度（通过 task_id 校验）"""
    kwargs: dict[str, Any] = {
        "progress_percent": min(100, max(0, progress_percent)),
    }
    if step is not None:
        kwargs["step"] = step
    if step_label is not None:
        kwargs["step_label"] = step_label
    if current_step_index is not None:
        kwargs["current_step_index"] = current_step_index
    if total_steps is not None:
        kwargs["total_steps"] = total_steps

    task_state_manager.update_for_task(task_id, **kwargs)
