from __future__ import annotations

from news_from_ai.cli import main


def test_render_output_accepts_downloaded_selected_path(fixture_dir, tmp_path) -> None:
    selected = fixture_dir / "selected_sample.json"
    exit_code = main(
        [
            "--root",
            str(tmp_path),
            "render-output",
            "--date",
            "2026-06-23",
            "--selected",
            str(selected),
        ]
    )
    assert exit_code == 0
    assert (tmp_path / "output" / "2026-06-23" / "ppt.html").exists()
    assert (tmp_path / "output" / "2026-06-23" / "script.md").exists()
