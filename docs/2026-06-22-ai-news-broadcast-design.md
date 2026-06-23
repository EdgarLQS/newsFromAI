# AI 资讯日报播报系统 · 设计文档 v4

> 设计日期：2026-06-22（第四次修订）
> 参考项目：`/Users/edgarlqs/Documents/GitHub/TrendRadar/`

---

## 1. 概述

**目标**：建立一个每日 AI 资讯从采集、整理到播报的完整工作流。
**运行模式**：Python 爬虫独立运行（采集层 + 整理层）+ Claude Code 交互生成（展示层）。
**阶段规划**：第一阶段做采集 → 整理 → 筛选 → PPT + 文字稿；第二阶段接入 TTS 语音和视频合成。

**数据路径统一约定**（全篇以此为准）：

```
data/2026-06-22/raw.json         ← 采集层产出
data/2026-06-22/candidate.json   ← 整理层产出
output/2026-06-22/selected.json  ← 用户筛选产出
output/2026-06-22/ppt.html       ← 展示层产物
output/2026-06-22/script.md      ← 展示层产物
output/2026-06-22/script_parts.json ← 展示层产物
```

**更新说明（v4）**：
- 统一全篇数据路径为 `data/YYYY-MM-DD/raw.json` 目录式
- 统一来源术语：`type`（数据形态）+ `tier`（业务层级）双字段
- 分离配置态与运行态：`runtime_status.db` 接管运行时状态
- 增加 Story Cluster 人工纠偏机制
- 评分算法给出初始默认值（v1 可调）
- 成功标准标记为 v1 目标值，上线后调参
- `candidate.json` 移除 `display_config`，解耦整理层与展示层

### 1.1 成功标准

> 定义什么叫"收集做得好"、"整理做得好"、"展示做得好"。
> 以下为 **v1 目标值**，上线后建议根据 2-4 周数据再调参（加粗行是硬底线，其余为建议范围）。

#### 采集层成功标准

| 指标 | v1 目标值 / 建议范围 | 说明 |
|---|---|---|
| **每日采集原始条数** | ≥ 50 条（v1 目标） | 覆盖主要 AI 资讯源 |
| **稳定源占比** | ≥ 80%（建议范围: 70%-90%） | core tier RSS 源贡献大部分内容，网页源作为补充 |
| **采集成功率** | ≥ 95%（硬底线，< 90% 触发告警） | 各源抓取成功率 |
| 日间覆盖率 | 每 6 小时覆盖一次（v1 目标） | 确保不遗漏重要资讯 |

#### 整理层成功标准

| 指标 | v1 目标值 / 建议范围 | 说明 |
|---|---|---|
| 新资讯占比 | ≥ 40%（建议范围: 30%-50%） | 候选池中非重复内容占比，随新闻周期波动 |
| **跨源验证率** | ≥ 30%（v1 目标） | 候选池中来自 ≥2 个源的资讯占比 |
| **去重误杀率** | < 5%（硬底线） | 不同话题被误合并为同一 cluster 的比例 |
| 最终候选池 | 20-30 条（v1 目标） | 供用户筛选的精选池大小 |

#### 展示层成功标准

| 指标 | v1 目标值 / 建议范围 | 说明 |
|---|---|---|
| **用户筛选时间** | < 3 分钟（硬底线） | 从打开页面到确认选择 |
| 最终播报条数 | 3-8 条（v1 目标） | 精选后进入播报的条数 |
| 每期总时长 | 3-8 分钟（v1 目标） | 含开场和结束语

---

## 2. 整体架构：三层模型

```
┌──────────────────────────────────────────────────────────────────┐
│  采集层（Acquisition Layer）                                     │
│  Python 爬虫 · 独立运行                                          │
│                                                                  │
│  ┌─ 来源注册表 ──┐   ┌─ 爬虫引擎 ──┐   ┌─ 原始数据缓存 ──┐    │
│  │  RSS 源       │──▶│ rss_fetcher │──▶│ 统一 JSON       │    │
│  │  网页源       │──▶│ web_scraper │──▶│ (含来源元数据)   │    │
│  │  独立展示源   │   └─────────────┘   └──────────────────┘    │
│  └───────────────┘                                              │
└──────────────────────────────────────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────┐
│  整理层（Curation Layer）                                        │
│  Python 脚本 · 独立运行                                          │
│                                                                  │
│  ┌─ 去重引擎 ─────┐   ┌─ 质量评估 ───┐   ┌─ 分组整理 ─────┐   │
│  │  标题 simhash  │   │  来源新鲜度  │   │  话题分类      │   │
│  │  跨日去重      │──▶│  重复热度    │──▶│  优先级排序    │──▶│
│  │  历史 DB       │   │  is_new 标记 │   │  可配置分组    │   │
│  └────────────────┘   └─────────────┘   └────────────────┘   │
│                                                                  │
│  ┌─ 历史存储 ──────┐                                             │
│  │  seen_titles.db │  ← 每日增量写入                              │
│  │  SQLite         │                                              │
│  └─────────────────┘                                              │
└──────────────────────────────────────────────────────────────────┘
                                │
                           data/2026-06-22/candidate.json
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────┐
│  展示层（Presentation Layer）                                    │
│  Claude Code 驱动 · 交互运行                                     │
│                                                                  │
│  ① 读取整理后的 JSON → 生成筛选页面                              │
│  ② 用户在浏览器中勾选确认                                       │
│  ③ 基于已整理数据生成：                                          │
│     ├─ ppt.html（HTML 演示文稿）                                  │
│     ├─ script.md（播报逐字稿）                                    │
│     └─ script_parts.json（分段文字稿，备 TTS 调用）               │
│  ④（第二阶段） TTS API → audio.mp3 → 视频合成 → video.mp4        │
└──────────────────────────────────────────────────────────────────┘
```

