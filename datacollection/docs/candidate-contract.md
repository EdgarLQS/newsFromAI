# 候选数据契约与现有字段盘点

本文记录阶段 1 对 Repository、候选 JSON、现有导出和 MCP 的只读盘点结果，并给出稳定候选导出的字段来源。它不改变当前数据权威，也不授权数据库 schema 迁移。

## 1. 结论

现有系统已经保存了 ChatGPT 候选输入所需的大部分事实，但数据分散在两层：

- `candidate.json` / `localized_candidate.json`：保存经过整理后的候选集合、类别、首次出现、重复次数和规则评分；
- `news_store.db`：保存稳定新闻 id、来源、正文、作者、标签、热度、观察记录、聚类和人工决定。

当前没有一个只读入口能完整、结构化地输出两层数据：

- `/api/synthesis/export` 只导出已确认的 5～10 条新闻，并包含派生中文标题/摘要，不是原始候选契约；
- MCP 只返回人类可读字符串，且只围绕已确认条目和主题；
- `list_integration_items_with_details` 只查询已经存在人工决定的 integration items，不代表完整候选池；
- 当前 join 虽查询了 `lang`，却没有在返回字典中透出，还缺少首次观察时间、外部链接和图片候选。

因此阶段 1 应先建立一个**过渡只读适配器**：候选文件决定“哪些项目属于当天候选池”，Repository 提供事实和增强字段。阶段 1 验证通过后，再决定是否把候选成员关系同步进现有 `metadata`，以实现长期 Repository-only 导出；这一步不得擅自新增表或修改 schema。

## 2. 当前数据来源

### 2.1 `CandidateItem`

当前候选模型提供：

```text
id
cluster_id
category
title
summary
source_id / source_name / source_type / source_tier
url
published_at
first_seen
repeat_count
multi_sources
event_status / freshness_status
score / score_breakdown / priority_label
lang
display_title / display_summary / translation_status
tags / authors
content_excerpt / external_links / image_candidates
```

其中 `score` 是本地整理评分，不等同于来源热度；`display_*` 是 LLM 派生本地化字段，不应写入候选事实字段。

### 2.2 `NewsItem`

主库新闻模型提供：

```text
id / dedup_key
source_id / source_name / source_type / source_tier
lang
title / url / summary
published_at / crawled_at / observed_at / created_at
authors / tags / content_text
external_links / image_candidates
source_rank / source_heat
metadata
```

`metadata` 当前可包含：

```text
candidate_id
cluster_id
display_title
display_summary
translation_status
author / comments / comment_count / score 等来源扩展字段
```

### 2.3 聚类与观察

- `cluster_members` / `story_clusters` 提供 `duplicateGroupId` 和主题；
- `news_observations` 提供指定采集批次的观察时间、来源排名和来源热度；
- `integration_items` 提供人工决定，但不能用来定义完整候选池。

## 3. 稳定 Schema 字段映射

| 目标字段 | 第一优先来源 | 兼容来源 | 当前状态 |
|---|---|---|---|
| `id` | `NewsItem.id` | `CandidateItem.id` | 可用；应优先数据库稳定 id |
| `title` | `NewsItem.title` | `CandidateItem.title` | 可用；不得使用 `display_title` 覆盖事实 |
| `url` | `NewsItem.url` | `CandidateItem.url` | 可用；导出时规范化并检查唯一性 |
| `source` | `NewsItem.source_name` | `CandidateItem.source_name/source_id` | 可用 |
| `publishedAt` | `NewsItem.published_at` | `CandidateItem.published_at` | 可用；保留完整时间格式 |
| `authors` | `NewsItem.authors` | `CandidateItem.authors` | 可用 |
| `sourceHeat` | 当日 observation / `NewsItem.source_heat` | 无 | 可用，但模型类型为 float，Schema 应允许非负 number |
| `comments` | `NewsItem.metadata.comments/comment_count` | 历史 HN 文本解析仅兼容 | 部分可用 |
| `language` | `NewsItem.lang` | `CandidateItem.lang` | 模型可用；当前 details join 未透出 |
| `summaryOriginal` | `NewsItem.summary` | `CandidateItem.summary` | 可用；不得使用 `display_summary` |
| `contentExcerpt` | `NewsItem.content_text` 截断 | `CandidateItem.content_excerpt` | 可用；必须设置长度上限 |
| `tags` | `NewsItem.tags` | `CandidateItem.tags` | 可用 |
| `duplicateGroupId` | `cluster_members.cluster_id` | `CandidateItem.cluster_id` | 可用 |
| `firstSeenAt` | `NewsItem.observed_at/created_at` | `CandidateItem.first_seen` | 模型可用；当前 details join 未透出 |
| `evidence` | 原始 URL + `external_links` | Candidate external links | 模型可用；当前 details join 未透出 |

