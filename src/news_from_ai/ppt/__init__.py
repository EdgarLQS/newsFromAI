"""PPT project export layer: content enrichment, deck outline, project package export."""

from news_from_ai.ppt.builder import (
    DeckOutline,
    build_deck_outline,
    build_deck_outline_with_script_parts,
)
from news_from_ai.ppt.enrich import build_enriched_context
from news_from_ai.ppt.exporter import export_ppt_project
from news_from_ai.ppt.models import (
    DeckPage,
    NewsContextItem,
    PptProjectExportResult,
)

__all__ = [
    "DeckOutline",
    "DeckPage",
    "NewsContextItem",
    "PptProjectExportResult",
    "build_deck_outline",
    "build_deck_outline_with_script_parts",
    "build_enriched_context",
    "export_ppt_project",
]