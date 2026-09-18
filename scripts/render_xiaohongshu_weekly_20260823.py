from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


W, H = 1242, 1660
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output/editorial/2026-08-23/xiaohongshu/imagegen"
COVER_BG = OUT / "cover-background.png"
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


def fnt(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_PATH, size=size, index=1 if bold else 0)


def text(draw: ImageDraw.ImageDraw, xy: tuple[int, int], value: str, size: int,
         fill: str = NAVY, bold: bool = False, spacing: int = 12) -> None:
    draw.multiline_text(xy, value, font=fnt(size, bold), fill=fill, spacing=spacing)


def rounded(draw: ImageDraw.ImageDraw, xy: tuple[int, int, int, int], fill: str = PAPER,
            outline: str | None = None, radius: int = 28, width: int = 2) -> None:
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=width)


def base(background: Image.Image | None = None) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    if background is not None:
        im = background.convert("RGB").resize((W, H))
    else:
        im = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(im)
    for x in range(40, W, 56):
        draw.line((x, 0, x, H), fill=GRID, width=1)
    for y in range(40, H, 56):
        draw.line((0, y, W, y), fill=GRID, width=1)
    rounded(draw, (32, 32, W - 32, H - 32), fill=(255, 253, 248, 235), outline=GRID, radius=36, width=3)
    return im, draw


def header(draw: ImageDraw.ImageDraw, kicker: str, title: str, page_no: int) -> None:
    text(draw, (74, 76), kicker, 25, CORAL, True, 5)
    text(draw, (74, 146), title, 53, NAVY, True, 10)
    draw.line((74, 294, 314, 294), fill=CORAL, width=10)
    text(draw, (1090, 78), f"0{page_no}", 24, MUTED, True)


def footer(draw: ImageDraw.ImageDraw, source: str) -> None:
    draw.line((74, 1470, W - 74, 1470), fill=GRID, width=2)
    text(draw, (74, 1500), source, 18, MUTED, False, 7)


def card(draw: ImageDraw.ImageDraw, y: int, title: str, body: str,
         fill: str = PAPER, height: int = 190) -> None:
    rounded(draw, (74, y, W - 74, y + height), fill=fill, outline=GRID, radius=24)
    text(draw, (104, y + 28), title, 30, NAVY, True, 8)
    text(draw, (104, y + 86), body, 25, NAVY, False, 11)


def flow_node(draw: ImageDraw.ImageDraw, x: int, y: int, label: str, color: str) -> None:
    rounded(draw, (x, y, x + 210, y + 100), fill=color, radius=24)
    text(draw, (x + 25, y + 31), label, 28, PAPER, True, 8)


def cover_background() -> Image.Image | None:
    if COVER_BG.exists():
        return Image.open(COVER_BG)
    return None


def render_cover() -> Image.Image:
    im, draw = base(cover_background())
    overlay = Image.new("RGBA", (W, H), (247, 241, 229, 190))
    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(im)
    rounded(draw, (74, 114, 1168, 790), fill=PAPER, outline=GRID, radius=34, width=3)
    text(draw, (116, 180), "AI 周报 · 2026.08.17—08.23", 25, CORAL, True, 5)
    text(draw, (116, 266), "AI从聊天\n走向执行", 76, NAVY, True, 13)
    text(draw, (120, 510), "过去一周 5 个值得关注的变化", 31, BLUE, False, 8)
    draw.line((120, 612, 500, 612), fill=CORAL, width=14)
    if COVER_BG.exists():
        raw = Image.open(COVER_BG).convert("RGB")
        band = ImageOps.fit(raw, (1018, 245), centering=(0.5, 0.62))
        im.paste(band, (112, 660))
        draw = ImageDraw.Draw(im)
        rounded(draw, (112, 660, 1130, 905), fill=None, outline=GRID, radius=24, width=2)
    y = 925
    flow_node(draw, 112, y, "聊天", BLUE)
    flow_node(draw, 370, y, "浏览器", "#7895A9")
    flow_node(draw, 628, y, "代码", "#91AAB5")
    flow_node(draw, 886, y, "受控执行", CORAL)
    for x in (322, 580, 838):
        draw.line((x, y + 50, x + 40, y + 50), fill=CORAL, width=7)
        draw.polygon((x + 40, y + 50, x + 25, y + 40, x + 25, y + 60), fill=CORAL)
    rounded(draw, (112, 1120, 1130, 1320), fill=MINT, radius=28)
    text(draw, (150, 1170), "重点不只是会回答，\n而是能不能把任务做完并保持可控。", 30, NAVY, True, 13)
    footer(draw, "官方来源已核验 · 等待作者终审，未发布")
    return im


