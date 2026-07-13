# datacollection — AI 新闻数据主线

`datacollection` 是 `newsFromAI` 的主线子项目，负责确定性的新闻采集、正文增强、规范化、去重、SQLite 历史、证据和只读导出。

当前稳定包版本为 **v0.30.0**，继续保留 **v0.29** 建立的 `news_store.db` 实时事实源、快照和只读数据设计。PR #3 已完成候选 v1、ChatGPT Skill 和只读 MCP 的工程基线，2026-07-12 的 v6 本地验收包已通过数据层审核；ChatGPT 内容选择、补充研究、日报、PPT 和生产观察仍是合并后的门禁。完成内容验收和发布决策后，再单独决定是否发布 v0.31.0。

## 文档

- 当前架构：[`docs/architecture.md`](docs/architecture.md)
- 产品边界：[`docs/product-boundary.md`](docs/product-boundary.md)
- 文档索引：[`docs/README.md`](docs/README.md)
- 当前工程状态：[`docs/roadmap-implementation-status.md`](docs/roadmap-implementation-status.md)
- v6 数据层验收：[`docs/phase1-v6-data-acceptance.md`](docs/phase1-v6-data-acceptance.md)
- 合并后计划：[`docs/post-merge-validation-and-observation-plan.md`](docs/post-merge-validation-and-observation-plan.md)
- 候选契约：[`docs/candidate-contract.md`](docs/candidate-contract.md)
- ChatGPT 验收方法：[`docs/chatgpt-validation.md`](docs/chatgpt-validation.md)
- 版本历史：[`docs/history.md`](docs/history.md)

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

这里的 `2026-07-11` 是示例历史业务日期，`2026-07-12` 是 v6 验收包执行日期。重新执行验收时应使用新的空输出目录，避免覆盖人工记录。

旧 JSON 迁移入口仍为 `news-ai storage migrate-json`；在 monorepo 中应显式指定父层根目录：

```bash
news-ai --root .. storage migrate-json --date 2026-07-11 --dry-run
news-ai --root .. storage migrate-json --all-dates
```

## 测试

```bash
git diff --check
ruff check src tests
mypy src
pytest -q
npm test
```

`datatoppt`、`ppttovideo`、`/presentation` 和 `/production` 当前属于 legacy / frozen-compatible。主线不再增加新的 Handoff、Materials 或内容生产平台能力；隐藏入口、停止写入、数据库迁移或归档必须等待内容验收、生产观察、备份恢复和用户再次明确确认。
