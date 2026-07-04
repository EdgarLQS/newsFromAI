"""TTS text preprocessing: clean text for better speech synthesis."""

from __future__ import annotations

import re


def preprocess_for_tts(text: str) -> str:
    """Preprocess text for TTS synthesis.

    Removes URLs, markdown formatting, and special symbols.
    Collapses whitespace and strips leading/trailing spaces.
    """
    if not text:
        return ""

    result = text

    # Remove markdown links [text](url) → keep text
    result = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", result)

    # Remove URLs (http/https) → replace with "链接已省略"
    result = re.sub(r"https?://\S+", "链接已省略", result)

    # Remove markdown bold/italic markers
    result = re.sub(r"\*{1,3}", "", result)
    result = re.sub(r"_{1,3}", "", result)

    # Remove inline code backticks
    result = re.sub(r"`{1,3}", "", result)

    # Remove hashtags and mentions (keep the word after # or @)
    result = re.sub(r"#(\w+)", r"\1", result)
    result = re.sub(r"@(\w+)", r"\1", result)

    # Collapse multiple spaces into one
    result = re.sub(r"\s+", " ", result)

    # Strip leading/trailing whitespace
    result = result.strip()

    return result