---

## 3. 采集层（Acquisition Layer）

### 3.1 来源注册表

参考 TrendRadar `config/config.yaml` 中 `platforms` / `rss.feeds` / `standalone` 的分层思想。

```yaml
# config.yaml
acquisition:
  rss:
    enabled: true
    freshness_filter:             # [参考 TrendRadar rss.freshness_filter]
      enabled: true
      max_age_days: 1             # 1 天内标记为新鲜，超过则标记过时；过滤/降权在整理层执行
    feeds:
      - id: "techcrunch-ai"
        name: "TechCrunch AI"
        type: "rss"               # 数据接入形态: rss / web / api
        tier: "core"              # 业务层级: core / supplementary / temporary
        enabled: true
        url: "https://techcrunch.com/category/artificial-intelligence/feed/"
        max_age_days: 1           # 可覆盖全局 max_age_days
        lang: "en"
      - id: "theverge-ai"
        name: "The Verge AI"
        type: "rss"
        tier: "core"
        enabled: true
        url: "https://www.theverge.com/ai-artificial-intelligence/rss"
        max_age_days: 1
        lang: "en"
      - id: "hacker-news"
        name: "Hacker News"
        type: "rss"
        tier: "supplementary"     # 综合技术社区，作为补充
        enabled: true
        url: "https://hnrss.org/frontpage"
        max_age_days: 1
        lang: "en"
      - id: "ruanyifeng"
        name: "阮一峰的网络日志"
        type: "rss"
        tier: "supplementary"     # 周更博客，补充采集
        enabled: true
        url: "http://www.ruanyifeng.com/blog/atom.xml"
        max_age_days: 3           # 周更博客，放宽采集窗口
        lang: "zh"
      - id: "jiqizhixin"
        name: "机器之心"
        type: "web"               # 网页爬取
        tier: "temporary"         # 待评估
        enabled: false
        url: "https://www.jiqizhixin.com/"
        parse_method: "article_list"
        lang: "zh"
      - id: "liangziwei"
        name: "量子位"
        type: "web"
        tier: "temporary"         # 待评估
        enabled: false
        url: "https://www.qbitai.com/"
        parse_method: "article_list"
        lang: "zh"
      # - id: "custom-feed"
      #   name: "自定义源（示例）"
      #   type: "rss"
      #   tier: "temporary"
      #   enabled: false
      #   url: "https://example.com/ai.xml"
```

**来源字段说明**：

每个源有**两个正交维度**：

| 维度 | 字段 | 可选值 | 含义 |
|---|---|---|---|
| **数据形态** | `type` | `rss` / `web` / `api` | 数据通过什么方式接入 |
| **业务层级** | `tier` | `core` / `supplementary` / `temporary` | 数据在系统中担当什么角色 |

**tier 层级含义**：

| tier | 含义 | 参与排序 | 维护成本 | 可靠性 |
|---|---|---|---|---|
| `core` | 核心源：官方 RSS 为主，长期稳定 | ✅ 主播报、展示，是候选池主力 | 低 | 高 |
| `supplementary` | 补充源：覆盖面广但权威性略低 | ✅ 进入候选池但降低权重，不主导排序 | 低 | 中-高 |
| `temporary` | 临时源：测试中或评估中的源 | ❌ 仅供观察，不计入核心统计 | 低 | 不确定 |

### 3.2 爬虫实现

| 模块 | 职责 | 参考 TrendRadar 位置 |
|---|---|---|
| `crawler/rss_fetcher.py` | requests + feedparser 抓取 RSS 源 | `trendradar/crawler/rss/` |
| `crawler/web_scraper.py` | requests + BeautifulSoup 抓取网页内容 | `trendradar/crawler/fetcher.py` |
| `crawler/cleaner.py` | 空白清洗、摘要截取、统一数据结构 | — |

**统一数据格式**（每条原始数据的字段）：

```json
{
  "source_id": "techcrunch-ai",
  "source_name": "TechCrunch AI",
  "source_type": "rss",          # 数据形态: rss / web
  "source_tier": "core",         # 业务层级: core / supplementary / temporary
  "lang": "en",
  "title": "OpenAI launches GPT-5",
  "url": "https://techcrunch.com/...",
  "summary": "OpenAI today announced...",
  "published_at": "2026-06-22T09:30:00Z",
  "crawled_at": "2026-06-22T10:00:00Z",
  "error": null
}
```

所有原始数据保留在 `data/2026-06-22/raw.json`，不做任何过滤——只要 RSS/网页能抓到的都保留。采集层仅在每条数据上标注 `published_at`（发布时间）和 `crawled_at`（采集时间），供整理层后续判断新鲜度；采集层本身不过滤、不降权。

### 3.3 来源生命周期管理

> 来源不是"加上就完事"的，需要有启用 → 观测 → 降级 → 停用的完整流程。

#### 3.3.1 配置态与运行态分离

