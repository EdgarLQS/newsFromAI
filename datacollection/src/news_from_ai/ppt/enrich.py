"""Content enrichment for PPT project export.

Two layers:
1. Rule-based assembly (guaranteed, always available).
2. LLM enhancement (optional, degradable — falls back to rule-based).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests

from news_from_ai.ppt.models import NewsContextItem
from news_from_ai.storage.sqlite import connect

logger = logging.getLogger(__name__)


@dataclass
class LLMEnhancementResult:
    """Result of LLM enhancement attempt.

    Attributes:
        item: Enhanced NewsContextItem (or rule-based fallback on failure).
        success: Whether LLM successfully returned valid JSON.
        api_call_count: Number of actual API calls made (0 if cache hit or no API key).
        cache_hit: Whether result came from cache.
    """

    item: NewsContextItem
    success: bool
    api_call_count: int
    cache_hit: bool


class PPTEnhancementCache:
    """SQLite cache for PPT enhancement results (stores full JSON)."""

    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self._init_db()

    def _init_db(self) -> None:
        """Initialize cache table."""
        with connect(self.db_path) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS ppt_enhancement_cache (
                    cache_key TEXT PRIMARY KEY,
                    model TEXT NOT NULL,
                    title TEXT NOT NULL,
                    full_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_ppt_cache_created
                    ON ppt_enhancement_cache(created_at);
                """
            )

    def get(self, cache_key: str) -> dict[str, Any] | None:
        """Get cached enhancement result."""
        with connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT full_json FROM ppt_enhancement_cache WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
            if not row:
                return None

            try:
                cached = json.loads(row["full_json"])
            except (json.JSONDecodeError, TypeError):
                cached = None

            if not isinstance(cached, dict):
                logger.warning("Removing invalid PPT enhancement cache entry: %s", cache_key)
                conn.execute(
                    "DELETE FROM ppt_enhancement_cache WHERE cache_key = ?",
                    (cache_key,),
                )
                return None

            return cached

    def set(
        self,
        cache_key: str,
        model: str,
        title: str,
        full_json: dict[str, Any],
    ) -> None:
        """Store enhancement result in cache."""
        with connect(self.db_path) as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO ppt_enhancement_cache
                (cache_key, model, title, full_json, created_at)
                VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                """,
                (cache_key, model, title, json.dumps(full_json, ensure_ascii=False)),
            )

    def cleanup_expired(self, ttl_days: int) -> int:
        """Remove cache entries older than ttl_days. Returns number of deleted entries."""
        with connect(self.db_path) as conn:
            result = conn.execute(
                "DELETE FROM ppt_enhancement_cache WHERE created_at < datetime('now', ?)",
                (f"-{ttl_days} days",),
            )
            return result.rowcount


def _enhancement_cache_key(
    model: str, title: str, summary: str = "", source: str = ""
) -> str:
    """Compute a cache key for PPT enhancement.

    Includes model, title, summary, and source to avoid stale cache hits
    when content changes but title remains the same.
    """
    raw = f"ppt:{model}:{title}:{summary}:{source}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _safe_str_or_fallback(value: Any, fallback: str) -> str:
    """Return stripped string, or fallback if value is not a non-empty string.

    Handles None, int, list, bool — any non-str value falls through to
    fallback instead of crashing .strip().
    """
    if isinstance(value, str) and value.strip():
        return value.strip()
    return fallback


def _display_text(item: dict[str, Any], field: str) -> str:
    """Get display text (localized or original) for an item field."""
    display_field = f"display_{field}"
    return (item.get(display_field) or item.get(field) or "").strip()


def _material_list(item: dict[str, Any], field: str) -> list[str]:
    """Get material list field (tags, authors) from item, ensuring it's a list."""
    val = item.get(field, [])
    if isinstance(val, list):
        return val
    return []


def _source_name(item: dict[str, Any]) -> str:
    return (item.get("source_name") or item.get("source_id") or "未知来源").strip()


def _build_default_why_it_matters(item: dict[str, Any]) -> str:
    """Build a default 'why it matters' from category/event_status hints."""
    category = (item.get("category") or "").lower()
    status = (item.get("event_status") or "").lower()
    if category == "standalone":
        return "本日特别推荐，值得重点关注。"
    if status == "new_event":
        return "这是一条最新动态，行业影响值得关注。"
    if status == "ongoing_update":
        return "事件持续发展中，后续进展值得追踪。"
    return "这条新闻反映了当前 AI 领域的最新趋势。"


