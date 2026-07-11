# CLAUDE.md — 父层上下文

本仓库当前主线是 **ChatGPT 可调用的 AI 新闻数据底座**。`datacollection/` 负责采集、确定性处理、SQLite 历史、结构化导出和只读 MCP；`datatoppt/` 与 `ppttovideo/` 为 legacy / frozen-compatible 子项目。

开始工作前依次阅读：

1. `README.md`
2. `datacollection/AGENTS.md`
3. `datacollection/docs/product-boundary.md`
4. `datacollection/docs/architecture.md`
5. `datacollection/docs/plan.md`

## 子项目索引

| 范围 | 状态 | 入口 | 文档 |
|---|---|---|---|
| `datacollection/` | 主线 | `cd datacollection && ./start.sh YYYY-MM-DD` | `datacollection/CLAUDE.md` |
| `datatoppt/` | legacy / frozen-compatible | `cd datatoppt && ./start.sh` | `datatoppt/README.md` |
| `ppttovideo/` | legacy / frozen-compatible | `cd ppttovideo && ./start.sh` | `ppttovideo/README.md` |
| 仓库根目录 | 兼容启动/停止 | `./start.sh` / `./stop.sh` | `README.md` |

默认端口由 `service-ports.sh` 定义：datacollection 4310、datatoppt 4311、ppttovideo 4312。

## 产品边界

- 本地代码负责采集、规范化、去重、持久化、证据、审计、稳定导出和确定性媒体渲染。
- ChatGPT 负责研究、判断、选题、翻译、摘要、趋势分析、日报、讲稿、PPT 和自然语言审核。
- `datatoppt/`、`ppttovideo/`、`/presentation`、`/production` 和新的 Pack/Manifest/Bundle/State 契约均处于冻结区。
- 冻结区允许兼容修复、安全修复和回归测试，不允许新增平台型能力。
- 删除、归档、SQLite schema 修改、MCP 写工具和永久移除 legacy 服务必须再次获得用户确认。

## 数据保护

- `dbstore/`、`output/`、`datatoppt/data/jobs/`、`ppttovideo/data/jobs/` 和日志目录都是用户运行数据。
- 未经明确授权，不删除、不迁移、不覆盖这些目录。
- `.gitignore` 不是备份；任何破坏性工作前必须先验证独立备份可读取。
- `dbstore/news_store.db` 是核心事实源；LLM 派生内容不得覆盖事实字段。

## 协作规则

- 评审、诊断和规划默认只读；只有用户明确要求实施时才修改。
- 保留用户既有改动，不擅自暂存、提交、推送、丢弃或重写历史。
- Bug 修复必须有回归测试。
- 新契约先写失败测试，再实现。
- 收缩顺序固定为：停止新增 → 隐藏入口 → 停止写入 → 保留只读 → 删除实现。
- 稳定架构事实写入 `architecture.md`，版本结果写入 `history.md`，只保留一份当前实施计划。

## 当前门禁

```bash
cd datacollection
ruff check src tests
mypy src
pytest -q
npm test

cd ../datatoppt && npm test
cd ../ppttovideo && npm test
```

Playwright 的 `package.json` 位于 `datacollection/`，不得从仓库根目录误执行 `npm test`。legacy 项目以后即使退出默认门禁，也必须保留独立测试入口。

## 当前版本

- 稳定实现：v0.30
- 当前计划：v0.31 ChatGPT 原生重构与产品收缩
- 当前计划不授权立即删除 legacy 代码或修改数据库 schema。
