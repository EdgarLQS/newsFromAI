# 生产观察、确定性重放与 MCP 对话验收

本文说明 `agent/phase2-production-observation` 中新增的只读记录工具。它用于执行 [`post-merge-validation-and-observation-plan.md`](post-merge-validation-and-observation-plan.md) 的工作包 B，不修改 SQLite schema，不停止 legacy 写入，也不改变 UI 或默认启动入口。

## 1. 每日生产观察记录

每日内容验收完成后，从候选导出、结构化内容验收结果和 `runtime_status.db` 生成一份观察记录：

```bash
news-ai --root .. observation collect \
  --date 2026-07-11 \
  --candidate-file ../output/chatgpt-validation/run-2026-07-12-v6/normal-2026-07-11.candidates.json \
  --validation-result ../output/chatgpt-validation/run-2026-07-12-v6/normal-2026-07-11.validation.json \
  --output ../output/production-observation/2026-07-11.json
```

默认只读查询：

```text
../dbstore/runtime_status.db
```

也可以通过 `--runtime-db` 指向另一份已存在的运行状态数据库。工具使用 SQLite `mode=ro`，数据库不存在或无法安全读取时只记录 warning，不创建数据库、不初始化表、不运行迁移。

观察记录包含：

- 采集来源成功、失败和抓取数量；
- 候选数、Schema 错误和隐私错误；
- 主库匹配数、fallback 数和匹配率；
- 摘要、正文和外部证据覆盖率；
- HN 数量和最高热度；
- `event-*` 事件组、规范化重复 URL 和时间 warning；
- 最终选择、合并事件、研究候选和补充引用数量；
- 人工修订程度和事实、证据、重复、PPT 问题；
- 日报/PPT 是否完成以及降级原因。

正式 Schema：

```text
../examples/production-observation.schema.json
```

只有候选、来源指标、内容验收、日报和 PPT 均完整时，记录才会标记为 `success`。缺少内容结果或来源指标时自动降级为 `degraded`；候选 Schema、隐私或内容事实门禁失败时标记为 `product_failure`。

## 2. 记录客观外部失败

因来源中断等客观原因没有候选文件时，可以记录外部失败：

```bash
news-ai --root .. observation collect \
  --date 2026-07-15 \
  --outcome external_failure \
  --external-reason "Upstream source was unavailable; no database or schema change was made." \
  --output ../output/production-observation/2026-07-15.json
```

`externalReason` 必须是可展示的安全说明，不得包含密钥、授权头或个人绝对路径。

## 3. 确定性重放

对相同业务日期、候选输入和数据库快照执行两次导出后，比较两个文件：

```bash
news-ai observation replay \
  --first ../output/replay/run-1/2026-07-11.candidates.json \
  --second ../output/replay/run-2/2026-07-11.candidates.json \
  --output ../output/replay/2026-07-11-comparison.json
```

比较同时覆盖：

- JSON 规范化后的语义 hash；
- 原始文件字节 hash；
- `candidateRef`；
- `event-*` 事件组；
- 来源族；
- `firstSeenAt`；
- 批次统计。

任何候选契约错误、语义漂移、字节漂移或关键字段漂移都会返回非零退出码。若只要求确认语义稳定，也应保留字节差异报告，并解释格式化或换行变化来源。

## 4. 汇总观察周期

传入每日记录并生成阶段 2 观察窗口汇总：

```bash
news-ai observation summarize \
  --record ../output/production-observation/2026-07-11.json \
  --record ../output/production-observation/2026-07-12.json \
  --record ../output/production-observation/2026-07-13.json \
  --output ../output/production-observation/summary.json
```

工具检查：

- 是否达到 7 个连续成功日；
- 或累计至少 10 个运行日且至少 7 个成功日；
- 成功日主库匹配率是否持续达到 80%；
- 是否存在高严重度事实问题；
- 是否有重复日期、损坏记录或未解释的产品失败。

外部失败可以进入累计运行日，但不会计入成功日。只有窗口、匹配率、事实和记录完整性全部通过时，`ready` 才为 `true`。

## 5. MCP 真实对话验收

MCP 对话验收记录使用：

```text
../examples/mcp-dialogue-acceptance.schema.json
```

一份记录至少包含 10 次代表性调用，并覆盖六个结构化工具：

- `list_candidates`；
- `get_candidate`；
- `get_candidate_evidence`；
- `get_recent_selected`；
- `get_topic_history`；
- `get_user_preferences`。

同时必须覆盖正常查询、空数据、非法日期、非法 ID、参数上限、数据库锁和数据库缺失。每次调用只记录验收元数据，不保存可能包含敏感信息的完整响应。

在真实对话前后分别计算 `dbstore/news_store.db` 的 SHA-256，并写入 `databaseHashBefore`、`databaseHashAfter`。校验命令：

```bash
news-ai observation check-mcp \
  --record ../output/mcp-acceptance/session-1.json \
  --output ../output/mcp-acceptance/session-1-check.json
```

校验要求：

- 查询前后数据库 hash 完全一致；
- 六个结构化工具均被覆盖；
- 至少 10 次代表性调用；
- 响应结构稳定；
- 参数上限至少验证一次；
- 所有失败场景确认未泄露 SQL、堆栈、密钥或绝对路径。

## 6. 边界

本工具只生成可复现的观察和验收报告，不建立第二套业务状态权威。所有输出应放在 `.gitignore` 覆盖的 `output/` 中。

下列动作仍不在本分支范围：

- 修改或迁移 SQLite schema；
- 停止 legacy 新写入；
- 隐藏或删除默认 UI；
- 增加 MCP 写工具；
- 归档或删除 `datatoppt`、`ppttovideo`；
- 自动发布、发送或写回外部系统。