## 4. 当前入口与适用性

### `GET /api/selection/candidates`

- 优点：返回完整整理候选集合；
- 缺点：依赖候选文件和 SelectionService，包含兴趣匹配及页面语义；
- 结论：可用于对照，不作为长期 ChatGPT 契约。

### `GET /api/synthesis/export`

- 优点：已有数量、URL、摘要和 HN 元数据校验；
- 缺点：仅导出人工确认项，字段只有成品需要的标题、摘要、来源等；摘要可能使用兜底生成文本；
- 结论：继续作为 legacy 成品导出，不复用为候选事实导出。

### Repository

- 优点：事实字段完整、可测试、可只读；
- 缺点：当前没有“当天完整整理候选池”的单一查询；join 缺少部分字段；
- 结论：作为长期事实来源，阶段 1 通过适配器与 CandidateFile 组合。

### MCP

- 优点：已使用 SQLite read-only 和 query-only；
- 缺点：旧实现按错误路径查找数据库，已在当前分支修复；工具返回字符串，缺少候选详情和结构化错误；
- 结论：路径修复后保持兼容，结构化最小工具在阶段 3 实施。

## 5. 阶段 1 过渡导出方案

输入：

```text
指定日期
candidate.json（候选成员关系）
news_store.db（事实和增强字段）
```

流程：

1. 严格解析 `CandidateFile`；
2. 扁平化所有 category items；
3. 以 candidate id metadata、规范化 URL 和 dedup key 顺序匹配 `NewsItem`；
4. 数据库字段优先用于事实，CandidateItem 只补候选关系和缺失兼容字段；
5. 用 `cluster_id` 生成 duplicateGroupId；
6. 原始 URL 始终进入 evidence；外部链接按上限补充；
7. 正文按字符上限截断；
8. 删除 `display_title`、`display_summary`、本地评分理由、个人路径和任何密钥；
9. 校验 Schema、URL 唯一性和必填字段；
10. 任何匹配失败以问题列表报告，不静默编造。

该方案不读取 `/presentation` DOM，不使用 Handoff/Manifest/Bundle，也不改变数据库。

## 6. 实施缺口

### P1

1. 增加独立候选导出模块和 CLI，不复用 synthesis 成品导出；
2. 明确候选文件与数据库匹配规则；
3. Repository 查询补齐 `lang`、`observed_at`、`created_at`、`external_links`、`image_candidates` 和 `dedup_key`；
4. 为正文截断、URL 唯一、缺失字段和隐私泄露增加阻断测试；
5. 使用真实历史日期验证 candidate 文件与主库匹配率。

### P2

1. 将 `sourceHeat` Schema 类型调整为非负 number；
2. 明确同一来源多次 observation 时采用哪个热度和观察时间；
3. 将 comments 的 metadata 键规范化；
4. 评估是否把候选类别和规则评分同步到现有 `NewsItem.metadata`，以逐步移除候选文件依赖。

## 7. 不在本阶段处理

- 不新增数据库表；
- 不修改 SQLite schema；
- 不增加 MCP 写工具；
- 不删除现有候选、selected、snapshot 或 synthesis 输出；
- 不把本地规则评分作为新闻事实；
- 不将 display title/summary 写回事实字段。
