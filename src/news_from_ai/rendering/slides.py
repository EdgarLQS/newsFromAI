from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape


def render_slides(selected_data: dict[str, Any], config: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    items = selected_data.get("items", [])
    sections = _sections(items, config)
    env = Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        autoescape=select_autoescape(["html", "xml"]),
    )
    html = env.get_template("ppt.html.j2").render(
        selected=selected_data,
        items=items,
        sections=sections,
        css=(Path(__file__).parent / "static" / "ppt.css").read_text(encoding="utf-8"),
        js=(Path(__file__).parent / "static" / "ppt.js").read_text(encoding="utf-8"),
    )
    output_path.write_text(html, encoding="utf-8")


def _sections(items: list[dict[str, Any]], config: dict[str, Any]) -> list[dict[str, Any]]:
    by_id = {category["id"]: category for category in config["curation"]["categories"]}
    sections = []
    for category_id in config.get("display", {}).get("region_order", []):
        category_items = [item for item in items if item.get("category") == category_id]
        if category_items or category_id in by_id:
            sections.append(
                {
                    "id": category_id,
                    "name": by_id.get(category_id, {}).get("name", category_id),
                    "count": len(category_items),
                }
            )
    return sections

