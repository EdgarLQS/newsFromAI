"""HTTP 服务器核心"""

from __future__ import annotations

import json
import logging
import os
import re
import socket
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from news_from_ai.serve.handlers import APIHandler
from news_from_ai.serve.task_state import task_state_manager

logger = logging.getLogger(__name__)

# Static file configuration
STATIC_ROOT = Path(__file__).parent / "static"

# v0.14.6.5: safe MIME types for static file serving
STATIC_MIME_TYPES: dict[str, str] = {
    ".css": "text/css",
    ".js": "text/javascript",
    ".html": "text/html",
    ".json": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
    ".map": "application/json",
}


def _serve_static_file(path: str, handler: BaseHTTPRequestHandler) -> bool:
    """Serve a file from the static directory.

    Returns True if the file was served (including 404), False if the path
    is not a static route.
    """
    if not path.startswith("/static/"):
        return False

    # Build relative path and resolve to prevent traversal
    try:
        rel_path = path[len("/static/"):].lstrip("/")
        # Reject empty path (directory listing)
        if not rel_path:
            handler.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return True
        resolved = (STATIC_ROOT / rel_path).resolve()
        # Security: reject traversal outside static root
        if not str(resolved).startswith(str(STATIC_ROOT.resolve())):
            handler.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return True
        # Security: reject directory reads
        if resolved.is_dir():
            handler.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return True
        if not resolved.exists():
            handler.send_error(HTTPStatus.NOT_FOUND, "Not Found")
            return True
    except (ValueError, OSError):
        handler.send_error(HTTPStatus.NOT_FOUND, "Not Found")
        return True

    # Determine MIME type
    ext = resolved.suffix.lower()
    mime_type = STATIC_MIME_TYPES.get(ext, "application/octet-stream")

    data = resolved.read_bytes()
    handler.send_response(HTTPStatus.OK)
    handler.send_header("Content-Type", mime_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.send_header("Cache-Control", "no-cache")
    handler.end_headers()
    handler.wfile.write(data)
    return True


class NewsRequestHandler(BaseHTTPRequestHandler):
    """HTTP 请求处理器"""

    def log_message(self, format: str, *args: Any) -> None:
        """覆盖日志输出，使用 logging 模块"""
        logger.info(f"{self.address_string()} - {format % args}")

    def do_GET(self) -> None:
        """处理 GET 请求"""
        try:
            # v0.14.6.5: serve static files first
            if _serve_static_file(self.path, self):
                return

            # Handle binary audio file directly (before APIHandler delegation)
            if self.path == "/audio.mp3":
                paths = self.server.paths  # type: ignore[attr-defined]
                if not paths.audio_mp3.exists():
                    self.send_error(HTTPStatus.NOT_FOUND, "音频文件不存在")
                    return
                audio_data = paths.audio_mp3.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(len(audio_data)))
                self.end_headers()
                self.wfile.write(audio_data)
                return

            handler = APIHandler(self.server.config, self.server.paths,  # type: ignore[attr-defined]
                                 self.server.serve_context)  # type: ignore[attr-defined]
            status_code, response = handler.handle_request("GET", self.path)

            self.send_response(status_code)

            # 根据响应类型设置 Content-Type
            if isinstance(response, str):
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(response.encode("utf-8"))
            else:
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(response, ensure_ascii=False).encode("utf-8"))

        except Exception as e:
            logger.exception(f"处理 GET 请求时发生错误: {e}")
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(e))

    def do_HEAD(self) -> None:
        """处理 HEAD 请求 — 与 GET 相同但不写入响应体"""
        try:
            # v0.14.7: reuse static file serving logic without body
            if self.path.startswith("/static/"):
                rel_path = self.path[len("/static/"):].lstrip("/")
                if not rel_path:
                    self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                    return
                resolved = (STATIC_ROOT / rel_path).resolve()
                if not str(resolved).startswith(str(STATIC_ROOT.resolve())):
                    self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                    return
                if resolved.is_dir() or not resolved.exists():
                    self.send_error(HTTPStatus.NOT_FOUND, "Not Found")
                    return
                ext = resolved.suffix.lower()
                mime_type = STATIC_MIME_TYPES.get(ext, "application/octet-stream")
                file_size = resolved.stat().st_size
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime_type)
                self.send_header("Content-Length", str(file_size))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                return

            # Audio HEAD
            if self.path == "/audio.mp3":
                paths = self.server.paths  # type: ignore[attr-defined]
                if not paths.audio_mp3.exists():
                    self.send_error(HTTPStatus.NOT_FOUND, "音频文件不存在")
                    return
                file_size = paths.audio_mp3.stat().st_size
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "audio/mpeg")
                self.send_header("Content-Length", str(file_size))
                self.end_headers()
                return

            handler = APIHandler(self.server.config, self.server.paths,  # type: ignore[attr-defined]
                                 self.server.serve_context)  # type: ignore[attr-defined]
            status_code, response = handler.handle_request("GET", self.path)
            self.send_response(status_code)
            if isinstance(response, str):
                self.send_header("Content-Type", "text/html; charset=utf-8")
            else:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()

        except Exception as e:
            logger.exception(f"处理 HEAD 请求时发生错误: {e}")
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(e))

    def do_POST(self) -> None:
        """处理 POST 请求"""
        try:
            # 读取请求体
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length > 0:
                body_data = self.rfile.read(content_length)
                body = json.loads(body_data.decode("utf-8"))
            else:
                body = {}

            server = self.server
            handler = APIHandler(server.config, server.paths,  # type: ignore[attr-defined]
                                 server.serve_context)  # type: ignore[attr-defined]
            status_code, response = handler.handle_request("POST", self.path, body)

            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()

            if isinstance(response, str):
                message_json = json.dumps({"message": response}, ensure_ascii=False)
                self.wfile.write(message_json.encode("utf-8"))
            else:
                self.wfile.write(json.dumps(response, ensure_ascii=False).encode("utf-8"))

        except Exception as e:
            logger.exception(f"处理 POST 请求时发生错误: {e}")
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(e))

    def do_PUT(self) -> None:
        """处理 PUT 请求 — 用于整包提交保存"""
        try:
            content_length = int(self.headers.get("Content-Length", 0))
            if content_length > 0:
                body_data = self.rfile.read(content_length)
                body = json.loads(body_data.decode("utf-8"))
            else:
                body = {}

            handler = APIHandler(self.server.config, self.server.paths,  # type: ignore[attr-defined]
                                 self.server.serve_context)  # type: ignore[attr-defined]
            status_code, response = handler.handle_request("PUT", self.path, body)

            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()

            if isinstance(response, str):
                message_json = json.dumps({"message": response}, ensure_ascii=False)
                self.wfile.write(message_json.encode("utf-8"))
            else:
                self.wfile.write(json.dumps(response, ensure_ascii=False).encode("utf-8"))

        except Exception as e:
            logger.exception(f"处理 PUT 请求时发生错误: {e}")
            self.send_error(HTTPStatus.INTERNAL_SERVER_ERROR, str(e))


