"""LLM-based localization: translate English titles/summaries to Chinese."""

from __future__ import annotations

import copy
import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import requests

from news_from_ai.localization.cache import TranslationCache, TranslationQuota, compute_cache_key
from news_from_ai.models.candidate import CandidateFile, CandidateItem


@dataclass
class TranslationResult:
    """Result of LLM translation attempt."""

    display_title: str | None
    display_summary: str | None
    status: str  # success / partial / failed / pending
    error: str | None = None
    cache_hit: bool = False  # Whether this result came from cache
    api_calls: int = 0  # Number of actual API calls made (including retries)


def detect_partial_translation(original_text: str, translated_text: str) -> bool:
    """Detect if translation result is partial (too much English or too similar to original).

    Returns True if translation should be marked as partial.
    Conditions (OR logic):
    1. More than 50% of words are English
    2. Similarity to original > 0.8
    """
    if not translated_text:
        return True

    # Condition 1: Check English word ratio
    words = translated_text.split()
    if words:
        en_words = sum(1 for w in words if re.match(r"^[a-zA-Z]+$", w))
        en_ratio = en_words / len(words)
        if en_ratio > 0.5:
            return True

    # Condition 2: Check similarity to original
    similarity = SequenceMatcher(None, original_text, translated_text).ratio()
    if similarity > 0.8:
        return True

    return False


def build_translation_prompt(title: str, summary: str) -> str:
    """Build prompt for LLM translation."""
    return f"""你是一个专业的 AI 资讯翻译助手。请将以下英文标题和摘要翻译为中文。

要求：
1. 保留英文专有名词（如 OpenAI、GPT-5、LLM、API）
2. 数字保留阿拉伯数字
3. 语言简洁，适合播报
4. 输出 JSON 格式：{{"display_title": "...", "display_summary": "..."}}

标题：{title}
摘要：{summary}

请只输出 JSON，不要输出其他内容。"""