> 关键原则：**config.yaml 只负责长期开关和基础属性**，运行时状态存储在 `runtime_status.db` 中。
> 两套状态不打架：`enabled: true` 表示"你想要它运行"，`runtime_status` 表示"它实际上能不能运行"。

**配置态**（config.yaml，人工维护）：

```yaml
- id: "techcrunch-ai"
  name: "TechCrunch AI"
  tier: "core"
  enabled: true      # ← 人工开关：我想不想要这个源
```

**运行态**（`runtime_status.db`，自动管理）：

```sql
CREATE TABLE source_runtime (
    source_id TEXT PRIMARY KEY,
    current_status TEXT NOT NULL DEFAULT 'active',   -- active / monitoring / degraded / paused
    last_success_at TIMESTAMP,
    last_fail_at TIMESTAMP,
    last_error TEXT
);

-- 采集运行日志（时间序列，用于计算 7 天窗口失败率）
CREATE TABLE source_run_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id TEXT NOT NULL,
    run_at DATE NOT NULL,
    success INTEGER NOT NULL,           -- 1=成功, 0=失败
    crawled_count INTEGER DEFAULT 0,
    error TEXT,
    FOREIGN KEY (source_id) REFERENCES source_runtime(source_id)
);
CREATE INDEX idx_run_logs_source ON source_run_logs(source_id, run_at);
```

**7 天失败率计算方法**（基于 `source_run_logs`）：

```sql
-- 过去 7 天失败率
SELECT source_id,
       SUM(success) * 1.0 / COUNT(*) AS success_rate,
       (COUNT(*) - SUM(success)) * 1.0 / COUNT(*) AS failure_rate,
       COUNT(*) - SUM(success) AS total_failures
FROM source_run_logs
WHERE run_at >= DATE('now', '-7 days')
GROUP BY source_id;
```

**状态优先级**（当 config.yaml 和 runtime_status.db 不一致时）：

```
config.enabled  | runtime_status.current_status  | 实际行为
────────────────┼───────────────────────────────┼──────────
true            | active                         | ✅ 正常采集
true            | monitoring                     | ✅ 采集，但权重降 1 档
true            | degraded                       | ✅ 采集，但降权 + 告警
true            | paused                         | ❌ 不采集（运行时自动暂停，7天自动重试）
false           | *                              | ❌ 不采集（人工关闭，覆盖运行态）
```

#### 3.3.2 来源层级（参考 TrendRadar 的 RSS / 热榜 / 独立展示区分层）：

| tier | 含义 | 使用范围 |
|---|---|---|
| **core** | 核心源：官方 RSS，长期稳定 | 参与主播报排序，是候选池主力 |
| **supplementary** | 补充源：覆盖面广但权威性/覆盖率略低 | 进入候选池但降低权重，不主导排序 |
| **temporary** | 临时源：测试中或评估中的源 | 仅供观察，不计入核心统计 |

**生命周期状态机**（存在 `runtime_status.db` 的 `current_status` 字段）：

```
        ┌───────────┐
        │ 待评估     │  ← 首次加入，手动验证 (temporary tier)
        └─────┬─────┘
              │ 验证通过
              ▼
     ┌───────────────┐
     │   active       │  ← enabled: true，正常采集
     │  (监测期: 7天) │
     └───────┬───────┘
             │
       ┌─────┴──────┬──────────┐
       ▼            ▼          ▼
    active       monitoring  degraded
    (正常)      (失败率↑)   (连续失败)
                            │ 持续失败
                            ▼
                         ┌────────┐
                         │ paused │  → 自动暂停，7天后自动重试 → monitoring/active
                         └────────┘

```

**各状态的判定规则**（运行在 `runtime_status.db` 之上）：

| 运行状态 | 触发条件 | 系统行为 |
|---|---|---|
| active | 配置文件 enabled: true 且通过验证 | 正常采集，全权重 |
| monitoring | 新源首次启用 / 过去 7 天失败率 10%-20% | 采集但权重降 1 档，自动评估 |
| degraded | 过去 7 天失败率 > 20% | 权重降 2 档，推送告警 |
| paused | 过去 7 天失败 > 5 次 | 自动暂停，不再采集，7天后自动重试 |

> **人工关闭不走运行态**：当用户想停用某源时，直接设 `config.enabled=false`，运行态保持最后状态。
> 这样运行时状态只有 active/monitoring/degraded/paused，不出现"双重真相"。

**验证标准**：
- RSS 源：首次启用时手动确认 feed 有效，解析正常
- 网页源：首次启用时手动确认 `parse_method` 可正确提取文章标题和摘要

---

## 4. 整理层（Curation Layer）

> 这是本系统与简单 "抓了就用" 的关键区别。
> 参考 TrendRadar 的 `freshness_filter`、`rank_threshold`、`is_new`、`display_mode` 控制点。

### 4.1 去重与主题聚类（`crawler/deduper.py`）

**参考 TrendRadar** storage/sqlite_mixin.py + local.py 的 SQLite 分库存储和 is_new 标记逻辑。

#### 4.1.1 三层数据边界

> 系统内部应严格区分三类数据，避免逻辑混乱：

