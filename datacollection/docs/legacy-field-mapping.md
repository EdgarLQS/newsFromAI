# Legacy 输出到候选 v1 的字段映射

本文用于迁移读取方，不改变任何 legacy 文件，也不授权停止现有写入。

## 1. 权威顺序

1. `candidate.json` 只定义某个业务日期的候选成员关系；
2. `news_store.db` 提供稳定新闻事实；
3. `selected.json`、synthesis、Presentation Pack、Handoff、Manifest 和 Bundle 属于人工决定或派生内容；
4. 派生中文标题、摘要、评分和演示内容不得覆盖候选事实字段。

## 2. 字段映射

| 候选 v1 | `candidate.json` | `selected.json` / synthesis | 处理规则 |
|---|---|---|---|
| `id` | `id` | 常见为候选槽位 id | 主库匹配时使用 `NewsItem.id`；否则保留槽位 id 并标记 `idScope=batch` |
| `candidateRef` | `date + id` | 无 | 始终按 `YYYY-MM-DD:candidate-id` 生成，供跨日期查询消歧 |
| `title` | `title` | `display_title` / 本地化标题 | 只用原始事实标题，不用 `display_title` 覆盖 |
| `url` | `url` | `url` | 必须是 http/https；按规范化 URL 检查重复 |
| `source` | `source_name/source_id` | `source` | 主库来源名优先 |
| `publishedAt` | `published_at` | `published_at` | 转为 UTC ISO 8601 |
| `firstSeenAt` | `first_seen` | 通常缺失 | 主库 observation/created 时间优先 |
| `summaryOriginal` | `summary` | 本地化或合成摘要 | 只用原始摘要；最大 2000 字符 |
| `contentExcerpt` | `content_excerpt` | 通常缺失 | 主库正文优先；最大 6000 字符 |
| `sourceHeat` | 无或规则评分 | `score` | 只使用来源热度，禁止把本地规则分数映射为热度 |
| `comments` | 来源 metadata | 可能混入摘要 | 统一导出为整数 `comments`，兼容读取旧 `comment_count/num_comments` |
| `duplicateGroupId` | `cluster_id` | topic/cluster id | 表示聚类，不等于多来源证据 |
| `multiSources` | `multi_sources` | 可能缺失 | 只保留可审计的来源标识，不猜测 URL |
| `evidence` | 原始 URL、`external_links` | 引用列表 | 原始 URL 必须存在；外链按上限去重 |
| `match` | 无 | 无 | 导出时记录 `dedup_key`、`normalized_url` 或 `fallback` |

## 3. 兼容窗口

- 候选 v1 继续接受没有 `stats`、`candidateRef`、`idScope` 和 `match` 的早期 v1 fixture；
- 新导出始终生成这些可观测字段；
- `schemaVersion` 高于 `1.0` 时拒绝读取，不静默降级；
- 旧格式读取器至少保留一个版本周期；
- 删除、归档或停止 legacy 写入必须另行确认。

## 4. 不允许的映射

- `display_title` → `title`；
- `display_summary`、LLM synthesis → `summaryOriginal`；
- 本地 `score`、兴趣分或优先级 → `sourceHeat`；
- Presentation DOM、Handoff、Manifest 或 Bundle → 候选成员关系；
- 模型推断的来源名或 URL → `multiSources` / `evidence`。
