"""单条按需翻译"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

from news_from_ai.production.state import save_translation, update_translation_status


def translate_item(
    item: dict[str, Any],
    fields: list[str],
    config: dict[str, Any],
    paths: Any,
) -> dict[str, Any]:
    """翻译单条新闻的指定字段

    Args:
        item: 新闻条目 dict（含 id, title, summary 等字段）
        fields: 需要翻译的字段列表 ["title", "summary", "content_excerpt"]
        config: LLM 配置
        paths: 路径对象

    Returns:
        {"status": "done"|"failed", "message": "..."}
    """
    item_id = str(item.get("id", ""))
    if not item_id:
        return {"status": "failed", "message": "item_id 为空"}

    lang = str(item.get("lang", "")).lower()
    if lang in ("zh", "zh-cn", "cn"):
        update_translation_status(paths, item_id, "not_needed")
        return {"status": "done", "message": "无需翻译"}

    # Check LLM config
    llm_config = config.get("llm", {})
    base_url = llm_config.get("base_url", "")
    model = llm_config.get("model", "")
    api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    timeout = llm_config.get("timeout", 30)
    max_retries = llm_config.get("max_retries", 2)

    if not base_url or not model:
        # P2-8 fix: 配置错误时写入 failed 状态
        update_translation_status(paths, item_id, "failed")
        return {"status": "failed", "message": "LLM 配置不完整"}

    api_key = os.environ.get(api_key_env)
    if not api_key:
        # P2-8 fix: API key 缺失时写入 failed 状态
        update_translation_status(paths, item_id, "failed")
        return {"status": "failed", "message": f"环境变量 {api_key_env} 未设置"}

    # 构建翻译内容
    title = str(item.get("title", ""))
    summary = str(item.get("summary", ""))
    content_excerpt = str(item.get("content_excerpt", ""))

    # 构建 prompt — 只翻译请求的字段
    field_instructions = []
    if "title" in fields:
        field_instructions.append(f"- 标题：{title}")
    if "summary" in fields:
        field_instructions.append(f"- 摘要：{summary}")
    if "content_excerpt" in fields:
        field_instructions.append(f"- 正文摘录：{content_excerpt}")

    if not field_instructions:
        return {"status": "failed", "message": "未指定要翻译的字段"}

    prompt = f"""你是一个专业的 AI 资讯翻译助手。请将以下英文内容翻译为中文。

要求：
1. 保留英文专有名词（如 OpenAI、GPT-5、LLM、API、Google）
2. 数字保留阿拉伯数字
3. 语言简洁通顺，适合中文播报
4. 输出 JSON 格式：
{{
  "translated_title": "翻译后的标题",
  "translated_summary": "翻译后的摘要",
  "translated_excerpt": "翻译后的正文摘录"
}}
5. 不存在的字段设置为空字符串

需要翻译的内容：
{chr(10).join(field_instructions)}

请只输出 JSON，不要输出其他内容。"""

    # Call LLM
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
                    "temperature": 0.3,
                },
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()

            # Extract content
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
                # Try to extract JSON from response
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

            def _safe_str(val: Any, default: str = "") -> str:
                return str(val).strip() if isinstance(val, str) else default

            translated_title = _safe_str(result.get("translated_title"))
            translated_summary = _safe_str(result.get("translated_summary"))
            translated_excerpt = _safe_str(result.get("translated_excerpt"))

            # Check for meaningful translation
            if "title" in fields and not translated_title:
                last_error = "翻译结果标题为空"
                continue

            # Save translation (P2-8: 只更新请求的字段，保留其他字段)
            save_translation(
                paths, item_id, lang,
                translated_title, translated_summary, translated_excerpt,
                fields_to_update=fields,
            )

            return {"status": "done", "message": "翻译完成"}

        except requests.exceptions.Timeout:
            last_error = "请求超时"
            continue
        except requests.exceptions.RequestException as e:
            last_error = str(e)
            if "401" in str(e) or "403" in str(e) or "429" in str(e):
                update_translation_status(paths, item_id, "failed")
                return {"status": "failed", "message": f"认证或配额错误: {e}"}
            continue

    update_translation_status(paths, item_id, "failed")
    return {"status": "failed", "message": f"翻译失败: {last_error}"}