```
raw/ ── 采集到的全部原始内容，不做任何过滤
        输出: data/YYYY-MM-DD/raw.json
        用途: 审计回溯、重新整理
        └── 保留所有抓取到的条目（含失败元数据）

candidate/ ── 经去重、聚类、评分、排序后的候选池
              输出: data/YYYY-MM-DD/candidate.json
              用途: 供 Claude Code 生成筛选页面
              ├── 去重后合并相似条目
              ├── 聚类后关联同一事件
              ├── 评分后按优先级排序
              └── 保留 20-30 条供用户筛选

selected/ ── 用户确认勾选后，进入播报的最终内容
             输出: output/YYYY-MM-DD/selected.json
             用途: PPT 生成、文字稿生成
              ├── 用户人工确认，无需再过滤
              └── 直接用于展示层
```

**编码约定**：
- `raw` 文件：`data/2026-06-22/raw.json`
- `candidate` 文件：`data/2026-06-22/candidate.json`
- `selected` 文件：`output/2026-06-22/selected.json`

#### 4.1.2 主题聚类 (Story Cluster)

> 同一事件可能持续发展多日，简单去重会误删有价值的更新。
> 例如"GPT-5 发布"会连续报导：官宣 → 详细评测 → 生态影响 → 竞品反应。
> 用 story_cluster 把同一事件串起来，区分"重复"与"新进展"。

`story_clusters.db` 表结构：

```sql
CREATE TABLE story_clusters (
    cluster_id TEXT PRIMARY KEY,        -- 事件唯一标识
    subject TEXT NOT NULL,              -- 事件主题（如 "GPT-5 发布"）
    first_seen DATE NOT NULL,           -- 首次出现
    last_update DATE NOT NULL,          -- 最新进展时间
    total_mentions INTEGER DEFAULT 1,   -- 所有来源累计提及次数
    status TEXT DEFAULT 'active',       -- active / fading / archived
    latest_summary TEXT,                -- 最新进展摘要
    related_keywords TEXT               -- 关联关键词（逗号分隔）
);

CREATE TABLE cluster_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cluster_id TEXT NOT NULL,            -- 所属事件
    title TEXT NOT NULL,                 -- 原始标题
    url TEXT NOT NULL,                   -- 原文链接
    source_id TEXT,                      -- 来源
    published_at DATE,                   -- 发布日期
    entry_type TEXT DEFAULT 'report',    -- report / update / development / analysis
    FOREIGN KEY (cluster_id) REFERENCES story_clusters(cluster_id)
);
```

**聚类算法**：

```
1. 新文章 → 归一化标题 → simhash 检索
   ├─ 命中已有 cluster (汉明距离 < 3):
   │   ├─ 同一天 → 标记 🔁 重复（count+1）
   │   └─ 不同天 → 标记 📌 新进展（entry_type=update）
   │       ├─ 更新 cluster.last_update
   │       └─ 这条候选保留，标记"持续关注"
   │
   └─ 未命中 → 新建 cluster
       └─ 标记 🆕 新事件
```

**"重复"与"更新"的区分**：

| 场景 | 同一天 | 跨天 |
|---|---|---|
| 标题高度相似 | 🔁 重复（合并展示） | 📌 持续关注（保留，标记第 N 天） |
| 同主题不同标题 | → 归入同一 cluster | 📌 新进展（保留，标记最新进展） |
| 同一事件的不同角度 | → 归入同一 cluster | 📌 深度分析（保留，标记 analysis） |

#### 4.1.3 聚类纠偏：误合并的人工修正

> 现实里"同词不同义"的情况会频繁发生，系统自动聚类必然有误判。
> 例："GPT-5 发布" vs "GPT-5 评测" vs "GPT-5 生态影响" 属同一事件不同角度，**不应拆分**（用 entry_type 区分）。
> 而"谷歌 Gemini 3.0" vs "谷歌广告 AI 生成" 会被误归入同一 cluster（因为都含"谷歌"），**才应强制分离**。

**保护机制**：

1. **强制分离关键词**：配置文件中定义 `cluster_exclusion` 规则——**只用于"同公司不同事件"**的误合并场景，不用于"同事件不同角度"：

   ```yaml
   curation:
     cluster_exclusions:
       - pair: ["谷歌", "广告"]    # 含"谷歌"和"广告"的标题，不和纯"谷歌"标题合并
       - pair: ["OpenAI", "融资"]  # 同一公司但不同话题
       # 注：GPT-5 + 评测 不放在这里——它们属同一事件不同角度，
       # 应归入同一 cluster 用 entry_type=analysis 区分
   ```

2. **clusters 允许拆分**：`story_clusters.db` 增加 `parent_cluster_id` 和 `split_reason` 字段，支持将误合并的 cluster 拆分为子集群，不影响历史数据：

   ```sql
   ALTER TABLE story_clusters ADD COLUMN parent_cluster_id TEXT;
   ALTER TABLE story_clusters ADD COLUMN split_reason TEXT;
   ```

3. **修正记录表**（供人工审核后保留修改历史）：

   ```sql
   CREATE TABLE cluster_overrides (
       id INTEGER PRIMARY KEY AUTOINCREMENT,
       source_title TEXT NOT NULL,       -- 被修正的标题
       old_cluster_id TEXT NOT NULL,     -- 原归属 cluster
       new_cluster_id TEXT NOT NULL,     -- 修正后归属 cluster
       reason TEXT,                      -- 修正原因
       applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
   );
   ```

4. **候选池的"人工修正通道"**：筛选页面中，如果用户发现某条新闻的 cluster 归属错误，可手动点击"归入新话题"按钮，将结果写入 `cluster_overrides`，次日整理时自动参考该修正记录。

