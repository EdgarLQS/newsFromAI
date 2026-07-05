# 当前架构

本文只记录当前仍生效的结构，不保留阶段实施过程。

## 数据权威

`dbstore/news_store.db` 是新闻、采集观察、跨来源主题、人工决定、摘要任务和每日整合状态的唯一事实源。业务、API 和页面通过 Repository 契约访问数据；SQLite 的 WAL、事务和 SQL 细节只存在于 SQLite 适配器中。

`daily_integrations.version` 在每次人工决定时原子递增，用于判断摘要是否过期。`snapshot_no` 只标识关闭日期后发布的不可变修订，不参与实时数据版本计算。

## 数据流

```text
多源采集
  -> news_items + news_observations
  -> story_clusters + cluster_members
  -> daily_integrations + integration_items
  -> synthesis_runs
  -> /api/synthesis/live
  -> /presentation
  -> output/datacollection/artifacts_{date}/snapshots/r{snapshot_no}/
```

`raw.json`、`candidate.json` 和 `localized_candidate.json` 在迁移期作为兼容导出保留。`output/datacollection/artifacts_{date}/` 下完整发布 `review_decisions.json`、`selected.json`、`synthesis_pack.json`、`topic_index.json` 和 `evidence_index.json`；读取端不使用这些文件驱动实时页面状态。

## 页面与接口

- `/`：采集、整理、本地化和人工决定工作台。
- `/presentation`：唯一实时新闻报告页面，轮询 version API 并按需刷新完整报告。
- `/production`：冻结的旧输出适配器入口，不扩展新能力。
- `/api/synthesis/live`：数据库实时报告。
- `/api/synthesis/version`：轻量版本和摘要状态查询。
- `/api/synthesis/close`、`/api/synthesis/reopen`：每日快照与历史修订控制。

## 兼容与安全

- 旧文件只迁移，不自动移动或删除；迁移按日期事务执行并校验源文件 SHA-256。
- MCP 以 SQLite 只读模式查询，不创建数据库、不运行迁移、不改变版本。
- 顶层 JSON 兼容文件仅在完整快照校验后原子替换；失败时保留上一套有效文件。
- `/production` 继续以 `production_state.json` 为状态权威，不建立第二套制作状态。
- Web 和 MCP 响应不得暴露 API Key、个人绝对路径或完整本地命令路径。

## PostgreSQL 适配边界

业务动作依赖 Repository 方法，不依赖连接对象、SQL 占位符或 SQLite row。后续 PostgreSQL 支持通过新增 Repository 适配器和迁移实现完成，不修改页面或领域行为。
