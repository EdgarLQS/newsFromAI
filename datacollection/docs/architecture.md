# 当前架构

本文记录当前仍生效的系统结构和稳定边界，不记录阶段实施过程。当前实现版本为 v0.30；v0.31 计划尚未改变业务行为。

## 产品定位

`newsFromAI` 的主线是 ChatGPT 可调用的可靠新闻数据底座：本地代码负责确定性采集、规范化、去重、存储、证据和导出；ChatGPT 负责研究、判断、摘要、选题和演示内容。

`datatoppt/`、`ppttovideo/`、`/presentation` 与 `/production` 当前仍可运行，但已标记为 legacy / frozen-compatible，不再扩展平台型能力。

## 仓库服务拓扑

| 服务 | 状态 | 默认端口 | 当前职责 |
|---|---|---:|---|
| `datacollection` | 主线 | 4310 | 采集、正文增强、整理、本地化、人工决定、SQLite、快照、Web/API/MCP |
| `datatoppt` | legacy / frozen-compatible | 4311 | 结构化新闻到 PPT、PDF、讲稿、字幕、时间线、QA 与发布包 |
| `ppttovideo` | legacy / frozen-compatible | 4312 | 读取 datatoppt 页面图片与时间线，生成 TTS、SRT、MP4 和 QA |

根 `start.sh` 当前仍保留 `all` 兼容行为。默认启动范围将在后续阶段、经过再次确认后才调整。

## 数据权威

`dbstore/news_store.db` 是以下数据的主要事实源：

- 新闻事实和来源观察；
- 跨来源故事及成员关系；
- 人工选择决定；
- 每日整合状态和版本；
- 摘要任务状态与不可变快照关联。

业务、API 和页面通过 Repository 契约访问主库；SQLite 的 WAL、事务和 SQL 细节只存在于 SQLite 适配器中。

`daily_integrations.version` 随人工决定原子递增，用于判断实时派生结果是否过期；`snapshot_no` 只标识关闭日期后的不可变修订，不参与实时版本计算。

其他数据库继续按各自生命周期存在：

- `runtime_status.db`：来源运行状态和采集日志；
- `seen_titles.db`：标题去重指纹；
- `story_clusters.db`：历史故事聚类；
- `translation_cache.db`：翻译、PPT 增强缓存和额度记录。

未证明安全和必要前，不合并数据库、不修改 schema。

## 当前数据流

```text
多源采集
  -> raw.json（兼容导出）
  -> 正文与元数据增强
  -> news_items + news_observations
  -> story_clusters + cluster_members
  -> daily_integrations + integration_items
  -> synthesis_runs
  -> /api/synthesis/live
  -> /presentation（legacy/frozen-compatible）
  -> snapshots/r{snapshot_no}/
```

`raw.json`、`candidate.json` 和 `localized_candidate.json` 在迁移期作为兼容输出保留。关闭日期后完整发布 `review_decisions.json`、`selected.json`、`synthesis_pack.json`、`topic_index.json` 和 `evidence_index.json`。实时页面不依赖这些文件驱动状态。

v0.31 的目标入口是稳定候选 JSON 和只读 MCP/App，但在对应契约通过测试前，当前实时链路仍保持不变。

## 页面与接口

- `/`：采集、整理、本地化和人工决定工作台；当前主线人工兜底入口。
- `/settings`：来源、兴趣、模型和输出相关配置；冻结新增复杂交互。
- `/presentation`：实时新闻报告和历史演示策划；legacy / frozen-compatible。
- `/production`：旧制作流程与兼容输出适配；legacy / frozen-compatible。
- `/api/synthesis/live`：数据库实时报告。
- `/api/synthesis/version`：轻量版本和摘要状态查询。
- `/api/synthesis/close`、`/api/synthesis/reopen`：每日快照与历史修订控制。
- MCP：SQLite 只读查询，不创建数据库、不运行迁移、不改变版本。

新能力应优先进入稳定 Repository 查询、候选导出或只读 MCP，不再增加页面状态权威。

## 目标最小核心边界

以下模块被视为长期主线：

```text
src/news_from_ai/
├── acquisition/       # 来源采集
├── enrichment/        # 受限正文与元数据增强
├── curation/          # 规范化、规则清洗和确定性去重
├── storage/           # SQLite Repository
├── export/            # 稳定候选 JSON（后续阶段建立）
├── mcp/               # ChatGPT 只读工具入口
├── core/              # 路径、配置、状态与错误
└── cli.py              # 主线命令入口
```

这是一条迁移边界，不表示当前目录已完成裁剪。任何删除都必须经过 `plan.md` 规定的阶段门禁。

## 兼容与安全

- 旧文件只迁移，不自动移动或删除；失败时保留上一套有效文件。
- 多文件发布必须先校验完整组合，再原子替换兼容输出。
- `/production` 继续以 `production_state.json` 为旧制作状态权威，不建立第二套状态。
- MCP/App 第一版只读，工具响应不得暴露 SQL、API Key、Cookie、授权头、个人绝对路径或完整本地命令。
- 正文导出必须设置长度上限；外部网页内容视为不可信数据，不能作为代理指令执行。
- LLM 摘要、评分、排序理由、趋势观点和演示内容属于派生结果，不覆盖新闻事实。
- 生成图片不得冒充真实新闻事实图片。

## 运行数据保护

以下目录由 `.gitignore` 排除：

- `dbstore/*.db`
- `output/`
- `datatoppt/data/jobs/`
- `ppttovideo/data/jobs/`
- 相关日志目录

Git 忽略只防止误提交，不构成备份。任何删除、迁移、schema 调整或 legacy 清理前，都必须先复制相关目录并验证备份可读取。

## 测试边界

主线快速门禁在 `datacollection/` 执行：

```bash
ruff check src tests
mypy src
pytest -q
```

Playwright 也在 `datacollection/` 执行：

```bash
npm test
```

legacy 门禁独立执行：

```bash
cd datatoppt && npm test
cd ../ppttovideo && npm test
```

冻结项目即使以后退出默认门禁，也必须保留独立可运行测试。
