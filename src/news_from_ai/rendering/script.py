from __future__ import annotations

from pathlib import Path
from typing import Any

from news_from_ai.models.selected import ScriptPart
from news_from_ai.storage.json_io import write_json


def render_script(selected_data: dict[str, Any], script_path: Path, parts_path: Path) -> None:
    script_path.parent.mkdir(parents=True, exist_ok=True)
    parts = _parts(selected_data)
    lines = [f"# AI 资讯速览 · {selected_data['date']} · 文字稿", ""]
    for part in parts:
        lines.extend([f"## {part.title}", part.text, f"[约 {part.est_s} 秒]", ""])
    script_path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    write_json(parts_path, [part.to_dict() for part in parts])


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
        # Use display_title/display_summary if available, fallback to title/summary
        display_title = item.get("display_title") or item.get("title", "")
        display_summary = item.get("display_summary") or item.get("summary", "")
        title = display_title
        summary = display_summary or title
        text = f"{title}。{summary} 来源：{item.get('source_name', '')}。"
        parts.append(
            ScriptPart(
                slide=index,
                title=title or f"第 {index - 1} 条",
                text=text,
                est_s=30,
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
