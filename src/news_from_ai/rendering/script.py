from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from news_from_ai.models.selected import ScriptPart
from news_from_ai.storage.json_io import write_json_atomic


def render_script(selected_data: dict[str, Any], script_path: Path, parts_path: Path) -> None:
    script_path.parent.mkdir(parents=True, exist_ok=True)
    parts = _parts(selected_data)
    lines = [f"# AI 资讯速览 · {selected_data['date']} · 文字稿", ""]
    for part in parts:
        lines.extend([f"## {part.title}", part.text, f"[约 {part.est_s} 秒]", ""])
    script_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    write_json_atomic(parts_path, [part.to_dict() for part in parts])


def estimate_duration(text: str) -> int:
    """Estimate narration duration in seconds based on text content.

    Formula: max(12, min(45, round(chinese_chars / 4.5 + english_words / 2.8)))
    """
    if not text:
        return 12
    chinese_chars = len(re.findall(r"[一-鿿]", text))
    english_words = len(re.findall(r"[a-zA-Z]+", text))
    duration = round(chinese_chars / 4.5 + english_words / 2.8)
    return max(12, min(45, duration))


def _template_for(item: dict[str, Any]) -> str:
    """Return the text template for a news item based on its event_status and category."""
    category = item.get("category", "")
    event_status = item.get("event_status", "")

    if category == "standalone":
        return "特别推荐：{title}。{summary} 来自 {source_name}。"
    if event_status == "new_event":
        return "最新消息：{title}。{summary} 来自 {source_name}。"
    if event_status == "ongoing_update":
        return "事件进展：{title}。{summary} 来自 {source_name}。"
    return "{title}。{summary} 来源：{source_name}。"


def _parts(selected_data: dict[str, Any]) -> list[ScriptPart]:
    items = selected_data.get("items", [])
    parts = [
        ScriptPart(
            slide=1,
            title="开场",
            text=(
                f"大家好，欢迎收听今日 AI 资讯速览。今天是 {selected_data['date']}。"
                f"今日精选 {len(items)} 条 AI 资讯带给大家。"
            ),
            est_s=10,
        )
    ]
    for index, item in enumerate(items, start=2):
        title = item.get("display_title") or item.get("title", "")
        summary = item.get("display_summary") or item.get("summary", "")
        template = _template_for(item)
        text = template.format(
            title=title,
            summary=summary or title,
            source_name=item.get("source_name", ""),
        )
        parts.append(
            ScriptPart(
                slide=index,
                title=title or f"第 {index - 1} 条",
                text=text,
                est_s=estimate_duration(text),
            )
        )
    parts.append(
        ScriptPart(
            slide=len(items) + 2,
            title="结束语",
            text="以上就是今日 AI 资讯速览的全部内容，感谢收听，我们明天见。",
            est_s=8,
        )
    )
    return parts
