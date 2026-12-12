# News From AI

## 公共采集

每天北京时间 07:17 计划生成 [公共元数据](public/latest.json)。云端只读取公开来源，条目只含标题、HTTPS 原文链接、来源名、来源 ID 和时间。带查询参数的链接会被跳过。时间来自来源适配器，部分缺日期的条目可能使用发现时间。请回到原文核查。历史版本中旧的 handoff 文件已停更，不应用于新订阅。个人配置、筛选和阅读状态请留在独立私有仓库中。以下为原有本地编辑工具的说明。

`newsFromAI` 每个工作日生成一份可交给 ChatGPT/Codex 的 AI 资讯编辑包，
帮助作者在 30～45 分钟内完成筛选、终审和手动发布。

项目只负责确定性的采集、正文提取、去重、历史关联和候选导出。新闻价值
判断、原始来源核查、中文写作和多平台改写交给 ChatGPT/Codex；最终发布由
作者确认。

采集只保留业务日期当天和前一天的内容，再进行正文提取；RSS 中更早的归档
不会进入当日候选，也不会拖慢编辑包生成。

## 使用

```bash
cd datacollection
uv run news-ai \
  --root .. \
  --config config.yaml \
  prepare --date 2026-07-19
```

同一天需要再次采集新内容时使用：

```bash
uv run news-ai \
  --root .. \
  --config config.yaml \
  prepare --date 2026-07-19 --refresh
```

`--refresh` 会重新采集并更新当日编辑包，供外部的 Codex 自动任务在上午、
下午和收盘前执行增量分析；未传该参数时仍稳定重放已有候选。

也可以直接执行一键采集脚本：

```bash
./scripts/collect_ai_news.sh
```

脚本可在任意时间手动执行，设置本机代理并刷新当天候选；它不会生成分析文件、发布内容或修改 `publication-ledger.csv`。

输出：

下面同时列出采集程序的日报输出和 Codex 工作流的周总结输出；`weekly/` 不由
`news-ai prepare` 生成。

```text
output/editorial/
├── publication-ledger.csv
├── weekly-feedback.md
├── weekly/
│   └── YYYY-Www/
│       ├── weekly-summary.json
│       └── weekly-summary.md
└── 2026-07-19/
    ├── candidates.json
    └── candidates.md
```

## 信息来源

自动采集的官方 RSS：

- OpenAI News、Google Blog、GitHub Changelog；
- Hugging Face Blog、Google DeepMind；
- NVIDIA AI Blog、AWS Machine Learning Blog。

人工检查的官方页面：

- Anthropic Newsroom；
- Mistral Latest News；
- Microsoft Foundry What's New；
- Google Gemini API Changelog、Microsoft AI Blog、Meta AI Blog；
- Cohere、Replicate、Ollama、Cursor、Vercel AI SDK、LangChain、LlamaIndex；
- NVIDIA NIM 文档和 Hugging Face Models。

官方 X 账号观察清单：

- OpenAI、Codex、ChatGPT、Anthropic、Claude、Gemini、Google DeepMind；
- Mistral、Meta AI、Microsoft Copilot、Cursor、Hugging Face、Ollama、Replicate、Vercel。

X 账号仅用于发现官方原帖线索，不自动抓取，也不能单独作为事实依据；正式内容必须回到
官方公告、产品文档、模型卡、官方仓库或事故报告核查。个人账号、截图、转述和未经确认的
“重置/故障”消息不直接入选。

Hacker News 只用于发现社区线索，不能单独作为正式内容依据。人工检查页不会被
程序抓取，会作为链接和检查说明出现在每天的 `candidates.md` 中。

将当日 `candidates.md` 交给 ChatGPT/Codex，按
[每日 AI 资讯分析与 PPT、小红书双版面工作流](docs/workflows/daily-ai-news-editorial-and-canva.md)
执行。核心顺序是：

1. 回到官方公告、产品文档或原始发布核查事实；
2. 结合 `duplicateGroupId`、规范化官方 URL 和实际事件进行增量去重；
3. 纳入新模型、新工具、API/平台、IDE 集成、开源项目和会影响职场人或技术从业者近期工作方式、工具、成本或效率的变化；
4. 将结果分为主推、备选、观察三层，每天目标保留 8–12 条供人工终审，内容不足时少选；
5. 每条说明发生了什么、影响谁、为什么重要、是否需要行动；观察项可明确写“暂时无需行动”，但必须有一手来源和跟踪价值；
6. 平台更新可以进入三层，研究、开源项目、模型卡和重要安全事件可进入观察层，服务事故单列警告；媒体、Hacker News 和聚合站只作线索，正式事实必须回到官方来源；
7. 先生成分时分析和日终总结，没有足够可靠内容时少选或不选；
8. 只有作者明确要求后，才生成统一内容稿和 PPT、小红书双版面。

每周总结按[AI 资讯周总结工作流](docs/workflows/weekly-ai-news-summary.md)执行：读取最近完整自然周的每日候选包，按实际事件去重，回到一手来源核验后最多选择 5 件代表性事件，生成 Markdown 和 JSON；缺少日期时不得标记为完整周报。

默认同时制作 `16:9` PPT 和 6 页、`1242 × 1660` 的小红书图文。两套版面共用
统一内容稿，在同一网页中分别适配宽屏和竖屏布局；最终导出可编辑 `.pptx` 和
小红书逐页图片，并可按需继续导入 Canva。定时任务不得自动生成平台内容或发布。
制作过程按“选题 → 交付格式与结构 → 统一内容稿 → 对比色卡 → 双版封面 →
网页双预览 → 双格式导出 → 成品复核”逐步提示作者选择。

当前仓库已记录这套目标流程，PPTX 和双版面网页生成能力尚待后续实现；现有
`news-ai prepare` 行为不变。

发布后按
[工作流的“发布确认与复盘”阶段](docs/workflows/daily-ai-news-editorial-and-canva.md#第八阶段发布确认与复盘)
补充 `publication-ledger.csv`。必须使用公开帖子链接和准确发布时间；信息不全时
先在当日平台目录记录“台账待补充”，不写占位行。一篇内容包含多个实际事件时，
按 `duplicateGroupId` 分别登记，共用同一帖子链接。下次遇到同一事件时，编辑包
会显示此前发布的日期、平台和链接，但不会自动删除候选，方便人工判断是否值得
跟进。每周在 `weekly-feedback.md` 记录阅读、收藏、转发、新增关注和典型反馈。

## 项目范围

保留：

- 重点官方来源和少量社区线索源；
- RSS/Hacker News 采集与正文提取；
- URL 规范化、确定性去重和事件历史；
- SQLite 事实存储；
- 隐私检查后的 JSON 与 Markdown 编辑包。

本地采集命令不包含 Web 工作台、自动发布、定时调度、本地模型写作、TTS 或
视频生产。作者确认后的交互式制作流程可以使用本地网页生成 PPT 和小红书双版面，
但不得并入定时采集或绕过人工终审。删除前的实现可从 Git 标签
`archive/pre-editorial-pivot-2026-07-19` 恢复。

## 开发验证

```bash
cd datacollection
uv run --extra dev ruff check src tests
uv run --extra dev mypy src
uv run --extra dev pytest -q
```

产品规格见 [docs/specs/2026-07-19-editorial-publishing-pivot.md](docs/specs/2026-07-19-editorial-publishing-pivot.md)。
