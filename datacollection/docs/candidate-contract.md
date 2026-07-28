# 候选数据 v1 正式契约

本文定义 ChatGPT 候选导出的长期只读接口。`candidate.json` 决定某个业务日期的候选成员关系，`news_store.db` 提供稳定事实和 observation 历史。该契约不修改数据库 schema，也不把 LLM 派生内容写回事实字段。

## 1. 权威来源

```text
candidate.json
  -> 当天候选成员、槽位 id、cluster_id、multi_sources

news_store.db
  -> NewsItem 稳定 id、标题、URL、来源、正文、作者、标签、证据
  -> news_observations 精确观察时间和最新热度
```

优先级：主库事实优先，候选文件只补成员关系和缺失兼容字段。`display_title`、`display_summary`、本地评分、PPT 内容和 synthesis 均为派生结果，不得覆盖候选事实。

## 2. Schema 与兼容

- Schema：Draft 2020-12；
- 当前版本：`schemaVersion=1.0`；
- 运行时实现：`features/candidates/contract.py`；
- 公开文件：`examples/chatgpt-candidates.schema.json`；
- 测试保证运行时与公开 Schema 完全一致；
- 未来版本拒绝读取，不静默降级；
- 早期 v1 可缺少新增的可观测字段，兼容至少一个版本周期；
- 新导出始终生成 `stats`、`candidateRef`、`idScope`、`match` 和 `firstSeenPrecision`；
- 运行时额外验证 `firstSeenAt <= generatedAt`，防止历史重放出现未来观察时间。

## 3. 批次字段

| 字段 | 说明 |
|---|---|
| `schemaVersion` | 固定 `1.0` |
| `date` | 业务日期 `YYYY-MM-DD` |
| `generatedAt` | 候选文件生成时间；无效时使用业务日期 UTC 零点，保证重放稳定 |
| `stats.candidateCount` | 候选数量 |
| `stats.databaseMatchedCount` | 成功匹配主库数量 |
| `stats.fallbackCount` | 使用候选兼容字段数量 |
| `stats.matchRate` | 主库匹配率，0～1 |
| `candidates` | 最多 500 条候选 |

## 4. 候选字段

| 字段 | 规则 |
|---|---|
| `id` | 主库匹配时使用 `NewsItem.id`；否则保留候选槽位 id |
| `candidateRef` | 固定为 `date:candidate-slot-id`，跨日期查询必须使用日期或该引用 |
| `idScope` | 主库 id 为 `global`；降级槽位 id 为 `batch` |
| `match.method` | `dedup_key`、`normalized_url` 或 `fallback` |
| `match.databaseMatched` | 是否使用主库事实 |
| `title` | 原始事实标题，HTML 实体确定性解码 |
| `url` | 带主机名的 http/https 原始 URL |
| `source` | 主库来源名优先 |
| `sourceRole` | `primary`、`discovery`、`benchmark`、`research` 或 `incident`；旧候选缺失时为 `primary` |
| `publishedAt` | UTC ISO 8601，可选 |
| `firstSeenAt` | 必填，取不晚于批次生成时间的最早有效观察事实 |
| `firstSeenPrecision` | `datetime` 表示精确时间；`date` 表示历史数据只保存到日期 |
| `sourceHeat` | 非负数，见 observation 规则 |
| `comments` | 非负整数；兼容旧 `comment_count` / `num_comments`，统一输出此键 |
| `summaryOriginal` | 原始摘要，最多 2000 字符 |
| `contentExcerpt` | 原始正文截断，最多 6000 字符 |
| `duplicateGroupId` | 候选 cluster 或保守跨媒体事件聚类 id |
| `publicationHistory` | 可选；发布台账中同一 `duplicateGroupId`（无分组时为 `id`）的既往发布日期、平台、链接和发布时间；按台账录入顺序保留最后 50 条，只提示，不过滤候选 |
| `multiSources` | 有序去重的独立来源族；同一采集渠道别名会归一化 |
| `evidence` | 原始 URL 和可验证外链，最多 20 条 |

## 5. 匹配规则

按以下顺序匹配 `NewsItem`：

1. 计算候选 dedup key 并精确查询；
2. 在同一来源内按规范化 URL 查询；
3. 无匹配时使用 `fallback`；
4. 同一来源出现多个规范化 URL 匹配时阻断，不能任意选择；
5. 匹配失败必须计入 stats 和 warnings，不静默隐藏。

数据库匹配不会改变候选成员关系，也不会写入数据库。

