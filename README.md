# News From AI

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

输出：

```text
output/editorial/
├── publication-ledger.csv
├── weekly-feedback.md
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
- Microsoft Foundry What's New。

Hacker News 只用于发现社区线索，不能单独作为正式内容依据。人工检查页不会被
程序抓取，会作为链接和检查说明出现在每天的 `candidates.md` 中。

将当日 `candidates.md` 交给 ChatGPT/Codex，要求它：

1. 回到官方公告、产品文档或原始发布核查事实；
2. 只选择会影响职场人或技术从业者近期工作方式的变化；
3. 每条说明发生了什么、影响谁、为什么重要、是否需要行动；
4. 分别生成公众号、小红书和头条草稿；
5. 没有重要内容时少选或不选。

发布后手动补充 `publication-ledger.csv`。下次遇到同一事件时，编辑包会显示
此前发布的日期、平台和链接，但不会自动删除候选，方便人工判断是否值得跟进。
每周在 `weekly-feedback.md` 记录阅读、收藏、转发、新增关注和典型反馈。

## 项目范围

保留：

- 重点官方来源和少量社区线索源；
- RSS/Hacker News 采集与正文提取；
- URL 规范化、确定性去重和事件历史；
- SQLite 事实存储；
- 隐私检查后的 JSON 与 Markdown 编辑包。

不包含 Web 工作台、自动发布、定时调度、本地模型写作、PPT、图片卡片、
TTS 或视频生产。删除前的实现可从 Git 标签
`archive/pre-editorial-pivot-2026-07-19` 恢复。

## 开发验证

```bash
cd datacollection
uv run --extra dev ruff check src tests
uv run --extra dev mypy src
uv run --extra dev pytest -q
```

产品规格见 [docs/specs/2026-07-19-editorial-publishing-pivot.md](docs/specs/2026-07-19-editorial-publishing-pivot.md)。
