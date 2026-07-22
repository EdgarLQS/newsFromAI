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

默认来源在 `config.yaml`。`acquisition.rss.feeds` 中的官方 RSS 自动采集，
`acquisition.manual_watchlist` 中的官方页面写入编辑包供人工检查，Hacker News
只用于发现社区线索。不要把没有稳定 RSS 的网页伪装成 RSS 来源。

```bash
uv run --extra dev ruff check src tests
uv run --extra dev mypy src
uv run --extra dev pytest -q
```
