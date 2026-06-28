"""PPT 大纲生成 — 从已确认新闻和播报稿生成结构化的 PPT 大纲"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from datetime import datetime
from typing import Any

import requests

try:
    from datetime import UTC
except ImportError:
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017

from news_from_ai.ppt_outline.models import PptOutlineFile, PptSlide
from news_from_ai.ppt_outline.style import get_style
from news_from_ai.storage.json_io import write_json_atomic

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _compute_source_hash(
    enabled_items: list[dict[str, Any]],
    script_parts_text: str,
    ppt_style_raw: dict[str, Any],
) -> str:
    """计算 source_hash

    基于以下内容生成：
    - enabled 新闻的 item_id + order
    - 每条 enabled 新闻的 script 文本
    - final_script_parts 内容
    - ppt_style.json 的规范化内容 hash（关键字段）
    """
    hash_input_parts: list[str] = []

    # enabled 新闻的 item_id + order
    for item in enabled_items:
        hash_input_parts.append(f"{item.get('item_id', '')}:{item.get('order', 0)}")

        # script 文本（from event_scripts or inline）
        script = item.get("script", "")
        if script:
            hash_input_parts.append(script)

    # final_script_parts 内容
    if script_parts_text:
        hash_input_parts.append(script_parts_text)

    # ppt_style 规范化内容 hash
    style_key_fields = {
        "style_name": ppt_style_raw.get("style_name", ""),
        "aspect_ratio": ppt_style_raw.get("aspect_ratio", ""),
        "tone": ppt_style_raw.get("tone", ""),
        "layout": ppt_style_raw.get("layout", ""),
        "color_palette": json.dumps(ppt_style_raw.get("color_palette", {}), sort_keys=True),
        "visual_rules": json.dumps(ppt_style_raw.get("visual_rules", []), sort_keys=True),
    }
    hash_input_parts.append(json.dumps(style_key_fields, sort_keys=True))

    raw = "|".join(hash_input_parts)
    return hashlib.md5(raw.encode("utf-8")).hexdigest()[:12]


def build_ppt_outline(
    production_state: dict[str, Any] | None,
    event_scripts: dict[str, Any] | None,
    script_parts: dict[str, Any] | None,
    materials_by_item_id: dict[str, Any] | None,
    selected_data: dict[str, Any] | None,
    config: dict[str, Any],
    paths: Any,
    slide_mode: str = "standard",
    style_name: str = "ai_news_editorial",
    persist: bool = True,
    generation_id: str | None = None,
) -> dict[str, Any]:
    """生成 PPT 大纲

    使用 LLM 从已确认新闻和播报稿生成 PPT 内容结构。

    Args:
        persist: 是否写入文件（False 时只返回内存数据）
        generation_id: 生成批次 ID

    Returns:
        {"status": "done", ...} 或 {"status": "failed", "message": "..."}
    """
    if not production_state:
        return {"status": "failed", "message": "制作项目未初始化"}

    items = production_state.get("items", [])
    if not isinstance(items, list):
        return {"status": "failed", "message": "production_state.items 结构异常"}

    # 获取 enabled 且 confirmed 的新闻
    enabled_items = [
        it
        for it in items
        if isinstance(it, dict)
        and it.get("enabled", False)
        and it.get("review_status") == "confirmed"
        and it.get("script_status") == "confirmed"
    ]
    enabled_items.sort(key=lambda x: x.get("order", 0))

    if not enabled_items:
        return {"status": "failed", "message": "没有已确认的新闻"}

    date = str(production_state.get("date", paths.date))

    # 构建新闻输入数据
    news_inputs: list[dict[str, Any]] = []
    for pit in enabled_items:
        item_id = pit.get("item_id", "")
        script_data = None
        if event_scripts:
            script_items = event_scripts.get("items", [])
            if isinstance(script_items, list):
                for si in script_items:
                    if isinstance(si, dict) and si.get("item_id") == item_id:
                        script_data = si
                        break

        news_input = {
            "item_id": item_id,
            "order": pit.get("order", 0),
            "script": (script_data or {}).get("script", "") if script_data else "",
        }

        # 从 selected 或 materials 获取标题/摘要
        if selected_data:
            sel_items = selected_data.get("items", [])
            if isinstance(sel_items, list):
                for si in sel_items:
                    if isinstance(si, dict) and si.get("id") == item_id:
                        news_input["title"] = si.get("title", "")
                        news_input["summary"] = si.get("summary", "")
                        news_input["category"] = si.get("category", "")
                        news_input["source_name"] = si.get("source_name", "")
                        break

        news_inputs.append(news_input)

    script_text_by_item_id = {
        ni.get("item_id", ""): ni.get("script", "") for ni in news_inputs if ni.get("item_id")
    }

    # 获取 script_parts 文本（用于关键词提取）
    # script_parts 来自 script_parts.json，server.py 以 list[dict] 写入
    script_parts_text = ""
    if isinstance(script_parts, list):
        texts = []
        for p in script_parts:
            if isinstance(p, dict):
                t = p.get("text", "")
                if t:
                    texts.append(t)
        script_parts_text = "\n".join(texts)
    elif isinstance(script_parts, dict):
        parts = script_parts.get("parts", [])
        if isinstance(parts, list):
            texts = []
            for p in parts:
                if isinstance(p, dict):
                    t = p.get("text", "")
                    if t:
                        texts.append(t)
            script_parts_text = "\n".join(texts)

    # 构建 LLM prompt
    news_descriptions = []
    for ni in news_inputs:
        news_descriptions.append(
            f"- [{ni.get('order', 0)}] {ni.get('item_id', '')}: "
            f"{ni.get('title', '')} ({ni.get('category', '')})"
        )

    prompt_lines = [
        "你是一个 AI 新闻 PPT 大纲编辑。请基于以下已确认新闻和播报稿，",
        f"为 {date} 的 AI 资讯日报生成 PPT 大纲。",
        "",
        "要求：",
        "1. 中文输出，标题要短，适合 16:9 PPT。",
        "2. 每页只表达一个核心观点。",
        "3. bullets 不超过 3 条。",
        "4. 不编造新闻中没有的信息。",
        "5. 今日要点（key_signals）必须从已确认新闻中归纳，每条要点必须能追溯到至少一个 item_id。",
        "6. key_signals 固定生成 3 条（如果不足 3 条新闻，可生成 1-2 条）。",
        "7. 每条启用新闻至少有一页 news_event。",
        "",
        "已确认新闻：",
    ]
    prompt_lines.extend(news_descriptions)
    prompt_lines.extend(
        [
            "",
            "每条新闻的详细播报稿：",
        ]
    )
    for ni in news_inputs:
        if ni.get("script"):
            prompt_lines.append(
                f"[{ni.get('order', 0)}] {ni.get('item_id', '')}: {ni.get('script', '')[:300]}"
            )

    prompt_lines.extend(
        [
            "",
            "总播报稿摘要（用于提取今日要点）：",
            script_parts_text[:500] if script_parts_text else "无",
            "",
            "请输出 JSON 格式，不要输出其他内容：",
            """{
  "title": "...",
  "subtitle": "...",
  "key_signals": [
    {"text": "...", "source_item_ids": ["news_001", "news_002"]}
  ],
  "slides": [
    {
      "item_id": "...",
      "title": "...",
      "message": "...",
      "bullets": ["...", "...", "..."]
    }
  ]
}""",
        ]
    )

    prompt = "\n".join(prompt_lines)

    # 调用 LLM
    llm_config = config.get("llm", {})
    base_url = llm_config.get("base_url", "")
    model = llm_config.get("model", "")
    api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    timeout = llm_config.get("timeout", 30)
    max_retries = llm_config.get("max_retries", 2)

    if not base_url or not model:
        return {"status": "failed", "message": "LLM 配置不完整"}

    api_key = os.environ.get(api_key_env)
    if not api_key:
        return {"status": "failed", "message": f"环境变量 {api_key_env} 未设置"}

    last_error = None
    result_data = None
    for _attempt in range(max_retries + 1):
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
                    "temperature": 0.3,
                },
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()

            try:
                content = data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as e:
                last_error = f"LLM 响应结构异常: {e}"
                continue

            if not isinstance(content, str):
                last_error = f"LLM 响应不是字符串: {type(content).__name__}"
                continue

            # 提取 JSON
            parsed = _extract_json(content)
            if parsed is None:
                last_error = "LLM 响应未包含有效 JSON"
                continue

            result_data = parsed
            break

        except requests.exceptions.Timeout:
            last_error = f"LLM 请求超时 (timeout={timeout}s)"
            continue
        except requests.exceptions.RequestException as e:
            last_error = f"LLM 请求失败: {e}"
            continue

    if result_data is None:
        return {"status": "failed", "message": f"LLM 调用失败: {last_error}"}

    # 构造 PptOutlineFile
    now = _now_iso()

    # 获取 style 并计算 source_hash
    style = get_style(date, style_name)
    style_raw = style.to_dict()

    enabled_items_for_hash: list[dict[str, Any]] = []
    for pit in enabled_items:
        item_id = pit.get("item_id", "")
        pit_with_script = dict(pit)
        if item_id:
            pit_with_script["script"] = script_text_by_item_id.get(item_id, "")
        enabled_items_for_hash.append(pit_with_script)

    source_hash = _compute_source_hash(enabled_items_for_hash, script_parts_text, style_raw)

    # 构造 slides
    slides: list[PptSlide] = []
    order = 1

    # 封面
    slides.append(
        PptSlide(
            slide_id="cover",
            type="cover",
            order=order,
            title=result_data.get("title", "AI 资讯速览"),
            subtitle=date,
            message=f"今日 {len(news_inputs)} 条，重点看 {min(3, len(news_inputs))} 件事",
            speaker_note_ref="intro",
        )
    )
    order += 1

    # 今日要点
    key_signals = result_data.get("key_signals", [])
    if key_signals:
        signal_texts = [ks.get("text", "") for ks in key_signals if ks.get("text")]
        # 收集所有 source_item_ids
        all_source_ids: list[str] = []
        for ks in key_signals:
            ids = ks.get("source_item_ids", [])
            if isinstance(ids, list):
                all_source_ids.extend(ids)
        all_source_ids = list(dict.fromkeys(all_source_ids))  # 去重保留顺序

        slides.append(
            PptSlide(
                slide_id="key_signals",
                type="key_signals",
                order=order,
                title="今天最值得记住的信号",
                message="",
                bullets=signal_texts[:3],
                source_item_ids=all_source_ids,
            )
        )
        order += 1

    # 新闻事件
    for news_input in news_inputs:
        item_id = news_input.get("item_id", "")
        # 找到对应 LLM 生成的 slide
        match = None
        for s in result_data.get("slides", []):
            if isinstance(s, dict) and s.get("item_id") == item_id:
                match = s
                break

        if match:
            slide_title = match.get("title", news_input.get("title", item_id))
            slide_message = match.get("message", "")
            slide_bullets = match.get("bullets", [])
            if not isinstance(slide_bullets, list):
                slide_bullets = []
        else:
            slide_title = news_input.get("title", item_id)
            slide_message = ""
            slide_bullets = []

        if not slide_title:
            slide_title = item_id

        visual_prompt_id = f"visual_{item_id}"

        slides.append(
            PptSlide(
                slide_id=item_id,
                type="news_event",
                order=order,
                title=slide_title,
                message=slide_message,
                bullets=slide_bullets[:3],
                item_id=item_id,
                speaker_note_ref=item_id,
                visual_prompt_id=visual_prompt_id,
            )
        )
        order += 1

    # 总结/结尾
    slides.append(
        PptSlide(
            slide_id="outro",
            type="outro",
            order=order,
            title="今日总结",
            message="AI 正在从模型能力走向组织、工具和基础设施层面的重构。",
            speaker_note_ref="outro",
        )
    )

    outline = PptOutlineFile(
        date=date,
        version=1,
        title=result_data.get("title", "AI 资讯速览"),
        subtitle=result_data.get("subtitle", ""),
        source_hash=source_hash,
        slides=slides,
        created_at=now,
        updated_at=now,
        generation_id=generation_id,
    )

    outline_dict = outline.to_dict()
    style_with_gen = dict(style_raw)
    if generation_id:
        style_with_gen["generation_id"] = generation_id

    if persist:
        # 保存文件
        paths.ensure_output_dir()
        write_json_atomic(paths.ppt_outline_json, outline_dict)
        write_json_atomic(paths.ppt_style_json, style_with_gen)

    return {
        "status": "done",
        "message": "PPT 大纲已生成",
        "slide_count": len(slides),
        "news_slide_count": len(news_inputs),
        "outline": outline_dict,
        "style": style_with_gen,
    }


def _extract_json(content: str) -> dict[str, Any] | None:
    """从 LLM 响应中提取 JSON"""
    content = content.strip()

    # 尝试直接解析
    if content.startswith("{"):
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

    # 尝试提取 ```json ... ``` 块
    import re

    m = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", content, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass

    # 尝试找 { 到 }
    start = content.find("{")
    end = content.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(content[start : end + 1])
        except json.JSONDecodeError:
            pass

    return None
