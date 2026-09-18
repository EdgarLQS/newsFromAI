from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


W, H = 1242, 1660
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/editorial/2026-08-23/xiaohongshu/imagegen"
COVER_BG = OUT / "price-duel-cover-background-v2.png"
FONT_PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"

BG = "#F7F1E5"
PAPER = "#FFFDF8"
NAVY = "#172A46"
BLUE = "#597C99"
MUTED = "#6C7883"
GRID = "#E6DCCB"
CORAL = "#E77C62"
CORAL_LIGHT = "#F4C7B7"
MINT = "#DCE8DE"
SLATE_LIGHT = "#E7EEF1"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size=size, index=1 if bold else 0)


def draw_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[int, int],
    value: str,
    size: int,
    fill: str = NAVY,
    bold: bool = False,
    spacing: int = 10,
) -> None:
    draw.multiline_text(xy, value, font=font(size, bold), fill=fill, spacing=spacing)


def rounded(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    fill: str = PAPER,
    outline: str | None = None,
    radius: int = 26,
    width: int = 2,
) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def base(background: Image.Image | None = None) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    if background is None:
        image = Image.new("RGB", (W, H), BG)
    else:
        image = ImageOps.fit(background.convert("RGB"), (W, H), centering=(0.5, 0.52))
        veil = Image.new("RGBA", (W, H), (247, 241, 229, 112))
        image = Image.alpha_composite(image.convert("RGBA"), veil).convert("RGB")
    draw = ImageDraw.Draw(image)
    for x in range(40, W, 56):
        draw.line((x, 0, x, H), fill=GRID, width=1)
    for y in range(40, H, 56):
        draw.line((0, y, W, y), fill=GRID, width=1)
    rounded(draw, (32, 32, W - 32, H - 32), fill="#FFFDF8", outline=GRID, radius=36, width=3)
    return image, draw


def header(draw: ImageDraw.ImageDraw, kicker: str, title: str, page_no: int) -> None:
    draw_text(draw, (74, 76), kicker, 25, CORAL, True, 5)
    draw_text(draw, (74, 146), title, 51, NAVY, True, 8)
    draw.line((74, 294, 314, 294), fill=CORAL, width=10)
    draw_text(draw, (1090, 78), f"0{page_no}", 24, MUTED, True)


def footer(draw: ImageDraw.ImageDraw, source: str) -> None:
    draw.line((74, 1470, W - 74, 1470), fill=GRID, width=2)
    draw_text(draw, (74, 1500), source, 18, MUTED, spacing=6)


def panel(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    title: str,
    body: str,
    fill: str = PAPER,
    title_color: str = NAVY,
    body_size: int = 25,
) -> None:
    rounded(draw, box, fill=fill, outline=GRID, radius=24)
    x, y, _, _ = box
    draw_text(draw, (x + 30, y + 27), title, 29, title_color, True, 7)
    draw_text(draw, (x + 30, y + 88), body, body_size, NAVY, spacing=11)


def centered(draw: ImageDraw.ImageDraw, y: int, value: str, size: int, fill: str, bold: bool = False) -> None:
    box = draw.multiline_textbbox((0, 0), value, font=font(size, bold), spacing=10)
    x = (W - (box[2] - box[0])) // 2
    draw.multiline_text((x, y), value, font=font(size, bold), fill=fill, spacing=10, align="center")