#### 4.1.4 去重规则详解

`seen_titles.db` 表结构（用于相似度匹配）：

```sql
CREATE TABLE seen_titles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title_hash TEXT NOT NULL,        -- simhash 值
    title_clean TEXT NOT NULL,       -- 归一化标题
    title_original TEXT NOT NULL,    -- 原始标题
    first_seen DATE NOT NULL,        -- 首次出现日期
    last_seen DATE NOT NULL,         -- 最近出现日期
    source_id TEXT,                  -- 来源标识
    source_url TEXT,                 -- 来源链接
    count INTEGER DEFAULT 1,         -- 累计出现次数
    cluster_id TEXT,                 -- 所属事件 cluster
    max_rank INTEGER                 -- 排名（热榜用）
);
CREATE INDEX idx_hash ON seen_titles(title_hash);
CREATE INDEX idx_cluster ON seen_titles(cluster_id);
```

**去重规则组合**：

```
标题归一化:
  - 英文: 转小写、去标点、stemming
  - 中文: 去标点、去停用词（如"的/了/是"）
  - 数字归一化: GPT-5 / GPT5 / GPT 5 → 统一

规则 A - 标题精确匹配（simhash 汉明距离 < 3）:
  → 判定为同一条新闻 → count+1 → 标记 🔁 重复

规则 B - 同一话题跨源（同一来源组内，内容高度相似）:
  如 TechCrunch 和 The Verge 同时报导 GPT-5
  → 合并为同一条 → 标记多源来源列表 → 较高优先级的源排前面

规则 C - 连续性热点（cluster 跨多日报导）:
  → 标记 📌 持续关注 → 但 if last_update < 昨日 → 热度衰减，降级

规则 D - 新鲜度判定（freshness_filter）:
  → published_at 早于当前采集时间超过 24 小时 → 标记 🕐 过时
  → 但仍然保留在候选池中，只是降低优先级
```

### 4.2 质量评估与准入策略

> 输入：`data/YYYY-MM-DD/raw.json`（采集层原始数据）
> 输出：`data/YYYY-MM-DD/candidate.json`（整理后的候选池）
> 参考 TrendRadar 的 `rank_threshold` + `is_new` + `display_mode`。

**候选池准入流程**：

```
raw/ 全部原始数据 (约 50-120 条)
    │
    ├─ [去重引擎] → 去除精确重复
    │
    ├─ [主题聚类] → 合并同一事件的多个报导
    │
    ├─ [新鲜度检查] (freshness_filter):
    │   max_age_days=1 → 1 天内 → 通过
    │                   > 1天 → 保留但标记 🕐 过时
    │
    ├─ [来源层级校验] (v1 初始默认值，后续可调):
    │   tier=core         → +2
    │   tier=supplementary → 0（不主导排序）
    │   tier=temporary     → -2（仅供观察）
    │
    ├─ [事件状态判断] (v1 初始默认值):
    │   🆕 新事件 (first_seen=今天)        → +3
    │   📌 持续关注 (跨天且新进展)          → +1
    │   🔁 同天重复 (count>1 且今天)        → -1（合并展示）
    │   📌 连续热点 (连续多天无新进展)       → -3（降级或淘汰）
    │
    ├─ [多源加成]:
    │   1 个源   → +0
    │   2 个源   → +1
    │   ≥3 个源  → +2
    │
    ├─ [新鲜度判定] (与 4.3 字段规范统一):
    │   发布时间距采集时间 < 6h   → +1
    │   发布时间距采集时间 6-24h  → +0
    │   发布时间距采集时间 > 24h   → -2
    │
    ├─ [优先级打分] (综合排序):
    │   总分 = 来源权重(tier) + 事件权重(is_new) + 多源加成 + 新鲜度加成
    │   同分时按 事件权重 > 多源加成 > 来源权重 的顺序裁剪
    │
    ├─ [最终入选规则]:
    │   ├─ 每个分类最多保留 8 条
    │   ├─ 全日候选池上限 30 条
    │   ├─ 连续热点：除非有新进展，否则最多保留 1 条做摘要
    │   ├─ 多源报导：≥2 个源时默认优先保留
    │   └─ 补充源(tier=supplementary)内容：排在前 20 名之后才考虑
    │
    └─ 最终输出 → candidate/ 文件 (20-30 条)
```

**输出格式**（`data/2026-06-22/candidate.json`）：

```json
{
  "date": "2026-06-22",
  "generated_at": "2026-06-22T10:00:00Z",
  "stats": {
    "total_crawled": 120,
    "new_items": 45,
    "repeated_items": 60,
    "expired_items": 15,
    "selected_pool": 30
  },
  "categories": {
    "llm": {
      "name": "大模型新发布",
      "description": "LLM 发布、升级、开源",
      "order": 1,
      "items": [
        {
          "id": "llm-001",
          "cluster_id": "cluster-gpt5-launch",
          "category": "llm",
          "title": "OpenAI 发布 GPT-5",
          "summary": "OpenAI 于今日正式发布 GPT-5...",
          "source_id": "techcrunch-ai",
          "source_name": "TechCrunch",
          "source_type": "rss",
          "source_tier": "core",
          "url": "https://techcrunch.com/...",
          "published_at": "2026-06-22T09:00:00Z",
          "first_seen": "2026-06-22",
          "repeat_count": 0,
          "multi_sources": ["techcrunch-ai", "theverge-ai"],
          "event_status": "new_event",
          "freshness_status": "fresh",
          "score": 7,
          "score_breakdown": {
            "tier": 2,
            "event": 3,
            "multi_source": 1,
            "freshness": 1
          },
          "priority_label": "high"
        },
        ...
      ]
    },
    "application": {
      "name": "AI 应用落地",
      "description": "AI 产品发布、功能更新",
      "order": 2,
      "items": [...]
    },
    "industry": {
      "name": "行业动态",
      "description": "融资、政策、市场趋势",
      "order": 3,
      "items": [...]
    },
    "standalone": {
      "name": "[特别推荐]",
      "description": "精选独立话题，独立展示",
      "order": 99,
      "items": []
    }
  }
}
```

