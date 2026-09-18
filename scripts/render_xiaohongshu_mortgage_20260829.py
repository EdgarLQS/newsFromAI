from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont


W, H = 1242, 1660
MARGIN = 72
BG = "#F7F2EA"
NAVY = "#14263D"
MUTED = "#60758A"
BLUE = "#2B6CB0"
CORAL = "#D95F45"
PALE_BLUE = "#E6EFF7"
PALE_CORAL = "#FCE5DE"
WHITE = "#FFFDFC"
BORDER = "#D9E0E3"
FONT_PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"
OUT = Path("output/editorial/2026-08-29/xiaohongshu-mortgage")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size=size, index=1 if bold else 0)


def text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], value: str, size: int,
         fill: str = NAVY, bold: bool = False, spacing: int = 12) -> None:
    draw.multiline_text(xy, value, font=font(size, bold), fill=fill, spacing=spacing)


def card(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], fill: str = WHITE,
         outline: Optional[str] = None, radius: int = 28) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline or fill,
                           width=3 if outline else 1)


def base(eyebrow: str, title: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((28, 28, W - 28, H - 28), radius=42, fill=BG,
                           outline=BORDER, width=3)
    text(draw, (MARGIN, 78), eyebrow, 27, BLUE, True, 4)
    text(draw, (MARGIN, 150), title, 68, NAVY, True, 12)
    return image, draw


def footer(draw: ImageDraw.ImageDraw, value: str) -> None:
    draw.line((MARGIN, 1480, W - MARGIN, 1480), fill=BORDER, width=2)
    text(draw, (MARGIN, 1510), value, 20, MUTED, False, 8)


def save(image: Image.Image, number: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    image.save(OUT / f"page-{number:02d}.png")


def render_cover() -> None:
    image, draw = base("政策解读 · 2026.08.29", "存量房贷\n能改成5年吗？")
    card(draw, (MARGIN, 510, W - MARGIN, 710), fill=PALE_CORAL, radius=30)
    text(draw, (MARGIN + 32, 555), "40年 ≠ 存量房贷自动降息", 46, CORAL, True)
    text(draw, (MARGIN + 32, 640), "剩余22年、33万元房贷\n到底怎么做更划算？", 42, NAVY, True, 18)
    text(draw, (MARGIN, 1110), "政策边界  ·  5年方案  ·  实操清单", 32, MUTED, True)
    footer(draw, "仅作政策解读与示例测算 · 具体执行以贷款银行为准")
    save(image, 1)


def render_policy() -> None:
    image, draw = base("01｜先看结论", "40年，和存量房贷\n有什么关系？")
    card(draw, (MARGIN, 400, W - MARGIN, 610), fill=PALE_BLUE, radius=28)
    text(draw, (MARGIN + 32, 440), "新增贷款", 36, BLUE, True)
    text(draw, (MARGIN + 32, 500), "个人住房贷款最长期限延长至40年。", 36, NAVY, True)
    card(draw, (MARGIN, 660, W - MARGIN, 895), fill=PALE_CORAL, radius=28)
    text(draw, (MARGIN + 32, 700), "存量贷款", 36, CORAL, True)
    text(draw, (MARGIN + 32, 760), "已签合同不会自动延长，\n也不会因为新政自动降息。", 36, NAVY, True, 16)
    card(draw, (MARGIN, 945, W - MARGIN, 1240), fill=WHITE, outline=BORDER, radius=28)
    text(draw, (MARGIN + 32, 985), "存量用户重点看：", 36, NAVY, True)
    text(draw, (MARGIN + 32, 1050), "浮动利率房贷在符合条件时，\n可与银行协商调利率，或用新的\n浮动利率住房贷款置换。", 34, NAVY, True, 16)
    footer(draw, "来源：央行、金融监管总局 · 公开政策未统一细化所有办理条件")
    save(image, 2)


def render_options() -> None:
    image, draw = base("02｜能不能改5年？", "可以问，但不是\n银行必须批准")
    items = [
        ("改原合同", "缩短剩余期限，需要双方同意并签变更协议。"),
        ("新贷款置换", "金额不超过剩余本金；5年档位看银行产品与审批。"),
        ("固定利率", "不要直接套用浮动利率规则，需单独向银行确认。"),
    ]
    y = 420
    for index, (heading, body) in enumerate(items, 1):
        fill = PALE_CORAL if index == 1 else WHITE
        card(draw, (MARGIN, y, W - MARGIN, y + 215), fill=fill,
             outline=BORDER if fill == WHITE else None, radius=26)
        text(draw, (MARGIN + 28, y + 24), f"{index:02d}  {heading}", 36,
             CORAL if index == 1 else BLUE, True)
        text(draw, (MARGIN + 28, y + 90), body, 32, NAVY, True, 14)
        y += 240
    card(draw, (MARGIN, 1150, W - MARGIN, 1300), fill=PALE_BLUE, radius=24)
    text(draw, (MARGIN + 28, 1192), "“可以申请”不等于“可以自由自定义”。", 32, BLUE, True)
    footer(draw, "依据：贷款期限变更需协商；置换条件和期限档位以银行执行为准")
    save(image, 3)


def render_calculation() -> None:
    image, draw = base("03｜示例测算", "33万元房贷，\n5年要还多少？")
    text(draw, (MARGIN, 350), "假设：等额本息、年利率3.0%、不含办理费用", 29, MUTED, True)
    left, top, right, bottom = MARGIN, 420, W - MARGIN, 1110
    card(draw, (left, top, right, bottom), fill=WHITE, outline=BORDER, radius=28)
    text(draw, (left + 34, top + 30), "期限", 29, MUTED, True)
    text(draw, (left + 365, top + 30), "月供", 29, MUTED, True)
    text(draw, (left + 810, top + 30), "剩余利息", 29, MUTED, True)
    rows = [("22年", "约1,709元", "约12.12万"), ("15年", "约2,279元", "约8.02万"),
            ("10年", "约3,187元", "约5.24万"), ("5年", "约5,930元", "约2.58万")]
    y = top + 92
    for index, row in enumerate(rows):
        if index % 2 == 0:
            draw.rectangle((left + 20, y - 10, right - 20, y + 105), fill="#FAF8F4")
        text(draw, (left + 34, y + 18), row[0], 35, NAVY, index == 3)
        text(draw, (left + 365, y + 18), row[1], 35, NAVY, index == 3)
        text(draw, (left + 810, y + 18), row[2], 35, NAVY, index == 3)
        y += 125
    card(draw, (MARGIN, 1160, W - MARGIN, 1325), fill=PALE_CORAL, radius=26)
    text(draw, (MARGIN + 28, 1195), "5年比22年：每月多还约4,221元，\n但理论上少付利息约9.54万元。", 32, CORAL, True, 14)
    footer(draw, "示例不等于银行报价 · 实际还要比较利率、费用和提前还款约束")
    save(image, 4)


def render_action() -> None:
    image, draw = base("04｜怎么做更划算？", "先要三套报价，\n再决定期限")
    actions = [
        "查合同：浮动/固定、当前利率、重定价日、剩余本金",
        "问银行：只降利率、10/15年、5年或提前还款",
        "比总成本：月供、总利息、手续费、违约金、重定价周期",
        "量力选择：现金流紧张先降息，有结余再缩短期限",
    ]
    y = 400
    for index, value in enumerate(actions, 1):
        card(draw, (MARGIN, y, W - MARGIN, y + 155), fill=WHITE, outline=BORDER, radius=24)
        text(draw, (MARGIN + 28, y + 28), f"{index}", 40, CORAL, True)
        text(draw, (MARGIN + 92, y + 32), value, 32, NAVY, index == 4, 12)
        y += 180
    card(draw, (MARGIN, 1115, W - MARGIN, 1305), fill=PALE_CORAL, radius=26)
    text(draw, (MARGIN + 28, 1150), "不要相信“保证转贷降息”。\n不要用消费贷、经营贷违规置换房贷。", 31, CORAL, True, 15)
    footer(draw, "最终以贷款银行审批、当地细则和个人还款能力为准")
    save(image, 5)


def main() -> None:
    render_cover()
    render_policy()
    render_options()
    render_calculation()
    render_action()


if __name__ == "__main__":
    main()
