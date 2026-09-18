from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


W, H = 1242, 1660
BG = "#F5EFE6"
NAVY = "#14263D"
BLUE = "#5A7892"
CORAL = "#E46C4C"
PALE_CORAL = "#F7D9CC"
WHITE = "#FFFDF9"
MUTED = "#78828B"
FONT_PATH = "/System/Library/Fonts/Hiragino Sans GB.ttc"
OUT = Path("output/editorial/2026-08-29/xiaohongshu-mortgage")


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size=size, index=1 if bold else 0)


def draw_text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], value: str,
              size: int, fill: str, bold: bool = False, spacing: int = 12) -> None:
    draw.multiline_text(xy, value, font=font(size, bold), fill=fill, spacing=spacing)


def draw_box_centered(draw: ImageDraw.ImageDraw, target_box: tuple[int, int, int, int],
                      value: str, size: int, fill: str, bold: bool = False) -> None:
    bbox = draw.multiline_textbbox((0, 0), value, font=font(size, bold), spacing=10)
    width = bbox[2] - bbox[0]
    height = bbox[3] - bbox[1]
    left, top, right, bottom = target_box
    x = left + (right - left - width) // 2
    y = top + (bottom - top - height) // 2 - bbox[1]
    draw.multiline_text((x, y), value, font=font(size, bold), fill=fill,
                        spacing=10, align="center")


def render() -> Path:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)

    draw.rounded_rectangle((28, 28, W - 28, H - 28), radius=42,
                           outline="#D8CEC1", width=3)
    draw_text(draw, (78, 82), "2026.08.28｜央行 + 金融监管总局", 30, BLUE, True)
    draw_text(draw, (946, 84), "2026.08.29", 26, MUTED, True)

    draw.ellipse((936, 138, 1148, 350), fill=PALE_CORAL)
    draw.arc((940, 142, 1144, 346), start=205, end=342, fill=CORAL, width=8)
    draw.line((1018, 222, 1158, 82), fill=CORAL, width=7)

    panel = (72, 248, W - 72, 1110)
    draw.rounded_rectangle(panel, radius=38, fill=NAVY)
    draw_text(draw, (126, 314), "新政先看这一句", 32, PALE_CORAL, True)

    draw_text(draw, (116, 385), "40年", 224, CORAL, True, 0)
    draw_text(draw, (121, 640), "个人住房贷款\n最长期限延长至40年", 72, WHITE, True, 20)
    draw.line((126, 864, 1115, 864), fill="#4B6075", width=3)
    draw_text(draw, (126, 914), "存量房贷怎么办？", 50, WHITE, True)
    draw_text(draw, (126, 1000), "我还剩33万元｜还剩22年", 42, PALE_CORAL, True, 14)

    draw.rounded_rectangle((72, 1180, W - 72, 1402), radius=32, fill=WHITE)
    draw.rounded_rectangle((114, 1222, 340, 1290), radius=34, fill=CORAL)
    draw_box_centered(draw, (114, 1222, 340, 1290), "这篇讲清", 30, WHITE, True)
    draw_text(draw, (382, 1210), "可调利率  ×  换银行  ×  5年方案", 34, NAVY, True)
    draw_text(draw, (382, 1270), "先讲新政，再看这笔贷款怎么做", 30, BLUE, True)

    draw.line((78, 1480, W - 78, 1480), fill="#D8CEC1", width=2)
    draw_text(draw, (78, 1510), "个人案例解读 · 具体执行以贷款银行审批为准", 23, MUTED, False)

    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "cover-v3.png"
    image.save(output)
    return output


