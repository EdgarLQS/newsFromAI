"""数据模型定义 — ProductionState, TranslationItem, EventScript"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# --- 允许的状态枚举 ---

REVIEW_STATUSES = frozenset({"pending", "confirmed", "rejected"})
TRANSLATION_STATUSES = frozenset({
    "unknown", "not_needed", "not_requested", "running", "done", "failed", "stale",
})
SCRIPT_STATUSES = frozenset({
    "not_started", "draft", "confirmed", "stale", "failed",
})
FINAL_SCRIPT_STATUSES = frozenset({"not_started", "ready", "stale", "failed"})
PPT_OUTLINE_STATUSES = frozenset({"not_started", "draft", "ready", "stale", "failed"})


def _validate_enum(value: str, allowed: frozenset[str], field_name: str) -> str:
    """校验枚举值，不合法则抛出 TypeError"""
    if value not in allowed:
        allowed_str = ", ".join(sorted(allowed))
        raise TypeError(
            f"{field_name}: expected one of {{{allowed_str}}}, got {value!r}"
        )
    return value


def _ensure_nonempty_str(value: Any, field_name: str) -> str:
    """确保值为非空字符串"""
    if not isinstance(value, str):
        raise TypeError(f"{field_name}: expected str, got {type(value).__name__}")
    if not value:
        raise ValueError(f"{field_name}: must not be empty")
    return value


def _ensure_str(value: Any, field_name: str) -> str:
    """确保值为字符串"""
    if not isinstance(value, str):
        raise TypeError(f"{field_name}: expected str, got {type(value).__name__}")
    return value


def _ensure_positive_int(value: Any, field_name: str) -> int:
    """确保值为正整数"""
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{field_name}: expected int, got {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{field_name}: must be non-negative, got {value}")
    return value


def _ensure_bool(value: Any, field_name: str) -> bool:
    """确保值为布尔值"""
    if not isinstance(value, bool):
        raise TypeError(f"{field_name}: expected bool, got {type(value).__name__}")
    return value


def _ensure_iso_datetime(value: Any, field_name: str) -> str:
    """确保值为 ISO 8601 格式的日期时间字符串"""
    value = _ensure_nonempty_str(value, field_name)
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field_name}: invalid ISO datetime {value!r}") from exc
    return value


@dataclass
class ProductionItemState:
    """每条新闻在制作项目中的状态"""

    item_id: str
    enabled: bool = True
    order: int = 0
    review_status: str = "pending"  # pending / confirmed / rejected
    translation_status: str = "unknown"
    # status values: unknown / not_needed / not_requested / running / done / failed / stale
    script_status: str = "not_started"  # not_started / draft / confirmed / stale / failed
    source_hash: str = ""  # P1-3 fix: 选题来源内容的哈希值，用于 reconcile 检测内容变化
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "enabled": self.enabled,
            "order": self.order,
            "review_status": self.review_status,
            "translation_status": self.translation_status,
            "script_status": self.script_status,
            "source_hash": self.source_hash,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProductionItemState:
        if not isinstance(data, dict):
            raise TypeError(
                f"ProductionItemState.from_dict: expected dict, got {type(data).__name__}"
            )
        item_id = _ensure_nonempty_str(data.get("item_id", ""), "item_id")
        enabled = _ensure_bool(data.get("enabled", True), "enabled")
        order = _ensure_positive_int(data.get("order", 0), "order")
        review_status = _validate_enum(
            _ensure_nonempty_str(data.get("review_status", "pending"), "review_status"),
            REVIEW_STATUSES, "review_status",
        )
        translation_status = _validate_enum(
            _ensure_nonempty_str(data.get("translation_status", "unknown"), "translation_status"),
            TRANSLATION_STATUSES, "translation_status",
        )
        script_status = _validate_enum(
            _ensure_nonempty_str(data.get("script_status", "not_started"), "script_status"),
            SCRIPT_STATUSES, "script_status",
        )
        source_hash = str(data.get("source_hash", ""))
        notes = str(data.get("notes", ""))
        return cls(
            item_id=item_id,
            enabled=enabled,
            order=order,
            review_status=review_status,
            translation_status=translation_status,
            script_status=script_status,
            source_hash=source_hash,
            notes=notes,
        )


@dataclass
class ProductionStateFile:
    """production_state.json 的结构"""

    date: str
    created_at: str
    updated_at: str
    version: int = 1
    final_script_status: str = "not_started"  # not_started / ready / stale / failed
    ppt_outline_status: str = "not_started"  # not_started / draft / ready / stale / failed
    items: list[ProductionItemState] = field(default_factory=list)
    ppt_generation_id: str | None = None  # v0.14.6: 关联 PPT 生成批次
    selection_generation_id: str | None = None  # v0.14.7: 关联选题生成批次

    def to_dict(self) -> dict[str, Any]:
        d = {
            "date": self.date,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "version": self.version,
            "final_script_status": self.final_script_status,
            "ppt_outline_status": self.ppt_outline_status,
            "items": [item.to_dict() for item in self.items],
        }
        if self.ppt_generation_id is not None:
            d["ppt_generation_id"] = self.ppt_generation_id
        if self.selection_generation_id is not None:
            d["selection_generation_id"] = self.selection_generation_id
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ProductionStateFile:
        if not isinstance(data, dict):
            raise TypeError(
                f"ProductionStateFile.from_dict: expected dict, got {type(data).__name__}"
            )
        date = _ensure_nonempty_str(data.get("date", ""), "date")
        created_at = _ensure_iso_datetime(data.get("created_at", ""), "created_at")
        updated_at = _ensure_iso_datetime(data.get("updated_at", ""), "updated_at")
        version = _ensure_positive_int(data.get("version", 1), "version")
        final_script_status = _validate_enum(
            _ensure_nonempty_str(
                data.get("final_script_status", "not_started"), "final_script_status",
            ),
            FINAL_SCRIPT_STATUSES, "final_script_status",
        )
        ppt_outline_status = _validate_enum(
            _ensure_nonempty_str(
                data.get("ppt_outline_status", "not_started"), "ppt_outline_status",
            ),
            PPT_OUTLINE_STATUSES, "ppt_outline_status",
        )
        raw_items = data.get("items", [])
        if not isinstance(raw_items, list):
            raise TypeError(
                f"items: expected list, got {type(raw_items).__name__}"
            )
        items = [ProductionItemState.from_dict(it) for it in raw_items]

        ppt_generation_id = data.get("ppt_generation_id")
        if ppt_generation_id is not None:
            if not isinstance(ppt_generation_id, str):
                raise TypeError(
                    f"ppt_generation_id: expected str/None, "
                    f"got {type(ppt_generation_id).__name__} ({ppt_generation_id!r})"
                )
            if not ppt_generation_id:
                raise ValueError("ppt_generation_id: must not be empty when present")

        selection_generation_id = data.get("selection_generation_id")
        if selection_generation_id is not None:
            if not isinstance(selection_generation_id, str):
                raise TypeError(
                    f"selection_generation_id: expected str/None, "
                    f"got {type(selection_generation_id).__name__} "
                    f"({selection_generation_id!r})"
                )
            if not selection_generation_id:
                raise ValueError(
                    "selection_generation_id: must not be empty when present"
                )

        return cls(
            date=date,
            created_at=created_at,
            updated_at=updated_at,
            version=version,
            final_script_status=final_script_status,
            ppt_outline_status=ppt_outline_status,
            items=items,
            ppt_generation_id=ppt_generation_id,
            selection_generation_id=selection_generation_id,
        )


@dataclass
class TranslationItem:
    """event_translations.json 中的一条翻译记录"""

    item_id: str
    source_lang: str
    target_lang: str = "zh-CN"
    translated_title: str = ""
    translated_summary: str = ""
    translated_excerpt: str = ""
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "source_lang": self.source_lang,
            "target_lang": self.target_lang,
            "translated_title": self.translated_title,
            "translated_summary": self.translated_summary,
            "translated_excerpt": self.translated_excerpt,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TranslationItem:
        if not isinstance(data, dict):
            raise TypeError(
                f"TranslationItem.from_dict: expected dict, got {type(data).__name__}"
            )
        return cls(
            item_id=_ensure_str(data.get("item_id", ""), "item_id"),
            source_lang=_ensure_str(data.get("source_lang", ""), "source_lang"),
            target_lang=_ensure_str(data.get("target_lang", "zh-CN"), "target_lang"),
            translated_title=_ensure_str(
                data.get("translated_title", ""), "translated_title"
            ),
            translated_summary=_ensure_str(
                data.get("translated_summary", ""), "translated_summary"
            ),
            translated_excerpt=_ensure_str(
                data.get("translated_excerpt", ""), "translated_excerpt"
            ),
            updated_at=_ensure_str(data.get("updated_at", ""), "updated_at"),
        )


@dataclass
class TranslationFile:
    """event_translations.json 的结构"""

    date: str
    items: list[TranslationItem] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TranslationFile:
        if not isinstance(data, dict):
            raise TypeError(
                f"TranslationFile.from_dict: expected dict, got {type(data).__name__}"
            )
        raw_items = data.get("items", [])
        if not isinstance(raw_items, list):
            raise TypeError(
                f"items: expected list, got {type(raw_items).__name__}"
            )
        items = [TranslationItem.from_dict(it) for it in raw_items]
        return cls(
            date=_ensure_str(data.get("date", ""), "date"),
            items=items,
        )


@dataclass
class EventScript:
    """event_scripts.json 中的一条播报稿"""

    item_id: str
    script: str = ""
    word_count: int = 0
    style: str = "news_anchor"
    source_hash: str = ""
    updated_at: str = ""
    target_length: int = 200  # v0.14.8: 本次生成使用的目标字数
    output_purpose: str = "daily_briefing"  # v0.14.8: 本次生成使用的用途

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "script": self.script,
            "word_count": self.word_count,
            "style": self.style,
            "source_hash": self.source_hash,
            "updated_at": self.updated_at,
            "target_length": self.target_length,
            "output_purpose": self.output_purpose,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EventScript:
        if not isinstance(data, dict):
            raise TypeError(
                f"EventScript.from_dict: expected dict, got {type(data).__name__}"
            )
        # v0.14.8 backward compat: missing target_length/output_purpose use defaults
        target_length = data.get("target_length", 200)
        if isinstance(target_length, (int, float)) and not isinstance(target_length, bool):
            target_length = max(50, min(2000, int(target_length)))
        else:
            target_length = 200

        output_purpose = str(data.get("output_purpose", "daily_briefing")) or "daily_briefing"

        return cls(
            item_id=_ensure_str(data.get("item_id", ""), "item_id"),
            script=_ensure_str(data.get("script", ""), "script"),
            word_count=_ensure_positive_int(data.get("word_count", 0), "word_count"),
            style=_ensure_str(data.get("style", "news_anchor"), "style"),
            source_hash=_ensure_str(data.get("source_hash", ""), "source_hash"),
            updated_at=_ensure_str(data.get("updated_at", ""), "updated_at"),
            target_length=target_length,
            output_purpose=output_purpose,
        )


@dataclass
class EventScriptFile:
    """event_scripts.json 的结构"""

    date: str
    items: list[EventScript] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date,
            "items": [item.to_dict() for item in self.items],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EventScriptFile:
        if not isinstance(data, dict):
            raise TypeError(
                f"EventScriptFile.from_dict: expected dict, got {type(data).__name__}"
            )
        raw_items = data.get("items", [])
        if not isinstance(raw_items, list):
            raise TypeError(
                f"items: expected list, got {type(raw_items).__name__}"
            )
        items = [EventScript.from_dict(it) for it in raw_items]
        return cls(
            date=_ensure_str(data.get("date", ""), "date"),
            items=items,
        )
