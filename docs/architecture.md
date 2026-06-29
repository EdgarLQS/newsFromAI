# 当前架构

本文档描述当前仍生效的系统结构，不记录阶段性实施过程。

## 系统目标

系统目标从“每日 AI 资讯播报与 PPT 制作闭环”调整为“信息获取与整合工作台”。

`newsFromAI` 的核心职责是把分散来源中的 AI 相关信息采集回来，经过清洗、去重、分类、本地化、人工筛选和主题整合，形成可追溯、可复用的信息材料包。

播报稿、音频、PPT HTML、PPT 大纲和 `ppt-master` 项目包继续作为历史兼容能力和可选输出适配器存在，但不再是系统主流程的完成标准。后续文章、PPT、播客、视频、Newsletter 等具体内容成品，建议由独立下游项目消费本项目产出的信息整合包。

## 核心数据流

```text
来源层
  -> config.yaml / config.local.yaml
  -> source status / source health

采集层
  -> data/YYYY-MM-DD/raw.json

整理层
  -> data/YYYY-MM-DD/candidate.json

理解层
  -> data/YYYY-MM-DD/localized_candidate.json

评审层
  -> output/YYYY-MM-DD/review_decisions.json
  -> output/YYYY-MM-DD/selected.json

整合层（当前主线 v0.15）
  -> output/YYYY-MM-DD/synthesis_pack.json
  -> output/YYYY-MM-DD/topic_index.json
  -> output/YYYY-MM-DD/evidence_index.json

演示策划层（v0.16 新增）
  -> output/YYYY-MM-DD/presentation_pack.json
  -> output/YYYY-MM-DD/presentation_pack_state.json

输出适配器（兼容能力）
  -> output/YYYY-MM-DD/production_state.json
  -> output/YYYY-MM-DD/event_translations.json
  -> output/YYYY-MM-DD/event_scripts.json
  -> output/YYYY-MM-DD/script.md
  -> output/YYYY-MM-DD/script_parts.json
  -> output/YYYY-MM-DD/audio.mp3
  -> output/YYYY-MM-DD/ppt.html
  -> output/YYYY-MM-DD/ppt_outline.json
  -> output/YYYY-MM-DD/image_prompts.json
  -> output/YYYY-MM-DD/ppt_style.json
```

## 各层职责

来源层：

- 来源定义在 `config.yaml`，本机覆盖项在 `config.local.yaml`。
- 支持 RSS / Web / API 来源。
- 来源已经是产品的一等对象，需要展示名称、类型、启用状态、最近采集结果和配置说明。
- Web 设置页可以展示只读来源清单和状态，但不通过 Web 随意编辑来源规则，避免把复杂配置写坏。

采集层：

- 输出完整原始抓取结果到 `raw.json`。
- 不在这一层做内容裁剪。
- 已增强 feed 素材提取：作者、标签、正文片段、外链和图片候选。

整理层：

- 去重、聚类、打分、分类。
- 产出 20 到 30 条左右的候选池。
- 维护 `raw -> candidate -> selected` 的清晰边界。
- 候选池保持轻量，只保留素材提示和摘录，不承载全文资料库。

理解层：

- 为英文内容生成 `display_title` 和 `display_summary`。
- 维护 `translation_status`。
- 逐条降级，单条失败不阻断整批流程。
- 保留 tags、authors、content_excerpt、external_links、image_candidates 等可用于整合的信息材料。

评审层：

- 根工作台 `/` 作为默认人工入口，负责采集、整理、理解、筛选和保存选择。
- 三列布局继续保留：左侧筛选面板（来源/主题/标签/兴趣）→ 中间候选列表 → 右侧预览与证据链。
- 选题决策通过 SelectionService 保存到 `review_decisions.json`，发布时合并到 `selected.json`。
- 兴趣匹配通过 InterestMatcher 基于标签权重打分（0-10），blocked_tags 标签自动扣 5 分。
- `selected.json` 的产品语义从“进入制作页的新闻”调整为“进入信息整合包的人工确认信息”。

整合层：

- 当前主线。
- 基于 `selected.json`、`localized_candidate.json` 和素材字段生成信息整合包。
- 输出主题、事实、来源证据、未解问题和推荐用途。
- 不承诺最终文体，不直接生成文章、PPT、音频或视频。
- 需要支持 LLM 路径和规则降级路径；LLM 失败不应阻断最小可用的信息包生成。

演示策划层（v0.16）：