def render_adjustable_rate() -> Path:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((28, 28, W - 28, H - 28), radius=42,
                           outline="#D8CEC1", width=3)
    draw_text(draw, (78, 82), "01｜先把“可调利率”讲清", 30, BLUE, True)
    draw_text(draw, (950, 84), "存量房贷", 26, MUTED, True)

    panel = (72, 248, W - 72, 1110)
    draw.rounded_rectangle(panel, radius=38, fill=NAVY)
    draw_text(draw, (126, 314), "关键不是改成40年", 32, PALE_CORAL, True)
    draw_text(draw, (116, 390), "可调利率", 150, CORAL, True, 0)
    draw_text(draw, (121, 620), "调的是利率\n不是自动改年限", 72, WHITE, True, 18)
    draw.line((126, 820, 1115, 820), fill="#4B6075", width=3)
    draw_text(draw, (126, 864), "普通浮动利率", 36, WHITE, True)
    draw_text(draw, (126, 920), "LPR变化  →  到重定价日  →  按合同重算", 32, PALE_CORAL, True)
    draw_text(draw, (126, 990), "新政下，符合条件时可协商：", 32, WHITE, True)
    draw_text(draw, (126, 1040), "调合同利率，或申请新的浮动房贷置换", 32, PALE_CORAL, True)

    draw.rounded_rectangle((72, 1180, W - 72, 1402), radius=32, fill=WHITE)
    draw_text(draw, (114, 1212), "先查三件事", 34, CORAL, True)
    draw_text(draw, (114, 1270), "浮动还是固定？  当前利率多少？\n重定价日是哪天？", 32, NAVY, True, 14)
    draw.line((78, 1480, W - 78, 1480), fill="#D8CEC1", width=2)
    draw_text(draw, (78, 1510), "存量浮动房贷不等于自动降息 · 具体以银行执行为准", 23, MUTED, False)

    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "page-02-v3.png"
    image.save(output)
    return output


def render_switch_bank() -> Path:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((28, 28, W - 28, H - 28), radius=42,
                           outline="#D8CEC1", width=3)
    draw_text(draw, (78, 82), "02｜换银行到底怎么换", 30, BLUE, True)
    draw_text(draw, (950, 84), "存量房贷", 26, MUTED, True)

    panel = (72, 248, W - 72, 1160)
    draw.rounded_rectangle(panel, radius=38, fill=NAVY)
    draw_text(draw, (126, 314), "先纠正一个说法", 32, PALE_CORAL, True)
    draw_text(draw, (116, 390), "换银行", 150, CORAL, True, 0)
    draw_text(draw, (121, 620), "不是“自由转按揭”", 68, WHITE, True, 18)
    draw.line((126, 790, 1115, 790), fill="#4B6075", width=3)

    draw.rounded_rectangle((126, 840, 1088, 920), radius=22, fill=PALE_CORAL)
    draw_text(draw, (160, 861), "你现在的房贷", 32, NAVY, True)
    draw_text(draw, (570, 861), "→", 34, CORAL, True)
    draw_text(draw, (650, 861), "承接银行重新审批", 32, NAVY, True)
    draw.rounded_rectangle((126, 950, 1088, 1030), radius=22, fill=WHITE)
    draw_text(draw, (160, 971), "新贷款结清旧贷款", 32, NAVY, True)
    draw_text(draw, (570, 971), "→", 34, CORAL, True)
    draw_text(draw, (650, 971), "重办抵押登记", 32, NAVY, True)
    draw_text(draw, (126, 1080), "新贷款金额通常不超过原贷款剩余本金", 30, PALE_CORAL, True)

    draw.rounded_rectangle((72, 1210, W - 72, 1402), radius=32, fill=WHITE)
    draw_text(draw, (114, 1240), "能不能跨行？先问三件事", 34, CORAL, True)
    draw_text(draw, (114, 1298), "新银行愿不愿意接？\n提前结清、登记和办理费用多少？", 30, NAVY, True, 14)
    draw.line((78, 1480, W - 78, 1480), fill="#D8CEC1", width=2)
    draw_text(draw, (78, 1510), "政策提供的是置换路径，不是无条件跨行权利", 23, MUTED, False)

    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "page-03-v3.png"
    image.save(output)
    return output