def render_cover() -> Image.Image:
    raw = Image.open(COVER_BG) if COVER_BG.exists() else None
    image, draw = base(raw)
    rounded(draw, (74, 92, 1168, 645), fill=PAPER, outline=GRID, radius=34, width=3)
    draw_text(draw, (116, 148), "AI 周报 · 2026.08.17—08.23", 25, CORAL, True, 5)
    draw_text(draw, (116, 220), "OpenAI和DeepSeek\n价格周报", 70, NAVY, True, 13)
    draw_text(draw, (120, 468), "两种价格逻辑，正面交锋", 32, BLUE, True, 8)
    draw.line((120, 570, 520, 570), fill=CORAL, width=14)
    rounded(draw, (112, 735, 398, 815), fill=NAVY, radius=22)
    rounded(draw, (844, 735, 1130, 815), fill=CORAL, radius=22)
    draw_text(draw, (160, 758), "OPENAI", 28, PAPER, True, 6)
    draw_text(draw, (878, 758), "DEEPSEEK", 28, PAPER, True, 6)
    draw.line((420, 775, 820, 775), fill=CORAL, width=6)
    draw.polygon((820, 775, 790, 758, 790, 792), fill=CORAL)
    rounded(draw, (112, 1100, 520, 1305), fill=PAPER, outline=GRID, radius=26, width=2)
    rounded(draw, (722, 1100, 1130, 1305), fill=PAPER, outline=GRID, radius=26, width=2)
    draw_text(draw, (146, 1140), "OPENAI", 23, BLUE, True, 5)
    draw_text(draw, (146, 1182), "Sol  $4 / $20\n1.05M context", 28, NAVY, True, 8)
    draw_text(draw, (756, 1140), "DEEPSEEK", 23, CORAL, True, 5)
    draw_text(draw, (756, 1182), "Flash / Pro\n峰谷计费", 28, NAVY, True, 8)
    rounded(draw, (112, 1340, 1130, 1435), fill=MINT, radius=22)
    centered(draw, 1362, "降价之后，谁更值得用？", 27, NAVY, True)
    footer(draw, "官方价格页已核验 · 等待作者终审，未发布")
    return image


def render_openai() -> Image.Image:
    image, draw = base()
    header(draw, "01 · OPENAI PRICE", "GPT-5.6 Sol临时降价", 2)
    rounded(draw, (74, 370, 1168, 690), fill=CORAL_LIGHT, radius=30)
    draw_text(draw, (112, 420), "当前促销价 · 至少到 2026-11-21", 27, NAVY, True, 6)
    draw_text(draw, (108, 485), "$4  /  $20", 78, CORAL, True, 10)
    draw_text(draw, (116, 605), "输入 / 输出 · 每 1M tokens", 27, BLUE, True, 6)
    panel(
        draw,
        (74, 760, 1168, 1010),
        "当前 API 价卡",
        "输入 $4.00 · 缓存输入 $0.40 · 输出 $20.00\nGPT-5.6 Sol 的阶段性价格下调超过 20%。",
        fill=PAPER,
    )
    panel(
        draw,
        (74, 1080, 1168, 1330),
        "上下文也到 1.05M",
        "上下文窗口 1,050,000；最大输出 128,000。\n超过 272K 输入后，输入按 2×、输出按 1.5×计费。",
        fill=SLATE_LIGHT,
    )
    footer(draw, "来源：OpenAI GPT-5.6 Sol 模型页 / 价格更新 · API 价格")
    return image


def table_cell(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    value: str,
    size: int = 22,
    fill: str = NAVY,
    bold: bool = False,
    align: str = "left",
    background: str = PAPER,
) -> None:
    x1, y1, x2, y2 = box
    draw.rectangle(box, fill=background, outline=GRID, width=2)
    box_text = draw.multiline_textbbox((0, 0), value, font=font(size, bold), spacing=8, align=align)
    text_w = box_text[2] - box_text[0]
    text_h = box_text[3] - box_text[1]
    x = x1 + 22 if align == "left" else x1 + (x2 - x1 - text_w) // 2
    y = y1 + (y2 - y1 - text_h) // 2
    draw.multiline_text((x, y), value, font=font(size, bold), fill=fill, spacing=8, align=align)


def render_table() -> Image.Image:
    image, draw = base()
    header(draw, "02 · PRICE TABLE", "OpenAI / DeepSeek价格对比", 3)
    x0, y0 = 74, 365
    widths = [214, 436, 436]
    heights = [86, 146, 118, 228, 166, 120]
    headers = ["对比项", "OpenAI", "DeepSeek"]
    x = x0
    for width, value in zip(widths, headers):
        table_cell(
            draw,
            (x, y0, x + width, y0 + heights[0]),
            value,
            25,
            PAPER,
            True,
            "center",
            background=NAVY,
        )
        x += width
    rows = [
        ("本周变化", "8/21 更新\nSol API + credits\n阶段性 ↓ >20%", "未找到 8/17—8/23\n官方调价公告"),
        ("当前价卡", "$4 in / $0.40 cached\n$20 out\n每 1M tokens", "API / 1M tokens\nFlash / Pro"),
        ("上下文", "1.05M window\n128K max output", "1M context\n384K max output"),
        ("计费规则", ">272K 输入：\n输入 2×、输出 1.5×", "高峰价格翻倍\n缓存命中另计"),
        ("怎么读", "降幅、单价、\n上下文都已公开", "低价之外，\n还要看稳定性"),
    ]
    y = y0 + heights[0]
    for row_index, row in enumerate(rows):
        height = heights[row_index + 1]
        x = x0
        for col_index, value in enumerate(row):
            cell_fill = SLATE_LIGHT if col_index == 0 else PAPER
            table_cell(
                draw,
                (x, y, x + widths[col_index], y + height),
                value,
                21 if row_index == 2 else 22,
                NAVY,
                col_index == 0,
                background=cell_fill,
            )
            x += widths[col_index]
        y += height
    rounded(draw, (74, 1255, 1168, 1385), fill=MINT, radius=24)
    draw_text(draw, (104, 1292), "单位：美元；DeepSeek 数字为非高峰、缓存未命中。\n两家价格口径不同，不直接推出性能结论。", 21, NAVY, True, 9)
    footer(draw, "来源：OpenAI GPT-5.6 · DeepSeek Models & Pricing")
    return image