- 在信息整合包（synthesis）之上新增一层可审核的演示策划包。
- 包结构：封面（cover）、议程（agenda）、概览（overview）、洞察（insight）、影响（impact）、建议（recommendation）等 slide 类型。
- 规划器有两种模式：LLM 规划（首选）和规则保底规划（当 LLM 失败时）。
- 校验分两层：结构校验（pack_id/version/slide_id 唯一性/block_type 枚举，失败阻断保存）和语义校验（封面要求/证据链完整性/篇幅限制，失败阻断定稿）。
- 状态管理：not_started → generating → draft → ready → stale → failed。
- Revision 冲突保护：write 和 finalize 均检查 expected_revision。
- Stale 检测：通过 synthesis_generation_id 变化检测上游整合包是否已过期。
- 输出到 `presentation_pack.json`（包内容）和 `presentation_pack_state.json`（状态），两者通过 revision 版本号同步。

输出适配器：

- 现有 `/production`、播报稿、音频、PPT、`ppt-master` 导出继续保留兼容。
- 这些能力不再作为首页默认主流程。
- UI 上应弱化为“输出适配器 / 旧流程 / 可选后续处理”。
- 后续如果独立下游项目成熟，再考虑迁出相关页面和 API。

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
- `authors`
- `tags`
- `has_materials`
- `content_excerpt`
- `external_links`
- `image_candidates`

候选统计字段：

- `source_distribution`
- `source_name_distribution`
- `event_status_distribution`
- `category_distribution`

评审状态：

- `review_decisions.json` 存储人工决策列表，包含 `selection_generation_id`。
- `selected.json` 存储人工确认进入整合的信息集合。
- 多文件一致性协议继续依赖 `selection_generation_id` 防止快照过期。

信息整合状态（当前）：

- `synthesis_pack.json` 是主交付物。
- `topic_index.json` 存储主题聚合与 item 映射。
- `evidence_index.json` 存储事实、来源 item、URL 和摘录的对应关系。
- 信息包生成状态可以进入 `synthesis_state` 或独立轻量状态文件；不要复用 `production_state.json` 作为权威状态。

音频状态（兼容）：

- 输入基于 `script_parts.json`。
- `audio_manifest.json` 记录分段状态和 `script_parts_hash`。
- 输入变更时不复用旧音频。

PPT 状态（兼容）：

- `newsFromAI` 只负责历史内容、项目包和状态检查。
- `ppt-master` 负责 SVG、后处理和 `pptx`。
- 当前状态会区分 `ready_for_generation`、`svg_ready`、`pptx_ready`、`stale_pptx`、`stale_svg`。

## 当前推荐工作流

1. `news-ai serve --date YYYY-MM-DD`
2. 在根工作台执行 `collect -> curate -> localize/understand`
3. 浏览候选池，按来源、主题、标签和兴趣筛选信息。
4. 对每条信息做决策：`加入整合` / `不相关` / `稍后看` / `标记重点`。
5. 保存选择到 `selected.json`。
6. 生成信息整合包：`synthesis_pack.json`、`topic_index.json`、`evidence_index.json`。
7. 根据需要，把信息整合包交给独立下游项目生成文章、PPT、播客、视频或知识库条目。
8. 如需沿用旧流程，可进入 `/production` 或相关输出适配器。

## v0.14.8 API 路由架构

采用路由表分发系统，支持 EXACT 和 PREFIX 两种匹配模式：

```text
POST /api/settings/preferences    -> settings.py (部分更新合并)
GET  /api/settings/config         -> settings.py (安全配置快照)
POST /api/settings/config         -> settings.py (白名单写入)
POST /api/settings/capabilities/test -> settings.py (连接测试)
GET  /api/status                  -> status.py
GET  /api/capabilities            -> status.py (PluginRegistry 优先)
GET  /api/selection/candidates    -> selection.py (SelectionService)
GET  /api/selection/decisions     -> selection.py
POST /api/selection/decision      -> selection.py
POST /api/selection/publish       -> selection.py
POST /api/selection/migrate       -> selection.py
POST /api/run-pipeline            -> pipeline.py (指向 handlers)
POST /api/run-step                -> pipeline.py (指向 handlers)
POST /api/render-output           -> pipeline.py (指向 handlers)
POST /api/render-audio            -> audio.py (指向 handlers)
GET  /api/production/state        -> production.py (指向 handlers)
...  /api/production/*            -> production.py (14 个端点)
...  /api/ppt-*                   -> ppt_project.py (10 个端点)
```

未显式注册的路由回退到 handlers.py 的兼容分支。

## 当前主线 API

```text
GET  /api/sources/status          -> sources.py
GET  /api/synthesis/state         -> synthesis.py
POST /api/synthesis/build         -> synthesis.py
GET  /api/synthesis/pack          -> synthesis.py
POST /api/synthesis/topic-note    -> synthesis.py
```

## v0.16 演示策划 API

```text
GET  /api/presentation/state      -> presentation.py (当前 pack + 状态)
POST /api/presentation/plan       -> presentation.py (基于 synthesis 生成新 draft)
GET  /api/presentation/pack       -> presentation.py (获取完整 pack)
PUT  /api/presentation/pack       -> presentation.py (保存 draft，含 expected_revision)
POST /api/presentation/validate   -> presentation.py (运行全量校验)
POST /api/presentation/finalize   -> presentation.py (定稿，含 revision 保护)
```

