from __future__ import annotations

from news_from_ai.config.loader import load_config
from news_from_ai.rendering.script import render_script
from news_from_ai.rendering.selection_page import render_selection_page
from news_from_ai.rendering.slides import render_slides
from news_from_ai.storage.json_io import read_json


def test_render_selection_page(fixture_dir, tmp_path) -> None:
    candidate = read_json(fixture_dir / "candidate_sample.json")
    output = tmp_path / "selection.html"
    render_selection_page(candidate, output)
    html = output.read_text(encoding="utf-8")
    assert "AI 资讯速览" in html
    assert "OpenAI launches GPT-5" in html


def test_render_slides_and_script(fixture_dir, tmp_path) -> None:
    config = load_config("config.yaml")
    selected = read_json(fixture_dir / "selected_sample.json")
    ppt = tmp_path / "ppt.html"
    script = tmp_path / "script.md"
    parts = tmp_path / "script_parts.json"
    render_slides(selected, config, ppt)
    render_script(selected, script, parts)
    assert "OpenAI launches GPT-5" in ppt.read_text(encoding="utf-8")
    assert "文字稿" in script.read_text(encoding="utf-8")
    assert read_json(parts)[0]["title"] == "开场"

