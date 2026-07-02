# CLAUDE.md

本文件为 Claude Code 在本仓库中协作时的快速上下文摘要，只保留当前仍生效的信息。
更完整、长期生效的协作规则请优先查看 [AGENTS.md](./AGENTS.md)。
如果两份文件内容出现冲突，以 [AGENTS.md](./AGENTS.md) 为准。

## 当前版本快照

- 当前状态：`v0.24` 已完成 Synthesis/Presentation 核心质量闭环；采集、整理和本地化层的结构化增强仍待后续迭代。
- 上一版本：`v0.23` 已将根工作台收口为筛选与生成入口，并新增只读 `/synthesis` 信息整合预览页。
- 稳定材料层：`v0.22` 已在 Materials Manifest 之上新增可复现、可校验、可由下游消费样板读取的 Materials Bundle 后端与 CLI 闭环。
- 推荐人工入口：`news-ai serve --date YYYY-MM-DD`
- 当前只读校验入口：`news-ai handoff validate --date YYYY-MM-DD [--revision N] [--json]`、`news-ai materials validate --date YYYY-MM-DD [--revision N] [--json]` 和 `news-ai materials bundle validate --date YYYY-MM-DD [--revision N] [--json]`
- 当前主要产物：
  - `data/YYYY-MM-DD/raw.json`
  - `data/YYYY-MM-DD/candidate.json`
  - `data/YYYY-MM-DD/localized_candidate.json`
  - `data/user_preferences.json`
  - `output/YYYY-MM-DD/selected.json`
  - `output/YYYY-MM-DD/review_decisions.json`
  - `output/YYYY-MM-DD/synthesis_pack.json`
  - `output/YYYY-MM-DD/topic_index.json`
  - `output/YYYY-MM-DD/evidence_index.json`
  - `output/YYYY-MM-DD/presentation_pack.json`
  - `output/YYYY-MM-DD/presentation_pack_state.json`
  - `output/YYYY-MM-DD/presentation_deck.r{revision}.md`
  - `output/YYYY-MM-DD/presentation_assets.json`
  - `output/YYYY-MM-DD/presentation_asset_manifest.r{revision}.json`
  - `output/YYYY-MM-DD/presentation_handoff.r{revision}.json`
  - `output/YYYY-MM-DD/presentation_handoff.r{revision}.md`
  - `output/YYYY-MM-DD/materials_manifest.r{revision}.json`
  - `output/YYYY-MM-DD/materials_manifest.r{revision}.md`
  - `output/YYYY-MM-DD/materials_bundle.r{revision}.json`
  - `output/YYYY-MM-DD/materials_bundle.r{revision}.md`
  - `output/YYYY-MM-DD/resource_snapshots.r{revision}.json`
  - `output/YYYY-MM-DD/remote_resources.r{revision}.json`
  - `output/YYYY-MM-DD/production_state.json`
  - `output/YYYY-MM-DD/event_translations.json`
  - `output/YYYY-MM-DD/event_scripts.json`
  - `output/YYYY-MM-DD/ppt.html`
  - `output/YYYY-MM-DD/script.md`
  - `output/YYYY-MM-DD/script_parts.json`
  - `output/YYYY-MM-DD/audio.mp3`
  - `output/YYYY-MM-DD/ppt_outline.json`
  - `output/YYYY-MM-DD/image_prompts.json`
  - `output/YYYY-MM-DD/ppt_style.json`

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
news-ai serve --date 2026-06-30
news-ai daily --date 2026-06-30 --mode auto --count 8
news-ai handoff validate --date 2026-06-30 --json
news-ai materials validate --date 2026-06-30 --json
news-ai materials export --date 2026-06-30
news-ai materials bundle --date 2026-06-30 --json
news-ai materials bundle validate --date 2026-06-30 --json
news-ai export-ppt-project --date 2026-06-30
news-ai render-audio --date 2026-06-30
```

## 当前架构

主线数据流：

```text
采集层      -> data/YYYY-MM-DD/raw.json
整理层      -> data/YYYY-MM-DD/candidate.json
本地化层    -> data/YYYY-MM-DD/localized_candidate.json
评审层      -> output/YYYY-MM-DD/{review_decisions.json,selected.json}
整合层      -> output/YYYY-MM-DD/{synthesis_pack.json,topic_index.json,evidence_index.json}
演示策划层  -> output/YYYY-MM-DD/{presentation_pack.json,presentation_pack_state.json,presentation_deck.rN.md}
素材资产层  -> output/YYYY-MM-DD/{presentation_assets.json,presentation_asset_manifest.rN.json}
交接包层    -> output/YYYY-MM-DD/{presentation_handoff.rN.json,presentation_handoff.rN.md}
原材料清单层 -> output/YYYY-MM-DD/{materials_manifest.rN.json,materials_manifest.rN.md}
完整材料包层 -> output/YYYY-MM-DD/{materials_bundle.rN.json,materials_bundle.rN.md,resource_snapshots.rN.json,remote_resources.rN.json}
兼容输出适配器 -> output/YYYY-MM-DD/{production_state.json,event_translations.json,event_scripts.json,ppt.html,script.md,script_parts.json,audio.mp3,ppt_outline.json,image_prompts.json,ppt_style.json}
```

工作台分工：

- 根工作台 `/` 负责：采集、整理、本地化、选题、兴趣匹配、保存选择、生成信息整合包。
- `/presentation` 负责：生成、审核、编辑、定稿 presentation pack，导出 Markdown Deck、Asset Manifest 和 Handoff Bundle。
- 设置页 `/settings` 负责：新闻来源、兴趣偏好、大模型、信息整合、输出适配器、高级环境。
- `/production` 负责：旧内容制作流程与兼容输出适配；当前冻结兼容，不承载新功能。

Web 服务路由基于注册表分发（EXACT + PREFIX 匹配），`serve/api/*.py` 承担路由注册。未注册路径仍回退到 `handlers.py` 的旧 if/elif 兼容分支。

## 当前仍生效的关键决策

- `newsFromAI` 的核心产品边界是信息材料生产，不是 PPTX、文章、视频、Newsletter 等成品生产。
- `config.yaml` 管人工配置，运行态进入数据目录、SQLite 或轻量状态文件，不混写。
- 候选池边界固定为 `raw -> candidate -> selected`，下游依赖候选 schema，不直接读原始抓取结果。
- 信息整合包、Presentation Pack、Markdown Deck、Asset Manifest、Handoff Bundle 和 Materials Manifest 必须保留可追溯证据链。
- `presentation_handoff.r{revision}.json` 是下游消费权威契约；同 revision Markdown 只用于人工审阅。
- v0.20 的 handoff consumer validator 是只读能力，不生成、不修改任何产物。
- `materials_manifest.r{revision}.json` 是结构化原材料审计与移交入口；`news-ai materials validate` 只读，`export` 仅在校验通过后写入产物。
- `materials_bundle.r{revision}.json` 是完整材料包索引入口；`news-ai materials bundle validate` 只读，`bundle` 仅在校验通过后写入 JSON/Markdown。
- Materials Bundle 复用 `presentation_pack_state.json.revision`，不新增第二套 revision 权威，也不替代 Handoff/Manifest。
- 工作台所有写操作共享同一把写任务锁，冲突返回 `409`。
- `/production`、PPT、音频能力仍保留为兼容输出适配器，但不再作为主流程完成标准。
- PPT 采用双仓协作，不在 `newsFromAI` 中重写 `ppt-master` 能力。
- Web 响应和 Handoff 输出不得暴露 API Key、个人绝对路径或完整本地命令路径。

## 当前已知风险

- `handlers.py` 仍承担部分业务逻辑；部分 `serve/api/*` 模块仍指向 handlers 方法，完整迁移属于后续优化。
- `/production`、PPT、音频能力仍可用，如果继续放在默认入口，会干扰“信息获取与整合”的产品定位。
- Playwright 浏览器真实验收依赖可用 runtime；CI 必须安装 Node、依赖和 Chromium 后运行 `npm test`。
- Handoff、Materials Manifest 和 Materials Bundle 下游消费必须先跑只读 validator，避免不完整、revision 不一致或证据引用异常的包进入下游。
- `/presentation` 尚未接入 Materials Bundle 导出 API/UI；浏览器验收仍需在后续版本补齐。

## 守则

- **修复 Bug 必须加测试**：任何 Bug 修复代码变更必须附带对应的回归测试，覆盖该 Bug 的核心场景（成功路径+失败路径），确保同类问题不再复现。
- **默认测试预算 2 分钟**：本仓库的默认本地测试循环应尽量控制在 2 分钟内；超过这个预算的用例应视为慢测，默认不进入日常门禁，必要时单独运行。
- 默认保持兼容输出适配器可用，除非当前计划明确要求迁移或删除。
- 不把临时执行总结、重复进度报告新增为长期文档；稳定事实进入 `architecture.md`，版本事实进入 `history.md`。

## 文档入口

- 架构与当前事实：`docs/architecture.md`
- 版本历史与踩坑：`docs/history.md`
- 文档索引：`docs/README.md`
- 最近完成计划：`docs/2026-07-01-v0.24-end-to-end-editorial-quality-loop-plan.md`
- 上一计划：`docs/2026-07-01-v0.23-synthesis-preview-page-plan.md`