API 模块仍只负责 HTTP 输入校验、调用 service 和输出稳定 JSON；来源校验、整合规则、证据链构造和状态落盘应进入 service。

## 关键设计决策

- `newsFromAI` 的核心产品边界是信息材料生产，不是内容成品生产。
- 配置态和运行态分离：人工配置留在 `config.yaml`，自动状态进入数据目录或轻量状态文件。
- 候选 schema 稳定优先，下游逻辑尽量依赖 schema 而不是上游临时细节。
- 素材增强优先利用 RSS feed 已有字段，不默认抓全文网页。
- 工作台所有写操作共享同一把写任务锁，避免文件竞争。
- 自动流程允许部分完成，使用明确状态表达 `partial`、`failed`、`stale_*` 等情况。
- 信息整合包必须尽量保留证据链，避免只产出不可追溯的摘要。
- `selected.json` 继续作为人工确认集合，但产品语义调整为“进入信息整合”。
- `synthesis_pack.json` 不应依赖 `production_state.json` 作为权威状态。
- PPT 采用双仓协作，不在 `newsFromAI` 中重写 `ppt-master` 能力。
- v0.14 根工作台与制作页职责拆分继续保留，当前制作页定位为输出适配器。
- v0.14 `ppt_outline_status` 以 `production_state.json` 为唯一权威源，仅对旧输出流程有效。
- v0.14 阶段式三栏布局：全局状态 → 阶段导航 → 左侧对象列表 → 中间内容 → 右侧动作。
- v0.14.7 选题决策使用 SelectionService，候选池快照校验确保决策不过期。
- v0.14.7 兴趣匹配基于标签权重评分（0-10），blocked_tags 自动扣 5 分。
- v0.14.7 配置文件写入采用白名单（CONFIG_LOCAL_WHITELIST），防止非法 key 污染 config.local.yaml。
- v0.14.7 `config.local.yaml` 优先级高于 `config.yaml`：`config.yaml` → `config.local.yaml` → `user_preferences.json`。
- v0.14.7 静态文件服务采用 MIME 白名单，路径遍历通过 `Path.resolve()` + 前缀检查防御。
- v0.14.8 偏好 API 采用部分更新合并策略：只提交变更的 section，未出现的 section 保留原值。
- v0.14.8 稿件参数采用五级优先级链：请求值 → 条目上次值（仅重新生成） → 用户默认值 → 项目默认值 → 兼容默认值（200 / daily_briefing）。该链路属于输出适配器兼容能力。
- v0.14.8 路由采用注册表分发系统（EXACT + PREFIX 匹配），不再依赖 if/elif 链。
- v0.14.8 PluginRegistry 注册 5 个内置能力（llm/tts/agent/ppt_export/interest），统一 `describe/check` 接口。
- v0.14.8 配置快照不返回 API Key、绝对路径或命令路径，保证 Web 响应安全。
- v0.14.8 生产页 JS 拆分为 4 个 ES module（state/api/render/entry），采用事件委托替换内联 onclick。

## 当前已知风险

- `synthesis_pack.json`、`topic_index.json`、`evidence_index.json` 已实现并可通过 `SynthesisService` 和合成 API 生成。
- 首页文案和按钮已调整为”信息获取与整合”主线语义，旧制作入口弱化为可选出口。
- 设置页已重组为：新闻来源、兴趣偏好、大模型、信息整合、输出适配器、高级环境。
- `/production`、PPT、音频能力仍可用，但如果继续放在默认入口，会干扰“信息获取与整合”的产品定位。
- `v0.9.1` 真实链路尚未完全验收。
- `ppt-master` 路径历史上出现过尾随空格目录，路径规范化需要谨慎处理。
- README 与协作文档必须始终同步当前版本状态，避免入口信息滞后。
- v0.14.8 `handlers.py` 仍承担部分业务逻辑；路由表分发已投产，但部分 `api/*` 模块仍指向 handlers 方法。完整迁移到独立模块属于后续优化。
- v0.14.8 生产页 JS 已升级为 ES module + 事件委托，移除所有内联 onclick。仍保留的 `window._transTabData` 模式后续可通过 Reactivity 或 Store 模式替代。
- v0.14.8 的浏览器真实验收未自动化，仍需手动验证 hash 导航、任务轮询恢复和阶段切换。
- v0.16 Presentation Intent Pack 的 UI 校验和定稿仅通过 API 测试覆盖，浏览器端交互未自动化。
- v0.16 后续需要 LLM 规划器接入（当前为规则保底），以及输出端（PPT／Markdown deck）消费 presentation_pack.json。