def call_llm_translation(
    config: dict[str, Any],
    title: str,
    summary: str,
    cache: TranslationCache,
    remaining_calls: int = 100,
    try_reserve: Callable[[int], bool] | None = None,
) -> TranslationResult:
    """Call LLM to translate title and summary to Chinese.

    Args:
        config: LLM configuration from config.yaml
        title: Original English title
        summary: Original English summary
        cache: Translation cache instance
        remaining_calls: Remaining daily API call budget. If <= 0,
            the call is skipped and returned as "pending" so it can
            be retried later. This prevents retries from exceeding the
            daily_limit quota.

    Returns:
        TranslationResult with display_title, display_summary, and status
    """
    llm_config = config.get("llm", {})
    base_url = llm_config.get("base_url", "")
    model = llm_config.get("model", "")
    api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    timeout = llm_config.get("timeout", 30)
    max_retries = llm_config.get("max_retries", 2)

    # Check cache first
    cache_key = compute_cache_key(model, title, summary)
    cached = cache.get(cache_key)
    if cached:
        return TranslationResult(
            display_title=cached["display_title"],
            display_summary=cached["display_summary"],
            status="success",  # Cache hit is always success
            cache_hit=True,
            api_calls=0,  # No API call needed
        )

    # If no budget remaining, skip (so item stays pending for next run)
    if remaining_calls <= 0:
        return TranslationResult(
            display_title=None,
            display_summary=None,
            status="pending",
            error="Daily limit reached, skipped for retry",
            api_calls=0,
        )

    # Get API key from environment
    api_key = os.environ.get(api_key_env)
    if not api_key:
        return TranslationResult(
            display_title=None,
            display_summary=None,
            status="failed",
            error=f"Environment variable {api_key_env} not set",
            api_calls=0,  # No API call made
        )

    # Build prompt
    prompt = build_translation_prompt(title, summary)

    # Cap retries to remaining budget (at least 1 attempt)
    actual_max_retries = min(max_retries, max(0, remaining_calls - 1))

    # Call LLM API with retries
    last_error = None
    actual_api_calls = 0
    for _attempt in range(actual_max_retries + 1):
        # Atomic quota reservation (concurrency-safe hard cap)
        if try_reserve is not None:
            if not try_reserve(1):
                # Budget exhausted — stop here
                if actual_api_calls == 0:
                    return TranslationResult(
                        display_title=None,
                        display_summary=None,
                        status="pending",
                        error="Daily limit reached",
                        api_calls=0,
                    )
                break
        elif actual_api_calls >= remaining_calls:
            # No try_reserve callback, fall back to soft check
            if actual_api_calls == 0:
                return TranslationResult(
                    display_title=None,
                    display_summary=None,
                    status="pending",
                    error="Daily limit reached",
                    api_calls=0,
                )
            break

        try:
            actual_api_calls += 1
            response = requests.post(
                f"{base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.3,
                },
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()

            # Extract content from response — handle malformed structure
            try:
                content = data["choices"][0]["message"]["content"]
            except (KeyError, IndexError, TypeError) as e:
                return TranslationResult(
                    display_title=None,
                    display_summary=None,
                    status="failed",
                    error=f"Unexpected LLM response structure: {e}",
                    api_calls=actual_api_calls,
                )
            if not isinstance(content, str):
                return TranslationResult(
                    display_title=None,
                    display_summary=None,
                    status="failed",
                    error=f"LLM response content is not a string: {type(content).__name__}",
                    api_calls=actual_api_calls,
                )
            content = content.strip()

            # Try to parse JSON
            try:
                result = json.loads(content)
                # json.loads accepts any valid JSON (list, int, str, etc.).
                # If the result is not a dict, result.get(...) would raise
                # AttributeError — treat as parse failure and fall through
                # to regex-based extraction.
                if not isinstance(result, dict):
                    raise json.JSONDecodeError("JSON is not an object", content, 0)
                raw_title = result.get("display_title")
                raw_summary = result.get("display_summary")
                display_title = raw_title.strip() if isinstance(raw_title, str) else ""
                display_summary = raw_summary.strip() if isinstance(raw_summary, str) else ""
            except json.JSONDecodeError:
                # Try to extract JSON from response (handle nested objects)
                json_match = re.search(r"\{.*\}", content, re.DOTALL)
                if json_match:
                    try:
                        result = json.loads(json_match.group())
                        if not isinstance(result, dict):
                            return TranslationResult(
                                display_title=None,
                                display_summary=None,
                                status="failed",
                                error="Extracted JSON is not an object",
                                api_calls=actual_api_calls,
                            )
                        raw_title = result.get("display_title")
                        raw_summary = result.get("display_summary")
                        display_title = raw_title.strip() if isinstance(raw_title, str) else ""
                        display_summary = (
                            raw_summary.strip() if isinstance(raw_summary, str) else ""
                        )
                    except json.JSONDecodeError:
                        return TranslationResult(
                            display_title=None,
                            display_summary=None,
                            status="failed",
                            error="Failed to extract JSON from LLM response",
                            api_calls=actual_api_calls,
                        )
                else:
                    return TranslationResult(
                        display_title=None,
                        display_summary=None,
                        status="failed",
                        error="No JSON found in LLM response",
                        api_calls=actual_api_calls,
                    )

            # Check for empty results
            if not display_title or not display_summary:
                return TranslationResult(
                    display_title=None,
                    display_summary=None,
                    status="failed",
                    error="LLM returned empty display_title or display_summary",
                    api_calls=actual_api_calls,  # API was called
                )

            # Check for partial translation
            original_combined = f"{title} {summary}"
            translated_combined = f"{display_title} {display_summary}"
            is_partial = detect_partial_translation(original_combined, translated_combined)

            # Only cache successful translations, not partial ones
            # Partial translations can be retried with --force
            if not is_partial:
                cache.set(cache_key, model, title, display_title, display_summary)

            return TranslationResult(
                display_title=display_title,
                display_summary=display_summary,
                status="partial" if is_partial else "success",
                api_calls=actual_api_calls,  # API was called
            )

        except requests.exceptions.Timeout:
            last_error = "Request timeout"
            continue
        except requests.exceptions.RequestException as e:
            last_error = str(e)
            # Check for auth/quota errors
            if "401" in str(e) or "403" in str(e) or "429" in str(e):
                return TranslationResult(
                    display_title=None,
                    display_summary=None,
                    status="failed",
                    error=f"Authentication or quota error: {e}",
                    api_calls=actual_api_calls,  # API was called
                )
            continue

    # All retries exhausted - keep as pending for incremental retry
    return TranslationResult(
        display_title=None,
        display_summary=None,
        status="pending",
        error=f"Failed after {max_retries} retries: {last_error}",
        api_calls=actual_api_calls,
    )


