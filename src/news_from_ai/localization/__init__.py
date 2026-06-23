"""Localization layer: LLM-based Chinese translation for English sources."""

from news_from_ai.localization.cache import TranslationCache, cleanup_expired_cache
from news_from_ai.localization.localize import (
    TranslationResult,
    detect_partial_translation,
    localize_candidate_file,
)

__all__ = [
    "TranslationCache",
    "cleanup_expired_cache",
    "localize_candidate_file",
    "TranslationResult",
    "detect_partial_translation",
]
