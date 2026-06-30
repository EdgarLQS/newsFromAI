"""Universal handoff bundle export for downstream consumers (v0.19)."""
from __future__ import annotations

import json
import os
import shutil
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from news_from_ai.features.presentation.assets import (
    ASSET_STATUS_ACCEPTED,
    ASSET_STATUS_REJECTED,
    ASSET_STATUS_STALE,
    ASSET_STATUS_SUGGESTED,
    PresentationAssetFile,
)
from news_from_ai.features.presentation.schema import (
    PRESENTATION_STATUS_READY,
    PRESENTATION_STATUS_STALE,
    PresentationPack,
    PresentationPackState,
)
from news_from_ai.features.synthesis.schema import EvidenceIndex, SynthesisPack, TopicIndex
from news_from_ai.storage.json_io import read_json, write_json_atomic, write_text_atomic
from news_from_ai.storage.paths import DatePaths

HANDOFF_VERSION = "presentation_handoff.v1"


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")


def _is_absolute_path_like(value: object) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urlparse(value)
    if parsed.scheme and parsed.netloc:
        return False
    return value.startswith("/") or ":\\" in value


def _assert_no_absolute_paths(value: object, path: str = "handoff") -> None:
    if isinstance(value, dict):
        for key, nested in value.items():
            _assert_no_absolute_paths(nested, f"{path}.{key}")
    elif isinstance(value, list):
        for index, nested in enumerate(value):
            _assert_no_absolute_paths(nested, f"{path}[{index}]")
    elif _is_absolute_path_like(value):
        raise ValueError(f"absolute path leaked at {path}")


def _file_name(path: Path) -> str:
    return path.name


class HandoffPreconditionError(Exception):
    """Raised when required handoff inputs are missing or inconsistent."""


