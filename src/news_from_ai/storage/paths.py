from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DatePaths:
    root: Path
    date: str

    @property
    def data_dir(self) -> Path:
        return self.root / "data" / self.date

    @property
    def output_dir(self) -> Path:
        return self.root / "output" / self.date

    @property
    def raw_json(self) -> Path:
        return self.data_dir / "raw.json"

    @property
    def candidate_json(self) -> Path:
        return self.data_dir / "candidate.json"

    @property
    def localized_candidate_json(self) -> Path:
        return self.data_dir / "localized_candidate.json"

    @property
    def selection_html(self) -> Path:
        return self.output_dir / "selection.html"

    @property
    def selected_json(self) -> Path:
        return self.output_dir / "selected.json"

    @property
    def ppt_html(self) -> Path:
        return self.output_dir / "ppt.html"

    @property
    def script_md(self) -> Path:
        return self.output_dir / "script.md"

    @property
    def script_parts_json(self) -> Path:
        return self.output_dir / "script_parts.json"

    @property
    def audio_dir(self) -> Path:
        return self.output_dir / "audio"

    @property
    def audio_manifest_json(self) -> Path:
        return self.output_dir / "audio_manifest.json"

    @property
    def audio_mp3(self) -> Path:
        return self.output_dir / "audio.mp3"

    @property
    def ppt_project_dir(self) -> Path:
        return self.output_dir / "ppt-project"

    @property
    def production_state_json(self) -> Path:
        return self.output_dir / "production_state.json"

    @property
    def event_translations_json(self) -> Path:
        return self.output_dir / "event_translations.json"

    @property
    def event_scripts_json(self) -> Path:
        return self.output_dir / "event_scripts.json"

    @property
    def ppt_outline_json(self) -> Path:
        return self.output_dir / "ppt_outline.json"

    @property
    def image_prompts_json(self) -> Path:
        return self.output_dir / "image_prompts.json"

    @property
    def ppt_style_json(self) -> Path:
        return self.output_dir / "ppt_style.json"

    @property
    def review_decisions_json(self) -> Path:
        return self.output_dir / "review_decisions.json"

    @property
    def synthesis_pack_json(self) -> Path:
        return self.output_dir / "synthesis_pack.json"

    @property
    def topic_index_json(self) -> Path:
        return self.output_dir / "topic_index.json"

    @property
    def evidence_index_json(self) -> Path:
        return self.output_dir / "evidence_index.json"

    @property
    def synthesis_state_json(self) -> Path:
        return self.output_dir / "synthesis_state.json"

    @property
    def presentation_pack_json(self) -> Path:
        return self.output_dir / "presentation_pack.json"

    @property
    def presentation_pack_state_json(self) -> Path:
        return self.output_dir / "presentation_pack_state.json"

    def presentation_deck_revision_md(self, revision: int) -> Path:
        return self.output_dir / f"presentation_deck.r{revision}.md"

    @property
    def presentation_deck_md(self) -> Path:
        try:
            if self.presentation_pack_state_json.exists():
                data = json.loads(self.presentation_pack_state_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    revision = int(data.get("revision", 0))
                    if revision > 0:
                        return self.presentation_deck_revision_md(revision)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return self.output_dir / "presentation_deck.md"

    @property
    def presentation_assets_json(self) -> Path:
        return self.output_dir / "presentation_assets.json"

    def presentation_asset_manifest_revision_json(self, revision: int) -> Path:
        return self.output_dir / f"presentation_asset_manifest.r{revision}.json"

    @property
    def presentation_asset_manifest_json(self) -> Path:
        try:
            if self.presentation_pack_state_json.exists():
                data = json.loads(self.presentation_pack_state_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    revision = int(data.get("revision", 0))
                    if revision > 0:
                        return self.presentation_asset_manifest_revision_json(revision)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return self.output_dir / "presentation_asset_manifest.json"

    def presentation_handoff_revision_json(self, revision: int) -> Path:
        return self.output_dir / f"presentation_handoff.r{revision}.json"

    def presentation_handoff_revision_md(self, revision: int) -> Path:
        return self.output_dir / f"presentation_handoff.r{revision}.md"

    @property
    def presentation_handoff_json(self) -> Path:
        try:
            if self.presentation_pack_state_json.exists():
                data = json.loads(self.presentation_pack_state_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    revision = int(data.get("revision", 0))
                    if revision > 0:
                        return self.presentation_handoff_revision_json(revision)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return self.output_dir / "presentation_handoff.json"

    @property
    def presentation_handoff_md(self) -> Path:
        try:
            if self.presentation_pack_state_json.exists():
                data = json.loads(self.presentation_pack_state_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    revision = int(data.get("revision", 0))
                    if revision > 0:
                        return self.presentation_handoff_revision_md(revision)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return self.output_dir / "presentation_handoff.md"

    def materials_manifest_revision_json(self, revision: int) -> Path:
        return self.output_dir / f"materials_manifest.r{revision}.json"

    def materials_manifest_revision_md(self, revision: int) -> Path:
        return self.output_dir / f"materials_manifest.r{revision}.md"

    @property
    def materials_manifest_json(self) -> Path:
        try:
            if self.presentation_pack_state_json.exists():
                data = json.loads(self.presentation_pack_state_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    revision = int(data.get("revision", 0))
                    if revision > 0:
                        return self.materials_manifest_revision_json(revision)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return self.output_dir / "materials_manifest.json"

    @property
    def materials_manifest_md(self) -> Path:
        try:
            if self.presentation_pack_state_json.exists():
                data = json.loads(self.presentation_pack_state_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    revision = int(data.get("revision", 0))
                    if revision > 0:
                        return self.materials_manifest_revision_md(revision)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return self.output_dir / "materials_manifest.md"

    def materials_bundle_revision_json(self, revision: int) -> Path:
        return self.output_dir / f"materials_bundle.r{revision}.json"

    def materials_bundle_revision_md(self, revision: int) -> Path:
        return self.output_dir / f"materials_bundle.r{revision}.md"

    @property
    def materials_bundle_json(self) -> Path:
        try:
            if self.presentation_pack_state_json.exists():
                data = json.loads(self.presentation_pack_state_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    revision = int(data.get("revision", 0))
                    if revision > 0:
                        return self.materials_bundle_revision_json(revision)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return self.output_dir / "materials_bundle.json"

    @property
    def materials_bundle_md(self) -> Path:
        try:
            if self.presentation_pack_state_json.exists():
                data = json.loads(self.presentation_pack_state_json.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    revision = int(data.get("revision", 0))
                    if revision > 0:
                        return self.materials_bundle_revision_md(revision)
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            pass
        return self.output_dir / "materials_bundle.md"

    def resource_snapshots_revision_json(self, revision: int) -> Path:
        return self.output_dir / f"resource_snapshots.r{revision}.json"

    def remote_resources_revision_json(self, revision: int) -> Path:
        return self.output_dir / f"remote_resources.r{revision}.json"

    def audio_part_path(self, slide: int) -> Path:
        return self.audio_dir / f"part_{slide:03d}.mp3"

    @property
    def trend_index_json(self) -> Path:
        return self.output_dir / "trend_index.json"

    @property
    def runtime_db(self) -> Path:
        return self.root / "runtime_status.db"

    @property
    def seen_titles_db(self) -> Path:
        return self.root / "seen_titles.db"

    @property
    def story_clusters_db(self) -> Path:
        return self.root / "story_clusters.db"

    @property
    def translation_cache_db(self) -> Path:
        return self.root / "translation_cache.db"

    @property
    def logs_dir(self) -> Path:
        return self.root / "logs"

    def ensure_data_dir(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)

    def ensure_output_dir(self) -> None:
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def ensure_audio_dir(self) -> None:
        self.audio_dir.mkdir(parents=True, exist_ok=True)


def date_paths(date: str, root: str | Path = ".") -> DatePaths:
    return DatePaths(root=Path(root), date=date)
