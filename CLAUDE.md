# CLAUDE.md

本文件为 Claude Code（claude.ai/code）在本仓库中工作时提供指导和上下文。

## 项目概述

AI 资讯日报播报系统 — 一个从采集、整理到播报的每日 AI 资讯工作流。四层架构：Python 爬虫负责采集层，Python 脚本负责整理层和本地化层，Claude Code 驱动展示层。

**当前状态**：v0.9 PPT 工作台与 Claude Runner 已实现。设计文档位于 `docs/2026-06-25-v0.9-ppt-workbench-claude-runner-plan.md`。

## Python 环境

本仓库使用 **Python 3.12**，通过 conda 环境 `news-from-ai` 管理。运行任何命令前，请先激活 conda 环境：

```bash
conda activate news-from-ai
```

验证工具链可用：

| 命令 | 用途 |
|------|------|
| `python --version` | 应显示 Python 3.12.x |
| `ruff check .` | 代码风格检查 |
| `mypy src/` | 类型检查 |
| `pytest tests/` | 运行测试 |

## 架构（四层模型）

```
采集层 (Python 爬虫，独立运行)
  → data/YYYY-MM-DD/raw.json
整理层 (Python 脚本，独立运行)
  → data/YYYY-MM-DD/candidate.json
本地化层 (Python 脚本，LLM 驱动)
  → data/YYYY-MM-DD/localized_candidate.json
展示层 (Claude Code，交互运行)
  → output/YYYY-MM-DD/selected.json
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

### 3. 本地化层（v0.3 新增）

- **LLM 中文化**：将英文来源的标题和摘要翻译为中文，生成 `display_title` 和 `display_summary` 字段
- **翻译状态管理**：`translation_status` 字段追踪翻译进度（pending/translating/success/partial/failed/skipped）
- **缓存机制**：使用 SQLite 缓存翻译结果（`translation_cache.db`），避免重复调用 LLM
- **降级策略**：LLM 失败时标记 `failed`，展示层回退到原文；部分翻译标记 `partial`
- **产出**：`data/YYYY-MM-DD/localized_candidate.json`

**LLM 配置**：在 `config.yaml` 的 `llm` 段配置，API Key 通过环境变量 `NEWS_FROM_AI_LLM_API_KEY` 传入。

**环境变量管理（v0.5.1 新增）**：支持 `.env` 文件管理敏感配置（如 API Key），无需手动设置系统环境变量：
1. 复制 `.env.sample` 为 `.env`：`cp .env.sample .env`
2. 在 `.env` 中填入真实 API Key
3. `.env` 已加入 `.gitignore`，不会被提交；`.env.sample` 作为模板可提交
4. 程序启动时自动从项目根目录加载 `.env`，已有系统环境变量优先不覆盖

**命令行使用**：

```bash
# 增量翻译（默认）
news-ai localize --date 2026-06-22

# 强制重新翻译
news-ai localize --date 2026-06-22 --force

# 清除缓存并重新翻译
news-ai localize --date 2026-06-22 --force --clear-cache

# 查看翻译统计
news-ai localize --date 2026-06-22 --stats
```

**翻译状态说明**：

| 状态 | 含义 |
|------|------|
| `pending` | 待翻译 |
| `translating` | 翻译中（预留，用于并发控制） |
| `success` | 翻译成功 |
| `partial` | 部分翻译（结果仍含大量英文或与原文高度相似） |
| `failed` | 翻译失败 |
| `skipped` | 跳过（中文来源） |

**成本估算**：假设每日 30 条英文候选，每条约 200 token 输入 + 100 token 输出，日成本约 ¥0.009（不到 1 分钱）。

### 来源验证（v0.5.1 新增）

`news-ai sources validate` 命令验证 RSS feed 的可访问性和结构完整性。

**命令行使用**：

```bash
# 验证 config.yaml 中所有启用的 RSS 源
news-ai sources validate

# 验证单个 feed URL
news-ai sources validate --url "https://techcrunch.com/category/artificial-intelligence/feed/"

