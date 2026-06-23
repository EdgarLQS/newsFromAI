# CLAUDE.md

本文件为 Claude Code（claude.ai/code）在本仓库中工作时提供指导和上下文。

## 项目概述

AI 资讯日报播报系统 — 一个从采集、整理到播报的每日 AI 资讯工作流。三层架构：Python 爬虫负责采集层，Python 脚本负责整理层，Claude Code 驱动展示层。

**当前状态**：设计阶段，尚未编写代码。设计文档位于 `docs/2026-06-22-ai-news-broadcast-design.md`。

## 架构（三层模型）

```
采集层 (Python 爬虫，独立运行)
  → data/YYYY-MM-DD/raw.json
整理层 (Python 脚本，独立运行)
  → data/YYYY-MM-DD/candidate.json
  → output/YYYY-MM-DD/selected.json
展示层 (Claude Code，交互运行)
  → output/YYYY-MM-DD/ppt.html
  → output/YYYY-MM-DD/script.md
```

### 1. 采集层

- **来源注册表**：`config.yaml` 中定义，每个源有两个正交维度 — `type`（rss/web/api）和 `tier`（core/supplementary/temporary）
- **爬虫模块**：`crawler/rss_fetcher.py`（feedparser）、`crawler/web_scraper.py`（BeautifulSoup）、`crawler/cleaner.py`
- **配置态与运行态分离**：`config.yaml` 持有人工开关；`runtime_status.db` 自动追踪来源健康状态（active/monitoring/degraded/paused），基于 7 天失败率窗口计算
- **产出**：`data/YYYY-MM-DD/raw.json` — 全部原始数据，不做任何过滤

### 2. 整理层

- **去重引擎**（`crawler/deduper.py`）：基于 simhash 的标题相似度匹配（汉明距离 < 3），通过 `seen_titles.db` 跨日去重
- **故事集群**（`story_clusters.db`）：跨日关联同一事件的多个报导。同一天相似标题 = 重复；跨天相似标题 = "新进展"（保留）。通过 `curation.cluster_exclusions` 配置防止"同公司不同话题"的误合并
- **质量评分**：来源层级加分 + 事件状态加分 + 多源报导加分 + 新鲜度加分。得分 0–10，标签为 high/medium/low
- **三层数据边界**：`raw/`（全部抓取）→ `candidate/`（20–30 条精选，经去重/聚类/评分）→ `selected/`（3–8 条用户确认）
- **产出**：`data/YYYY-MM-DD/candidate.json`

### 3. 展示层（Claude Code）

- 从 `candidate.json` 生成筛选交互页面，用户浏览并勾选。展示：emoji 状态标记、来源、多源计数、优先级标签、原文链接。确认后保存为 `output/YYYY-MM-DD/selected.json`
- 生成 HTML 幻灯片（`output/YYYY-MM-DD/ppt.html`），含分类分段进度条、方向键翻页、自动播放
- 生成播报文字稿（`output/YYYY-MM-DD/script.md` + `script_parts.json`），含每段预估时长
- 未来阶段：TTS → audio.mp3，Puppeteer + ffmpeg → video.mp4

## 数据路径约定（全文通用）

所有数据文件使用日期目录：
```
data/YYYY-MM-DD/raw.json             ← 采集层产出
data/YYYY-MM-DD/candidate.json       ← 整理层产出
output/YYYY-MM-DD/selected.json      ← 用户筛选产出
output/YYYY-MM-DD/ppt.html           ← 展示层产出
output/YYYY-MM-DD/script.md          ← 展示层产出
output/YYYY-MM-DD/script_parts.json  ← 展示层产出
```

## 关键设计决策

- **配置态与运行态分离**：`config.yaml` 持有人工开关；`runtime_status.db` 持有自动健康状态。两者不重叠 — 优先级表见设计文档 3.3.1 节
- **故事集群**：跨日事件记录在 `story_clusters.db` 中。同日相似标题 = 重复；跨日相似标题 = "持续关注"（保留）。通过 `curation.cluster_exclusions` 配置防止"同公司不同话题"的误合并，通过 `cluster_overrides` 表支持人工修正
- **候选条目 Schema**：每条候选条目包含设计文档 4.3 节定义的字段 — `event_status`（new_event/ongoing_update/repeated/stale）、`freshness_status`（fresh/today/yesterday/older）、`score_breakdown`、`priority_label`。所有下游层（筛选页、PPT、文字稿）依赖此 schema
- **质量评分公式**：`score = tier_bonus + event_bonus + multi_source_bonus + freshness_bonus`，截断到 0–10。优先级标签：≥5 = high、2–4 = medium、<2 = low

## 计划技术栈

| 组件 | 选型 |
|------|------|
| 爬虫 | Python 3.12（conda: news-from-ai）, requests, BeautifulSoup4, feedparser |
| 存储 | SQLite3（标准库） |
| 模板引擎 | Jinja2 |
| 前端 | Vanilla JS + CSS，单 HTML 文件 |
| 语音 | 待定（第二阶段） |
| 视频 | ffmpeg（第三阶段） |