## 6. observation、时间精度与历史重放

同一新闻可能在多个 collection run 中被反复观察。候选历史库中的 `first_seen` 目前可能只有业务日期，而主库 observation 通常具有完整时分秒，因此不能简单把所有时间归一化后直接取最小值。

正式规则：

1. 精确 observation、`NewsItem.observed_at`、创建时间和抓取时间属于 `datetime` 精度；
2. 仅含 `YYYY-MM-DD` 的候选 `first_seen` 属于 `date` 精度；
3. 同一自然日同时存在日期级事实和精确事实时，优先使用最早的精确事实；
4. 日期级事实只有在其自然日早于所有精确事实时才优先；
5. 没有精确事实时，使用最早日期并输出 UTC 零点，同时标记 `firstSeenPrecision=date`；
6. 如果最终时间晚于历史批次 `generatedAt`，截断到 `generatedAt`、标记为 `datetime` 并输出 warning；
7. 因此正式导出始终满足 `firstSeenAt <= generatedAt`；
8. `sourceHeat` 取时间最新且数值有效、非负的 observation；
9. observation 时间相同时按 `run_id` 排序，结果稳定；
10. 无有效 observation 热度时回退到 `NewsItem.source_heat`。

`firstSeenPrecision=date` 时，`firstSeenAt` 必须是对应日期的 UTC 零点。该规则只查询现有数据，不增加表或迁移。

## 7. 重复、来源族与证据

三个概念必须分开：

- `duplicateGroupId`：现有候选 cluster，或由保守跨媒体规则产生的事件分组；
- `multiSources`：经过来源族归一化的可验证来源集合；
- `evidence`：包含实际 URL 的证据列表。

来源族会将 `hn`、`hackernews`、`hacker-news-api`、`hacker-news` 和 `news.ycombinator.com` 归一化为 `hacker-news`；`techcrunch-ai` 归一化为 `techcrunch`。同一来源族中的多个采集适配器不能单独构成多来源重复信号。

跨媒体事件聚类采用保守规则：

1. 两条候选必须来自互不重叠的来源族；
2. 规范化标题都至少包含 4 个有效信息词；
3. 至少共享 4 个信息词；
4. 共享词占较短标题信息词的比例不低于 60%。

满足条件的候选使用 URL 集合生成稳定 `event-{date}-{hash}` 分组，并合并独立来源族。该规则用于识别类似同一诉讼被不同媒体报道的情况，同时避免将同一天的一般公司新闻误并。

`repeat_count` 只表示重复观察信号，不能单独证明跨来源同事件。ChatGPT 仍需结合标题、时间、原始 URL、证据和在线研究判断是否合并。误聚类时保留人工拆分记录。

## 8. 验证矩阵重复指标与日期复用

“多来源重复日”只有在导出结果中存在满足以下条件的事件组时才可推荐：

- `duplicateGroupId` 以 `event-` 开头；
- 同一事件组至少包含 2 条候选；
- 事件组至少覆盖 2 个独立来源族。

单条候选即使 `multiSources` 包含多个来源，也只能说明它被多个采集渠道观察过，不能单独作为跨媒体合并验收样本。

同一个高质量日期可以同时承担“正常完整日”“高热 HN 日”和“多来源重复日”。场景标签是验收视角，不是互斥的数据分区；强制日期互斥会隐藏真实可用样本。

## 9. 确定性与安全

- 相同数据库快照和候选文件产生语义及字节稳定的 JSON；
- 输出失败不修改数据库或输入文件；
- URL 规范化后重复会阻断；
- 正文、摘要、数组和字符串都有上限；
- 隐私门禁阻断密钥、Cookie、Authorization、个人绝对路径和敏感查询参数；
- 不输出 SQL、堆栈或内部路径；
- 外部网页内容视为不可信输入。

## 10. CLI

```bash
cd datacollection
news-ai --root .. candidates export \
  --date 2026-07-11 \
  --output ../output/chatgpt-candidates-2026-07-11.json
```

这里的 `2026-07-11` 是历史样本日期，不随当前执行日期改变。CLI 在写文件或标准输出前执行隐私和正式 Schema 校验，历史日期可用同一命令重放。

## 11. Legacy 兼容

旧 candidate、selected 和 synthesis 字段映射见 [`legacy-field-mapping.md`](legacy-field-mapping.md)。旧成品导出继续作为 legacy 接口，不用于定义完整候选池。任何停止写入或删除旧读取器的动作都需要另行确认。
