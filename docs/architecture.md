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
```

## 各层职责

采集层：

- 来源定义在 `config.yaml`
- 支持 RSS / Web / API 来源
- 输出完整原始抓取结果，不在这一层做内容裁剪
- 下一步 `v0.10` 计划增强 feed 已有素材：作者、标签、正文片段、外链和图片候选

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

- 工作台提供唯一人工入口
- 负责候选浏览、保存选择、生成 PPT HTML、播报稿、音频
- 负责导出 `ppt-master` 项目包，并跟踪 PPT 产物状态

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
- `v0.10` 计划新增轻量素材提示：`authors`、`tags`、`has_materials`、`content_excerpt`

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
- `v0.10` 计划增强该文件，而不是新增默认 `materials.json`
- 图片候选只做 URL 和元数据记录，不默认下载图片

## 当前推荐工作流

1. `news-ai serve --date YYYY-MM-DD`
2. 在工作台执行 `collect -> curate -> localize`
3. 勾选新闻并保存 `selected.json`
4. 生成 `ppt.html`、`script.md`、`script_parts.json`
5. 如需音频，生成 `audio.mp3`
6. 如需可编辑 PPT，导出 `ppt-master` 项目包并运行后续 PPT 流程

## 关键设计决策

- 配置态和运行态分离：人工配置留在 `config.yaml`，自动状态进入 SQLite。
- 候选 schema 稳定优先，下游逻辑尽量依赖 schema 而不是上游临时细节。
- 素材增强优先利用 RSS feed 已有字段，不默认抓全文网页。
- 工作台所有写操作共享同一把写任务锁，避免文件竞争。
- 自动流程允许部分完成，使用明确状态表达 `partial`、`failed`、`stale_*` 等情况。
- PPT 采用双仓协作，不在 `newsFromAI` 中重写 `ppt-master` 能力。

## 当前已知风险

- `v0.9.1` 真实链路尚未完全验收。
- `ppt-master` 路径历史上出现过尾随空格目录，路径规范化需要谨慎处理。
- README 与协作文档必须始终同步当前版本状态，避免入口信息滞后。
