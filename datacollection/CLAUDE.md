# CLAUDE.md — datacollection（采集与整合）

本文件为 `datacollection/` 子项目的快速上下文摘要。父层概览见 [../CLAUDE.md](../CLAUDE.md)。

更完整、长期生效的协作规则请优先查看 [AGENTS.md](./AGENTS.md)。
如果两份文件内容出现冲突，以 [AGENTS.md](./AGENTS.md) 为准。

> **注意**：运行时产物（数据、DB、日志）统一存储在父层目录 `../output/datacollection/` 和 `../dbstore/`，
> 不在 `datacollection/` 内部。所有产物路径均以父层根目录为基准。

---

## 当前版本快照

- 当前状态：`v0.30` 已完成双子项目合并（datacollection + datatoppt），`main` 分支统一管理。
- 上一版本：`v0.29` 已完成 SQLite 统一数据库、选择决定实时桥接至 DB、后台合成 worker、快照发布、Presentation/Materials/Handoff 删除。
- 推荐人工入口：`cd datacollection && ./start.sh`
- 当前只读校验入口：`news-ai handoff validate --date YYYY-MM-DD [--revision N] [--json]`、`news-ai materials validate --date YYYY-MM-DD [--revision N] [--json]` 和 `news-ai materials bundle validate --date YYYY-MM-DD [--revision N] [--json]`
- 当前主要产物（以父层根目录为基准）：
  - `output/datacollection/data_{date}/raw.json`
  - `output/datacollection/data_{date}/candidate.json`
  - `output/datacollection/data_{date}/localized_candidate.json`
  - `output/datacollection/user_preferences.json`
  - `output/datacollection/artifacts_{date}/selected.json`
  - `output/datacollection/artifacts_{date}/review_decisions.json`
  - `output/datacollection/artifacts_{date}/synthesis_pack.json`
  - `output/datacollection/artifacts_{date}/topic_index.json`
  - `output/datacollection/artifacts_{date}/evidence_index.json`
  - `output/datacollection/artifacts_{date}/trend_index.json`
  - `output/datacollection/artifacts_{date}/presentation_pack.json`
  - `output/datacollection/artifacts_{date}/presentation_pack_state.json`
  - `output/datacollection/artifacts_{date}/production_state.json`
  - `output/datacollection/artifacts_{date}/event_translations.json`
  - `output/datacollection/artifacts_{date}/event_translations.json`
  - `dbstore/news_store.db` — 核心业务库
  - `dbstore/runtime_status.db` — 采集源监控
  - `dbstore/seen_titles.db` — 去重指纹库
  - `dbstore/story_clusters.db` — 故事聚类
  - `dbstore/translation_cache.db` — 翻译缓存
  - `output/datacollection/logs/` — 运行日志

## 环境与常用命令

运行以下命令时，请先 `cd datacollection/` 进入子目录：

```bash
cd /Users/edgarlqs/Downloads/newsFromAI/datacollection
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai ruff check src tests
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai mypy src
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai python -m pytest tests
```

从父层运行（需加 `datacollection/` 前缀）：

```bash
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai ruff check datacollection/src datacollection/tests
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai mypy datacollection/src
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai python -m pytest datacollection/tests
```

常用工作流：

```bash
cd datacollection && ./start.sh --date 2026-07-04
# 或从父层
news-ai --root . --config datacollection/config.yaml serve --date 2026-06-30
news-ai --root . --config datacollection/config.yaml daily --date 2026-06-30 --mode auto --count 8
news-ai --root . --config datacollection/config.yaml handoff validate --date 2026-06-30 --json
news-ai --root . --config datacollection/config.yaml materials validate --date 2026-06-30 --json
news-ai --root . --config datacollection/config.yaml materials export --date 2026-06-30
news-ai --root . --config datacollection/config.yaml materials bundle --date 2026-06-30 --json
news-ai --root . --config datacollection/config.yaml materials bundle validate --date 2026-06-30 --json
news-ai --root . --config datacollection/config.yaml export-ppt-project --date 2026-06-30
news-ai --root . --config datacollection/config.yaml render-audio --date 2026-06-30
```

## 当前架构

主线数据流（产物路径以父层根目录为基准）：

```text
采集层      -> output/datacollection/data_{date}/raw.json
整理层      -> output/datacollection/data_{date}/candidate.json
本地化层    -> output/datacollection/data_{date}/localized_candidate.json
评审层      -> output/datacollection/artifacts_{date}/{review_decisions.json,selected.json}
整合层      -> output/datacollection/artifacts_{date}/{synthesis_pack.json,topic_index.json,evidence_index.json}
演示策划层  -> output/datacollection/artifacts_{date}/{presentation_pack.json,...}
素材资产层  -> output/datacollection/artifacts_{date}/{presentation_assets.json,...}
交接包层    -> output/datacollection/artifacts_{date}/{presentation_handoff.rN.json,...}
原材料清单层 -> output/datacollection/artifacts_{date}/{materials_manifest.rN.json,...}
完整材料包层 -> output/datacollection/artifacts_{date}/{materials_bundle.rN.json,...}
兼容输出适配器 -> output/datacollection/artifacts_{date}/{production_state.json,...,audio.mp3}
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
- `/production`、PPT、音频能力仍可用，如果继续放在默认入口，会干扰"信息获取与整合"的产品定位。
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
- 当前唯一实施计划：`docs/plan.md`
- 版本历史与踩坑：`docs/history.md`
- 文档索引：`docs/README.md`
- 父层概览：`../CLAUDE.md`
- DB 说明：`../dbstore/README.md`
- 旧计划稿如需查看，优先从 git 历史恢复