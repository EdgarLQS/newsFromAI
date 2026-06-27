# 当前架构

本文档描述当前仍生效的系统结构，不记录阶段性实施过程。

## 系统目标

系统用于生成每日 AI 资讯播报，从采集到筛选、播报稿、音频和 PPT 项目包形成完整闭环。

## 四层模型

```text
采集层
  -> data/YYYY-MM-DD/raw.json

整理层
  -> data/YYYY-MM-DD/candidate.json

本地化层
  -> data/YYYY-MM-DD/localized_candidate.json

展示层
  -> output/YYYY-MM-DD/selected.json
  -> output/YYYY-MM-DD/ppt.html
  -> output/YYYY-MM-DD/script.md
  -> output/YYYY-MM-DD/script_parts.json
  -> output/YYYY-MM-DD/audio.mp3

制作层（v0.13）
  -> output/YYYY-MM-DD/production_state.json
  -> output/YYYY-MM-DD/event_translations.json
  -> output/YYYY-MM-DD/event_scripts.json

PPT 大纲层（v0.14）
  -> output/YYYY-MM-DD/ppt_outline.json
  -> output/YYYY-MM-DD/image_prompts.json
  -> output/YYYY-MM-DD/ppt_style.json
```

## 各层职责

采集层：

- 来源定义在 `config.yaml`
- 支持 RSS / Web / API 来源
- 输出完整原始抓取结果，不在这一层做内容裁剪
- 已增强 feed 素材提取：作者、标签、正文片段、外链和图片候选（v0.10）

整理层：

- 去重、聚类、打分、分类
- 产出 20 到 30 条左右的候选池
- 维护 `raw -> candidate -> selected` 的清晰边界
- 候选池保持轻量，只保留素材提示和摘录，不承载全文资料库

本地化层：

- 为英文内容生成 `display_title` 和 `display_summary`
- 维护 `translation_status`
- 逐条降级，单条失败不阻断整批流程

展示层：

- 根工作台 `/` 作为唯一人工入口，负责采集、整理、本地化、选题和保存选择
- 生成 PPT HTML、播报稿、音频
- 导出 `ppt-master` 项目包，并跟踪 PPT 产物状态

制作层（v0.13）：

- `production_state.json` 管理制作项目状态（翻译、稿件、确认、总稿）
- `event_translations.json` 存储单条新闻翻译结果
- `event_scripts.json` 存储单条播报稿

PPT 大纲层（v0.14）：

- `ppt_outline.json` 存储 PPT 内容结构（slides、消息、要点）
- `image_prompts.json` 存储每页的视觉提示词（中英文）
- `ppt_style.json` 存储风格规范（颜色、字体、视觉规则）
- 状态统一由 `production_state.ppt_outline_status` 管理（not_started/draft/ready/stale/failed）

## 关键数据与状态

候选条目关键字段：

- `event_status`
- `freshness_status`
- `score_breakdown`
- `priority_label`
- `lang`
- `display_title`
- `display_summary`
- `translation_status`
- `v0.10` 已新增轻量素材提示：`authors`、`tags`、`has_materials`、`content_excerpt`

候选统计字段：

- `source_distribution`
- `source_name_distribution`
- `event_status_distribution`
- `category_distribution`

音频状态：

- 输入基于 `script_parts.json`
- `audio_manifest.json` 记录分段状态和 `script_parts_hash`
- 输入变更时不复用旧音频

PPT 状态：

- `newsFromAI` 只负责内容、项目包和状态检查
- `ppt-master` 负责 SVG、后处理和 `pptx`
- 当前状态会区分 `ready_for_generation`、`svg_ready`、`pptx_ready`、`stale_pptx`、`stale_svg`

PPT 分析素材：

- 当前项目包使用 `analysis/news_context.json` 作为 PPT 分析入口
- `v0.10` 已增强该文件（tags/authors/content_excerpt/external_links/image_candidates）
- 图片候选只做 URL 和元数据记录，不默认下载图片

## 当前推荐工作流

1. `news-ai serve --date YYYY-MM-DD`
2. 在根工作台执行 `collect -> curate -> localize`
3. 勾选新闻并保存 `selected.json`（自动进入 `/production` 制作页）
4. 在 `/production` 页完成：翻译 → 生成播报稿 → 确认每条新闻
5. 生成总播报稿（`script.md` + `script_parts.json`）
6. 生成 PPT 大纲与图片提示词（`ppt_outline.json` + `image_prompts.json`）
7. 生成 `ppt.html`
8. 如需音频，生成 `audio.mp3`
9. 如需可编辑 PPT，导出 `ppt-master` 项目包并运行后续 PPT 流程

## 关键设计决策

- 配置态和运行态分离：人工配置留在 `config.yaml`，自动状态进入 SQLite。
- 候选 schema 稳定优先，下游逻辑尽量依赖 schema 而不是上游临时细节。
- 素材增强优先利用 RSS feed 已有字段，不默认抓全文网页。
- 工作台所有写操作共享同一把写任务锁，避免文件竞争。
- 自动流程允许部分完成，使用明确状态表达 `partial`、`failed`、`stale_*` 等情况。
- PPT 采用双仓协作，不在 `newsFromAI` 中重写 `ppt-master` 能力。
- v0.14 根工作台与制作页职责拆分：根工作台只负责采集/整理/选题，制作能力统一归属 `/production`。
- v0.14 `ppt_outline_status` 以 `production_state.json` 为唯一权威源，`ppt_outline.json` 不含 outline_status 字段。
- v0.14 阶段式三栏布局：全局状态 → 阶段导航 → 左侧对象列表 → 中间内容 → 右侧动作。

## 当前已知风险

- `v0.9.1` 真实链路尚未完全验收。
- `ppt-master` 路径历史上出现过尾随空格目录，路径规范化需要谨慎处理。
- README 与协作文档必须始终同步当前版本状态，避免入口信息滞后。
- v0.14 PPT 大纲/图片提示词尚未与 `ppt-master` 项目包生成对接（属于 v0.15 范围）。
- `image_prompts.json` 的 `generated`/`selected`/`rejected` 状态为预留值未实际写入。
- `image_prompt_builder` 逐 slide 串行调用 LLM，新闻数量多时耗时较长。
