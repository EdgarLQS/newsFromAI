"""单条 200 字播报稿生成"""

from __future__ import annotations

import hashlib
import json
import os
import re
from typing import Any

import requests

from news_from_ai.production.state import save_script, update_script_status


def build_event_script(
    item: dict[str, Any],
    translation: dict[str, Any] | None,
    materials: dict[str, Any] | None,
    config: dict[str, Any],
    paths: Any,
    target_length: int = 200,
    style: str = "news_anchor",
    output_purpose: str = "daily_briefing",
) -> dict[str, Any]:
    """生成单条中文播报稿

    Args:
        item: 新闻条目 dict
        translation: 可选的翻译结果 dict
        materials: 可选的素材 dict
        config: LLM 配置
        paths: 路径对象
        target_length: 目标字数
        style: 播报风格

    Returns:
        {"status": "done"|"failed", "message": "...", "script": "..."}
    """
    item_id = str(item.get("id", ""))
    if not item_id:
        return {"status": "failed", "message": "item_id 为空"}

    llm_config = config.get("llm", {})

    # 确定使用的标题和摘要（优先用翻译后的）
    title = item.get("title", "")
    summary = item.get("summary", "")

    if translation:
        if translation.get("translated_title"):
            title = translation["translated_title"]
        if translation.get("translated_summary"):
            summary = translation["translated_summary"]

    # 正文摘录
    content_excerpt = ""
    if materials:
        content_excerpt = materials.get("content_excerpt", "") or ""
    if not content_excerpt and translation:
        content_excerpt = translation.get("translated_excerpt", "") or ""

    # 标签
    tags = ""
    if materials:
        raw_tags = materials.get("tags", [])
        if isinstance(raw_tags, list):
            tags = "、".join(raw_tags)

    # 来源
    source_name = item.get("source_name", "")

    # 构建 prompt
    prompt_lines = [
        "你是一个中文 AI 新闻播报编辑。请基于下面新闻素材，",
        f"生成一段约 {target_length} 字的中文口播稿。",
        "",
        "要求：",
        "1. 只使用给定素材，不要编造。",
        "2. 语言适合新闻播报，清楚、自然、有节奏。",
        "3. 结构为：事件是什么 → 背景 → 为什么重要 → 可能影响。",
        f"4. 字数控制在 {max(150, target_length - 30)} 到 {target_length + 30} 个中文字符。",
        "5. 不要使用夸张营销语。",
        "6. 不要输出标题，只输出正文。",
        f'7. 输出 JSON 格式：{{"script": "...", "tone": "{style}"}}',
        "",
        "新闻素材：",
        f"标题：{title}",
        f"来源：{source_name}",
        f"摘要：{summary}",
        f"正文摘录：{content_excerpt}",
        f"标签：{tags}",
        "",
        "请只输出 JSON，不要输出其他内容。",
    ]
    prompt = "\n".join(prompt_lines)

    # P2-7 fix: 源内容哈希统一使用原始 item 字段（而非翻译后字段），
    # 使 stale.py 的 check_script_stale 能用 item 内容校验内容是否变化。
    raw_title = str(item.get("title", ""))
    raw_summary = str(item.get("summary", ""))
    raw_content = str(
        item.get("content_excerpt", "")
        or item.get("content_text", "")
    )
    source_hash = hashlib.md5(
        f"{raw_title}|{raw_summary}|{raw_content}".encode()
    ).hexdigest()[:12]

    # Call LLM
    base_url = llm_config.get("base_url", "")
    model = llm_config.get("model", "")
    api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    timeout = llm_config.get("timeout", 30)
    max_retries = llm_config.get("max_retries", 2)

    if not base_url or not model:
        # P2-8 fix: 配置错误时写入 failed 状态
        update_script_status(paths, item_id, "failed")
        return {"status": "failed", "message": "LLM 配置不完整"}

    api_key = os.environ.get(api_key_env)
    if not api_key:
        # P2-8 fix: API key 缺失时写入 failed 状态
        update_script_status(paths, item_id, "failed")
        return {"status": "failed", "message": f"环境变量 {api_key_env} 未设置"}

    last_error = None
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
                    "temperature": 0.5,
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

            content = content.strip()

            # Parse JSON
            try:
                result = json.loads(content)
                if not isinstance(result, dict):
                    raise json.JSONDecodeError("Not an object", content, 0)
            except json.JSONDecodeError:
                json_match = re.search(r"\{.*\}", content, re.DOTALL)
                if json_match:
                    try:
                        result = json.loads(json_match.group())
                        if not isinstance(result, dict):
                            last_error = "提取的 JSON 不是对象"
                            continue
                    except json.JSONDecodeError:
                        last_error = "无法解析 LLM 返回的 JSON"
                        continue
                else:
                    last_error = "未在 LLM 响应中找到 JSON"
                    continue

            script_text = ""
            raw_script = result.get("script")
            if isinstance(raw_script, str):
                script_text = raw_script.strip()
            if not script_text:
                last_error = "播报稿内容为空"
                continue

            # 保存播报稿（script_status → draft）
            save_script(paths, item_id, script_text, source_hash,
                        target_length=target_length, output_purpose=output_purpose)

            return {
                "status": "done",
                "message": "播报稿已生成",
                "script": script_text,
            }

        except requests.exceptions.Timeout:
            last_error = "请求超时"
            continue
        except requests.exceptions.RequestException as e:
            last_error = str(e)
            if "401" in str(e) or "403" in str(e) or "429" in str(e):
                update_script_status(paths, item_id, "failed")
                return {"status": "failed", "message": f"认证或配额错误: {e}"}
            continue

    update_script_status(paths, item_id, "failed")
    return {"status": "failed", "message": f"播报稿生成失败: {last_error}"}