**关于展示分组**：

> `candidate.json` 只存放内容（数据 + 排序结果）。
> 展示配置（章节顺序、显示模式、渲染风格）独立存放在 `config.yaml` 的 `display` 段，
> 参考 TrendRadar 的 `display.region_order`。

```yaml
# config.yaml：展示配置段（只负责渲染，不负责整理）
display:
  region_order:                     # 章节排列顺序
    - llm
    - application
    - industry
    - standalone
  display_mode: "category"          # category = 按分类, source = 按来源
  max_items_per_category: 8
  render_style: "slide"             # slide / list

# 分类关键词规则独立在 curation 段（整理层逻辑）
curation:
  categories:
    - id: "llm"
      name: "大模型新发布"
      keywords: ["GPT", "Gemini", "Llama", "大模型", "LLM"]
      order: 1
    - id: "application"
      name: "AI 应用落地"
      keywords: ["Copilot", "Agent", "应用", "工具"]
      order: 2
    - id: "industry"
      name: "行业动态"
      keywords: ["融资", "政策", "监管", "收购"]
      order: 3
```

### 4.3 candidate.json 字段规范

> 候选池中每条新闻的必填字段清单。后面前端筛选页、PPT 生成、文字稿生成都依赖此 schema。

```jsonc
{
  // 带注释的 JSON 规范示例，实现时按字段定义编写代码
  "id": "llm-001",               // 条目唯一 ID（category-序号），必填
  "cluster_id": "cluster-gpt5",  // 所属事件 cluster，必填
  "category": "llm",             // 分类标识，与 curation.categories.id 对应，必填
  "title": "OpenAI 发布 GPT-5",  // 标题，必填
  "summary": "OpenAI 于今日正式发布 GPT-5...", // 摘要，必填

  "source_id": "techcrunch-ai",     // 首选来源标识，必填
  "source_name": "TechCrunch",      // 首选来源显示名，必填
  "source_type": "rss",             // 数据形态: rss / web，必填
  "source_tier": "core",            // 业务层级: core / supplementary / temporary，必填

  "url": "https://...",             // 原文链接，必填
  "published_at": "2026-06-22T09:00:00Z", // 发布时间，必填

  "first_seen": "2026-06-22",       // 首次出现日期，必填
  "repeat_count": 0,                // 重复出现次数，必填
  "multi_sources": ["techcrunch-ai", "theverge-ai"], // 多源来源列表，可选

  "event_status": "new_event",      // new_event / ongoing_update / repeated / stale，必填
  "freshness_status": "fresh",      // fresh / today / yesterday / older，必填

  "score": 7,                       // 综合评分（原始分可为负，落盘时截断/归一化到 0-10），必填
  "score_breakdown": {              // 评分明细，可选
    "tier": 2,                      // 来源层级分
    "event": 3,                     // 事件权重分
    "multi_source": 1,              // 多源加分
    "freshness": 1                  // 新鲜度分
  },
  "priority_label": "high"          // high / medium / low，必填
}
```

**event_status 取值**：

| 值 | 含义 | 评分参考 |
|---|---|---|
| `new_event` | 今天首次出现的事件 | +3 |
| `ongoing_update` | 持续关注事件，今天有新进展 | +1 |
| `repeated` | 同天稍早出现过 | -1 |
| `stale` | 连续出现多天无新进展 | -3 |

**freshness_status 取值**：

| 值 | 含义 | 评分参考 |
|---|---|---|
| `fresh` | 6 小时内发布 | +1 |
| `today` | 今天内发布 | 0 |
| `yesterday` | 昨天发布 | -1 |
| `older` | 超过 24 小时 | -2 |

**priority_label 计算规则**：

| score 范围 | 标签 | 筛选页底色 |
|---|---|---|
| ≥ 5 | `high` | 🔥 高优先级 |
| 2-4 | `medium` | 中等优先级 |
| < 2 | `low` | 低优先级 |

---

## 5. 展示层（Presentation Layer）

### 5.1 筛选交互页面

基于整理后的 `data/2026-06-22/candidate.json` 生成。

