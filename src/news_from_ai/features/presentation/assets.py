"""Presentation Asset Layer (v0.18).

This module plans and manages lightweight asset suggestions derived from a
finalized presentation pack. It intentionally does not generate images,
download media, or build PPTX files.
"""
# ruff: noqa: E501
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from news_from_ai.features.presentation.schema import (
    PRESENTATION_STATUS_READY,
    PRESENTATION_STATUS_STALE,
    PresentationPack,
)
from news_from_ai.features.presentation.service import PresentationService
from news_from_ai.features.synthesis.schema import SynthesisPack
from news_from_ai.storage.json_io import read_json, write_json_atomic
from news_from_ai.storage.paths import DatePaths

ASSET_FILE_VERSION = "presentation_assets.v1"
ASSET_MANIFEST_VERSION = "presentation_asset_manifest.v1"

ASSET_TYPE_IMAGE_PROMPT = "image_prompt"
ASSET_TYPE_CHART_SPEC = "chart_spec"
ASSET_TYPE_SOURCE_QUOTE = "source_quote"
ASSET_TYPES = frozenset({
    ASSET_TYPE_IMAGE_PROMPT,
    ASSET_TYPE_CHART_SPEC,
    ASSET_TYPE_SOURCE_QUOTE,
})

ASSET_STATUS_SUGGESTED = "suggested"
ASSET_STATUS_ACCEPTED = "accepted"
ASSET_STATUS_REJECTED = "rejected"
ASSET_STATUS_STALE = "stale"
ASSET_STATUSES = frozenset({
    ASSET_STATUS_SUGGESTED,
    ASSET_STATUS_ACCEPTED,
    ASSET_STATUS_REJECTED,
    ASSET_STATUS_STALE,
})


def _now_iso() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")


@dataclass
class PresentationAsset:
    """A single reviewable asset suggestion for one slide."""

    asset_id: str
    slide_id: str
    asset_type: str
    status: str = ASSET_STATUS_SUGGESTED
    title: str = ""
    prompt: str = ""
    chart_spec: dict[str, Any] = field(default_factory=dict)
    source_item_id: str = ""
    source_quote: str = ""
    evidence_refs: list[str] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PresentationAsset:
        return cls(
            asset_id=str(data["asset_id"]),
            slide_id=str(data["slide_id"]),
            asset_type=str(data.get("asset_type", ASSET_TYPE_IMAGE_PROMPT)),
            status=str(data.get("status", ASSET_STATUS_SUGGESTED)),
            title=str(data.get("title", "")),
            prompt=str(data.get("prompt", "")),
            chart_spec=dict(data.get("chart_spec", {})),
            source_item_id=str(data.get("source_item_id", "")),
            source_quote=str(data.get("source_quote", "")),
            evidence_refs=[str(v) for v in data.get("evidence_refs", [])],
            notes=str(data.get("notes", "")),
        )


@dataclass
class PresentationAssetFile:
    """Stored presentation_assets.json contract."""

    pack_id: str
    revision: int
    synthesis_generation_id: str
    assets: list[PresentationAsset] = field(default_factory=list)
    version: str = ASSET_FILE_VERSION
    status: str = ASSET_STATUS_SUGGESTED
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "pack_id": self.pack_id,
            "revision": self.revision,
            "synthesis_generation_id": self.synthesis_generation_id,
            "status": self.status,
            "updated_at": self.updated_at,
            "assets": [asset.to_dict() for asset in self.assets],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PresentationAssetFile:
        return cls(
            version=str(data.get("version", ASSET_FILE_VERSION)),
            pack_id=str(data["pack_id"]),
            revision=int(data.get("revision", 0)),
            synthesis_generation_id=str(data.get("synthesis_generation_id", "")),
            status=str(data.get("status", ASSET_STATUS_SUGGESTED)),
            updated_at=str(data.get("updated_at", "")),
            assets=[PresentationAsset.from_dict(v) for v in data.get("assets", [])],
        )