def build_rule_enriched_context(items: list[dict[str, Any]]) -> dict[str, NewsContextItem]:
    """Build enriched context purely from rule-based assembly (no LLM).

    Args:
        items: List of items from selected.json.

    Returns:
        Dict mapping item_id -> NewsContextItem.
    """
    result: dict[str, NewsContextItem] = {}
    for item in items:
        item_id = item.get("id", "")
        title = _display_text(item, "title")
        summary = _display_text(item, "summary")
        source = _source_name(item)

        # v0.10 material fields
        tags = _material_list(item, "tags")
        authors = _material_list(item, "authors")
        content_excerpt = item.get("content_excerpt") or None
        external_links = item.get("external_links", [])
        if not isinstance(external_links, list):
            external_links = []
        image_candidates = item.get("image_candidates", [])
        if not isinstance(image_candidates, list):
            image_candidates = []

        # Build source_facts that include material info when available
        source_facts = [summary] if summary else []
        if tags:
            source_facts.append(f"标签: {'、'.join(tags)}")
        if authors:
            source_facts.append(f"作者: {'、'.join(authors)}")

        ctx = NewsContextItem(
            item_id=item_id,
            deck_title=title,
            deck_summary=summary or title,
            key_points=[summary] if summary else [title],
            why_it_matters=_build_default_why_it_matters(item),
            entities=[source] + [a for a in authors if a != source],
            visual_hint="",
            source_facts=source_facts,
            # v0.10 material enhancement fields
            tags=tags,
            authors=authors,
            content_excerpt=content_excerpt,
            external_links=external_links,
            image_candidates=image_candidates,
        )
        result[item_id] = ctx
    return result


# --- LLM enhancement ---

_PPT_ENHANCE_PROMPT = """你是一个 AI 资讯播报专家。请为以下新闻生成 PPT 页面内容。

新闻标题：{title}
新闻摘要：{summary}
来源：{source_name}
标签：{tags_str}
作者：{authors_str}
内容摘录：{content_excerpt_str}

请输出 JSON：
{{
  "deck_title": "适合做 PPT 标题的简短标题",
  "deck_summary": "一页 PPT 的核心内容摘要（50 字以内）",
  "key_points": ["要点1", "要点2", "要点3"],
  "why_it_matters": "为什么这则新闻重要（30 字以内）",
  "entities": ["OpenAI", "GPT-5"],
  "visual_hint": "配图描述或版式建议（不要编造真实配图，可描述图表、排版布局等）",
  "source_facts": ["引用自来源的原始事实"]
}}

## 约束
- 不得编造标签、作者、图片或数据来源。
- source_facts 必须基于提供的新闻内容。
- 没有图片时 visual_hint 应描述版式、图表类型或抽象视觉表达。
- 标签和作者字段仅用于辅助生成，不作为核心输出。

请只输出 JSON，不要输出其他内容。"""