# 显式验证所有启用 RSS
news-ai sources validate --all
```

**验证内容**：HTTP 可访问性、feedparser bozo 状态、entries 数量、样例 entry 是否包含 title/link/published 或 updated。验证只输出结果，不自动修改配置。

### 候选池诊断（v0.5.1 新增）

`candidate.json` 的 `stats` 字段新增 4 个分布字段：
- `source_distribution`: 按 source_id 统计候选来源分布
- `source_name_distribution`: 按 source_name 统计
- `event_status_distribution`: 按 event_status 统计
- `category_distribution`: 按 category 统计

这些分布从最终候选列表（selected pool）计算，工作台健康卡片直接读取展示。

### 4. 展示层（Claude Code）

- 从 `candidate.json` 生成筛选交互页面，用户浏览并勾选。展示：emoji 状态标记、来源、多源计数、优先级标签、原文链接。确认后保存为 `output/YYYY-MM-DD/selected.json`
- 生成 HTML 幻灯片（`output/YYYY-MM-DD/ppt.html`），含分类分段进度条、方向键翻页、自动播放
- 生成播报文字稿（`output/YYYY-MM-DD/script.md` + `script_parts.json`），含每段预估时长
- 未来阶段：TTS → audio.mp3，Puppeteer + ffmpeg → video.mp4

## 数据路径约定（全文通用）

所有数据文件使用日期目录：
```
data/YYYY-MM-DD/raw.json             ← 采集层产出
data/YYYY-MM-DD/candidate.json       ← 整理层产出
data/YYYY-MM-DD/localized_candidate.json  ← 本地化层产出（v0.3）
output/YYYY-MM-DD/selected.json      ← 用户筛选产出
output/YYYY-MM-DD/ppt.html           ← 展示层产出
output/YYYY-MM-DD/script.md          ← 展示层产出
output/YYYY-MM-DD/script_parts.json  ← 展示层产出
```

### 4. 本地工作台（v0.4 新增）

- **HTTP 服务**：使用 Python 标准库 `http.server`，提供 Web UI 作为唯一人工入口
- **启动命令**：`news-ai serve --date 2026-06-23`，默认绑定 `127.0.0.1:8765`
- **API 端点**：
  - `GET /api/status` - 获取产物存在状态和任务状态
  - `GET /api/candidate` - 获取候选数据（优先 localized_candidate.json）
  - `POST /api/run-pipeline` - 触发完整流程（collect → curate → localize）
  - `POST /api/run-step` - 执行单步（collect/curate/localize）
  - `POST /api/selected` - 保存用户选择
  - `POST /api/render-output` - 生成 PPT 和文稿
  - `GET /` - 工作台页面
  - `GET /ppt.html` - PPT 页面
- **写任务锁**：pipeline、run-step、save-selected、render-output 共享同一个写任务锁，冲突时返回 409
- **幂等性**：默认跳过已有产物，`force_*` 参数控制是否覆盖
- **依赖检查**：curate 需要 raw.json，localize 需要 candidate.json
- **优雅关闭**：捕获 KeyboardInterrupt，设置 should_stop 标志，后台任务在步骤边界停止
- **前端轮询**：每 2 秒调用 `/api/status` 获取进度，running 状态持续轮询
- **产出**：所有操作在网页端完成，无需命令行交互
- **候选池健康卡片**（v0.5.1）：候选区上方有折叠的健康信息卡片，显示候选总数、过滤拒绝数、来源分布、事件状态分布和分类分布。数据直接从 `/api/candidate` 的 `data.stats` 读取，旧格式 candidate 缺少字段时页面不报错

**使用流程**：
1. 启动服务：`news-ai serve --date 2026-06-23`
2. 打开浏览器访问 `http://127.0.0.1:8765`
3. 点击"开始今日流程"执行完整流程
4. 勾选 3-8 条新闻并保存选择
5. 点击"生成播报"生成 PPT 和文稿
6. 点击"打开 PPT"在新标签页查看

**注意事项**：
- 不要同时运行 `daily` 和 `serve` 操作同一天数据，避免文件竞争
- 服务重启后状态回到 idle，文件状态从磁盘重新读取
- 支持现代浏览器（Chrome、Firefox、Safari、Edge）

## 关键设计决策

- **配置态与运行态分离**：`config.yaml` 持有人工开关；`runtime_status.db` 持有自动健康状态。两者不重叠 — 优先级表见设计文档 3.3.1 节
- **故事集群**：跨日事件记录在 `story_clusters.db` 中。同日相似标题 = 重复；跨日相似标题 = "持续关注"（保留）。通过 `curation.cluster_exclusions` 配置防止"同公司不同话题"的误合并，通过 `cluster_overrides` 表支持人工修正
- **候选条目 Schema**：每条候选条目包含设计文档 4.3 节定义的字段 — `event_status`（new_event/ongoing_update/repeated/stale）、`freshness_status`（fresh/today/yesterday/older）、`score_breakdown`、`priority_label`。v0.3 新增 `lang`、`display_title`、`display_summary`、`translation_status` 字段。所有下游层（筛选页、PPT、文字稿）依赖此 schema
- **质量评分公式**：`score = tier_bonus + event_bonus + multi_source_bonus + freshness_bonus`，截断到 0–10。优先级标签：≥5 = high、2–4 = medium、<2 = low
- **语言平衡**（v0.3）：`curation.language_balance` 配置控制自动筛选时的中英文比例。采用软约束：目标比例 ± 容忍度内不调整，偏离过大时尝试替换，但仍以质量优先
- **逐条降级**（v0.3）：每条英文条目独立翻译，失败时标记 `failed` 并回退原文；部分翻译标记 `partial`。展示层使用 `display_title/display_summary` 展示中文化内容，英文条目保留原文折叠区

## 计划技术栈

| 组件 | 选型 |
|------|------|
| 爬虫 | Python 3.12（conda: news-from-ai）, requests, BeautifulSoup4, feedparser |
| 存储 | SQLite3（标准库） |
| 模板引擎 | Jinja2 |
| 前端 | Vanilla JS + CSS，单 HTML 文件 |
| 语音 | 待定（第二阶段） |
| 视频 | ffmpeg（第三阶段） |