class PresentationHandoffService:
    """Build a revisioned handoff bundle for downstream projects."""

    def __init__(self, paths: DatePaths) -> None:
        self.paths = paths

    def export_handoff(self, expected_revision: int) -> tuple[bool, str | dict[str, Any]]:
        try:
            loaded = self._load_ready_inputs(expected_revision)
            pack, state, assets, manifest, synthesis, topic_index, evidence_index = loaded
            handoff = self._build_handoff(
                pack=pack,
                state=state,
                assets=assets,
                manifest=manifest,
                synthesis=synthesis,
                topic_index=topic_index,
                evidence_index=evidence_index,
                deck_file_name=_file_name(
                    self.paths.presentation_deck_revision_md(expected_revision)
                ),
            )
            markdown = render_handoff_markdown(handoff)
            _assert_no_absolute_paths(handoff)

            json_path = self.paths.presentation_handoff_revision_json(expected_revision)
            md_path = self.paths.presentation_handoff_revision_md(expected_revision)
            self._write_revisioned_bundle(json_path, handoff, md_path, markdown)
            return True, {
                "file_name": _file_name(json_path),
                "markdown_file_name": _file_name(md_path),
                "pack_id": pack.pack_id,
                "revision": expected_revision,
                "handoff": handoff,
            }
        except HandoffPreconditionError as e:
            return False, str(e)

    def _load_ready_inputs(
        self,
        expected_revision: int,
    ) -> tuple[
        PresentationPack,
        PresentationPackState,
        PresentationAssetFile,
        dict[str, Any],
        SynthesisPack,
        TopicIndex,
        EvidenceIndex,
    ]:
        state = self._read_state()
        if state.status == PRESENTATION_STATUS_STALE:
            raise HandoffPreconditionError("Cannot export handoff: presentation pack is stale")
        if state.status != PRESENTATION_STATUS_READY:
            raise HandoffPreconditionError(
                f"Cannot export handoff: status is '{state.status}', must be 'ready'"
            )
        if state.revision != expected_revision:
            raise HandoffPreconditionError(
                f"Revision conflict: expected {expected_revision}, current {state.revision}"
            )

        pack = self._read_pack()
        if pack.synthesis_generation_id != state.synthesis_generation_id:
            raise HandoffPreconditionError("Presentation pack is stale — please replan first")
        if not self.paths.presentation_deck_revision_md(expected_revision).exists():
            raise HandoffPreconditionError("Cannot export handoff: missing Markdown Deck")

        assets = self._read_assets()
        if assets.status == ASSET_STATUS_STALE:
            raise HandoffPreconditionError("Cannot export handoff: presentation assets are stale")
        if assets.pack_id != pack.pack_id:
            raise HandoffPreconditionError("Asset pack_id does not match presentation pack")
        if assets.revision != expected_revision:
            raise HandoffPreconditionError("Asset revision does not match current revision")
        if assets.synthesis_generation_id != state.synthesis_generation_id:
            raise HandoffPreconditionError(
                "Asset synthesis_generation_id does not match current pack"
            )

        manifest_path = self.paths.presentation_asset_manifest_revision_json(expected_revision)
        if not manifest_path.exists():
            raise HandoffPreconditionError("Cannot export handoff: missing asset manifest")
        manifest = self._read_dict(manifest_path, "asset manifest")
        self._validate_manifest(manifest, pack, state, expected_revision)

        synthesis = self._read_synthesis()
        if synthesis.generation_id != state.synthesis_generation_id:
            raise HandoffPreconditionError("Synthesis pack changed — please replan first")
        return (
            pack,
            state,
            assets,
            manifest,
            synthesis,
            self._read_topic_index(),
            self._read_evidence_index(),
        )

    def _validate_manifest(
        self,
        manifest: dict[str, Any],
        pack: PresentationPack,
        state: PresentationPackState,
        expected_revision: int,
    ) -> None:
        if manifest.get("pack_id") != pack.pack_id:
            raise HandoffPreconditionError(
                "Asset manifest pack_id does not match presentation pack"
            )
        try:
            manifest_revision = int(manifest.get("revision", -1))
        except (TypeError, ValueError) as exc:
            raise HandoffPreconditionError("Asset manifest revision is invalid") from exc
        if manifest_revision != expected_revision:
            raise HandoffPreconditionError(
                "Asset manifest revision does not match current revision"
            )
        if manifest.get("synthesis_generation_id") != state.synthesis_generation_id:
            raise HandoffPreconditionError(
                "Asset manifest synthesis_generation_id does not match current pack"
            )

    def _read_state(self) -> PresentationPackState:
        return PresentationPackState.from_dict(
            self._read_dict(self.paths.presentation_pack_state_json, "presentation state")
        )

    def _read_pack(self) -> PresentationPack:
        return PresentationPack.from_dict(
            self._read_dict(self.paths.presentation_pack_json, "presentation pack")
        )

    def _read_assets(self) -> PresentationAssetFile:
        return PresentationAssetFile.from_dict(
            self._read_dict(self.paths.presentation_assets_json, "presentation assets")
        )

    def _read_synthesis(self) -> SynthesisPack:
        return SynthesisPack.from_dict(
            self._read_dict(self.paths.synthesis_pack_json, "synthesis pack")
        )

    def _read_topic_index(self) -> TopicIndex:
        return TopicIndex.from_dict(self._read_dict(self.paths.topic_index_json, "topic index"))

    def _read_evidence_index(self) -> EvidenceIndex:
        return EvidenceIndex.from_dict(
            self._read_dict(self.paths.evidence_index_json, "evidence index")
        )

    def _read_dict(self, path: Path, label: str) -> dict[str, Any]:
        if not path.exists():
            raise HandoffPreconditionError(f"Cannot export handoff: missing {label}")
        try:
            data = read_json(str(path))
        except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise HandoffPreconditionError(f"Cannot export handoff: invalid {label}") from exc
        if not isinstance(data, dict):
            raise HandoffPreconditionError(f"Cannot export handoff: invalid {label}")
        return data

    def _write_revisioned_bundle(
        self,
        json_path: Path,
        handoff: dict[str, Any],
        md_path: Path,
        markdown: str,
    ) -> None:
        self.paths.ensure_output_dir()
        json_backup = self._backup_existing_file(json_path)
        md_backup = self._backup_existing_file(md_path)
        try:
            write_json_atomic(str(json_path), handoff)
            write_text_atomic(md_path, markdown)
        except BaseException:
            self._restore_or_remove(json_path, json_backup)
            self._restore_or_remove(md_path, md_backup)
            raise
        else:
            self._cleanup_backup(json_backup)
            self._cleanup_backup(md_backup)

    def _backup_existing_file(self, path: Path) -> Path | None:
        if not path.exists():
            return None
        fd, backup_path_str = tempfile.mkstemp(
            dir=path.parent,
            prefix=f".{path.name}.bak.",
            suffix=".tmp",
        )
        os.close(fd)
        backup_path = Path(backup_path_str)
        shutil.copy2(path, backup_path)
        return backup_path

    def _restore_or_remove(self, path: Path, backup: Path | None) -> None:
        if backup is None:
            path.unlink(missing_ok=True)
            return
        os.replace(backup, path)

    def _cleanup_backup(self, backup: Path | None) -> None:
        if backup is None:
            return
        backup.unlink(missing_ok=True)

    def _build_handoff(
        self,
        *,
        pack: PresentationPack,
        state: PresentationPackState,
        assets: PresentationAssetFile,
        manifest: dict[str, Any],
        synthesis: SynthesisPack,
        topic_index: TopicIndex,
        evidence_index: EvidenceIndex,
        deck_file_name: str,
    ) -> dict[str, Any]:
        accepted = [asset for asset in assets.assets if asset.status == ASSET_STATUS_ACCEPTED]
        pending_count = sum(1 for asset in assets.assets if asset.status == ASSET_STATUS_SUGGESTED)
        rejected_count = sum(1 for asset in assets.assets if asset.status == ASSET_STATUS_REJECTED)
        warnings = self._build_warnings(pack, accepted, evidence_index)
        return {
            "version": HANDOFF_VERSION,
            "pack_id": pack.pack_id,
            "revision": state.revision,
            "synthesis_generation_id": state.synthesis_generation_id,
            "exported_at": _now_iso(),
            "files": {
                "presentation_pack": "presentation_pack.json",
                "markdown_deck": deck_file_name,
                "asset_manifest": f"presentation_asset_manifest.r{state.revision}.json",
            },
            "presentation": {
                "title": pack.slides[0].title if pack.slides else "",
                "audience": pack.intent.audience,
                "goal": pack.intent.goal,
                "core_message": pack.narrative.core_message,
                "slides": [self._slide_summary(slide) for slide in pack.slides],
            },
            "assets": [self._accepted_asset_to_dict(asset) for asset in accepted],
            "evidence": self._build_evidence(pack, accepted, evidence_index),
            "quality": {
                "accepted_asset_count": len(accepted),
                "review_pending_count": pending_count,
                "rejected_asset_count": rejected_count,
                "missing_evidence_count": len(warnings),
                "warnings": warnings,
            },
            "downstream_notes": [
                "JSON is the authoritative handoff contract; Markdown is for human review.",
                "Use slide_id, block_id, asset_id, and evidence refs to map downstream artifacts.",
                "This bundle does not include generated images, downloaded media, or PPTX files.",
            ],
            "source_context": {
                "synthesis_summary": synthesis.summary,
                "topic_count": len(topic_index.topics),
                "evidence_fact_count": len(evidence_index.facts),
                "asset_manifest_asset_count": len(manifest.get("assets", [])),
            },
        }

    def _accepted_asset_to_dict(self, asset: Any) -> dict[str, Any]:
        return {
            "asset_id": asset.asset_id,
            "slide_id": asset.slide_id,
            "asset_type": asset.asset_type,
            "title": asset.title,
            "prompt": asset.prompt,
            "chart_spec": asset.chart_spec,
            "source_quote": asset.source_quote,
            "evidence_refs": asset.evidence_refs,
        }

    def _slide_summary(self, slide: Any) -> dict[str, Any]:
        refs = list(dict.fromkeys(ref for block in slide.blocks for ref in block.evidence_refs))
        return {
            "slide_id": slide.slide_id,
            "slide_type": slide.slide_type,
            "title": slide.title,
            "subtitle": slide.subtitle,
            "block_count": len(slide.blocks),
            "evidence_refs": refs,
        }

    def _build_evidence(
        self,
        pack: PresentationPack,
        accepted_assets: list[Any],
        evidence_index: EvidenceIndex,
    ) -> dict[str, Any]:
        known_refs = {fact.item_id: fact.to_dict() for fact in evidence_index.facts}
        slides: list[dict[str, Any]] = []
        for slide in pack.slides:
            block_refs = [
                {"block_id": block.block_id, "refs": block.evidence_refs}
                for block in slide.blocks
                if block.evidence_refs
            ]
            if block_refs:
                slides.append({"slide_id": slide.slide_id, "blocks": block_refs})
        asset_refs = [
            {"asset_id": asset.asset_id, "slide_id": asset.slide_id, "refs": asset.evidence_refs}
            for asset in accepted_assets
            if asset.evidence_refs
        ]
        all_refs = list(
            dict.fromkeys(
                ref for slide in slides for block in slide["blocks"] for ref in block["refs"]
            )
        )
        all_refs.extend(ref for asset in asset_refs for ref in asset["refs"] if ref not in all_refs)
        return {
            "slides": slides,
            "assets": asset_refs,
            "source_refs": [self._source_ref_to_dict(ref, known_refs) for ref in all_refs],
        }

    def _source_ref_to_dict(
        self,
        ref: str,
        known_refs: dict[str, dict[str, Any]],
    ) -> dict[str, str]:
        known = known_refs.get(ref, {})
        return {
            "item_id": ref,
            "source_name": str(known.get("source_name", "")),
            "source_url": str(known.get("source_url", "")),
            "fact_id": str(known.get("fact_id", "")),
        }

    def _build_warnings(
        self,
        pack: PresentationPack,
        accepted_assets: list[Any],
        evidence_index: EvidenceIndex,
    ) -> list[str]:
        known_refs = {fact.item_id for fact in evidence_index.facts}
        warnings: list[str] = []
        for slide in pack.slides:
            for block in slide.blocks:
                for ref in block.evidence_refs:
                    if ref not in known_refs:
                        warnings.append(f"missing evidence for block {block.block_id}: {ref}")
        for asset in accepted_assets:
            for ref in asset.evidence_refs:
                if ref not in known_refs:
                    warnings.append(f"missing evidence for asset {asset.asset_id}: {ref}")
        return warnings


