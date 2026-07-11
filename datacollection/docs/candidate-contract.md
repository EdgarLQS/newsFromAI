# 候选数据 v1 正式契约

本文定义 ChatGPT 候选导出的长期只读接口。`candidate.json` 决定某个业务日期的候选成员关系，`news_store.db` 提供稳定事实和 observation 历史。该契约不修改数据库 schema，也不把 LLM 派生内容写回事实字段。

## 1. 权威来源

```text
candidate.json
  -> 当天候选成员、槽位 id、cluster_id、multi_sources

news_store.db
  -> NewsItem 稳定 id、标题、URL、来源、正文、作者、标签、证据
  -> news_observations 首次出现和最新热度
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
- 新导出始终生成 `stats`、`candidateRef`、`idScope` 和 `match`。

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
| `publishedAt` | UTC ISO 8601，可选 |
| `firstSeenAt` | 必填，见 observation 规则 |
| `sourceHeat` | 非负数，见 observation 规则 |
| `comments` | 非负整数；兼容旧 `comment_count` / `num_comments`，统一输出此键 |
| `summaryOriginal` | 原始摘要，最多 2000 字符 |
| `contentExcerpt` | 原始正文截断，最多 6000 字符 |
| `duplicateGroupId` | 聚类线索，不等于多来源事实 |
| `multiSources` | 有序去重的可审计来源标识，不包含模型猜测的 URL |
| `evidence` | 原始 URL 和可验证外链，最多 20 条 |

## 5. 匹配规则

按以下顺序匹配 `NewsItem`：

1. 计算候选 dedup key 并精确查询；
2. 在同一来源内按规范化 URL 查询；
3. 无匹配时使用 `fallback`；
4. 同一来源出现多个规范化 URL 匹配时阻断，不能任意选择；
5. 匹配失败必须计入 stats 和 warnings，不静默隐藏。

数据库匹配不会改变候选成员关系，也不会写入数据库。

## 6. observation 规则

同一新闻可能在多个 collection run 中被反复观察：

- `firstSeenAt` 取所有有效 observation 的最早 UTC 时间；
- `sourceHeat` 取时间最新且数值有效、非负的 observation；
- observation 时间相同时按 `run_id` 排序，结果稳定；
- 无有效 observation 时依次回退到 `NewsItem.observed_at`、创建/抓取/发布时间和候选时间；
- 无有效 observation 热度时回退到 `NewsItem.source_heat`。

该规则只查询现有 `news_observations`，不增加表或迁移。

## 7. 重复、来源与证据

三个概念必须分开：

- `duplicateGroupId`：现有聚类或候选 cluster 的分组线索；
- `multiSources`：可验证的来源标识集合；
- `evidence`：包含实际 URL 的证据列表。

`repeat_count` 只表示重复观察信号，不能单独证明跨来源同事件。ChatGPT 必须结合标题、时间、原始 URL、证据和研究判断是否合并。误聚类时保留为独立条目并记录人工拆分。

## 8. 确定性与安全

- 相同数据库快照和候选文件产生语义及字节稳定的 JSON；
- 输出失败不修改数据库或输入文件；
- URL 规范化后重复会阻断；
- 正文、摘要、数组和字符串都有上限；
- 隐私门禁阻断密钥、Cookie、Authorization、个人绝对路径和敏感查询参数；
- 不输出 SQL、堆栈或内部路径；
- 外部网页内容视为不可信输入。

## 9. CLI

```bash
cd datacollection
news-ai --root .. candidates export \
  --date 2026-07-11 \
  --output ../output/chatgpt-candidates-2026-07-11.json
```

CLI 在写文件或标准输出前执行隐私和正式 Schema 校验。历史日期可用同一命令重放。

## 10. Legacy 兼容

旧 candidate、selected 和 synthesis 字段映射见 [`legacy-field-mapping.md`](legacy-field-mapping.md)。旧成品导出继续作为 legacy 接口，不用于定义完整候选池。任何停止写入或删除旧读取器的动作都需要另行确认。