def _init_serve_context(config: dict[str, Any], paths: Any) -> Any:
    """Create and initialize the ServeContext with built-in plugins.

    Returns the ServeContext instance.
    """
    from news_from_ai.plugins.builtins import (
        AgentPlugin,
        InterestPlugin,
        LLMPlugin,
        PptExportPlugin,
        TTSPlugin,
    )
    from news_from_ai.serve.context import create_serve_context
    from news_from_ai.serve.router import register_routes

    context = create_serve_context(config, paths)

    # Register built-in capabilities
    context.registry.register("llm", "llm", LLMPlugin(config))
    context.registry.register("tts", "tts", TTSPlugin(config))
    context.registry.register("agent", "agent", AgentPlugin(config))
    context.registry.register("ppt_export", "ppt_export", PptExportPlugin(config))
    context.registry.register("interest", "interest", InterestPlugin(paths))

    register_routes(APIHandler, context)
    logger.info("ServeContext initialized with built-in plugins")
    return context


class NewsServer(HTTPServer):
    """自定义 HTTP 服务器"""

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[NewsRequestHandler],
        config: dict[str, Any],
        paths: Any,
    ) -> None:
        super().__init__(server_address, handler_class)
        self.config = config
        self.paths = paths
        self.serve_context: Any = None


def check_port_available(host: str, port: int) -> bool:
    """检查端口是否可用"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.settimeout(1)
            s.connect((host, port))
            return False
    except (TimeoutError, OSError):
        return True


def run_server(
    config: dict[str, Any],
    paths: Any,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> None:
    """启动 HTTP 服务器

    Args:
        config: 配置字典
        paths: 日期路径对象
        host: 绑定地址，默认 127.0.0.1
        port: 绑定端口，默认 8765
    """
    # 配置日志
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # 检查端口是否可用
    if not check_port_available(host, port):
        print(f"错误: 端口 {port} 已被占用，请使用 --port 指定其他端口")
        sys.exit(1)

    # 创建服务器
    server = NewsServer((host, port), NewsRequestHandler, config, paths)

    # v0.14.7: 初始化 ServeContext + 注册内置插件
    server.serve_context = _init_serve_context(config, paths)

    try:
        from news_from_ai.serve.api.selection import sync_localized_candidates_to_db

        synced = sync_localized_candidates_to_db(paths)
        if synced:
            logger.info("Synced localization metadata for %d news items", synced)
    except Exception as e:
        logger.warning("Failed to sync localization metadata: %s", e)

    # 写入服务器状态文件（绑定成功后）
    from news_from_ai.serve.server_status import remove_server_status, write_server_status

    root = getattr(paths, "root", ".")
    write_server_status(root, os.getpid(), host, port, paths.date)

    print("新闻播报工作台已启动")
    print(f"  服务地址: http://{host}:{port}")
    print(f"  日期: {paths.date}")
    print("  按 Ctrl+C 停止服务")
    print()

    # v0.29: Start background synthesis worker
    _synthesis_worker = None
    try:
        from news_from_ai.features.synthesis.worker import SynthesisWorker
        _synthesis_worker = SynthesisWorker(str(paths.news_store_db))
        _synthesis_worker.start()
    except Exception as e:
        logger.warning("Failed to start synthesis worker: %s", e)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止服务...")

        # v0.29: Stop synthesis worker
        if _synthesis_worker is not None:
            try:
                _synthesis_worker.stop()
            except Exception as e:
                logger.warning("Error stopping synthesis worker: %s", e)

        # 设置优雅关闭标志
        task_state_manager.set_should_stop()

        # 等待后台任务完成
        task_state_manager.join_background_thread(timeout=30)

        # 停止服务器
        server.shutdown()
        print("服务已停止")
    finally:
        server.server_close()
        # 清理状态文件
        remove_server_status(root)


def run_pipeline_task(
    config: dict[str, Any],
    paths: Any,
    force_collect: bool,
    force_curate: bool,
    force_localize: bool,
) -> None:
    """后台执行完整流程任务（写任务锁已由调用方获取）"""
    try:
        # Clear result from previous task to avoid stale data
        task_state_manager.update(result=None)

        # v0.11 progress: 3 steps
        TOTAL_STEPS = 3

        # 采集 (step 1/3)
        if not task_state_manager.get_should_stop():
            if force_collect or not paths.raw_json.exists():
                task_state_manager.update(step="collect", message="正在采集数据",
                    progress_percent=5, current_step_index=1, total_steps=TOTAL_STEPS,
                    step_label="正在采集数据")
                _run_collect(config, paths)
                logger.info("采集步骤完成")
            else:
                logger.info("采集步骤已跳过（产物已存在）")
            task_state_manager.update(progress_percent=33, current_step_index=1,
                step_label="采集完成")

        # 整理 (step 2/3)
        if not task_state_manager.get_should_stop():
            if force_curate or not paths.candidate_json.exists():
                task_state_manager.update(step="curate", message="正在整理数据",
                    progress_percent=35, current_step_index=2, total_steps=TOTAL_STEPS,
                    step_label="正在整理数据")
                _run_curate(config, paths)
                logger.info("整理步骤完成")
            else:
                logger.info("整理步骤已跳过（产物已存在）")
            task_state_manager.update(progress_percent=66, current_step_index=2,
                step_label="整理完成")

        # 本地化 (step 3/3)
        if not task_state_manager.get_should_stop():
            if force_localize or not paths.localized_candidate_json.exists():
                task_state_manager.update(step="localize", message="正在本地化数据",
                    progress_percent=68, current_step_index=3, total_steps=TOTAL_STEPS,
                    step_label="正在本地化数据")
                _run_localize(config, paths)
                logger.info("本地化步骤完成")
            else:
                logger.info("本地化步骤已跳过（产物已存在）")
            task_state_manager.update(progress_percent=99, current_step_index=3,
                step_label="本地化完成")

        # 完成
        if task_state_manager.get_should_stop():
            task_state_manager.update(
                status="failed",
                error="用户中断",
                progress_percent=0,
                step_label="已中断",
            )
        else:
            task_state_manager.update(
                status="success",
                message="流程执行完成",
                progress_percent=100,
                step_label="流程执行完成",
            )

    except Exception as e:
        logger.exception(f"流程执行失败: {e}")
        task_state_manager.update(
            status="failed",
            error=str(e),
            progress_percent=0,
            step_label="流程执行失败",
        )
    finally:
        task_state_manager.release_write_lock()


def run_step_task(
    config: dict[str, Any],
    paths: Any,
    step: str,
    force: bool,
) -> None:
    """后台执行单步任务（写任务锁已由调用方获取）"""
    try:
        # Clear result from previous task to avoid stale data
        task_state_manager.update(result=None)

        # 检查 should_stop
        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断")
            return

        skipped = False
        if step == "collect":
            if force or not paths.raw_json.exists():
                task_state_manager.update(message="正在采集数据")
                _run_collect(config, paths)
            else:
                logger.info("采集步骤已跳过（产物已存在）")
                skipped = True
        elif step == "curate":
            if force or not paths.candidate_json.exists():
                task_state_manager.update(message="正在整理数据")
                _run_curate(config, paths)
            else:
                logger.info("整理步骤已跳过（产物已存在）")
                skipped = True
        elif step == "localize":
            if force or not paths.localized_candidate_json.exists():
                task_state_manager.update(message="正在本地化数据")
                _run_localize(config, paths)
            else:
                logger.info("本地化步骤已跳过（产物已存在）")
                skipped = True

        # 完成后再次检查 should_stop
        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断")
        elif skipped:
            task_state_manager.update(
                status="success",
                message=f"{step} 已跳过（产物已存在）",
            )
        else:
            task_state_manager.update(
                status="success",
                message=f"{step} 执行完成",
            )

    except Exception as e:
        logger.exception(f"{step} 执行失败: {e}")
        task_state_manager.update(
            status="failed",
            error=str(e),
        )
    finally:
        task_state_manager.release_write_lock()


def render_output_task(config: dict[str, Any], paths: Any) -> None:
    """后台执行生成任务（写任务锁已由调用方获取）"""
    try:
        # Clear result from previous task to avoid stale data
        task_state_manager.update(result=None)

        # 检查 should_stop
        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            return

        task_state_manager.update(message="正在生成 PPT 和文稿",
            progress_percent=5, current_step_index=1, total_steps=2,
            step_label="正在生成 PPT")

        from news_from_ai.rendering.script import render_script
        from news_from_ai.rendering.slides import render_slides
        from news_from_ai.storage.json_io import read_json

        # 读取 selected.json
        selected_data = read_json(paths.selected_json)

        # 检查 should_stop
        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            return

        # 生成 PPT
        paths.ensure_output_dir()
        render_slides(selected_data, config, paths.ppt_html)
        logger.info(f"已生成: {paths.ppt_html}")
        task_state_manager.update(progress_percent=50, current_step_index=1,
            step_label="PPT 生成完成")

        # 检查 should_stop
        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            return

        # 生成文稿
        task_state_manager.update(progress_percent=55, current_step_index=2,
            step_label="正在生成文稿")
        render_script(selected_data, paths.script_md, paths.script_parts_json)
        logger.info(f"已生成: {paths.script_md}")
        logger.info(f"已生成: {paths.script_parts_json}")
        task_state_manager.update(progress_percent=99, current_step_index=2,
            step_label="文稿生成完成")

        # 检查 should_stop
        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
        else:
            # P2-6 fix: 旧 render 接口不再标记 final_script_status
            # final_script_status 只应由专门的总稿生成任务标记
            task_state_manager.update(
                status="success",
                message="生成完成",
                progress_percent=100,
                step_label="全部生成完成",
            )

    except Exception as e:
        logger.exception(f"生成失败: {e}")
        task_state_manager.update(
            status="failed",
            error=str(e),
            progress_percent=0,
            step_label="生成失败",
        )
    finally:
        task_state_manager.release_write_lock()


def render_final_script_task(config: dict[str, Any], paths: Any) -> None:
    """后台执行总播报稿生成任务（写任务锁已由调用方获取）

    P1-2: 基于 event_scripts.json 聚合 enabled 且 confirmed 的稿件，
    按 production_state 的 order 排序生成最终总稿。
    """
    from news_from_ai.production.state import (
        load_production_state,
        load_scripts,
        set_final_script_status,
    )

    try:
        task_state_manager.update(result=None)

        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            set_final_script_status(paths, "failed")
            return

        task_state_manager.update(message="正在生成总播报稿",
            progress_percent=10, current_step_index=1, total_steps=2,
            step_label="正在聚合稿件")
        from news_from_ai.storage.json_io import write_json_atomic

        # 加载 production_state
        state = load_production_state(paths)
        if state is None:
            task_state_manager.update(status="failed", error="制作项目未初始化",
                progress_percent=0, step_label="状态缺失")
            set_final_script_status(paths, "failed")
            return

        # 加载 event_scripts
        scripts_file = load_scripts(paths)
        scripts_map: dict[str, str] = {}
        if scripts_file:
            for s in scripts_file.items:
                scripts_map[s.item_id] = s.script

        # 获取 enabled 且已确认的条目，按 order 排序
        enabled_items = [it for it in state.items if it.enabled]
        enabled_items.sort(key=lambda x: x.order)

        # P1-2 fix: 重新验证"全部 enabled 均 confirmed"，任一缺失/为空则整体失败
        all_confirmed = all(
            it.review_status == "confirmed" and it.script_status == "confirmed"
            for it in enabled_items
        )
        if not all_confirmed:
            unconfirmed = [
                it.item_id for it in enabled_items
                if it.review_status != "confirmed" or it.script_status != "confirmed"
            ]
            task_state_manager.update(status="failed",
                error=f"以下新闻尚未确认，请先确认所有启用的新闻: {', '.join(unconfirmed)}",
                progress_percent=0, step_label="未确认条目")
            set_final_script_status(paths, "failed")
            return

        confirmed_items = [
            it for it in enabled_items
            if it.review_status == "confirmed" and it.script_status == "confirmed"
        ]
        if not confirmed_items:
            task_state_manager.update(status="failed",
                error="没有已确认的稿件，请先确认所有启用的新闻",
                progress_percent=0, step_label="无已确认稿件")
            set_final_script_status(paths, "failed")
            return

        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            set_final_script_status(paths, "failed")
            return

        # 聚合稿件内容
        script_parts: list[dict[str, Any]] = []
        aggregated_text_parts: list[str] = []

        # 开场白
        date_str = state.date or paths.date
        aggregated_text_parts.append(f"# AI 资讯速览 · {date_str} · 文字稿")
        aggregated_text_parts.append("")
        opening = (
                f"大家好，欢迎收听今日 AI 资讯速览。今天是 {date_str}。"
                f"今日精选 {len(confirmed_items)} 条 AI 资讯带给大家。"
            )
        aggregated_text_parts.append(opening)
        aggregated_text_parts.append("")

        script_parts.append({
            "slide": 1,
            "part_id": "intro",
            "title": "开场",
            "text": opening,
            "est_s": 10,
        })

        # P1-2 fix: 逐条新闻稿件，任一为空则整体失败
        item_index = 2  # 从 slide 2 开始
        for item in confirmed_items:
            item_script = scripts_map.get(item.item_id, "")
            if not item_script.strip():
                task_state_manager.update(status="failed",
                    error=f"新闻 {item.item_id} 稿件内容为空，请先生成或保存稿件",
                    progress_percent=0, step_label="稿件为空")
                set_final_script_status(paths, "failed")
                return

            # 从脚本中提取标题（取前 20 字或第一句）
            title = item_script[:20].split("。")[0] if len(item_script) > 20 else item_script
            if not title:
                title = f"第 {item_index - 1} 条新闻"

            aggregated_text_parts.append(f"## {title}")
            aggregated_text_parts.append(item_script)

            # 估算时长
            chinese_chars = len(re.findall(r"[一-鿿]", item_script))
            english_words = len(re.findall(r"[a-zA-Z]+", item_script))
            est_s = max(12, min(45, round(chinese_chars / 4.5 + english_words / 2.8)))

            aggregated_text_parts.append(f"[约 {est_s} 秒]")
            aggregated_text_parts.append("")

            script_parts.append({
                "slide": item_index,
                "part_id": item.item_id,
                "title": title,
                "text": item_script,
                "est_s": est_s,
            })
            item_index += 1

        # 结束语
        closing = "以上就是今日 AI 资讯速览的全部内容，感谢收听，我们明天见。"
        aggregated_text_parts.append(closing)
        script_parts.append({
            "slide": len(script_parts) + 1,
            "part_id": "outro",
            "title": "结束语",
            "text": closing,
            "est_s": 8,
        })

        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            set_final_script_status(paths, "failed")
            return

        # 写入文件
        paths.ensure_output_dir()
        script_content = "\n".join(aggregated_text_parts).rstrip() + "\n"
        paths.script_md.write_text(script_content, encoding="utf-8")
        logger.info(f"已生成总播报稿: {paths.script_md}")

        write_json_atomic(paths.script_parts_json, script_parts)
        logger.info(f"已生成稿件分段: {paths.script_parts_json}")

        task_state_manager.update(progress_percent=90, current_step_index=2,
            step_label="稿件生成完成")

        # P2-5 fix: 在标记 ready 之前检查用户中断，避免"总稿 ready、任务失败"的矛盾
        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            return

        # 标记 final_script_status 为 ready
        set_final_script_status(paths, "ready")

        # v0.14: PPT 大纲 stale 级联
        from news_from_ai.production.state import mark_ppt_outline_stale_if_needed
        mark_ppt_outline_stale_if_needed(paths)

        task_state_manager.update(
            status="success",
            message=f"总播报稿生成完成，共 {len(confirmed_items)} 条新闻",
            progress_percent=100,
            step_label="总稿生成完成",
        )

    except Exception as e:
        logger.exception(f"总播报稿生成失败: {e}")
        set_final_script_status(paths, "failed")
        task_state_manager.update(
            status="failed",
            error=str(e),
            progress_percent=0,
            step_label="生成失败",
        )
    finally:
        task_state_manager.release_write_lock()


def render_audio_task(
    config: dict[str, Any],
    paths: Any,
    force: bool = False,
) -> None:
    """后台执行音频生成任务（写任务锁已由调用方获取）"""
    try:
        # Clear result from previous task to avoid stale data
        task_state_manager.update(result=None)

        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            return

        task_state_manager.update(message="正在生成音频",
            progress_percent=5, current_step_index=1, total_steps=1,
            step_label="正在生成音频")

        from news_from_ai.tts.render_audio import render_audio_for_date

        result = render_audio_for_date(config, paths, force=force)

        status = result["overall_status"]
        if status == "failed":
            task_state_manager.update(
                status="failed",
                error=result.get("error", "音频生成失败"),
                progress_percent=0,
                step_label="音频生成失败",
            )
        elif status == "partial":
            task_state_manager.update(
                status="partial",
                message=f"音频部分生成: {result.get('error', '')}",
                progress_percent=50,
                step_label="音频部分生成",
            )
        else:
            task_state_manager.update(
                status="success",
                message=f"音频生成完成，共 {result.get('segment_count', 0)} 段",
                progress_percent=100,
                step_label="音频生成完成",
            )

    except Exception as e:
        logger.exception(f"音频生成失败: {e}")
        task_state_manager.update(
            status="failed",
            error=str(e),
            progress_percent=0,
            step_label="音频生成失败",
        )
    finally:
        task_state_manager.release_write_lock()


def export_ppt_project_task(
    config: dict[str, Any],
    paths: Any,
    project_root: str | None = None,
) -> None:
    """后台执行 PPT 项目包导出任务（写任务锁已由调用方获取）"""
    try:
        # Clear result from previous task to avoid stale data
        task_state_manager.update(result=None)

        if task_state_manager.get_should_stop():
            task_state_manager.update(status="failed", error="用户中断",
                progress_percent=0, step_label="已中断")
            return

        task_state_manager.update(message="正在导出 PPT 项目包",
            progress_percent=5, current_step_index=1, total_steps=1,
            step_label="正在导出 PPT 项目包")

        from news_from_ai.ppt import export_ppt_project

        result = export_ppt_project(
            config=config,
            paths=paths,
            project_root=project_root,
        )

        task_state_manager.update(
            status="success",
            message=(
                f"PPT 项目包已导出: {result.project_path} "
                f"({result.page_count} 页, {result.event_count} 个事件, "
                f"增强: {result.enrichment_mode})"
            ),
            result=result.to_dict(),
            progress_percent=100,
            step_label="PPT 项目包导出完成",
        )

    except ValueError as e:
        logger.exception(f"PPT 项目导出失败: {e}")
        task_state_manager.update(
            status="failed",
            error=str(e),
            progress_percent=0,
            step_label="PPT 项目导出失败",
        )
    except Exception as e:
        logger.exception(f"PPT 项目导出失败: {e}")
        task_state_manager.update(
            status="failed",
            error=str(e),
            progress_percent=0,
            step_label="PPT 项目导出失败",
        )
    finally:
        task_state_manager.release_write_lock()


def _run_collect(config: dict[str, Any], paths: Any) -> None:
    """执行采集步骤"""
    from news_from_ai.acquisition.adapter import get_adapter, list_adapters
    from news_from_ai.storage.json_io import write_json_atomic

    paths.ensure_data_dir()
    raw_items = []
    for source_type in list_adapters():
        try:
            adapter_cls = get_adapter(source_type)
            adapter = adapter_cls()
            raw_items.extend(adapter.collect(config, paths.runtime_db))
        except Exception as exc:
            logger.warning("适配器采集失败 %s: %s", source_type, exc)
    write_json_atomic(paths.raw_json, [item.to_dict() for item in raw_items])
    logger.info(f"采集完成: {paths.raw_json} ({len(raw_items)} 条)")


def _run_curate(config: dict[str, Any], paths: Any) -> None:
    """执行整理步骤"""
    from news_from_ai.curation.pipeline import curate_raw_items
    from news_from_ai.models.raw import RawItem
    from news_from_ai.storage.json_io import read_json, write_json_atomic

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
    logger.info(f"整理完成: {paths.candidate_json} ({candidate.stats['selected_pool']} 条候选)")


def _run_localize(config: dict[str, Any], paths: Any) -> None:
    """执行本地化步骤"""
    from news_from_ai.localization import localize_candidate_file
    from news_from_ai.models.candidate import CandidateFile
    from news_from_ai.storage.json_io import read_json, write_json_atomic

    # 加载 candidate.json
    candidate_data = read_json(paths.candidate_json)
    candidate = CandidateFile.from_dict(candidate_data)

    # 运行本地化
    localized_candidate, stats = localize_candidate_file(
        config, candidate, paths.translation_cache_db
    )

    # 保存本地化统计
    localized_candidate.localization_stats = stats

    # 保存结果
    write_json_atomic(paths.localized_candidate_json, localized_candidate.to_dict())
    logger.info(f"本地化完成: {paths.localized_candidate_json}")
