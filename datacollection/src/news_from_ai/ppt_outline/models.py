"""数据模型定义 — PptSlide, PptOutlineFile, ImagePromptItem, ImagePromptsFile, PptStyleFile"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# --- 合法值枚举 ---

SLIDE_TYPES = frozenset(
    {
        "cover",
        "key_signals",
        "section",
        "news_event",
        "summary",
        "outro",
    }
)
IMAGE_PROMPT_TYPES = frozenset(
    {
        "cover_visual",
        "key_signals_visual",
        "section_visual",
        "news_event_visual",
        "summary_visual",
        "outro_visual",
    }
)
PPTLINE_OUTLINE_STATUSES = frozenset(
    {
        "not_started",
        "draft",
        "ready",
        "stale",
        "failed",
    }
)
IMAGE_PROMPT_STATUSES = frozenset(
    {
        "not_generated",
        "stale",
        "generated",
        "selected",
        "rejected",
    }
)
SLIDE_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
GENERATION_ID_PATTERN = re.compile(r"^pptgen_[0-9a-f]{32}$")


def _ensure_generation_id(value: Any, field_name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{field_name}: expected str/None, got {type(value).__name__}")
    if not GENERATION_ID_PATTERN.fullmatch(value):
        raise ValueError(
            f"{field_name}: must match 'pptgen_<32hex>' or be None, got {value!r}"
        )
    return value


def _validate_enum(value: str, allowed: frozenset[str], field_name: str) -> str:
    if value not in allowed:
        allowed_str = ", ".join(sorted(allowed))
        raise TypeError(f"{field_name}: expected one of {{{allowed_str}}}, got {value!r}")
    return value


def _ensure_nonempty_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name}: expected str, got {type(value).__name__}")
    if not value:
        raise ValueError(f"{field_name}: must not be empty")
    return value


def _ensure_str(value: Any, field_name: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{field_name}: expected str, got {type(value).__name__}")
    return value


def _ensure_positive_int(value: Any, field_name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{field_name}: expected int, got {type(value).__name__}")
    if value < 0:
        raise ValueError(f"{field_name}: must be non-negative, got {value}")
    return value


def _ensure_bool(value: Any, field_name: str) -> bool:
    if not isinstance(value, bool):
        raise TypeError(f"{field_name}: expected bool, got {type(value).__name__}")
    return value


def _ensure_iso_datetime(value: Any, field_name: str) -> str:
    value = _ensure_nonempty_str(value, field_name)
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field_name}: invalid ISO datetime {value!r}") from exc
    return value


def _ensure_safe_slide_id(value: Any, field_name: str) -> str:
    value = _ensure_nonempty_str(value, field_name)
    if not SLIDE_ID_PATTERN.fullmatch(value):
        raise ValueError(
            f"{field_name}: must match {SLIDE_ID_PATTERN.pattern!r}, got {value!r}"
        )
    return value


@dataclass
class PptSlide:
    """PPT 中的一页"""

    slide_id: str
    type: str  # cover / key_signals / section / news_event / summary / outro
    order: int
    title: str
    message: str = ""
    subtitle: str = ""
    bullets: list[str] = field(default_factory=list)
    item_id: str | None = None
    source_item_ids: list[str] = field(default_factory=list)  # 用于 key_signals 汇总页
    speaker_note_ref: str | None = None
    visual_prompt_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "slide_id": self.slide_id,
            "type": self.type,
            "order": self.order,
            "title": self.title,
        }
        if self.message:
            d["message"] = self.message
        if self.subtitle:
            d["subtitle"] = self.subtitle
        if self.bullets:
            d["bullets"] = self.bullets
        if self.item_id is not None:
            d["item_id"] = self.item_id
        if self.source_item_ids:
            d["source_item_ids"] = self.source_item_ids
        if self.speaker_note_ref is not None:
            d["speaker_note_ref"] = self.speaker_note_ref
        if self.visual_prompt_id is not None:
            d["visual_prompt_id"] = self.visual_prompt_id
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PptSlide:
        if not isinstance(data, dict):
            raise TypeError(f"PptSlide.from_dict: expected dict, got {type(data).__name__}")
        slide_id = _ensure_safe_slide_id(data.get("slide_id", ""), "slide_id")
        stype = _validate_enum(
            _ensure_nonempty_str(data.get("type", ""), "type"),
            SLIDE_TYPES,
            "type",
        )
        order = _ensure_positive_int(data.get("order", 0), "order")
        title = _ensure_nonempty_str(data.get("title", ""), "title")

        message = _ensure_str(data.get("message", ""), "message")
        subtitle = _ensure_str(data.get("subtitle", ""), "subtitle")

        raw_bullets = data.get("bullets", [])
        if not isinstance(raw_bullets, list):
            raise TypeError(f"bullets: expected list, got {type(raw_bullets).__name__}")
        bullets = [_ensure_str(b, "bullets[]") for b in raw_bullets]

        item_id = data.get("item_id")
        if item_id is not None and not isinstance(item_id, str):
            raise TypeError(f"item_id: expected str/None, got {type(item_id).__name__}")

        raw_source_ids = data.get("source_item_ids", [])
        if not isinstance(raw_source_ids, list):
            raise TypeError(f"source_item_ids: expected list, got {type(raw_source_ids).__name__}")
        source_item_ids = [_ensure_str(sid, "source_item_ids[]") for sid in raw_source_ids]

        speaker_note_ref = data.get("speaker_note_ref")
        if speaker_note_ref is not None and not isinstance(speaker_note_ref, str):
            raise TypeError(
                f"speaker_note_ref: expected str/None, got {type(speaker_note_ref).__name__}"
            )

        visual_prompt_id = data.get("visual_prompt_id")
        if visual_prompt_id is not None and not isinstance(visual_prompt_id, str):
            raise TypeError(
                f"visual_prompt_id: expected str/None, got {type(visual_prompt_id).__name__}"
            )

        return cls(
            slide_id=slide_id,
            type=stype,
            order=order,
            title=title,
            message=message,
            subtitle=subtitle,
            bullets=bullets,
            item_id=item_id,
            source_item_ids=source_item_ids,
            speaker_note_ref=speaker_note_ref,
            visual_prompt_id=visual_prompt_id,
        )


@dataclass
class PptOutlineFile:
    """ppt_outline.json 的结构

    outline_status 已移除 — 状态统一由 production_state.ppt_outline_status 管理。
    """

    date: str
    version: int
    title: str
    subtitle: str
    source_hash: str
    slides: list[PptSlide]
    created_at: str
    updated_at: str
    generation_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = {
            "date": self.date,
            "version": self.version,
            "title": self.title,
            "subtitle": self.subtitle,
            "source_hash": self.source_hash,
            "slides": [s.to_dict() for s in self.slides],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if self.generation_id is not None:
            d["generation_id"] = self.generation_id
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PptOutlineFile:
        if not isinstance(data, dict):
            raise TypeError(f"PptOutlineFile.from_dict: expected dict, got {type(data).__name__}")
        date = _ensure_nonempty_str(data.get("date", ""), "date")
        version = _ensure_positive_int(data.get("version", 1), "version")
        title = _ensure_nonempty_str(data.get("title", ""), "title")
        subtitle = _ensure_str(data.get("subtitle", ""), "subtitle")
        source_hash = _ensure_str(data.get("source_hash", ""), "source_hash")

        # 确保 outline_status 不存在
        if "outline_status" in data:
            raise ValueError(
                "ppt_outline.json must not contain 'outline_status'. "
                "Use production_state.ppt_outline_status instead."
            )

        raw_slides = data.get("slides", [])
        if not isinstance(raw_slides, list):
            raise TypeError(f"slides: expected list, got {type(raw_slides).__name__}")
        slides = [PptSlide.from_dict(s) for s in raw_slides]

        created_at = _ensure_iso_datetime(data.get("created_at", ""), "created_at")
        updated_at = _ensure_iso_datetime(data.get("updated_at", ""), "updated_at")
        generation_id = _ensure_generation_id(data.get("generation_id"), "generation_id")

        return cls(
            date=date,
            version=version,
            title=title,
            subtitle=subtitle,
            source_hash=source_hash,
            slides=slides,
            created_at=created_at,
            updated_at=updated_at,
            generation_id=generation_id,
        )


@dataclass
class ImagePromptItem:
    """image_prompts.json 中的一条图片提示词"""

    prompt_id: str
    slide_id: str
    type: str  # cover_visual / key_signals_visual / section_visual / news_event_visual / ...
    prompt_zh: str
    prompt_en: str
    aspect_ratio: str = "16:9"
    style: str = ""
    negative_prompt: str = ""
    status: str = "not_generated"  # v0.14: not_generated / stale
    item_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "prompt_id": self.prompt_id,
            "slide_id": self.slide_id,
            "type": self.type,
            "prompt_zh": self.prompt_zh,
            "prompt_en": self.prompt_en,
            "aspect_ratio": self.aspect_ratio,
            "style": self.style,
            "negative_prompt": self.negative_prompt,
            "status": self.status,
        }
        if self.item_id is not None:
            d["item_id"] = self.item_id
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ImagePromptItem:
        if not isinstance(data, dict):
            raise TypeError(f"ImagePromptItem.from_dict: expected dict, got {type(data).__name__}")
        prompt_id = _ensure_nonempty_str(data.get("prompt_id", ""), "prompt_id")
        slide_id = _ensure_nonempty_str(data.get("slide_id", ""), "slide_id")
        ptype = _validate_enum(
            _ensure_nonempty_str(data.get("type", ""), "type"),
            IMAGE_PROMPT_TYPES,
            "type",
        )
        prompt_zh = _ensure_nonempty_str(data.get("prompt_zh", ""), "prompt_zh")
        prompt_en = _ensure_nonempty_str(data.get("prompt_en", ""), "prompt_en")
        aspect_ratio = _ensure_str(data.get("aspect_ratio", "16:9"), "aspect_ratio")
        style = _ensure_str(data.get("style", ""), "style")
        negative_prompt = _ensure_str(data.get("negative_prompt", ""), "negative_prompt")
        status = _validate_enum(
            _ensure_nonempty_str(data.get("status", "not_generated"), "status"),
            IMAGE_PROMPT_STATUSES,
            "status",
        )

        item_id = data.get("item_id")
        if item_id is not None and not isinstance(item_id, str):
            raise TypeError(f"item_id: expected str/None, got {type(item_id).__name__}")

        return cls(
            prompt_id=prompt_id,
            slide_id=slide_id,
            type=ptype,
            prompt_zh=prompt_zh,
            prompt_en=prompt_en,
            aspect_ratio=aspect_ratio,
            style=style,
            negative_prompt=negative_prompt,
            status=status,
            item_id=item_id,
        )


@dataclass
class ImagePromptsFile:
    """image_prompts.json 的结构"""

    date: str
    version: int = 1
    items: list[ImagePromptItem] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    generation_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = {
            "date": self.date,
            "version": self.version,
            "items": [it.to_dict() for it in self.items],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if self.generation_id is not None:
            d["generation_id"] = self.generation_id
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ImagePromptsFile:
        if not isinstance(data, dict):
            raise TypeError(f"ImagePromptsFile.from_dict: expected dict, got {type(data).__name__}")
        date = _ensure_nonempty_str(data.get("date", ""), "date")
        version = _ensure_positive_int(data.get("version", 1), "version")
        raw_items = data.get("items", [])
        if not isinstance(raw_items, list):
            raise TypeError(f"items: expected list, got {type(raw_items).__name__}")
        items = [ImagePromptItem.from_dict(it) for it in raw_items]
        created_at = _ensure_str(data.get("created_at", ""), "created_at")
        updated_at = _ensure_str(data.get("updated_at", ""), "updated_at")
        generation_id = _ensure_generation_id(data.get("generation_id"), "generation_id")
        return cls(
            date=date,
            version=version,
            items=items,
            created_at=created_at,
            updated_at=updated_at,
            generation_id=generation_id,
        )


@dataclass
class PptStyleFile:
    """ppt_style.json 的结构"""

    date: str
    version: int = 1
    style_name: str = "ai_news_editorial"
    aspect_ratio: str = "16:9"
    tone: str = "clean, modern, editorial, technology news"
    layout: str = "grid-based"
    color_palette: dict[str, str] = field(
        default_factory=lambda: {
            "primary": "blue",
            "secondary": "white",
            "accent": "cyan",
            "neutral": "dark gray",
        }
    )
    typography: dict[str, str] = field(
        default_factory=lambda: {
            "title": "bold, clear, high contrast",
            "body": "readable, medium density",
            "caption": "small, subtle",
        }
    )
    visual_rules: list[str] = field(
        default_factory=lambda: [
            "不要使用真实公司 logo",
            "不要生成伪造新闻截图",
            "不要生成真实人物肖像作为新闻现场",
            "优先使用概念图、抽象科技图、数据流和组织结构隐喻",
            "保持每页信息密度中等",
            "中文标题必须简洁，适合 16:9 PPT",
        ]
    )
    animation_preference: str = "minimal"
    created_at: str = ""
    updated_at: str = ""
    generation_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = {
            "date": self.date,
            "version": self.version,
            "style_name": self.style_name,
            "aspect_ratio": self.aspect_ratio,
            "tone": self.tone,
            "layout": self.layout,
            "color_palette": dict(self.color_palette),
            "typography": dict(self.typography),
            "visual_rules": list(self.visual_rules),
            "animation_preference": self.animation_preference,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if self.generation_id is not None:
            d["generation_id"] = self.generation_id
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PptStyleFile:
        if not isinstance(data, dict):
            raise TypeError(f"PptStyleFile.from_dict: expected dict, got {type(data).__name__}")
        date = _ensure_nonempty_str(data.get("date", ""), "date")
        version = _ensure_positive_int(data.get("version", 1), "version")
        style_name = _ensure_str(data.get("style_name", "ai_news_editorial"), "style_name")
        aspect_ratio = _ensure_str(data.get("aspect_ratio", "16:9"), "aspect_ratio")
        tone = _ensure_str(data.get("tone", ""), "tone")
        layout = _ensure_str(data.get("layout", ""), "layout")

        raw_palette = data.get("color_palette", {})
        if not isinstance(raw_palette, dict):
            raise TypeError(f"color_palette: expected dict, got {type(raw_palette).__name__}")
        color_palette = {str(k): str(v) for k, v in raw_palette.items()}

        raw_typo = data.get("typography", {})
        if not isinstance(raw_typo, dict):
            raise TypeError(f"typography: expected dict, got {type(raw_typo).__name__}")
        typography = {str(k): str(v) for k, v in raw_typo.items()}

        raw_rules = data.get("visual_rules", [])
        if not isinstance(raw_rules, list):
            raise TypeError(f"visual_rules: expected list, got {type(raw_rules).__name__}")
        visual_rules = [str(r) for r in raw_rules]

        animation_preference = _ensure_str(
            data.get("animation_preference", "minimal"), "animation_preference"
        )
        created_at = _ensure_str(data.get("created_at", ""), "created_at")
        updated_at = _ensure_str(data.get("updated_at", ""), "updated_at")
        generation_id = _ensure_generation_id(data.get("generation_id"), "generation_id")

        return cls(
            date=date,
            version=version,
            style_name=style_name,
            aspect_ratio=aspect_ratio,
            tone=tone,
            layout=layout,
            color_palette=color_palette,
            typography=typography,
            visual_rules=visual_rules,
            animation_preference=animation_preference,
            created_at=created_at,
            updated_at=updated_at,
            generation_id=generation_id,
        )