def render_handoff_markdown(handoff: dict[str, Any]) -> str:
    presentation = handoff.get("presentation", {})
    quality = handoff.get("quality", {})
    lines = [
        f"# {presentation.get('title', 'Presentation Handoff')}",
        "",
        f"- Pack: `{handoff.get('pack_id', '')}`",
        f"- Revision: `{handoff.get('revision', '')}`",
        f"- Synthesis: `{handoff.get('synthesis_generation_id', '')}`",
        "",
        "## Core Message",
        "",
        str(presentation.get("core_message", "") or "未填写"),
        "",
        "## Slides",
        "",
    ]
    for slide in presentation.get("slides", []):
        lines.append(
            f"- `{slide.get('slide_id')}` **{slide.get('title', '')}** "
            f"({slide.get('slide_type', '')})"
        )
        refs = slide.get("evidence_refs") or []
        if refs:
            lines.append(f"  - evidence: {', '.join(f'`{ref}`' for ref in refs)}")
    lines.extend(["", "## Accepted Assets", ""])
    assets = handoff.get("assets", [])
    if assets:
        for asset in assets:
            lines.append(
                f"- `{asset.get('asset_id')}` / `{asset.get('slide_id')}` / "
                f"{asset.get('asset_type')}: {asset.get('title', '')}"
            )
            refs = asset.get("evidence_refs") or []
            if refs:
                lines.append(f"  - evidence: {', '.join(f'`{ref}`' for ref in refs)}")
    else:
        lines.append("- 无 accepted assets。")
    lines.extend(["", "## Evidence", ""])
    for source_ref in handoff.get("evidence", {}).get("source_refs", []):
        lines.append(
            f"- `{source_ref.get('item_id', '')}` "
            f"{source_ref.get('source_name', '')} {source_ref.get('source_url', '')}".strip()
        )
    lines.extend(["", "## Pending Work", ""])
    lines.append(f"- Pending asset review: {quality.get('review_pending_count', 0)}")
    lines.append(f"- Missing evidence warnings: {quality.get('missing_evidence_count', 0)}")
    for warning in quality.get("warnings", []):
        lines.append(f"  - {warning}")
    return "\n".join(lines).strip() + "\n"
