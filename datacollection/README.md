# datacollection — AI 新闻数据主线

`datacollection` 是 `newsFromAI` 的主线子项目，负责确定性的新闻采集、正文增强、规范化、去重、SQLite 历史、证据和只读导出。

当前稳定实现版本为 **v0.30**，保留 **v0.29** 建立的 `news_store.db` 实时事实源、快照和只读 MCP 设计。v0.31 正在将研究、筛选、摘要和演示生成迁移到 ChatGPT。

## 文档

- 当前架构：[`docs/architecture.md`](docs/architecture.md)
- 版本历史：[`docs/history.md`](docs/history.md)
- 文档索引：[`docs/README.md`](docs/README.md)
- 当前计划：[`docs/plan.md`](docs/plan.md)
- 候选契约：[`docs/candidate-contract.md`](docs/candidate-contract.md)
- ChatGPT 验收：[`docs/chatgpt-validation.md`](docs/chatgpt-validation.md)

## 常用命令

从本目录执行：

```bash
python -m pip install -e ".[dev]"

news-ai --root .. serve --date 2026-07-11
news-ai --root .. candidates export --date 2026-07-11
news-ai --root .. validation samples
news-ai --root .. validation prepare \
  --output-dir ../output/chatgpt-validation/run-2026-07-12-v6
```

`--date 2026-07-11` 表示可重放的历史业务样本；`run-2026-07-12-v6` 中的日期表示本轮验收包生成日期。

旧 JSON 迁移入口仍为 `news-ai storage migrate-json`；在 monorepo 中应显式指定父层根目录：

```bash
news-ai --root .. storage migrate-json --date 2026-07-11 --dry-run
news-ai --root .. storage migrate-json --all-dates
```

## 测试

```bash
ruff check src tests
mypy src
pytest -q
npm test
```

`datatoppt`、`ppttovideo`、`/presentation` 和 `/production` 当前属于 legacy / frozen-compatible；主线不再增加新的 Handoff、Materials 或内容生产平台能力。