def render_five_years() -> Path:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((28, 28, W - 28, H - 28), radius=42,
                           outline="#D8CEC1", width=3)
    draw_text(draw, (78, 82), "03｜为什么要问5年方案", 30, BLUE, True)
    draw_text(draw, (950, 84), "期限与利率", 26, MUTED, True)

    panel = (72, 248, W - 72, 1160)
    draw.rounded_rectangle(panel, radius=38, fill=NAVY)
    draw_text(draw, (126, 314), "5年是一个重要的比较节点", 32, PALE_CORAL, True)
    draw_text(draw, (116, 390), "5年", 180, CORAL, True, 0)
    draw_text(draw, (121, 620), "可能对应另一档报价\n但不是自动低息按钮", 62, WHITE, True, 18)
    draw.line((126, 820, 1115, 820), fill="#4B6075", width=3)
    draw_text(draw, (126, 864), "为什么值得问？", 36, WHITE, True)
    draw_text(draw, (126, 920), "银行可能按期限区间定价，超过5年\n可能进入另一档，所以要分别要报价。", 31, PALE_CORAL, True, 14)
    draw_text(draw, (126, 1020), "还要分清：商业房贷通常参考“5年期以上LPR”\n5年期限不等于年利率自动更低。", 30, WHITE, True, 14)

    draw.rounded_rectangle((72, 1210, W - 72, 1402), radius=32, fill=WHITE)
    draw_text(draw, (114, 1240), "对你的33万、剩22年", 34, CORAL, True)
    draw_text(draw, (114, 1298), "同时要22年、10年、5年三套实价\n再比较月供、总利息和全部费用", 30, NAVY, True, 14)
    draw.line((78, 1480, W - 78, 1480), fill="#D8CEC1", width=2)
    draw_text(draw, (78, 1510), "利率接近时，5年利息少首先因为还得快 · 真实年利率仍要看银行报价", 23, MUTED, False)

    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "page-04-v3.png"
    image.save(output)
    return output


def render_action_list() -> Path:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((28, 28, W - 28, H - 28), radius=42,
                           outline="#D8CEC1", width=3)
    draw_text(draw, (78, 82), "04｜你的33万、剩22年怎么做", 30, BLUE, True)
    draw_text(draw, (950, 84), "行动清单", 26, MUTED, True)

    panel = (72, 248, W - 72, 1130)
    draw.rounded_rectangle(panel, radius=38, fill=NAVY)
    draw_text(draw, (126, 314), "先别急着转", 32, PALE_CORAL, True)
    draw_text(draw, (116, 390), "先把三种方案拿全", 82, CORAL, True, 0)
    draw.line((126, 560, 1115, 560), fill="#4B6075", width=3)
    rows = [
        ("01", "原合同调利率", "通常先问，办理链条和额外成本较少"),
        ("02", "5年 / 10年 / 15年置换", "原行、跨行都问实际年利率、月供和费用"),
        ("03", "部分提前还款", "有结余再考虑，先留足应急资金"),
    ]
    y = 620
    for number, heading, body in rows:
        draw_text(draw, (126, y), number, 34, CORAL, True)
        draw_text(draw, (240, y), heading, 34, WHITE, True)
        draw_text(draw, (240, y + 52), body, 28, PALE_CORAL, True)
        y += 150

    draw.rounded_rectangle((72, 1180, W - 72, 1402), radius=32, fill=WHITE)
    draw_text(draw, (114, 1210), "去银行直接这样问", 34, CORAL, True)
    draw_text(draw, (114, 1268), "请分别报价22年、15年、10年、5年方案，\n列明实际年利率、月供、总还款和全部费用。", 29, NAVY, True, 14)
    draw.line((78, 1480, W - 78, 1480), fill="#D8CEC1", width=2)
    draw_text(draw, (78, 1510), "最大化利好：先争取降息，再比期限，最后看是否提前还款", 23, MUTED, False)

    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "page-05-v3.png"
    image.save(output)
    return output


def render_contact_sheet() -> Path:
    pages = [
        OUT / "cover-v3.png",
        OUT / "page-02-v3.png",
        OUT / "page-03-v3.png",
        OUT / "page-04-v3.png",
        OUT / "page-05-v3.png",
    ]
    thumb_w = 450
    thumb_h = round(thumb_w * H / W)
    margin, gap, label_h = 36, 24, 48
    columns, rows = 2, 3
    sheet = Image.new("RGB", (margin * 2 + columns * thumb_w + gap,
                               margin * 2 + rows * (label_h + thumb_h) + gap * 2),
                      "#E8DED2")
    draw = ImageDraw.Draw(sheet)
    for index, path in enumerate(pages):
        row, column = divmod(index, columns)
        x = margin + column * (thumb_w + gap)
        y = margin + row * (label_h + thumb_h + gap)
        draw_text(draw, (x, y + 6), "封面" if index == 0 else f"第{index + 1}张",
                  25, NAVY, True)
        page = Image.open(path).convert("RGB")
        page.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(page, (x, y + label_h))

    output = OUT / "contact-sheet-v3.png"
    sheet.save(output)
    return output


if __name__ == "__main__":
    print(render())
    print(render_adjustable_rate())
    print(render_switch_bank())
    print(render_five_years())
    print(render_action_list())
    print(render_contact_sheet())
