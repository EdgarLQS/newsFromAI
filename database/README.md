# 数据库目录说明

本目录存放所有 SQLite 数据库文件，按职责分离为 5 个独立数据库。

## 文件清单

### 1. `news_store.db` — 主业务库（148 KB, 13 表）

**用途**：新闻、采集源、聚类、整合、合成全链路数据的唯一事实源。

**核心表**：
| 表名 | 行数 | 说明 |
|------|------|------|
| `sources` | 2 | 配置的采集源（hacker-news-api, techcrunch-ai） |
| `news_items` | 7 | 采集的新闻条目 |
| `story_clusters` | 7 | 故事聚类 |
| `cluster_members` | 7 | 聚类成员关联 |
| `daily_integrations` | 1 | 每日整合状态 |
| `integration_items` | 7 | 整合条目 |
| `synthesis_runs` | 7 | 摘要生成记录 |

**生命周期**：持久保留。删库会导致所有新闻数据丢失。

---

### 2. `runtime_status.db` — 采集源监控（32 KB, 2 表）

**用途**：各采集源的运行状态、健康检查和爬取历史。

**核心表**：
| 表名 | 行数 | 说明 |
|------|------|------|
| `source_runtime` | 5 | 5 个采集源的最新状态 |
| `source_run_logs` | 74 | 爬取历史记录 |

**生命周期**：可安全清空。清空后下次采集会自动重建。

---

### 3. `seen_titles.db` — 去重指纹库（92 KB, 2 表）

**用途**：已处理新闻标题的哈希指纹，用于跨批次去重。

**核心表**：
| 表名 | 行数 | 说明 |
|------|------|------|
| `seen_titles` | 139 | 已见标题指纹 |
| `seen_title_events` | 29 | 重复出现事件记录 |

**生命周期**：可安全清空。清空后下次采集会重新建立指纹库，可能导致短时重复。

---

### 4. `story_clusters.db` — 故事聚类（168 KB, 3 表）

**用途**：跨来源故事聚类分组，含历史聚类数据。

**核心表**：
| 表名 | 行数 | 说明 |
|------|------|------|
| `story_clusters` | 139 | 故事聚类 |
| `cluster_members` | 348 | 成员文章关联 |
| `cluster_overrides` | 0 | 人工聚类覆盖（未使用） |

**生命周期**：半持久。清空后聚类会基于当前 news_items 重新计算。

---

### 5. `translation_cache.db` — 翻译缓存（68 KB, 3 表）

**用途**：LLM 翻译结果缓存、PPT 增强缓存、API 额度追踪。

**核心表**：
| 表名 | 行数 | 说明 |
|------|------|------|
| `translation_cache` | 49 | 翻译结果缓存 |
| `ppt_enhancement_cache` | 8 | PPT 增强数据缓存 |
| `translation_quota` | 5 | 每日翻译调用量 |

**生命周期**：可安全清空。清空后下次使用时会重新调用 LLM 翻译。

---

## 为什么是 5 个数据库？

每个 DB 的生命周期和清理策略不同。分开存储的好处：
- `news_store.db`（主库）— 删缓存时不会误删业务数据
- `seen_titles.db` / `translation_cache.db` / `runtime_status.db` — 可直接 `rm` 清空，不影响主业务
- `story_clusters.db` — 半持久数据，可重建

如果合到一个 DB，`DROP TABLE` 或 `DELETE` 可能误伤其他业务数据。

## 大小

5 个 DB 合计约 **508 KB**，均为轻量级数据。