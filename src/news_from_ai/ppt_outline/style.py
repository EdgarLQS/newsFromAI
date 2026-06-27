"""PPT 风格规范 — 默认风格配置和可扩展风格工厂"""

from __future__ import annotations

import logging
from datetime import datetime

try:
    from datetime import UTC
except ImportError:
    from datetime import timezone

    UTC = timezone.utc  # noqa: UP017

from news_from_ai.ppt_outline.models import PptStyleFile

logger = logging.getLogger(__name__)


def _now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


_STYLE_REGISTRY: dict[str, type[PptStyleFile] | None] = {
    "ai_news_editorial": None,  # sentinel — will be created via default_ai_news_style
}


def get_style(date: str, style_name: str = "ai_news_editorial") -> PptStyleFile:
    """根据 style_name 返回对应的风格配置

    如果 style_name 不在注册表中，回退到默认风格。
    slide_mode 可用于后续按幻灯片类型做风格微调，当前版本暂不依赖。
    """
    if style_name not in _STYLE_REGISTRY:
        logger.warning("未知风格 %r，回退到默认风格", style_name)
        return default_ai_news_style(date)
    return default_ai_news_style(date)


def default_ai_news_style(date: str) -> PptStyleFile:
    """返回固定的默认风格配置（AI 新闻编辑风、蓝白灰、16:9）

    第一版 PPT 风格建议固定为"AI 新闻编辑风"：
    - 科技媒体风
    - 蓝白灰
    - 干净网格
    - 中等信息密度
    - 少动画
    - 强调标题、信号和影响判断
    """
    now = _now_iso()
    return PptStyleFile(
        date=date,
        version=1,
        style_name="ai_news_editorial",
        aspect_ratio="16:9",
        tone="clean, modern, editorial, technology news",
        layout="grid-based",
        color_palette={
            "primary": "blue",
            "secondary": "white",
            "accent": "cyan",
            "neutral": "dark gray",
        },
        typography={
            "title": "bold, clear, high contrast",
            "body": "readable, medium density",
            "caption": "small, subtle",
        },
        visual_rules=[
            "不要使用真实公司 logo",
            "不要生成伪造新闻截图",
            "不要生成真实人物肖像作为新闻现场",
            "优先使用概念图、抽象科技图、数据流和组织结构隐喻",
            "保持每页信息密度中等",
            "中文标题必须简洁，适合 16:9 PPT",
        ],
        animation_preference="minimal",
        created_at=now,
        updated_at=now,
    )
