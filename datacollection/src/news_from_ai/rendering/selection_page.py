from __future__ import annotations

from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape


def render_selection_page(candidate_data: dict[str, Any], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    env = _env()
    template = env.get_template("selection.html.j2")
    html = template.render(
        candidate=candidate_data,
        css=_static("selection.css"),
        js=_static("selection.js"),
    )
    output_path.write_text(html, encoding="utf-8")


def _env() -> Environment:
    return Environment(
        loader=FileSystemLoader(Path(__file__).parent / "templates"),
        autoescape=select_autoescape(["html", "xml"]),
    )


def _static(name: str) -> str:
    return (Path(__file__).parent / "static" / name).read_text(encoding="utf-8")