def validate_assets(
    asset_file: PresentationAssetFile,
    pack: PresentationPack,
    synthesis: SynthesisPack | None,
) -> list[str]:
    """Return validation errors for asset file consistency."""
    errors: list[str] = []
    slide_ids = {slide.slide_id for slide in pack.slides}
    item_ids: set[str] = set()
    if synthesis is not None:
        for topic in synthesis.topics:
            item_ids.update(topic.items)
            for fact in topic.key_facts:
                if fact.source_item_id:
                    item_ids.add(fact.source_item_id)

    if asset_file.pack_id != pack.pack_id:
        errors.append("asset pack_id does not match current presentation pack")
    if asset_file.synthesis_generation_id != pack.synthesis_generation_id:
        errors.append("asset synthesis_generation_id does not match current presentation pack")

    seen_asset_ids: set[str] = set()
    for asset in asset_file.assets:
        if asset.asset_id in seen_asset_ids:
            errors.append(f"duplicate asset_id: {asset.asset_id}")
        seen_asset_ids.add(asset.asset_id)

        if asset.slide_id not in slide_ids:
            errors.append(f"unknown slide_id: {asset.slide_id}")
        if asset.asset_type not in ASSET_TYPES:
            errors.append(f"unknown asset_type: {asset.asset_type}")
        if asset.status not in ASSET_STATUSES:
            errors.append(f"unknown asset status: {asset.status}")
        if synthesis is not None:
            refs = list(asset.evidence_refs)
            if asset.source_item_id:
                refs.append(asset.source_item_id)
            for ref in refs:
                if ref not in item_ids:
                    errors.append(f"unknown evidence item id: {ref}")
    return errors


