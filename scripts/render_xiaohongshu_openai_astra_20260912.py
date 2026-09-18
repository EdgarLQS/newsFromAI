from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


W, H = 1242, 1660
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/editorial/2026-09-12/xiaohongshu/imagegen"
BG = "#F7F1E5"
PAPER = "#FFFDF8"
NAVY = "#172A46"
BLUE = "#597C99"
MUTED = "#6C7883"
GRID = "#E6DCCB"
CORAL = "#E77C62"
CORAL_LIGHT = "#F4C7B7"
MINT = "#DCE8DE"
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"


def font(size: int, bold: bool = False):
    return ImageFont.truetype(FONT, size=size, index=1 if bold else 0)


def put(draw, xy, value, size, fill=NAVY, bold=False, spacing=12):
    draw.multiline_text(xy, value, font=font(size, bold), fill=fill, spacing=spacing)


def rounded(draw, box, fill=PAPER, outline=GRID, radius=26, width=2):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def base():
    im = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(im)
    for x in range(40, W, 56):
        draw.line((x, 0, x, H), fill=GRID, width=1)
    for y in range(40, H, 56):
        draw.line((0, y, W, y), fill=GRID, width=1)
    rounded(draw, (32, 32, W - 32, H - 32), fill=PAPER, radius=36, width=3)
    return im, draw


def header(draw, kicker, title, page):
    put(draw, (74, 76), kicker, 24, CORAL, True, 6)
    put(draw, (74, 140), title, 51, NAVY, True, 10)
    draw.line((74, 286, 335, 286), fill=CORAL, width=10)
    put(draw, (1090, 78), f"0{page}", 24, MUTED, True)


def footer(draw, text):
    draw.line((74, 1480, W - 74, 1480), fill=GRID, width=2)
    put(draw, (74, 1510), text, 17, MUTED, spacing=6)


def cover_footer(draw, text):
    rounded(draw, (74, 1452, 820, 1570), fill=PAPER, outline=GRID, radius=18, width=1)
    put(draw, (96, 1508), text, 17, MUTED, spacing=6)


def card(draw, y, title, body, fill=PAPER, height=205):
    rounded(draw, (74, y, W - 74, y + height), fill=fill)
    put(draw, (106, y + 27), title, 29, NAVY, True, 8)
    put(draw, (106, y + 84), body, 24, NAVY, spacing=11)


def dot(draw, x, y, color=CORAL, radius=18):
    draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=color)


def arrow(draw, x1, y1, x2, y2):
    draw.line((x1, y1, x2, y2), fill=CORAL, width=7)
    draw.polygon((x2, y2, x2 - 21, y2 - 12, x2 - 21, y2 + 12), fill=CORAL)


def cover():
    background = OUT / "Astra发布1-封面背景.png"
    if background.exists():
        im = Image.open(background).convert("RGB").resize((W, H))
        draw = ImageDraw.Draw(im)
        rounded(draw, (32, 32, W - 32, H - 32), fill=None, outline=GRID, radius=36, width=3)
    else:
        im, draw = base()
    put(draw, (1090, 78), "01", 24, MUTED, True)
    put(draw, (92, 105), "发布后动作速览 · 2026.09", 25, CORAL, True)
    put(draw, (92, 220), "GPT-6 发布后，\nOpenAI 做了什么？", 70, NAVY, True, 15)
    put(draw, (96, 475), "模型 → 平台 → 企业 / 科研 → 治理", 29, BLUE, True, 8)
    draw.line((96, 575, 480, 575), fill=CORAL, width=13)
    labels = [(120, 820, "模型", BLUE), (390, 820, "Agent", CORAL),
              (660, 820, "科研", "#91AAB5"), (930, 820, "治理", "#889B86")]
    for x, y, label, color in labels:
        dot(draw, x, y, color, 44)
        put(draw, (x - 40, y + 68), label, 27, NAVY, True)
    for x in (164, 434, 704):
        arrow(draw, x, 820, x + 135, 820)
    rounded(draw, (92, 1030, 1150, 1300), fill=MINT, radius=30)
    put(draw, (132, 1100), "编辑判断：重点不只是模型变强，\n而是能力开始被连续接入不同场景。", 34, NAVY, True, 15)
    cover_footer(draw, "官方来源已对照 · 争议项单独标注")
    return im


def timeline():
    im, draw = base()
    header(draw, "01 · TIMELINE", "先看这几天发生了什么", 2)
    draw.line((150, 410, 150, 1300), fill=CORAL, width=8)
    items = [
        ("09/03", "GPT-6 Astra 发布", "开始进入 Work、Codex、API、Azure、Bedrock", BLUE),
        ("09/08", "图像 + 数学", "Images 2.5 上新；发布 Navier–Stokes 论文与 Lean 形式化证明", CORAL),
        ("09/09", "工程生态跟进", "Codex 0.154.0 稳定版加入 Astra 入口和实验性 worktree", "#91AAB5"),
        ("09/10", "平台与行业扩张", "Agents API、GPT-Live-1、Data agent、金融与政府方案集中出现", "#889B86"),
    ]
    y = 400
    for date, title, body, color in items:
        dot(draw, 150, y + 25, color, 24)
        put(draw, (210, y), date, 25, color, True)
        put(draw, (210, y + 49), title, 30, NAVY, True)
        put(draw, (210, y + 101), body, 23, NAVY, spacing=10)
        y += 215
    rounded(draw, (74, 1320, 1168, 1420), fill=MINT, radius=22)
    put(draw, (106, 1352), "编辑判断：这不是一次发布，而是一轮连续扩展。", 27, NAVY, True)
    footer(draw, "日期按官方页面日期整理 · 具体能力以来源页为准")
    return im


