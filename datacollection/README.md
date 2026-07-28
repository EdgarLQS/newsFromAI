# datacollection

Python 3.12+ 的 AI 资讯编辑包生成器。

```bash
uv run news-ai --root .. --config config.yaml prepare --date 2026-07-19
```

新日期会先采集、增强和去重；已有该日期候选数据时会稳定重放。输出位于
`../output/editorial/YYYY-MM-DD/`。

同一天需要重新采集新增资讯时追加 `--refresh`：

```bash
uv run news-ai --root .. --config config.yaml prepare --date 2026-07-19 --refresh
```

默认来源在 `config.yaml`。`acquisition.rss.feeds` 中的官方发布、论文、评测、事故和社区
线索都会自动采集到候选池；`acquisition.manual_watchlist` 中没有稳定 RSS 的官方页面、论文
和评测页写入编辑包供人工检查。每条候选通过 `sourceRole` 标记采集用途：发现线索、评测、
研究和事故都不能绕过一手来源核查。X 账号不自动抓取，原帖必须回到官方公告、产品文档、
模型卡、官方仓库或事故报告核查；不要把没有稳定 RSS 的网页或社交账号伪装成 RSS 来源。
国内重点来源（Qwen、DeepSeek、Kimi、智谱、豆包、文心/千帆、混元、盘古、MiniMax）
目前进入人工核查清单；发现正式更新后，再回到对应官方页面确认。

```bash
uv run --extra dev ruff check src tests
uv run --extra dev mypy src
uv run --extra dev pytest -q
```
