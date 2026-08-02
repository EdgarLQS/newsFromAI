from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

W, H = 1242, 1660
BG, NAVY, BLUE, WHITE, GREEN, GREEN_TEXT = "#EEF7FF", "#102A43", "#177DDC", "#FFFFFF", "#D9F7BE", "#1F4D2B"
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
OUT = Path("output/editorial/2026-08-01/xiaohongshu")

def font(size, bold=False):
    return ImageFont.truetype(FONT, size=size, index=1 if bold else 0)

def text(draw, xy, value, size, fill=NAVY, bold=False, spacing=12):
    draw.multiline_text(xy, value, font=font(size, bold), fill=fill, spacing=spacing)

def box(draw, xy, fill=WHITE, radius=24, outline=None):
    draw.rounded_rectangle(xy, radius=radius, fill=fill, outline=outline, width=2 if outline else 1)

def page(eyebrow, title, body=None, source=None):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((28, 28, W - 28, H - 28), radius=38, fill=BG, outline="#CFE4F7", width=3)
    text(d, (66, 76), eyebrow, 27, BLUE, True, 4)
    text(d, (66, 155), title, 54, NAVY, False, 8)
    if body:
        text(d, (66, body[0]), body[1], body[2], NAVY, False, 12)
    if source:
        text(d, (66, 1515), source, 20, "#49657D", False, 8)
    return im, d

def card(d, y, value, height=108, size=29, bold=False):
    box(d, (66, y, W - 66, y + height), radius=24)
    text(d, (92, y + 25), value, size, NAVY, bold, 10)

def save(im, n):
    OUT.mkdir(parents=True, exist_ok=True)
    im.save(OUT / f"page-{n:02d}.png")

def main():
    im, d = page("AI MODEL UPDATE · 2026.08", "AI 模型\n价格战来了", (315, "OpenAI 大幅降价\nDeepSeek V4-Flash 更新", 30), "OpenAI × DeepSeek\n工具成本与效率")
    box(d, (66, 570, W - 66, 760), radius=28)
    text(d, (98, 625), "开发者怎么选？", 48, BLUE, True)
    card(d, 825, "OpenAI：API 价格下调", 112, 30, True)
    card(d, 967, "DeepSeek：V4-Flash public beta", 112, 30, True)
    card(d, 1109, "重点：成本下降，任务分层更重要", 130, 30, True)
    save(im, 1)

    im, d = page("01 · OPENAI", "GPT-5.6\n真的降价了", (285, "API 新价格（每百万 token）：", 28))
    box(d, (66, 430, W - 66, 625), radius=28)
    text(d, (92, 470), "Luna ↓80%\nTerra ↓20%", 48, BLUE, True, 9)
    card(d, 690, "Luna：输入 $0.20   输出 $1.20", 128, 29)
    card(d, 848, "Terra：输入 $2   输出 $12", 128, 29)
    card(d, 1006, "ChatGPT 和 Codex 订阅价格不变。", 112, 28, True)
    text(d, (66, 1395), "价格变化针对 API；订阅服务另行计算。", 23)
    text(d, (66, 1515), "来源：OpenAI 官方公告\nopenai.com/index/advancing-the-price-performance-frontier-with-gpt-5-6/", 18, "#49657D", False, 7)
    save(im, 2)

    im, d = page("02 · DEEPSEEK", "V4-Flash\n正式进入 public beta")
    box(d, (66, 350, W - 66, 490), radius=25)
    for x, label in [(92, "Responses API"), (350, "Codex 适配"), (576, "Agent 更新")]:
        box(d, (x, 392, x + (230 if x == 92 else 210), 450), fill=BLUE, radius=28)
        text(d, (x + 18, 407), label, 22, WHITE, True)
    text(d, (66, 570), "官方称 V4-Flash-0731 主要进行了后训练，\n保留预览版的架构和规模。", 28, NAVY, False, 12)
    box(d, (66, 900, W - 66, 1090), fill=GREEN, radius=28)
    text(d, (94, 950), "注意：这不是 V4-Pro 最终版。\nPro 正式版仍待官方发布。", 28, GREEN_TEXT, True, 12)
    card(d, 1160, "先看 API 能力和任务适配，不要提前当成 Pro。", 132, 27, True)
    text(d, (66, 1515), "来源：DeepSeek API 更新日志\napi-docs.deepseek.com/updates/", 20, "#49657D", False, 8)
    save(im, 3)

    im, d = page("03 · 影响", "更多任务\n可以自动化了", (300, "低价模型更适合承担高频、重复、结构明确的工作：", 27))
    card(d, 475, "批量摘要和分类", 120, 31, True)
    card(d, 625, "代码初稿和测试生成", 120, 31, True)
    card(d, 775, "Agent 的重复性子任务", 120, 31, True)
    card(d, 925, "文档整理和信息抽取", 120, 31, True)
    box(d, (66, 1100, W - 66, 1300), fill=GREEN, radius=28)
    text(d, (94, 1145), "别只看 token 价格：还要看成功率、\n重试次数和人工修改时间。", 28, GREEN_TEXT, True, 12)
    card(d, 1360, "先从低风险、可量化的任务开始。", 110, 28, True)
    save(im, 4)

    im, d = page("04 · 选择", "不是越便宜\n就越适合")
    card(d, 305, "Luna\n高频、低风险、格式明确", 150, 28)
    card(d, 490, "Terra\n日常办公、代码辅助、一般 Agent", 150, 28)
    card(d, 675, "V4-Flash\n长上下文、工具调用、Coding Agent 实验", 150, 28)
    card(d, 860, "高阶模型\n复杂规划、关键判断、最终把关", 150, 28, True)
    box(d, (66, 1080, W - 66, 1260), fill=GREEN, radius=28)
    text(d, (94, 1125), "按任务分层，而不是按模型名气统一采购。", 29, GREEN_TEXT, True)
    card(d, 1320, "便宜模型负责规模，高阶模型负责判断。", 112, 27, True)
    save(im, 5)

    im, d = page("05 · ACTION", "今天就做一个\n小型 A/B 测试")
    card(d, 305, "① 选 20 个真实任务", 112, 30, True)
    card(d, 455, "② 记录成本、耗时、成功率", 112, 30, True)
    card(d, 605, "③ 统计重试和人工修改时间", 112, 30, True)
    card(d, 755, "④ 再决定是否迁移", 112, 30, True)
    box(d, (66, 950, W - 66, 1160), fill=GREEN, radius=28)
    text(d, (94, 1000), "先让低价模型承担重复劳动，\n再把高阶模型留给关键决策。", 29, GREEN_TEXT, True, 12)
    text(d, (66, 1260), "价格和版本信息以官方页面最新状态为准。", 22, "#49657D")
    save(im, 6)

if __name__ == "__main__":
    main()