class PresentationAssetService:
    """Manage v0.18 presentation asset suggestions and manifests."""

    def __init__(self, paths: DatePaths) -> None:
        self.paths = paths
        self.presentation = PresentationService(paths=paths)

    def get_assets(self) -> PresentationAssetFile | None:
        if not self.paths.presentation_assets_json.exists():
            return None
        data = read_json(str(self.paths.presentation_assets_json))
        if not isinstance(data, dict):
            return None
        assets = PresentationAssetFile.from_dict(data)
        state = self.presentation.get_state()
        if (
            assets.revision != state.revision
            or assets.synthesis_generation_id != state.synthesis_generation_id
            or state.status == PRESENTATION_STATUS_STALE
        ):
            assets.status = ASSET_STATUS_STALE
            for asset in assets.assets:
                asset.status = ASSET_STATUS_STALE
        return assets

    def plan_assets(self, expected_revision: int) -> tuple[bool, str | PresentationAssetFile]:
        state = self.presentation.get_state()
        if state.status != PRESENTATION_STATUS_READY:
            return False, f"Cannot plan assets: status is '{state.status}', must be 'ready'"
        if state.revision != expected_revision:
            return False, (
                f"Revision conflict: expected {expected_revision}, current {state.revision}"
            )
        pack = self.presentation.get_pack()
        if pack is None:
            return False, "No presentation pack available"
        if pack.synthesis_generation_id != state.synthesis_generation_id:
            return False, "Presentation pack is stale — please replan first"
        synthesis = self.presentation._read_synthesis_pack()
        asset_file = self._build_asset_file(pack, state.revision, synthesis)
        self._write_assets(asset_file)
        return True, asset_file

    def save_assets(
        self,
        asset_file: PresentationAssetFile,
        expected_revision: int,
    ) -> tuple[bool, str | PresentationAssetFile]:
        state = self.presentation.get_state()
        if state.status != PRESENTATION_STATUS_READY:
            return False, f"Cannot save assets: status is '{state.status}', must be 'ready'"
        if state.revision != expected_revision:
            return False, (
                f"Revision conflict: expected {expected_revision}, current {state.revision}"
            )
        current = self.get_assets()
        if current is None:
            return False, "No presentation assets available. Plan assets first."
        if current.status == ASSET_STATUS_STALE:
            return False, "Cannot save stale presentation assets"
        if asset_file.revision != expected_revision:
            return False, "Asset revision does not match expected_revision"

        pack = self.presentation.get_pack()
        if pack is None:
            return False, "No presentation pack available"
        synthesis = self.presentation._read_synthesis_pack()
        errors = validate_assets(asset_file, pack, synthesis)
        if errors:
            return False, "; ".join(errors)
        asset_file.updated_at = _now_iso()
        self._write_assets(asset_file)
        return True, asset_file

    def export_asset_manifest(self, expected_revision: int) -> tuple[bool, str | dict[str, Any]]:
        state = self.presentation.get_state()
        if state.status != PRESENTATION_STATUS_READY:
            return False, f"Cannot export asset manifest: status is '{state.status}', must be 'ready'"
        if state.revision != expected_revision:
            return False, (
                f"Revision conflict: expected {expected_revision}, current {state.revision}"
            )
        assets = self.get_assets()
        if assets is None:
            return False, "No presentation assets available. Plan assets first."
        if assets.status == ASSET_STATUS_STALE:
            return False, "Cannot export stale presentation assets"
        pack = self.presentation.get_pack()
        if pack is None:
            return False, "No presentation pack available"
        synthesis = self.presentation._read_synthesis_pack()
        errors = validate_assets(assets, pack, synthesis)
        if errors:
            return False, "; ".join(errors)

        manifest = {
            "version": ASSET_MANIFEST_VERSION,
            "pack_id": assets.pack_id,
            "revision": assets.revision,
            "synthesis_generation_id": assets.synthesis_generation_id,
            "exported_at": _now_iso(),
            "assets": [asset.to_dict() for asset in assets.assets],
        }
        file_name = f"presentation_asset_manifest.r{state.revision}.json"
        self.paths.ensure_output_dir()
        write_json_atomic(
            str(self.paths.presentation_asset_manifest_revision_json(state.revision)),
            manifest,
        )
        return True, {
            "file_name": file_name,
            "pack_id": assets.pack_id,
            "revision": state.revision,
            "manifest": manifest,
        }

    def _write_assets(self, asset_file: PresentationAssetFile) -> None:
        self.paths.ensure_output_dir()
        write_json_atomic(str(self.paths.presentation_assets_json), asset_file.to_dict())

    def _build_asset_file(
        self,
        pack: PresentationPack,
        revision: int,
        synthesis: SynthesisPack | None,
    ) -> PresentationAssetFile:
        assets: list[PresentationAsset] = []
        quote_lookup = self._build_quote_lookup(synthesis)
        for slide_index, slide in enumerate(pack.slides, start=1):
            refs: list[str] = []
            for block in slide.blocks:
                refs.extend(block.evidence_refs)
            refs = list(dict.fromkeys(refs))

            if slide.visual_brief.strip():
                assets.append(PresentationAsset(
                    asset_id=f"asset-{slide_index:04d}-image-0001",
                    slide_id=slide.slide_id,
                    asset_type=ASSET_TYPE_IMAGE_PROMPT,
                    title=f"{slide.title} 视觉提示词".strip(),
                    prompt=slide.visual_brief.strip(),
                    evidence_refs=refs,
                ))

            metric_blocks = [block for block in slide.blocks if block.block_type in {"metric", "table"}]
            if metric_blocks:
                assets.append(PresentationAsset(
                    asset_id=f"asset-{slide_index:04d}-chart-0001",
                    slide_id=slide.slide_id,
                    asset_type=ASSET_TYPE_CHART_SPEC,
                    title=f"{slide.title} 图表规格".strip(),
                    chart_spec={
                        "title": slide.title,
                        "slide_id": slide.slide_id,
                        "blocks": [block.to_dict() for block in metric_blocks],
                    },
                    evidence_refs=refs,
                ))

            for ref_index, ref in enumerate(refs[:3], start=1):
                quote = quote_lookup.get(ref, "")
                assets.append(PresentationAsset(
                    asset_id=f"asset-{slide_index:04d}-quote-{ref_index:04d}",
                    slide_id=slide.slide_id,
                    asset_type=ASSET_TYPE_SOURCE_QUOTE,
                    title=f"{slide.title} 来源摘录".strip(),
                    source_item_id=ref,
                    source_quote=quote,
                    evidence_refs=[ref],
                ))
        return PresentationAssetFile(
            pack_id=pack.pack_id,
            revision=revision,
            synthesis_generation_id=pack.synthesis_generation_id,
            assets=assets,
            status=ASSET_STATUS_SUGGESTED,
            updated_at=_now_iso(),
        )

    def _build_quote_lookup(self, synthesis: SynthesisPack | None) -> dict[str, str]:
        if synthesis is None:
            return {}
        quotes: dict[str, str] = {}
        for topic in synthesis.topics:
            for fact in topic.key_facts:
                if fact.source_item_id and fact.source_item_id not in quotes:
                    quotes[fact.source_item_id] = fact.fact
        return quotes