def localize_candidate_file(
    config: dict[str, Any],
    candidate_file: CandidateFile,
    cache_db: str | Path,
) -> tuple[CandidateFile, dict[str, int]]:
    """Localize all English items in candidate file.

    Args:
        config: Full configuration from config.yaml
        candidate_file: Candidate file to localize (not modified)
        cache_db: Path to translation cache database

    Returns:
        Tuple of (NEW localized candidate file, stats dict)
    """
    # Deep copy to avoid modifying input
    result_file = copy.deepcopy(candidate_file)

    llm_config = config.get("llm", {})
    daily_limit = llm_config.get("daily_limit", 100)
    ttl_days = llm_config.get("cache_ttl_days", 7)

    # Initialize cache and cleanup expired entries
    cache = TranslationCache(cache_db)
    cache.cleanup_expired(ttl_days)

    # Reset any interrupted translations
    for category in result_file.categories.values():
        for item in category.items:
            if item.translation_status == "translating":
                item.translation_status = "pending"

    # Collect all English items that need translation
    en_items_to_translate: list[CandidateItem] = []
    total_en_items = 0  # Count all English items
    for category in result_file.categories.values():
        for item in category.items:
            if item.lang == "en":
                total_en_items += 1
                if item.translation_status in ("pending", "failed"):
                    en_items_to_translate.append(item)
                elif item.translation_status == "skipped":
                    # Should not happen for English items, but handle it
                    item.translation_status = "pending"
                    en_items_to_translate.append(item)

    # Sort by score descending (prioritize high-quality items)
    en_items_to_translate.sort(key=lambda x: x.score, reverse=True)

    # Independent daily quota tracker (persisted in SQLite, survives force-run)
    quota = TranslationQuota(cache_db, daily_limit)

    # Translate items
    stats = {
        "total_en": total_en_items,  # Total English items in candidate
        "to_translate": len(en_items_to_translate),  # Items needing translation
        "translated": 0,
        "cache_hits": 0,
        "api_calls": quota.today_calls,  # Real cumulative count from SQLite
        "success": 0,
        "partial": 0,
        "failed": 0,
        "pending": 0,  # Items kept as pending for retry
    }

    for item in en_items_to_translate:
        result = call_llm_translation(
            config, item.title, item.summary, cache,
            remaining_calls=quota.remaining,
            try_reserve=quota.try_reserve,
        )

        # Track cache hits vs actual API calls
        if result.cache_hit:
            stats["cache_hits"] += 1
        if result.api_calls > 0:
            # try_reserve inside call_llm_translation already atomically
            # reserved the quota — no separate record_call needed.
            stats["api_calls"] += result.api_calls

        item.translation_status = result.status
        if result.status in ("success", "partial"):
            item.display_title = result.display_title
            item.display_summary = result.display_summary
            stats["translated"] += 1
            if result.status == "success":
                stats["success"] += 1
            else:
                stats["partial"] += 1
        elif result.status == "pending":
            # Cache miss when quota exhausted, or network errors — keep for retry
            stats["pending"] += 1
        else:
            # Actual failures (auth errors, invalid JSON, etc.)
            stats["failed"] += 1

    # Set Chinese items to skipped
    for category in result_file.categories.values():
        for item in category.items:
            if item.lang == "zh":
                item.display_title = item.title
                item.display_summary = item.summary
                item.translation_status = "skipped"

    return result_file, stats