def product_platform():
    im, draw = base()
    header(draw, "02 · PRODUCT / PLATFORM", "从聊天产品走向 Agent 平台", 3)
    card(draw, 350, "Agents API", "公开 beta：长会话、工具调用、多 Agent 协作，\n并提供托管沙箱。底层是 Codex harness。", fill=CORAL_LIGHT)
    card(draw, 580, "GPT-Live-1", "把全双工语音开放到 API：可以处理打断、\n背景噪声，并把复杂推理交给后端模型。")
    card(draw, 810, "Data agent", "连接公司数据，用自然语言生成\n交互式报告和仪表盘。")
    card(draw, 1040, "行业方案", "金融服务与政府合作方案同步出现。\n编辑判断：能力开始被包装成行业服务。", fill=MINT)
    footer(draw, "官方来源：Agents API · GPT-Live-1 · Data agent · Government")
    return im


def science():
    im, draw = base()
    header(draw, "03 · AI FOR SCIENCE", "AI 开始被拿去做科研", 4)
    card(draw, 350, "数学", "Navier–Stokes：发布论文 + Lean 形式化证明。\n使用的是比 Astra 更强的内部模型。", fill=CORAL_LIGHT)
    card(draw, 580, "量子实验", "GPT-5.6 Sol + Codex：完成量子比特测量、\n分析和校准流程。")
    card(draw, 810, "抗菌分子", "研究团队用自己的模型搜索候选分子，\nChatGPT / Codex 辅助假设、代码和分析。")
    rounded(draw, (74, 1080, 1168, 1325), fill=MINT, radius=25)
    put(draw, (108, 1128), "注意：这些是 AI 辅助科研案例，\n不能都归因于 Astra，也不等于成果已被独立验收。", 27, NAVY, True, 13)
    footer(draw, "来源：OpenAI Research · 案例中的模型和成果边界不同")
    return im


def engineering_safety():
    im, draw = base()
    header(draw, "04 · ENGINEERING / SAFETY", "能力扩张，也在补控制边界", 5)
    card(draw, 350, "工程生态", "Codex 0.154.0 稳定版：Astra 进入模型选择器和\nBedrock 目录，并加入实验性 worktree。", fill=CORAL_LIGHT)
    card(draw, 590, "安全门槛", "Astra 首次达到 Preparedness Framework 的\nCritical 网络安全能力阈值，配套加强监控与隔离。")
    card(draw, 830, "治理动作", "Paul Christiano 加入 Foundation 董事会和\nSafety and Security Committee。")
    card(draw, 1070, "服务现实", "ChatGPT Project 直链事故已恢复；\nPro 暂停注册仍主要来自媒体报道。", fill=MINT)
    footer(draw, "Status 事故已恢复 · Pro 暂停注册需保留媒体来源标签")
    return im


def controversy():
    im, draw = base()
    header(draw, "05 · WATCHLIST", "快，但不等于所有结论都成立", 6)
    card(draw, 350, "官方回应", "OpenAI 发布了数学论文和 Lean 形式化证明，\n并在 09/10 官方更新中回应了第一起争议。", fill=MINT)
    card(draw, 590, "仍需观察", "第二起“未发表工作进入训练”的说法，\n目前仍缺少独立核验。")
    card(draw, 830, "报道不等于定论", "Pro 暂停注册可以写成媒体报道，\n不能直接写成“需求挤爆产能”。", fill=CORAL_LIGHT)
    rounded(draw, (74, 1090, 1168, 1335), fill=PAPER, radius=25)
    put(draw, (108, 1135), "我的判断", 29, CORAL, True)
    put(draw, (108, 1192), "模型发布只是起点，真正的变化是：\n能力被快速接入平台、行业和科研。", 29, NAVY, True, 14)
    put(draw, (108, 1380), "你最想先把哪类工作交给 Agent？", 26, BLUE, True)
    footer(draw, "官方事实、媒体报道、未核验争议和编辑判断已分开标注")
    return im


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pages = [
        ("Astra发布1-01-封面.png", cover()),
        ("Astra发布1-02-时间线.png", timeline()),
        ("Astra发布1-03-产品平台.png", product_platform()),
        ("Astra发布1-04-科学应用.png", science()),
        ("Astra发布1-05-工程治理.png", engineering_safety()),
        ("Astra发布1-06-争议总结.png", controversy()),
    ]
    for name, image in pages:
        image.save(OUT / name, format="PNG", optimize=True)


if __name__ == "__main__":
    main()