**页面布局**：
```
┌─────────────────────────────────────────────────────────────────┐
│  🎯 AI 资讯速览 · 2026-06-22                     共收集 120 条 │
│  来源统计：TechCrunch 15 ｜ The Verge 12 ｜ HN 8 ｜ ...         │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌─ 大模型新发布 (8条) ── 展开 ▼ ────────────────────────────┐ │
│  │                                                              │ │
│  │  ☑ 🆕 GPT-5 发布                          [查看原文]  ⏱ 09:00│ │
│  │     来源: TechCrunch · The Verge (2源)    🔥 首选  高优先级 │ │
│  │                                                              │ │
│  │  ☐ 🔁 Gemini 3.0 更新（昨日报导过·第2天）  [查看原文]  ⏱ 10:30│ │
│  │     来源: The Verge                        中等优先级        │ │
│  │                                                              │ │
│  │  ☑ 🆕 Meta 开源 Llama 4                    [查看原文]  ⏱ 08:15│ │
│  │     来源: TechCrunch                       高优先级          │ │
│  │                                                              │ │
│  │  ☐ 🆕 文心一言 5.0 发布                     [查看原文]  ⏱ 11:00│ │
│  │     来源: 机器之心 (爬取)                   中等优先级        │ │
│  └──────────────────────────────────────────────────────────────┘ │
│                                                                 │
│  ┌─ AI 应用落地 (5条) ── 展开 ▼ ──────────────────────────────┐ │
│  │  ☑ 🆕 GitHub Copilot Agent 模式上线        [查看原文]  ⏱ 09:30│ │
│  ...                                                             │
│                                                                 │
│  ┌─ 行业动态 (4条) ── 展开 ▼ ────────────────────────────────┐ │
│  ...                                                             │
│                                                                 │
│  ┌─ [特别推荐] (1条) ── 展开 ▼ ──────────────────────────────┐ │
│  ...                                                             │
│                                                                 │
├─────────────────────────────────────────────────────────────────┤ │
│    大模型发布    AI应用落地      行业动态      [特别推荐]       │ │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐      │ │
│  │██████████│  │░░░░░░░░░░│  │░░░░░░░░░░│  │░░░░░░░░░░│      │ │
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘      │ │
│       ✅           ⏳            ⬜             ⬜               │ │
│                                                                 │ │
│  📡 收集 ✅ → 筛选 ✔︎ → 生成PPT → 语音合成                      │ │
│  ██████████████████████░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░  │ │
│                  当前：筛选 (已选 3 条 / 共 17 条)              │ │
│                                              [确认选择 3 条 →]   │ │
├─────────────────────────────────────────────────────────────────┤
│  🔒 免责声明：本页面仅作个人学习使用，不构成投资建议。          │
└─────────────────────────────────────────────────────────────────┘
```

**筛选依据字段**（用户判断是否选中时的参考信息）：

| 字段 | 说明 |
|---|---|
| 🆕/🔁/📌 | 新鲜度标记 |
| ⏱ | 发布时间（助判断时效性） |
| 来源 | 来源名称 + 是否多源报导 |
| 优先级 | 高/中/低（由 score 和 priority_label 综合计算） |
| 多源标记 | 多个来源同时报导 → 更可信 |
| 原文链接 | 点击跳转查看全文，辅助决策 |

**交互行为**：
- 点击 [查看原文] 在新标签页打开原文
- 每条可勾选/取消勾选
- 支持全选/反选本章
- [确认选择] 后保存为 `output/2026-06-22/selected.json`

### 5.2 HTML PPT 生成

基于 `selected.json` 生成。**关键区分**：PPT 依赖的是 **已整理数据**（selected.json），而非原始爬取结果。

**结构**：

```
封面 → 目录（分段导航） → 第1条 → 第2条 → ... → 结束页
```

**底部分段进度条**：
```
                        ┌─────────────────────────────────────┐
 大模型新发布      AI应用落地       行业动态      [特别推荐]
┌──────────┐    ┌──────────┐    ┌──────────┐    ┌──────────┐
│██████████│    │░░░░░░░░░░│    │░░░░░░░░░░│    │░░░░░░░░░░│
└──────────┘    └──────────┘    └──────────┘    └──────────┘
     ✅             ⏳              ⬜               ⬜

     1/2 · 当前：AI应用落地 ──── 下一页 ▶
```

**功能**：
- 左右键/箭头翻页
- 自动播放（点击后定时翻页，方便录屏）
- CSS 淡入淡出过渡
- 底部状态：分段进度条 + 页码 + 章节名 + 翻页按钮

### 5.3 播报文字稿生成

同步生成 `script.md`，每页对应一段播报词：

```markdown
# AI 资讯速览 · 2026-06-22 · 文字稿

## 开场
大家好，欢迎收听今日 AI 资讯速览。今天是 2026 年 6 月 22 日，星期三。
今日共收集 120 条 AI 资讯，精选 3 条带给大家。
[约 10 秒]

## GPT-5 正式发布
OpenAI 于今日正式发布 GPT-5，具备原生多模态能力...
[约 30 秒]

## Meta 开源 Llama 4
Meta 宣布开源 Llama 4 模型权重...
[约 25 秒]

## 结束语
以上就是今日 AI 资讯速览的全部内容，感谢收听，我们明天见。
[约 8 秒]
```

同时生成 `script_parts.json`（分段文字稿，备 TTS 调用）：

```json
[
  {"slide": 1, "title": "开场",           "text": "大家好，欢迎收听...",      "est_s": 10},
  {"slide": 2, "title": "GPT-5发布",      "text": "OpenAI 于今日正式发布...",  "est_s": 30},
  {"slide": 3, "title": "Llama 4开源",    "text": "Meta 宣布...",            "est_s": 25},
  {"slide": 4, "title": "结束语",         "text": "以上就是今日...",          "est_s": 8}
]
```

---

## 6. 语音合成（第二阶段，预留接口）

