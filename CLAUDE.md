# CLAUDE.md

本文件为 Claude Code 在本仓库中协作时的快速上下文摘要，只保留当前仍生效的信息。

## 当前版本快照

- 当前状态：`v0.10` PPT 素材增强已实施（RSS 素材提取 + 三层传播 + PPT 增强字段），292 项测试通过；下一步是 `v0.11` 制作详情页与进度可视化。
- 推荐人工入口：`news-ai serve --date YYYY-MM-DD`
- 当前主要产物：
  - `data/YYYY-MM-DD/raw.json`
  - `data/YYYY-MM-DD/candidate.json`
  - `data/YYYY-MM-DD/localized_candidate.json`
  - `output/YYYY-MM-DD/selected.json`
  - `output/YYYY-MM-DD/ppt.html`
  - `output/YYYY-MM-DD/script.md`
  - `output/YYYY-MM-DD/script_parts.json`
  - `output/YYYY-MM-DD/audio.mp3`

## 环境与常用命令

- Python：`3.12`
- conda 环境：`news-from-ai`
- conda 路径：`/Users/edgarlqs/miniforge3/bin/conda`

```bash
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai ruff check src tests
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai mypy src
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai python -m pytest tests
```

常用工作流：

```bash
news-ai serve --date 2026-06-25
news-ai daily --date 2026-06-25 --mode auto --count 8
news-ai export-ppt-project --date 2026-06-25
news-ai render-audio --date 2026-06-25
```

## 当前架构

四层数据流：

```text
采集层      -> data/YYYY-MM-DD/raw.json
整理层      -> data/YYYY-MM-DD/candidate.json
本地化层    -> data/YYYY-MM-DD/localized_candidate.json
展示层      -> output/YYYY-MM-DD/{selected.json,ppt.html,script.md,script_parts.json}
```

工作台负责：

- 运行 `collect -> curate -> localize`
- 浏览候选池并保存 `selected.json`
- 生成 PPT HTML、播报稿、音频
- 导出 `ppt-master` 项目包
- 驱动 Claude Runner 和 `ppt-master` 后处理命令

## 当前仍生效的关键决策

- `config.yaml` 管人工配置，SQLite 运行库管运行态，不把两者混在一起。
- 候选池边界固定为 `raw -> candidate -> selected`，下游只依赖候选 schema，不直接读原始抓取结果。
- `v0.10` 素材增强优先利用 RSS 已有的 `tags/authors`，`content_text` 有则保留，图片候选不作为成功条件。
- 本地化采用逐条降级：英文条目翻译失败时允许回退原文，不阻断整批流程。
- 工作台的写操作共享同一把写任务锁，冲突返回 `409`。
- 音频产物由 `script_parts.json` 驱动，`audio_manifest.json` 用 `script_parts_hash` 防止输入变更后复用旧音频。
- PPT 生成采用双仓分工：`newsFromAI` 负责内容、项目包和状态；`ppt-master` 负责真实 PPT 页面生成和导出。

## 当前已知风险

- `v0.9.1` 三项代码修复已完成（--verbose、权限误判、路径规范化），12 项测试通过；
  但真实工作台端到端验收（`news-ai serve` 触发 Claude CLI → SVG → PPTX）尚未执行。
- README 和历史文档只保留摘要，详细阶段演进与踩坑记录统一看 `docs/history.md`。
- `v0.10` 计划只增强现有 `analysis/news_context.json`，不默认新增并行 `materials.json`。
- `v0.11` 计划聚焦 `/production` 页面和任务进度展示，不把 Agent / ppt-master 进度强行合并。

## 文档入口

- 架构与当前事实：`docs/architecture.md`
- 版本历史与踩坑：`docs/history.md`
- 文档索引：`docs/README.md`
- 当前计划：`docs/2026-06-26-v0.11-production-page-progress-plan.md`
- 上一计划：`docs/2026-06-25-v0.10-ppt-materials-plan.md`