def _enhance_one_item_llm(
    config: dict[str, Any],
    item: dict[str, Any],
    rule_ctx: NewsContextItem,
    cache: PPTEnhancementCache | None = None,
    max_api_calls: int = -1,
    try_reserve: Callable[[int], bool] | None = None,
) -> LLMEnhancementResult:
    """Try to enhance a single news item via LLM; return rule-based on failure.

    Uses PPTEnhancementCache (stores full JSON) if provided.

    Args:
        max_api_calls: Maximum API calls allowed for this item (-1 = unlimited).
                      Limits actual retries to avoid exceeding quota.
        try_reserve: Optional callback for atomic quota reservation.
                     Called with count=1 before each API attempt.
                     If reservation fails, enhancement is skipped/exhausted.

    Returns:
        LLMEnhancementResult with success flag, actual api_call_count, and cache_hit.
    """
    llm_config = config.get("llm", {})
    base_url = llm_config.get("base_url", "")
    model = llm_config.get("model", "")
    api_key_env = llm_config.get("api_key_env", "NEWS_FROM_AI_LLM_API_KEY")
    timeout = llm_config.get("timeout", 30)
    max_retries = llm_config.get("max_retries", 2)

    api_key = os.environ.get(api_key_env)
    if not api_key:
        return LLMEnhancementResult(
            item=rule_ctx, success=False, api_call_count=0, cache_hit=False
        )

    title = _display_text(item, "title")
    summary = _display_text(item, "summary")
    source = _source_name(item)

    # Check cache first (uses PPT-specific cache that stores full JSON)
    if cache is not None:
        cache_key = _enhancement_cache_key(model, title, summary, source)
        cached = cache.get(cache_key)
        if cached:
            # Cache hit: validate via from_dict (same as LLM response path).
            # Old cache entries with corrupt/mis-typed fields degrade to the
            # LLM call rather than crashing the export.
            if isinstance(cached, dict):
                cached_merged = {
                    "item_id": rule_ctx.item_id,
                    "deck_title": _safe_str_or_fallback(
                        cached.get("deck_title"), rule_ctx.deck_title
                    ),
                    "deck_summary": _safe_str_or_fallback(
                        cached.get("deck_summary"), rule_ctx.deck_summary
                    ),
                    "key_points": (
                        cached.get("key_points") if isinstance(cached.get("key_points"), list)
                        else rule_ctx.key_points
                    ),
                    "why_it_matters": _safe_str_or_fallback(
                        cached.get("why_it_matters"), rule_ctx.why_it_matters
                    ),
                    "entities": (
                        cached.get("entities") if isinstance(cached.get("entities"), list)
                        else rule_ctx.entities
                    ),
                    "visual_hint": _safe_str_or_fallback(
                        cached.get("visual_hint"), rule_ctx.visual_hint
                    ),
                    "source_facts": (
                        cached.get("source_facts") if isinstance(cached.get("source_facts"), list)
                        else rule_ctx.source_facts
                    ),
                    # Material fields always from rule context
                    "tags": rule_ctx.tags,
                    "authors": rule_ctx.authors,
                    "content_excerpt": rule_ctx.content_excerpt,
                    "external_links": rule_ctx.external_links,
                    "image_candidates": rule_ctx.image_candidates,
                }
                try:
                    cached_item = NewsContextItem.from_dict(cached_merged)
                    return LLMEnhancementResult(
                        item=cached_item, success=True, api_call_count=0, cache_hit=True,
                    )
                except (TypeError, ValueError):
                    pass  # corrupt cache — fall through to LLM call

    tags = _material_list(item, "tags")
    authors = _material_list(item, "authors")
    content_excerpt = item.get("content_excerpt") or ""

    prompt = _PPT_ENHANCE_PROMPT.format(
        title=title,
        summary=summary or title,
        source_name=source,
        tags_str="、".join(tags) if tags else "无",
        authors_str="、".join(authors) if authors else "无",
        content_excerpt_str=content_excerpt[:200] if content_excerpt else "无",
    )

    api_call_count = 0
    # Limit retries to max_api_calls if specified
    actual_max_retries = max_retries
    if max_api_calls >= 0:
        actual_max_retries = min(max_retries, max_api_calls - 1)

    for _attempt in range(actual_max_retries + 1):
        # Check if we've exceeded quota before making another call
        if max_api_calls >= 0 and api_call_count >= max_api_calls:
            break

        # Atomic quota reservation: try to reserve 1 call before each API attempt
        if try_reserve is not None:
            if not try_reserve(1):
                if api_call_count == 0:
                    return LLMEnhancementResult(
                        item=rule_ctx, success=False, api_call_count=0, cache_hit=False
                    )
                break

        try:
            api_call_count += 1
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

            # v0.12: guard against malformed LLM responses (missing choices,
            # non-string content, etc.) — degrade to retry/rule fallback.
            try:
                content = data["choices"][0]["message"]["content"].strip()
            except (KeyError, IndexError, TypeError, AttributeError) as e:
                logger.debug("LLM response parse error: %s", e)
                continue

            # Try to parse JSON
            try:
                parsed = json.loads(content)
            except json.JSONDecodeError:
                json_match = re.search(r"\{.*\}", content, re.DOTALL)
                if json_match:
                    try:
                        parsed = json.loads(json_match.group())
                    except (json.JSONDecodeError, TypeError):
                        continue
                else:
                    continue

            # v0.12: reject non-dict JSON (list, int, null, str) —
            # .get() / .strip() calls below would crash on those.
            if not isinstance(parsed, dict):
                continue

            # Build validated NewsContextItem by merging LLM-enhanced fields
            # over rule context. _safe_str_or_fallback prevents crashes when
            # the LLM returns non-string values (e.g. {"deck_title": 42}).
            # from_dict() provides the final type validation layer.
            merged = {
                "item_id": rule_ctx.item_id,
                "deck_title": _safe_str_or_fallback(
                    parsed.get("deck_title"), rule_ctx.deck_title
                ),
                "deck_summary": _safe_str_or_fallback(
                    parsed.get("deck_summary"), rule_ctx.deck_summary
                ),
                "key_points": (
                    parsed.get("key_points") if isinstance(parsed.get("key_points"), list)
                    else rule_ctx.key_points
                ),
                "why_it_matters": _safe_str_or_fallback(
                    parsed.get("why_it_matters"), rule_ctx.why_it_matters
                ),
                "entities": (
                    parsed.get("entities") if isinstance(parsed.get("entities"), list)
                    else rule_ctx.entities
                ),
                "visual_hint": _safe_str_or_fallback(
                    parsed.get("visual_hint"), rule_ctx.visual_hint
                ),
                "source_facts": (
                    parsed.get("source_facts") if isinstance(parsed.get("source_facts"), list)
                    else rule_ctx.source_facts
                ),
                # Material fields always from rule context (not LLM-generated)
                "tags": rule_ctx.tags,
                "authors": rule_ctx.authors,
                "content_excerpt": rule_ctx.content_excerpt,
                "external_links": rule_ctx.external_links,
                "image_candidates": rule_ctx.image_candidates,
            }
            try:
                enhanced = NewsContextItem.from_dict(merged)
            except (TypeError, ValueError) as e:
                logger.debug("LLM enhancement field validation failed: %s", e)
                continue

            # Cache successful result (non-blocking, stores full JSON)
            if cache is not None:
                try:
                    cache.set(
                        _enhancement_cache_key(model, title, summary, source),
                        model,
                        title,
                        parsed,
                    )
                except Exception:
                    pass

            return LLMEnhancementResult(
                item=enhanced, success=True, api_call_count=api_call_count, cache_hit=False
            )

        except requests.exceptions.Timeout:
            continue
        except requests.exceptions.RequestException as e:
            # Auth/quota errors are fatal
            if "401" in str(e) or "403" in str(e):
                return LLMEnhancementResult(
                    item=rule_ctx, success=False, api_call_count=api_call_count, cache_hit=False
                )
            continue

    return LLMEnhancementResult(
        item=rule_ctx, success=False, api_call_count=api_call_count, cache_hit=False
    )


