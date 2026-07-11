# 设计：datatoppt 接入 enrichment 字段

**日期**: 2026-07-11
**状态**: 设计文档
**目标**: 让 datatoppt 在生成 PPT 时使用来自 datacollection 的 enrichment 字段（正文、配图、作者、标签），提升幻灯片内容质量。

## 背景

datacollection 的 enrichment 模块已通过 `export-ppt-project` 将数据写入 `ppt-project/analysis/news_context.json`，包含：

| 字段 | 来源 | 当前去向 |
|------|------|----------|
| `content_excerpt` | trafilatura 提取的正文（~150 字摘要） | `news_context.json`，ppt-master 使用 |
| `image_candidates` | OG:image / twitter:image | `news_context.json` |
| `authors` | meta author / twitter:creator | `news_context.json` |
| `tags` | meta keywords / article:tag | `news_context.json` |
| `external_links` | 文章链接 | `news_context.json` |

但 datatoppt 的 `NewsItem` 接口只有 `id, title, url, source, summary, publishedAt, author, score, comments`，从未使用这些字段。

## 方案选型：直读目录（方案 A）

datatoppt 新增一个导入路径，直接读取 `ppt-project` 目录结构，而非通过现有 API 的 JSON/Markdown 解析。

**选择理由：**
- 数据已存在 `news_context.json`，无需修改 datacollection 导出流程
- 改动集中在 datatoppt 内部，边界清晰
- 现有 API 输入路径（JSON/Markdown）100% 向后兼容

## 架构变更

### 数据流（新增路径）

```
ppt-project/ 目录结构                  datatoppt 内部
────────────────────                   ──────────────
sources/selected.json  ──→  parseProjectDir() ──→  NewsItem[] (含 enrichment)
analysis/news_context.json ──→  enrich NewsItem[]  │
                                                   │
                                                   ▼
                                          editorial.ts 用 tags 分组
                                          + content_text 增强画外音
                                          + authors 显示在卡片
                                          + image_candidates 配图
                                                   │
                                                   ▼
                                          presentation.ts 渲染新内容
```

### 变更文件清单

| 文件 | 变更类型 | 说明 |
|------|---------|------|
| `src/types.ts` | 修改 | `NewsItem` 加 `content_excerpt`、`imageCandidates`、`authors`、`tags` |
| `src/pipeline/ingest.ts` | 修改 | 新增一个导入路径，读取 ppt-project 目录结构 |
| `src/pipeline/editorial.ts` | 修改 | `topicSlide()` 使用 tags 分组、content_excerpt 增强画外音、authors 展示 |
| `src/render/presentation.ts` | 修改 | 幻灯片卡片增加作者行、标签行、配图候选 |
| `src/render/templates.ts` | 修改 | 新增卡片样式变体，支持标签/作者行 |
| `src/jobs/service.ts` | 修改 | 新增 `fromProjectDir` 入口，不走 stage 0 的 parseNewsInput |
| `src/http/app.ts` | 修改 | 新增 `POST /api/jobs/project` 端点接收 ppt-project 路径 |

### 不修改的文件

`sources.ts`、`script.ts`、`timeline.ts`、`qa.ts`、`package.ts`、`player.ts`、`preview.ts`、`qa-report.ts`

## 详细设计

### 1. types.ts — NewsItem 扩展

```typescript
export interface NewsItem {
  id: string;
  title: string;
  url: string;
  source: string;
  summary: string;
  publishedAt?: string;
  author?: string;
  score?: number;
  comments?: number;
  // v0.31: enrichment fields (from datacollection enrichment)
  contentExcerpt?: string;       // 正文摘要 (~150 chars)
  imageCandidates?: string[];    // 配图候选 URL
  authors?: string[];            // 作者列表
  tags?: string[];               // 标签列表
}
```

### 2. ingest.ts — 新增 `parseProjectDir()`

```typescript
export function parseProjectDir(projectPath: string): NewsItem[] {
  // 1. 读取 sources/selected.json → items[]
  // 2. 读取 analysis/news_context.json → contextMap (keyed by item_id)
  // 3. 合并：items 中的 enrichment 字段来自 contextMap
  // 4. 返回 NewsItem[]
}
```

### 3. editorial.ts — 使用 enrichment 字段

**分组逻辑增强：** `groupFor()` 不仅查 `title + summary + source`，还查 `tags`：
```typescript
function groupFor(item: NewsItem): Group {
  const haystack = `${item.title} ${item.summary} ${item.source} ${(item.tags ?? []).join(" ")}`.toLowerCase();
  return GROUPS.find((group) => group.words.some((word) => haystack.includes(word.toLowerCase()))) ?? GROUPS[2];
}
```

**画外音增强：** `topicSlide()` 使用 `contentExcerpt` 生成更丰富的画外音：
```typescript
function topicSlide(group, items: NewsItem[], number: number): SlidePlan {
  const facts = items.map((item) => item.contentExcerpt || item.summary);
  // 如果某个 item 有 content_excerpt 且长度 > 摘要，优先用它
  // 画外音保留原有结构，但内容更丰富
}
```

**SlidePlan 扩展：** 新增 `authorsByItem` 和 `tagsByItem` 字段，供渲染器使用：
```typescript
export interface SlidePlan {
  number: number;
  title: string;
  claim: string;
  newsIds: string[];
  visibleText: string[];
  narration: string[];
  // v0.31: enrichment fields for rendering
  authorsByItem?: Record<string, string[]>;  // newsId → [author, ...]
  tagsByItem?: Record<string, string[]>;     // newsId → [tag, ...]
  imagesByItem?: Record<string, string[]>;   // newsId → [url, ...]
}
```

### 4. presentation.ts — 渲染新内容

**正文卡片：** 每个新闻卡片增加：
- 标题行（现有）
- 摘要行（现有，保持 `shortLabel` 截断）
- **作者行**（新增）：`by {authors[0]}` 或 `by {authors[0]} et al.`
- **标签行**（新增）：显示最多 3 个标签作为小 chip
- 来源脚注（现有）

**配图：** 如果 `imageCandidates` 有值，在幻灯片右上角或底部插入图片占位（供后续人力替换为实际图片），或直接作为背景装饰。

### 5. service.ts / app.ts — 新增入口

**新增 `POST /api/jobs/project`** 端点：
```typescript
if (url.pathname === "/api/jobs/project" && request.method === "POST") {
  const body = await readJson(request);
  // body.projectPath: ppt-project 目录路径
  const state = await runJobFromProject(body.projectPath, { jobsRoot });
  // runJobFromProject 与 runJob 类似，但用 parseProjectDir 替代 parseNewsInput
}
```

## 向后兼容

- 现有 `POST /api/jobs` 端点不变，Markdown/JSON 输入工作方式不变
- 新端点 `POST /api/jobs/project` 可独立使用
- 不含 enrichment 字段的旧项目仍可正常渲染（`authorsByItem`、`tagsByItem` 为 undefined 时跳过）

## 测试计划

1. 单元测试：`parseProjectDir()` 读取已知目录结构，验证返回的 NewsItem[] 包含 enrichment 字段
2. 单元测试：`groupFor()` 使用 tags 增强分组，验证分组结果
3. 单元测试：`topicSlide()` 含 enrichment 字段时生成更丰富的画外音
4. 集成测试：启动 datatoppt 服务，POST 到 `/api/jobs/project`，验证 job 完成且 PPT 包含新内容