当前阶段产出物到文字稿 + script_parts.json 为止。语音 API 后续提供。

---

## 7. 视频合成（第三阶段，预留）

第三阶段接入：Puppeteer 截图 PPT → 匹配对应段音频 → ffmpeg 合成视频。

---

## 8. 来源参考与免责声明

### 8.1 数据源清单（核心 vs 补充）

> 参考 TrendRadar 的 `display.region_order` 分层思路：**核心源**参与主播报排序，**补充源**只作为候选池后排附加。

| 来源 | 层级 | 类型 | 可靠性 | 参与排序 |
|---|---|---|---|---|
| TechCrunch AI | 🟢 核心 | 官方 RSS | 高 | ✅ 主播报、展示 |
| The Verge AI | 🟢 核心 | 官方 RSS | 高 | ✅ 主播报、展示 |
| Hacker News | 🟡 补充 | 官方 RSS | 高 | ❌ 仅进入候选池后排 |
| 阮一峰博客 | 🟡 补充 | 官方 Atom | 高 | ❌ 仅补充，不主导排序 |
| 机器之心 | 🔴 待评估 | 网页爬取 | 中 | ❌ 仅供观察 |
| 量子位 | 🔴 待评估 | 网页爬取 | 中 | ❌ 仅供观察 |

### 8.2 免责声明

> 本系统仅作个人学习和信息聚合用途。
> **数据来源**：所有资讯均来自公开的 RSS Feed 和可公开访问的网页。
> **版权声明**：各条资讯的著作权归原始发布方所有。本系统不对内容作二次创作，仅作摘要和链接引用。
> **准确性**：爬取内容可能包含机器翻译或自动摘要不准确的情况，请以原文为准。
> **稳定性**：网页爬取源可能因目标网站改版而失效，需定期维护。
> **不构成建议**：本系统内容不构成任何形式的投资建议或决策依据。

### 8.3 维护原则

1. **RSS 源**：长期稳定，故障时自动重试 3 次，过去 7 天失败超过 5 次自动暂停
2. **网页源**：首次启用前先手动验证页面结构，启动后定期检查解析成功率
3. **源增删**：在 `config.yaml` 中增删条目即可，无需修改代码
4. **故障处理**：系统记录每个源的抓取失败率，失败率 > 20% 时输出告警

---

## 9. 产出物汇总（第一阶段成果）

### 9.1 数据文件流

```
data/
└── 2026-06-22/
    ├── raw.json           ← 采集层产出：全部原始数据（不限量）
    └── candidate.json     ← 整理层产出：经去重/聚类/评分后的候选池（20-30条）

output/
└── 2026-06-22/
    ├── selected.json      ← 用户确认的播报内容（3-8条）
    ├── ppt.html           ← 分段进度条 HTML 演示文稿
    ├── script.md          ← 播报逐字稿
    └── script_parts.json  ← 分段文字稿（备 TTS 调用）
```

### 9.2 各阶段依赖关系

| 阶段 | 输入 | 处理 | 输出 |
|---|---|---|---|
| 采集 | config.yaml 来源注册 | rss_fetcher + web_scraper | raw.json |
| 整理 | raw.json | deduper + cluster + score + select | candidate.json |
| 筛选 | candidate.json | 用户手动勾选 | selected.json |
| 生成 | selected.json | Claude Code 生成 PPT + 文字稿 | ppt.html + script.md |
| 语音 | script_parts.json | TTS API（后续接入） | audio.mp3 |
| 视频 | ppt.html + audio.mp3 | Puppeteer + ffmpeg（第三阶段） | video.mp4 |

---

## 10. 技术栈

| 组件 | 选用 | 来源 |
|---|---|---|
| 爬虫 | Python 3.12（conda: news-from-ai）+ requests + BeautifulSoup4 + feedparser | 已安装 |
| 数据存储 | SQLite3 | 标准库 |
| 模板引擎 | Jinja2 | 已安装 |
| 前端 | Vanilla JS + CSS，单 HTML 文件 | 无外部依赖 |
| 语音 | 待定（用户提供 API） | 第二阶段 |
| 视频 | ffmpeg | 已安装，第三阶段 |

---

## 附录：与 TrendRadar 的对应关系

| 本系统 | TrendRadar 参考位置 | 借鉴点 |
|---|---|---|
| config.yaml 来源注册 | `config/config.yaml`（platforms / rss.feeds / standalone） | 来源分层：热榜平台 / RSS / 独立展示区 |
| freshness_filter | `config/config.yaml` rss.freshness_filter | 按天标记新鲜度，整理层用于降权/筛选 |
| seen_titles.db | `trendradar/storage/sqlite_mixin.py` + `local.py` | SQLite 按日期分库 + 标题去重索引 |
| deduper.py 去重逻辑 | `trendradar/core/` 的 is_new 标记 + ranks 合并 | 跨日去重 + 热度计数 + 多源合并 |
| 可配置展示分组 | `config/config.yaml` 的 display_mode / region_order | config-driven 分组排序 |
| 筛选页风格 | `index.html` + `docs/assets/script.js` | 响应式卡片 + 渐变色 + 配置编辑器 |
| 免责声明 | `docs/index.html` RSS 参考库区域 | 来源清单 + 维护指导 |

> TrendRadar 项目路径：`/Users/edgarlqs/Documents/GitHub/TrendRadar/`