def build_enriched_context(
    config: dict[str, Any],
    items: list[dict[str, Any]],
    remaining_api_calls: int = -1,
    cache: PPTEnhancementCache | None = None,
    try_reserve: Callable[[int], bool] | None = None,
) -> tuple[dict[str, NewsContextItem], str]:
    """Build enriched context for all items.

    Always starts with rule-based assembly, then attempts LLM enhancement.
    LLM is non-blocking: failure or quota exhaustion falls back to rule mode.

    Args:
        config: Full configuration from config.yaml.
        items: List of items from selected.json.
        remaining_api_calls: Remaining LLM API calls for today (-1 = unlimited).
                             Used as a soft check when try_reserve is not provided.
        cache: Optional PPTEnhancementCache instance for caching results.
        try_reserve: Optional atomic quota reservation callback.
                     When provided, preferred over remaining_api_calls soft check.
                     Called with count=1 before each item's enhancement attempt.

    Returns:
        Tuple of (item_id -> NewsContextItem, enrichment_mode).
        enrichment_mode is "llm" if any LLM call succeeded, "rule" otherwise.
    """
    # Phase 1: rule-based baseline
    context = build_rule_enriched_context(items)

    # Phase 2: try LLM enhancement (non-blocking)
    total_api_calls = 0
    any_llm = False

    for item in items:
        item_id = item.get("id", "")
        rule_ctx = context[item_id]

        # Check remaining quota before trying
        if remaining_api_calls >= 0 and total_api_calls >= remaining_api_calls:
            break

        # Calculate remaining quota for this item
        item_max_calls = -1  # unlimited
        if remaining_api_calls >= 0:
            item_max_calls = remaining_api_calls - total_api_calls

        result = _enhance_one_item_llm(
            config, item, rule_ctx, cache=cache, max_api_calls=item_max_calls,
            try_reserve=try_reserve,
        )

        # Use actual api_call_count from result (accounts for retries)
        total_api_calls += result.api_call_count

        # Use success flag instead of deck_title comparison
        if result.success:
            any_llm = True
            context[item_id] = result.item

    enrichment_mode = "llm" if any_llm else "rule"
    return context, enrichment_mode