def render_deepseek() -> Image.Image:
    image, draw = base()
    header(draw, "03 · DEEPSEEK", "价格之外，还要看稳定性", 4)
    panel(draw, (74, 370, 1168, 600), "当前价格规则", "V4 Flash / Pro 按 API tokens 计费，\n并区分高峰与非高峰时段。", fill=SLATE_LIGHT)
    timeline_y = 790
    draw.line((150, timeline_y, 1092, timeline_y), fill=BLUE, width=5)
    events = [(210, "8/19", "Web / API\n性能下降"), (570, "8/21", "Web / API\n性能下降"), (930, "8/22", "API\n性能下降")]
    for x, date, label in events:
        draw.ellipse((x - 16, timeline_y - 16, x + 16, timeline_y + 16), fill=CORAL, outline=PAPER, width=4)
        draw_text(draw, (x - 50, timeline_y - 95), date, 24, CORAL, True, 5)
        draw_text(draw, (x - 82, timeline_y + 42), label, 22, NAVY, True, 8)
    rounded(draw, (74, 1010, 1168, 1305), fill=CORAL_LIGHT, radius=28)
    draw_text(draw, (110, 1060), "这不等于“整体不稳定”", 31, NAVY, True, 8)
    draw_text(draw, (110, 1140), "但低单价只有在服务连续可用时，\n才真正等于低成本。", 29, NAVY, spacing=12)
    footer(draw, "来源：DeepSeek 官方价格页 / Status 页面 · 仅记录事件，不推断原因与时长")
    return image


def render_conclusion() -> Image.Image:
    image, draw = base()
    header(draw, "04 · CONCLUSION", "真正的性价比怎么算？", 5)
    rounded(draw, (74, 370, 1168, 610), fill=CORAL_LIGHT, radius=30)
    centered(draw, 425, "性价比 = 单价 × 计费规则 × 服务连续性", 34, NAVY, True)
    cards = [
        (74, 720, "单价", "OpenAI：\nSol 阶段性降价 >20%", CORAL_LIGHT),
        (420, 720, "计费规则", "DeepSeek：\n峰谷、缓存命中另计", SLATE_LIGHT),
        (766, 720, "连续可用", "DeepSeek：\n本周多次性能下降记录", MINT),
    ]
    for x, y, title, body, fill in cards:
        panel(draw, (x, y, x + 326, 1050), title, body, fill=fill, body_size=24)
    rounded(draw, (74, 1160, 1168, 1340), fill=PAPER, outline=GRID, radius=24)
    draw_text(draw, (114, 1210), "本周一句话：OpenAI 在降高端模型门槛；\nDeepSeek 要把低价和稳定性一起证明。", 28, NAVY, True, 12)
    draw_text(draw, (74, 1390), "你更在意 AI 便宜，还是稳定？", 25, BLUE, True, 7)
    footer(draw, "编辑判断 · 等待作者终审，未发布")
    return image


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pages = {
        "price-page-01-cover.png": render_cover(),
        "price-page-02-openai.png": render_openai(),
        "price-page-03-comparison.png": render_table(),
        "price-page-04-deepseek.png": render_deepseek(),
        "price-page-05-conclusion.png": render_conclusion(),
    }
    for name, image in pages.items():
        image.save(OUT / name, format="PNG", optimize=True)


if __name__ == "__main__":
    main()
