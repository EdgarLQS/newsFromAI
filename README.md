# News From AI — ChatGPT 新闻数据底座

`newsFromAI` 用于采集、规范化、去重、存储和追溯 AI 新闻，并向 ChatGPT 提供稳定的候选数据与证据。

> **产品边界：** 本地代码负责可靠、确定、可追溯的数据处理；ChatGPT 负责研究、判断、翻译、摘要、选题、日报和演示内容生成。

当前稳定版本为 **v0.30**；`v0.31` 正在进行产品收缩与 ChatGPT 原生工作流重构。完整边界见 [`datacollection/docs/product-boundary.md`](datacollection/docs/product-boundary.md)，实施顺序见 [`datacollection/docs/plan.md`](datacollection/docs/plan.md)。

## 当前仓库结构

```text
/
├── datacollection/    # 主线：采集、数据增强、去重、SQLite、候选导出与 MCP
├── datatoppt/         # legacy/frozen：新闻到 PPT/PDF/字幕/QA
├── ppttovideo/        # legacy/frozen：TTS、SRT 与 FFmpeg 视频渲染
├── dbstore/           # 5 个 SQLite 数据库（运行时数据，gitignored）
├── output/            # datacollection 运行产物（gitignored）
├── start.sh           # 当前兼容启动器
├── stop.sh
└── service-ports.sh   # 本地服务默认端口
```

## 子项目状态与基线

| 子项目 | 状态 | 入口 | 默认端口 | 输入 | 主要输出 | 测试 |
|---|---|---|---:|---|---|---|
| `datacollection/` | **主线** | `cd datacollection && ./start.sh YYYY-MM-DD` | 4310 | 来源配置、RSS/API/网页 | SQLite、候选 JSON、历史快照 | `ruff check src tests`、`mypy src`、`pytest -q`、`npm test` |
| `datatoppt/` | **legacy / frozen-compatible** | `cd datatoppt && ./start.sh` | 4311 | 5～10 条 JSON 或 Markdown 新闻 | PPTX、PDF、SRT、timeline、QA、ZIP | `npm test` |
| `ppttovideo/` | **legacy / frozen-compatible** | `cd ppttovideo && ./start.sh` | 4312 | `timeline.json`、`slides/slide-*.png` | MP4、SRT、音频、timeline、QA | `npm test` |

冻结区域保持最后可用能力和兼容修复，但不再新增通用 PPT、视频、审核或发布平台功能。

## 推荐使用方式

当前推荐只启动主线数据工作台：

```bash
./start.sh datacollection 2026-07-11
```

当前兼容启动器仍支持全部服务：

```bash
./start.sh
./start.sh datatoppt
./start.sh ppttovideo
./stop.sh
```

默认 `all` 行为会在后续阶段、经过再次确认后才调整；本阶段不改变运行行为。

## 数据权威与运行目录

`dbstore/news_store.db` 是新闻事实、来源观察、人工决定和每日状态的主要事实源。LLM 摘要、评分、趋势观点和演示内容属于派生结果，不得覆盖原始事实字段。

| 目录 | 内容 | 生命周期 |
|---|---|---|
| `dbstore/` | 5 个 SQLite 数据库 | 主库持久保留，其他库按各自策略维护 |
| `output/datacollection/data_{date}/` | `raw.json`、`candidate.json`、兼容本地化产物 | 运行时兼容输出 |
| `output/datacollection/artifacts_{date}/` | 选择、整合、快照和历史 legacy 产物 | 收缩前保持可读 |
| `datatoppt/data/jobs/` | PPT 任务产物 | legacy 运行数据 |
| `ppttovideo/data/jobs/` | 视频任务产物 | legacy 运行数据 |

这些目录均不应提交到 Git。**Git 忽略不是备份**；删除、迁移或修改数据库前必须单独备份并验证可读取。

数据库职责详见 [`dbstore/README.md`](dbstore/README.md)。

## 开发门禁

```bash
# Python 主线
cd datacollection
ruff check src tests
mypy src
pytest -q
npm test                 # Playwright，慢测/需浏览器 runtime

# legacy 独立门禁
cd ../datatoppt && npm test
cd ../ppttovideo && npm test
```

Bug 修复必须附带回归测试。冻结项目即使退出默认门禁，也必须保留独立可运行测试，不能无声腐化。

## 当前重构方向

目标链路：

```text
多源采集
  -> 规范化与确定性去重
  -> SQLite 历史与证据
  -> 稳定 JSON / 只读 MCP App
  -> ChatGPT Project + Skill + Deep Research
  -> 人工确认
  -> JSON / 日报 / PPT
  -> 可选确定性视频渲染
```

第一批工作只建立边界、基线、候选 Schema 和 ChatGPT 闭环验收材料，不删除业务代码、不修改数据库 schema，也不停止现有权威产物。
