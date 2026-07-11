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

## 导出 ChatGPT 候选数据

新契约从当天 `candidate.json` 读取候选成员关系，并在已有 `dbstore/news_store.db` 中补充稳定 ID、原始摘要、正文、作者、标签、热度和证据。它不读取 `/presentation`、Handoff、Manifest 或 Bundle，也不会创建或修改数据库。

切换到本分支后先刷新可编辑安装，使 `news-ai` 入口指向新的分发层：

```bash
cd datacollection
pip install -e . --no-deps --no-build-isolation
```

导出到标准输出：

```bash
news-ai --root .. candidates export --date 2026-07-11
```

原子写入文件：

```bash
news-ai --root .. candidates export \
  --date 2026-07-11 \
  --output ../output/datacollection/data_2026-07-11/chatgpt-candidates.json
```

也可以使用同一入口运行：

```bash
python -m news_from_ai --root .. candidates export --date 2026-07-11
```

导出会阻断非法或重复 URL、日期不一致、缺失必填字段、个人绝对路径、显式密钥/授权信息和敏感 URL 查询参数。主库缺失或单条匹配失败时不会创建数据库，而是使用候选文件中的兼容事实并向标准错误输出警告。

字段说明见 [`datacollection/docs/candidate-contract.md`](datacollection/docs/candidate-contract.md)，Schema 见 [`datacollection/examples/chatgpt-candidates.schema.json`](datacollection/examples/chatgpt-candidates.schema.json)。

## 历史样本验证

推荐正常、高热 HN、重复、稀疏和不完整五类历史日期：

```bash
cd datacollection
news-ai --root .. validation samples
```

生成 Markdown 验收表：

```bash
news-ai --root .. validation samples \
  --format markdown \
  --output ../output/chatgpt-validation/sample-matrix.md
```

一键生成候选 JSON、矩阵和验收清单：

```bash
news-ai --root .. validation prepare \
  --output-dir ../output/chatgpt-validation/run-2026-07-11
```

验收包目标目录必须不存在或为空，避免覆盖人工记录。命令只读访问历史候选和数据库，并将相对文件名、候选数量和警告写入新的 manifest。

完整步骤见 [`datacollection/docs/chatgpt-validation.md`](datacollection/docs/chatgpt-validation.md)。验证结果 Schema 位于 [`datacollection/examples/chatgpt-validation-result.schema.json`](datacollection/examples/chatgpt-validation-result.schema.json)。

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

仓库根目录的 `.github/workflows/datacollection-ci.yml` 会在 `main`、`agent/**` 和面向 `main` 的 PR 上运行 datacollection 主线门禁。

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

候选导出与历史验证快速回归：

```bash
cd datacollection
pytest -q \
  tests/test_candidate_export.py \
  tests/test_candidate_export_privacy.py \
  tests/test_mcp_v028.py \
  tests/test_validation_samples.py \
  tests/test_validation_bundle.py \
  tests/test_validation_bundle_safety.py
```

Bug 修复必须附带回归测试。冻结项目即使退出默认门禁，也必须保留独立可运行测试，不能无声腐化。

## 当前重构方向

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

阶段 0 已完成。阶段 1 的数据接口、历史样本推荐和验收包工具已经实现；仍需在真实本地历史数据上运行完整门禁和五类 ChatGPT 验收，未满足门禁前不进入 UI 删除、数据库迁移或 legacy 归档。
