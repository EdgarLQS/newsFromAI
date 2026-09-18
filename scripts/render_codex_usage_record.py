from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


W, H = 1242, 1660
BG = "#FBF7EE"
NAVY = "#15324A"
BLUE = "#5D7892"
CORAL = "#F28C6D"
GRID = "#F0E7D8"
CARD = "#FFFDF8"
LINE = "#E2D6C5"
FONT_PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/editorial/2026-08-08/xiaohongshu/imagegen"
BG_IMAGE = Path(
    "/Users/edgarlqs/.codex/generated_images/019fdef5-67d9-7cc3-83b5-5426c16b6883/"
    "exec-afd360be-9369-4719-9a92-32c008ab5dc7.png"
)
WEEKLY_IMAGE = Path(
    "/var/folders/z6/n6g4xc114rq43q7qjvz5827w0000gn/T/"
    "codex-clipboard-f77f76fa-8067-48f2-bb15-7221581cba02.png"
)
CC_SWITCH_IMAGE = Path(
    "/var/folders/z6/n6g4xc114rq43q7qjvz5827w0000gn/T/"
    "codex-clipboard-555f5ead-f8b8-4e8b-b206-fe1f58fa1b2b.png"
)


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT_PATH, size=size, index=1 if bold else 0)


def add_grid(draw: ImageDraw.ImageDraw):
    for x in range(0, W, 54):
        draw.line((x, 0, x, H), fill=GRID, width=1)
    for y in range(0, H, 54):
        draw.line((0, y, W, y), fill=GRID, width=1)


def rounded(draw, xy, fill=CARD, outline=LINE, radius=28, width=2):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def text(draw, xy, value, size, fill=NAVY, bold=False, spacing=12):
    draw.multiline_text(
        xy,
        value,
        font=font(size, bold),
        fill=fill,
        spacing=spacing,
    )


def base_page():
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    add_grid(draw)
    draw.rounded_rectangle((28, 28, W - 28, H - 28), radius=38, outline=LINE, width=3)
    return image, draw


def paste_contained(canvas, source, box):
    x1, y1, x2, y2 = box
    width, height = x2 - x1, y2 - y1
    fitted = ImageOps.contain(source.convert("RGB"), (width - 24, height - 24))
    left = x1 + (width - fitted.width) // 2
    top = y1 + (height - fitted.height) // 2
    canvas.paste(fitted, (left, top))


def page_one():
    source = Image.open(BG_IMAGE).convert("RGB")
    image = ImageOps.fit(source, (W, H), centering=(0.5, 0.64), method=Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((28, 28, W - 28, H - 28), radius=38, outline="#DED2C0", width=3)
    draw.line((86, 164, 86, 450), fill=CORAL, width=8)
    text(draw, (124, 165), "AI 开发使用记录", 30, BLUE, True, 8)
    text(draw, (124, 245), "一周 6.6 亿\nToken", 76, NAVY, True, 12)
    draw.line((126, 470, 520, 470), fill=CORAL, width=8)
    text(draw, (126, 520), "Mac / Win · Codex / CC Switch", 29, NAVY, False, 8)
    rounded(draw, (126, 610, 575, 716), fill="#FFFDF8", outline="#E2D6C5", radius=26)
    text(draw, (158, 643), "一份个人使用记录", 29, NAVY, True, 8)
    text(draw, (126, 1452), "规划：Sol    执行：Luna", 28, BLUE, True, 8)
    text(draw, (126, 1510), "不做性能测评，只记录真实使用体验", 23, NAVY, False, 8)
    return image


def page_two():
    image, draw = base_page()
    text(draw, (66, 76), "01 · 原始数据", 28, BLUE, True, 6)
    text(draw, (66, 142), "两个面板，两个口径", 56, NAVY, True, 10)
    text(draw, (66, 218), "截图保留原样，仅做缩放与排版", 24, BLUE, False, 8)

    rounded(draw, (66, 274, W - 66, 620), fill=CARD, radius=26)
    text(draw, (92, 294), "面板 A · 2026 年 8 月 2 日当周", 24, NAVY, True, 6)
    paste_contained(image, Image.open(WEEKLY_IMAGE), (78, 340, W - 78, 608))

    rounded(draw, (66, 654, W - 66, 1372), fill=CARD, radius=26)
    text(draw, (92, 674), "面板 B · Mac / CC Switch / 7d", 24, NAVY, True, 6)
    paste_contained(image, Image.open(CC_SWITCH_IMAGE), (78, 716, W - 78, 1358))

    rounded(draw, (66, 1412, W - 66, 1570), fill="#FFF1EA", outline="#F4B39C", radius=24)
    text(draw, (94, 1442), "6.6 亿与 3.82 亿来自不同面板，本文不直接相加。", 25, NAVY, True, 9)
    text(draw, (94, 1500), "Mac 面板：382,230,059 Token · 3,370 请求 · 面板估算成本 $39.6422", 19, BLUE, False, 6)
    return image


def page_three():
    image, draw = base_page()
    text(draw, (66, 76), "02 · 我的体验", 28, BLUE, True, 6)
    text(draw, (66, 142), "规划与执行，\n我这样分工", 56, NAVY, True, 10)

    rounded(draw, (66, 342, 584, 570), fill=CARD, radius=28)
    text(draw, (96, 376), "规划", 27, CORAL, True, 6)
    text(draw, (96, 430), "Sol", 55, NAVY, True, 8)
    text(draw, (96, 500), "高频使用", 25, BLUE, False, 6)

    rounded(draw, (616, 342, W - 66, 570), fill=CARD, radius=28)
    text(draw, (646, 376), "执行", 27, CORAL, True, 6)
    text(draw, (646, 430), "Luna", 55, NAVY, True, 8)
    text(draw, (646, 500), "高频使用", 25, BLUE, False, 6)

    rounded(draw, (66, 632, W - 66, 1006), fill=CARD, radius=28)
    text(draw, (96, 670), "Win 为什么更费？", 35, NAVY, True, 8)
    text(
        draw,
        (96, 744),
        "这是我的当前观察：\nPowerShell 7 已经替换，但路径、脚本和\n终端工具链的摩擦仍然存在。\n做 AI 开发时，原生 Linux 目前更顺手。",
        27,
        NAVY,
        False,
        13,
    )

    rounded(draw, (66, 1068, W - 66, 1262), fill="#FFF1EA", outline="#F4B39C", radius=28)
    text(
        draw,
        (96, 1112),
        "这是使用体验，不是性能定论。\nWindows 暂无精确差额截图，所以不写具体数字。",
        27,
        NAVY,
        True,
        13,
    )

    text(draw, (66, 1340), "你做 AI 开发时，更习惯 Mac、Windows", 26, BLUE, False, 8)
    text(draw, (66, 1392), "还是原生 Linux？", 34, NAVY, True, 8)
    draw.line((66, 1470, 850, 1470), fill=CORAL, width=7)
    text(draw, (66, 1502), "个人记录 · 截至 2026 年 8 月 8 日", 21, BLUE, False, 6)
    return image


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for number, page in ((1, page_one()), (2, page_two()), (3, page_three())):
        page.save(OUT / f"page-{number:02d}.png")


if __name__ == "__main__":
    main()
