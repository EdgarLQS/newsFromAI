# CLAUDE.md

本文件为 Claude Code 在本仓库中协作时的快速上下文摘要，只保留当前仍生效的信息。
更完整、长期生效的协作规则请优先查看 [AGENTS.md](./AGENTS.md)。
如果两份文件内容出现冲突，以 [AGENTS.md](./AGENTS.md) 为准。

## 当前版本快照

- 当前状态：`v0.16` Presentation Intent Pack 已落地。synthesis 主线之后新增可审核、可编辑、可定稿的演示策划层。
- 推荐人工入口：`news-ai serve --date YYYY-MM-DD`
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
news-ai serve --date 2026-06-25
news-ai daily --date 2026-06-25 --mode auto --count 8
news-ai export-ppt-project --date 2026-06-25
news-ai render-audio --date 2026-06-25
```

## 当前架构

五层数据流：

```text
采集层          -> data/YYYY-MM-DD/raw.json
整理层          -> data/YYYY-MM-DD/candidate.json
本地化层        -> data/YYYY-MM-DD/localized_candidate.json
评审层          -> output/YYYY-MM-DD/{review_decisions.json,selected.json}
整合层          -> output/YYYY-MM-DD/{synthesis_pack.json,topic_index.json,evidence_index.json}
兼容输出适配器  -> output/YYYY-MM-DD/{production_state.json,event_translations.json,event_scripts.json,ppt.html,script.md,script_parts.json,audio.mp3,ppt_outline.json,image_prompts.json,ppt_style.json}
选题与设置层    -> data/user_preferences.json
```

工作台与制作详情页分工明确：

- 根工作台 `/` 负责：采集、整理、本地化、选题（三列布局：筛选/候选/预览）、兴趣匹配、保存选择、生成信息整合包
- 设置页 `/settings` 负责：新闻来源、兴趣偏好、大模型、信息整合、输出适配器、高级环境
- 制作页 `/production` 负责：旧内容制作流程与兼容输出适配
- 后续阶段按独立计划推进，当前优先完成 v0.15 信息获取与整合

Web 服务路由基于注册表分发（EXACT + PREFIX 匹配），`serve/api/*.py` 承担真实路由注册：
- `status.py`（2 路由）/ `settings.py`（5 路由）/ `selection.py`（5 路由）已迁移为独立实现
  - `pipeline.py`（3 路由）/ `audio.py`（1 路由）/ `ppt_project.py`（10 路由）/ `production.py`（14 路由）指向 handlers.py 方法
- 未注册路径回退到 `handlers.py` 的旧 if/elif 兼容分支

## 当前仍生效的关键决策

- `config.yaml` 管人工配置，SQLite 运行库管运行态，不把两者混在一起。
- 候选池边界固定为 `raw -> candidate -> selected`，下游只依赖候选 schema，不直接读原始抓取结果。
- `v0.10` 素材增强优先利用 RSS 已有的 `tags/authors`，`content_text` 有则保留，图片候选不作为成功条件。
- 本地化采用逐条降级：英文条目翻译失败时允许回退原文，不阻断整批流程。
- 工作台的写操作共享同一把写任务锁，冲突返回 `409`。
- 音频产物由 `script_parts.json` 驱动，`audio_manifest.json` 用 `script_parts_hash` 防止输入变更后复用旧音频。
- PPT 生成采用双仓分工：`newsFromAI` 负责内容、项目包和状态；`ppt-master` 负责真实 PPT 页面生成和导出。
- 详情页素材数据采用三层回退：`news_context.json`（按 `item_id` 键）→ `selected.items` 自带 v0.10 字段 → 空。API 层聚合后通过 `materials_by_item_id` 一次返回。
- `v0.14` ppt_outline_status 以 `production_state.json` 为唯一权威源，`ppt_outline.json` 不含 outline_status 字段。
- `v0.14` 阶段式三栏原则：顶部显示全局状态和阶段导航，左侧导航当前阶段对象，中间展示当前对象内容，右侧只展示当前阶段可执行动作。
- `v0.14` 制作能力统一归属 `/production`，根工作台不再承载生成播报、音频、PPT 项目、Agent 制作及后处理等生产控制按钮。
- `v0.14.7` SelectionService 管理选题决策，InterestMatcher 基于标签权重评分（0-10），blocked_tags 自动扣 5 分。
- `v0.14.7` 根工作台采用三列布局（筛选/候选/预览），选题决策通过 review_decisions.json 持久化。
- `v0.14.7` 配置文件写入采用 CONFIG_LOCAL_WHITELIST 白名单控制，防止非法 key 污染。
- `v0.14.7` 配置优先级链：`config.yaml` → `config.local.yaml` → `data/user_preferences.json`。
- `v0.14.7` 静态文件服务采用 MIME 白名单 + `Path.resolve()` 前缀检查防御路径遍历。
- `v0.14.8` 设置偏好 API 采用部分更新合并（只修改提交的 section，未出现的 section 保留原值）。
- `v0.14.8` 稿件参数采用五级优先级链：请求值 → 条目上次值 → 用户默认值 → 项目默认值 → 兼容默认值。
- `v0.14.8` 路由采用注册表分发（EXACT + PREFIX），不再依赖 if/elif 链。
- `v0.14.8` PluginRegistry 注册 5 个内置能力（llm/tts/agent/ppt_export/interest）。
- `v0.14.8` 配置快照不返回 API Key、绝对路径或命令路径。
- `v0.14.8` 生产页 JS 拆分为 4 个 ES module（事件委托替换内联 onclick）。
- `v0.14.8` DeepSeek 预设默认模型统一为 `deepseek-v4-flash`；SiliconFlow 继续使用 `deepseek-ai/DeepSeek-V3.2`，设置页回填与配置快照保持一致。

## 当前已知风险

- 生产页的进度轮询采用 2s/5s 心跳，没有 WebSocket，轮询间隔在快速任务中可能不够平滑。
- 总稿生成的回归测试仍需补充（成功总稿、批量部分失败、reconcile 内容变化、news_context 素材读取）。
- PPT 大纲图片提示词已实施但尚未与 `ppt-master` 项目包生成对接（属于 v0.15 范围），当前 image_prompts.json 的 `generated`/`selected`/`rejected` 状态为预留值未实际写入。
- `image_prompt_builder.py` 逐 slide 调用 LLM，新闻数量多时耗时可能较长，且当前未实现批量并发。
- `handlers.py` 仍包含业务逻辑；`api/*` 模块从指向 handlers 方法到包含完整逻辑的迁移属于 v0.15+。
- 浏览器真实验证（hash 导航、任务恢复、阶段切换）尚未自动化。
- `window._transTabData` 模式后续可通过 Store 或 Reactivity 替代。
- 文档（CLAUDE.md / architecture.md）需持续同步；v0.15 主线已转向信息获取与整合，不再继续把 PPT 项目生成当作下一阶段主目标。

## 守则

- **修复 Bug 必须加测试**：任何 Bug 修复代码变更必须附带对应的回归测试，覆盖该 Bug 的核心场景（成功路径+失败路径），确保同类问题不再复现。

## 文档入口

- 架构与当前事实：`docs/architecture.md`
- 版本历史与踩坑：`docs/history.md`
- 文档索引：`docs/README.md`
- 当前计划：`docs/2026-06-28-v0.15-information-intake-synthesis-plan.md`
- 上一计划：`docs/2026-06-28-v0.14.8-product-workbench-closure-plan.md`
