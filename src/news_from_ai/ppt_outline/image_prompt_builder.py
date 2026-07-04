"""图片提示词生成 — 从 PPT 大纲和新闻内容生成视觉提示词"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from typing import Any

import requests

from news_from_ai.ppt_outline.models import ImagePromptItem, ImagePromptsFile
from news_from_ai.storage.json_io import write_json_atomic

try:
    from datetime import UTC
except ImportError:
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _extract_json(content: str) -> dict[str, Any] | None:
    """从 LLM 响应中提取 JSON"""
    content = content.strip()
    if content.startswith("{"):
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass
    import re

    m = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", content, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    start = content.find("{")
    end = content.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(content[start : end + 1])
        except json.JSONDecodeError:
            pass
    return None


def build_image_prompts(
    ppt_outline: dict[str, Any],
    materials_by_item_id: dict[str, Any] | None,
    ppt_style: dict[str, Any] | None,
    config: dict[str, Any],
    paths: Any,
    persist: bool = True,
    generation_id: str | None = None,
    progress_callback: Any = None,
    should_stop: Any = None,
) -> dict[str, Any]:
    """生成图片提示词

    为 PPT 大纲中的每个 slide 生成对应的图片提示词。

    Args:
        persist: 是否写入文件（False 时只返回内存数据）
        generation_id: 生成批次 ID
        progress_callback: 可选回调，签名 (current, total, slide_id)
        should_stop: 可选函数，返回 True 时终止生成

    Returns:
        {"status": "done", ...} 或 {"status": "failed", "message": "..."}
    """
    slides = ppt_outline.get("slides", [])
    if not isinstance(slides, list) or not slides:
        return {"status": "failed", "message": "ppt_outline.slides 为空"}

    date = str(ppt_outline.get("date", paths.date))
    now = _now_iso()

    # 获取 style 规则
    style_rules = []
    if ppt_style:
        rules = ppt_style.get("visual_rules", [])
        if isinstance(rules, list):
            style_rules = rules

    negative_prompt = "no real company logos, no fake screenshots, no distorted text, no watermark"

    prompts: list[ImagePromptItem] = []

    # 构建 LLM 调用所需的输入
    slide_descriptions: list[dict[str, Any]] = []
    for slide in slides:
        if not isinstance(slide, dict):
            continue
        slide_type = slide.get("type", "")
        if slide_type in ("cover", "key_signals", "news_event", "outro"):
            desc = {
                "slide_id": slide.get("slide_id", ""),
                "type": slide_type,
                "title": slide.get("title", ""),
                "message": slide.get("message", ""),
            }
            if slide_type == "news_event":
                item_id = slide.get("item_id", "")
                desc["item_id"] = item_id
                # 获取新闻详情
                if materials_by_item_id and item_id in materials_by_item_id:
                    mat = materials_by_item_id[item_id]
                    desc["news_title"] = mat.get("title", "")
                    desc["news_summary"] = mat.get("summary", "")

            slide_descriptions.append(desc)

    if not slide_descriptions:
        return {"status": "failed", "message": "没有需要生成提示词的 slide"}

    # 对每个 slide 生成提示词（使用 LLM）
    llm_config = config.get("llm", {})
    base_url = llm_config.get("base_url", "")
    model = llm_config.get("model", "")
    api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    timeout = llm_config.get("timeout", 30)

    if not base_url or not model:
        return {"status": "failed", "message": "LLM 配置不完整"}

    api_key = os.environ.get(api_key_env)
    if not api_key:
        return {"status": "failed", "message": f"环境变量 {api_key_env} 未设置"}

    # 逐个 slide 生成提示词
    total_descs = len(slide_descriptions)
    for idx, desc in enumerate(slide_descriptions):
        # 生成前检查停止标志
        if should_stop is not None and should_stop():
            return {"status": "cancelled", "message": "任务已取消"}

        slide_type = desc.get("type", "")
        slide_id = desc.get("slide_id", "")
        title = desc.get("title", "")
        message = desc.get("message", "")
        item_id = desc.get("item_id", "")
        news_title = desc.get("news_title", "")
        news_summary = desc.get("news_summary", "")

        # 构建 type 映射
        type_mapping = {
            "cover": "cover_visual",
            "key_signals": "key_signals_visual",
            "news_event": "news_event_visual",
            "outro": "outro_visual",
        }
        prompt_type = type_mapping.get(slide_type, "news_event_visual")

        # 构建 prompt
        prompt_lines = [
            "你是一个 PPT 视觉设计师。为以下 PPT 页面生成图片提示词。",
            "",
            "PPT 页面信息：",
            f"类型：{slide_type}",
            f"标题：{title}",
        ]
        if message:
            prompt_lines.append(f"核心信息：{message}")
        if news_title:
            prompt_lines.append(f"新闻标题：{news_title}")
        if news_summary:
            prompt_lines.append(f"新闻摘要：{news_summary}")

        prompt_lines.extend(
            [
                "",
                "风格规范：",
                "- 比例：16:9",
                "- 风格：clean tech editorial, modern, blue gray white",
            ]
        )
        if style_rules:
            prompt_lines.append("- 视觉规则：")
            for rule in style_rules:
                prompt_lines.append(f"  * {rule}")

        prompt_lines.extend(
            [
                "",
                "输出要求：",
                "1. 生成适合 16:9 PPT 的视觉提示词",
                "2. 不出现真实公司 logo",
                "3. 不伪造产品截图",
                "4. 不伪造真实新闻现场",
                "5. 优先使用抽象科技、组织结构、数据流、界面隐喻",
                "6. 英文 prompt 要适合生图模型",
                "7. 中文 prompt 要适合人工理解",
                "",
                "输出 JSON 格式：",
                """{
  "prompt_zh": "中文提示词...",
  "prompt_en": "English prompt...",
  "style": "clean tech editorial, ...",
  "negative_prompt": "no real logos, ..."
}""",
            ]
        )

        prompt = "\n".join(prompt_lines)

        # 生成后再次检查停止标志
        if should_stop is not None and should_stop():
            return {"status": "cancelled", "message": "任务已取消"}

        # 回调进度
        if progress_callback is not None:
            progress_callback(idx + 1, total_descs, slide_id)

        # 调用 LLM
        result = None
        for _attempt in range(2):
            try:
                response = requests.post(
                    f"{base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.4,
                    },
                    timeout=timeout,
                )
                response.raise_for_status()
                data = response.json()

                try:
                    content = data["choices"][0]["message"]["content"]
                except (KeyError, IndexError, TypeError):
                    continue

                if not isinstance(content, str):
                    continue

                parsed = _extract_json(content)
                if parsed is None:
                    continue

                result = parsed
                break

            except (requests.exceptions.Timeout, requests.exceptions.RequestException):
                continue
                continue

        if result is None:
            # 使用默认提示词
            result = {
                "prompt_zh": f"一张科技媒体风格概念图，表现 {title}",
                "prompt_en": f"An editorial technology illustration representing {title}",
                "style": "clean tech editorial, modern, blue gray white",
                "negative_prompt": negative_prompt,
            }

        prompt_id = f"visual_{slide_id}" if slide_type != "news_event" else f"visual_{item_id}"

        prompts.append(
            ImagePromptItem(
                prompt_id=prompt_id,
                slide_id=slide_id,
                type=prompt_type,
                prompt_zh=result.get("prompt_zh", ""),
                prompt_en=result.get("prompt_en", ""),
                aspect_ratio="16:9",
                style=result.get("style", "clean tech editorial, modern, blue gray white"),
                negative_prompt=result.get("negative_prompt", negative_prompt),
                status="not_generated",
                item_id=item_id if slide_type == "news_event" else None,
            )
        )

    image_prompts = ImagePromptsFile(
        date=date,
        version=1,
        items=prompts,
        created_at=now,
        updated_at=now,
        generation_id=generation_id,
    )

    prompts_dict = image_prompts.to_dict()

    if persist:
        paths.ensure_output_dir()
        write_json_atomic(paths.image_prompts_json, prompts_dict)

    return {
        "status": "done",
        "message": "图片提示词已生成",
        "image_prompt_count": len(prompts),
        "image_prompts": prompts_dict,
    }
