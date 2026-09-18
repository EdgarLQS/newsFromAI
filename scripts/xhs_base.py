"""小红书图文渲染共享原语。

所有 render_xiaohongshu_*.py 脚本共用 1242×1660 画布、Pillow 合成与
Hiragino Sans GB 字体。本模块集中字体加载(带跨平台 fallback 链)与通用
绘制原语，让各脚本只保留各自的调色板、坐标与内容。

刻意不收口 header/footer/base 等带坐标的函数：它们的页脚基线、内边距、
网格步长在各脚本之间有意不同，强行统一会改变已发布图片的视觉。
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1242, 1660

# macOS 系统字体为首选；给出 Linux 候选，避免脚本只在 macOS 上运行。
_FONT_CANDIDATES = (
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
)
FONT_PATH = next((p for p in _FONT_CANDIDATES if Path(p).exists()), _FONT_CANDIDATES[0])


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """加载指定字号的 Hiragino Sans GB；bold 用 ttc 的 index=1 字重。"""
    return ImageFont.truetype(FONT_PATH, size=size, index=1 if bold else 0)


def text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    value: str,
    size: int,
    fill: str = "#14263D",
    bold: bool = False,
    spacing: int = 12,
) -> None:
    """多行文本绘制，font 由 load_font 提供。"""
    draw.multiline_text(xy, value, font=load_font(size, bold), fill=fill, spacing=spacing)


def rounded(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int, int, int],
    fill: str | None = None,
    outline: str | None = None,
    radius: int = 24,
    width: int = 1,
) -> None:
    """圆角矩形；outline 为 None 时不画边框。"""
    draw.rounded_rectangle(
        xy,
        radius=radius,
        fill=fill,
        outline=outline,
        width=width if outline else 1,
    )


def card(
    draw: ImageDraw.ImageDraw,
    y: int,
    value: str,
    *,
    canvas_width: int = W,
    inset: int = 72,
    height: int = 108,
    radius: int = 24,
    fill: str | None = None,
    outline: str | None = None,
    text_xy: tuple[int, int] | None = None,
    size: int = 29,
    bold: bool = False,
    text_fill: str = "#14263D",
    text_spacing: int = 10,
) -> int:
    """画一张圆角卡片并在其中写一行文字，返回卡片底部 y。

    坐标默认与最早的 render_xiaohongshu.py 对齐(inset=72)；各脚本可覆盖。
    """
    x0 = inset
    x1 = canvas_width - inset
    rounded(draw, (x0, y, x1, y + height), fill=fill, outline=outline, radius=radius)
    tx, ty = text_xy or (inset + 20, y + 25)
    text(draw, (tx, ty), value, size, text_fill, bold, text_spacing)
    return y + height


def save_png(image: Image.Image, out_dir: Path, name: str, *, optimize: bool = True) -> Path:
    """确保目录存在后保存 PNG，返回写入路径。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / name
    image.save(path, format="PNG", optimize=optimize)
    return path