def render_page(page_no: int, kicker: str, title: str, cards: list[tuple[str, str]],
                source: str, callout: str | None = None) -> Image.Image:
    im, draw = base()
    header(draw, kicker, title, page_no)
    y = 370
    for card_title, body in cards:
        card(draw, y, card_title, body)
        y += 224
    if callout:
        rounded(draw, (74, 1230, W - 74, 1390), fill=MINT, radius=24)
        text(draw, (106, 1270), callout, 27, NAVY, True, 10)
    footer(draw, source)
    return im


def render_conclusion() -> Image.Image:
    im, draw = base()
    header(draw, "本周结论 · ACTION", "先看能不能接入你的工作流", 6)
    card(draw, 370, "我的判断", "AI 的竞争重点，正在从\n“谁回答得更聪明”转向“谁能连续完成任务”。", fill=CORAL_LIGHT, height=230)
    card(draw, 650, "给普通用户的建议", "优先观察它能否接入已有的浏览器、\n聊天工具、代码仓库和工作流程。", height=230)
    rounded(draw, (74, 970, W - 74, 1220), fill=MINT, radius=26)
    text(draw, (108, 1022), "你最想让 AI 替你完成哪类\n重复工作？", 34, NAVY, True, 14)
    text(draw, (74, 1305), "#AI工具  #人工智能  #AI办公  #智能体  #效率提升", 22, BLUE, False, 8)
    footer(draw, "本页为编辑判断；功能地区、套餐和预览状态以官方页面为准")
    return im


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pages = {
        "page-01-cover.png": render_cover(),
        "page-02-team-chat.png": render_page(
            2, "01 · TEAM CHAT", "团队聊天变成任务入口",
            [("GitHub Copilot 公开预览", "在 Slack / Microsoft Teams 中提及 @GitHub，\n从讨论直接发起 Agent 任务。"),
             ("从讨论到交付", "团队可以补充上下文，异步排查问题，\n再回到 IDE 或 Pull Request 继续工作。"),
             ("边界", "需要付费 Copilot 计划；云端 Agent 会消耗\nAI credits，仍需团队权限和人工复核。",)],
            "来源：GitHub Changelog · Slack / Microsoft Teams",
            "工作入口从 IDE 扩展到团队讨论。"),
        "page-03-browser.png": render_page(
            3, "02 · BROWSER", "浏览器开始替你跑流程",
            [("Gemini in Chrome for Android", "美国 Android 用户可使用 Gemini in Chrome，\n完成网页总结、问答和跨应用整理。"),
             ("auto browse", "部分 AI Pro / Ultra 用户可以让它处理停车、\n订单和旅行等重复流程。"),
             ("边界", "当前有地区和套餐限制；模型会检测已知威胁，\n敏感操作设计为先请求确认。",)],
            "来源：Google Chrome 官方博客 · 2026-08-18",
            "浏览器从信息入口变成任务入口。"),
        "page-04-software.png": render_page(
            4, "03 · SOFTWARE", "软件创作门槛继续下降",
            [("Replit Free Mode", "由 GPT-5.6 Luna 支持，官方介绍中可先做\n想法探索、规划和反馈，再进入构建。"),
             ("真正的变化", "模型价格表现改善，开始被转化成更低的\n软件试错成本，而不只是跑分。"),
             ("边界", "这不等于完全不需要编程，也不代表\n全球无限免费；具体能力以 Replit 实际开放为准。",)],
            "来源：OpenAI 官方案例 · Replit · 2026-08-19",
            "先验证想法，再决定是否投入完整开发。"),
        "page-05-controls.png": render_page(
            5, "04 · CONTROL", "AI 能行动，也必须被管住",
            [("钱要有上限", "AWS AgentCore payments 支持 Agent 支付 API、\nMCP 服务和付费内容，并提供额度、过期时间和审计。"),
             ("数据要可控", "OpenAI 重申符合条件的 API 客户可使用 ZDR，\n并预览 Private Safety Processing。"),
             ("共同结论", "Agent 越能连续行动，权限、费用、数据保留\n和审计越不能缺席。",)],
            "来源：AWS AgentCore payments · OpenAI ZDR",
            "真正的企业级能力 = 执行能力 + 控制边界。"),
        "page-06-conclusion.png": render_conclusion(),
    }
    for name, image in pages.items():
        image.save(OUT / name, format="PNG", optimize=True)


if __name__ == "__main__":
    main()
