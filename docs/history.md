# 版本历史与踩坑

本文档按版本记录做过什么、为什么这么做、踩过哪些坑、还剩什么问题。旧的阶段性计划、进度和修复文档已吸收到这里。

当前主线已完成 v0.24 的 Synthesis/Presentation 内容质量核心闭环。采集、整理和本地化层的结构化增强仍待后续迭代；v0.23 的信息整合预览页与 v0.22 的完整 Materials Bundle 继续作为稳定基础能力。

## v0.24 内容质量核心闭环（核心链路已完成）

- SynthesisService 直接生成事件级新闻主线，`synthesis_pack.json`、`topic_index.json` 和 `evidence_index.json` 从同一 Pack 派生。
- `synthesis_pack.v1` 以兼容可选字段补充主线实体、事件类型、意义、影响对象、风险、机会、观察项、跨主线判断和建议。
- PresentationService 使用内容密度规划器作为规则主路径，保留用户 intent 配置、LLM 增强与 trace 契约。
- validate 保持只读；finalize 和 Markdown export 组合执行结构、语义和编辑质量门禁，warning 不作为阻断错误。
- 编辑门禁覆盖重复标题、重复正文、占位文案、无证据 claim 和主线缺失提示。
- 回归测试覆盖黄金样本、非黄金样本、同实体不同事件、短中文重复句、schema round-trip、三件套一致性和服务生命周期。
- 延期项：采集来源诊断的流程展示、整理层近重复关系、本地化事实结构和筛选前质量提示尚未接入主流程。
- 计划文档：`docs/2026-07-01-v0.24-end-to-end-editorial-quality-loop-plan.md`。

## v0.23 信息整合预览独立页与工作台收口（已完成 ✅）

- 目标：将信息整合包从工作台右侧附属预览迁移为独立 `/synthesis` 页面，让根工作台专注筛选、保存选择和生成整合包。
- 已批准范围：
  - 在筛选面板顶部增加整合预览入口。
  - 删除重复的信息详情和内嵌整合预览面板，工作台由三栏调整为两栏。
  - 信息整合包生成成功后自动跳转独立预览页；失败或超时不跳转。
  - 保持 Synthesis API、文件名、schema 和候选详情字段不变。
- 状态：已完成，可作为当前已交付能力使用。
- 计划文档：`docs/2026-07-01-v0.23-synthesis-preview-page-plan.md`。
- 已完成：
  - 根工作台由三栏收口为筛选面板 + 候选池两栏布局。
  - 在筛选面板顶部加入整合预览入口，直达 `/synthesis`。
  - 删除了重复的信息详情和内嵌整合预览区域。
  - 新增只读 `/synthesis` 页面，展示整合摘要、主题、关键事实、来源、未解问题和推荐用途。
  - 信息整合包生成成功后自动跳转独立预览页。
  - 新增对应后端契约测试与浏览器 smoke 测试。
- 遗留风险：
  - 真实浏览器回归目前只有轻量烟雾级覆盖，慢测已按仓库当前策略收缩。

## v0.22 后续修复：状态 API 契约统一（已完成 ✅）

- 背景：根工作台候选池不显示，但 `candidate.json` 和 `localized_candidate.json` 已存在；日志只有 `/api/status` 请求，没有 `/api/selection/candidates` 请求。
- 根因：新 `/api/status` 路由把 `artifacts` 输出成 `has_curate`、`has_localized` 等阶段字段，前端仍读取 `candidate_json`、`localized_candidate_json` 等文件字段，导致页面误判候选产物不存在。
- 修复：
  - `/api/status` 统一为 `{date, task, artifacts, stages}`。
  - `artifacts` 只使用产物文件名字段，`stages` 只表达阶段状态。
  - 前端工作台和冻结的 `/production` 轮询统一读取 `data.task` 与 `data.artifacts`。
  - 根工作台初始化时主动请求 `/api/selection/candidates`，候选池显示不再完全依赖 `/api/status.artifacts` 触发。
  - 契约测试明确拒绝 `has_collect`、`has_curate` 等旧混合字段回流。
  - 新增浏览器回归：即使 `/api/status.artifacts` 返回旧形状，只要候选接口有数据，信息候选池仍显示。

## v0.22 完整材料包与下游验收闭环（已完成后端/CLI ✅）

- 目标：把 `newsFromAI` 从“结构化材料可校验”推进到“完整材料包可复现、可交接、可被下游项目消费验证”。
- 已完成：
  - 新增 `materials_bundle.v1`，在 `materials_manifest.v1` 之上形成可复现材料包入口。
  - 新增 `news-ai materials bundle --date YYYY-MM-DD [--revision N] [--json]`。
  - 新增 `news-ai materials bundle validate --date YYYY-MM-DD [--revision N] [--json]`。
  - 新增 `docs/examples/materials_bundle_consumer.py`，证明独立项目可读取 Bundle/Handoff 核心契约。
  - 新增 `tests/test_v022_materials_bundle.py`，覆盖导出成功、只读 validate、缺文件、坏 JSON、Manifest/Handoff 失败、revision mismatch、绝对路径泄漏、sha256/size 变化、可选资源 warning、失败不留半套产物、旧文件恢复、下游 fixture 和 CLI JSON/返回码。
- 关键边界：
  - 不恢复 `/production` 为新功能主入口。
  - 不在本仓库重写 PPTX、视频、文章或 Newsletter 成品生成器。
  - 不把网页全文或图片二进制直接塞进 Manifest/Bundle JSON。
- 关键决策：
  - Bundle 复用 `presentation_pack_state.json.revision`，不新增第二套 revision 权威。
  - Bundle JSON 只记录相对路径、hash、size、entrypoints、resources、summary、readiness 和 validation。
  - `validate` 只读；`bundle` 导出失败时不保留本轮半套产物，覆盖失败时保留旧产物。
  - 绝对路径泄漏同时覆盖 POSIX 路径、`file://` URI 和 Windows 盘符路径；普通远程 URL 不阻断。
- 遗留风险：
  - `/presentation` Materials Bundle readiness 展示、导出 API/UI 与 Playwright 浏览器验收尚未接入。
  - `resource_snapshots.r{revision}.json` 和 `remote_resources.r{revision}.json` 当前是可选索引，缺失只产生 warning。
- 计划文档：`docs/2026-06-30-v0.22-materials-bundle-downstream-acceptance-plan.md`。

## v0.21 原材料包 Manifest 与完整性校验（已完成 ✅）

- 目标：把现有结构化材料链路整理成可校验、可审计、可下游消费的 Raw Materials Manifest。
- 已完成：
  - 新增 `materials_manifest.v1`，覆盖 `data/YYYY-MM-DD/` 与 `output/YYYY-MM-DD/` 下的主线材料文件。
  - 新增 `news-ai materials export --date YYYY-MM-DD [--revision N]` 和 `news-ai materials validate --date YYYY-MM-DD [--revision N] [--json]`。
  - Manifest 只保存相对路径、文件存在性、大小、sha256、关键统计和 readiness，不内联复制完整 JSON 内容。
  - 复用 `presentation_pack_state.json.revision` 作为 revision 来源，不新增独立 materials revision。
  - `validate` 保持只读；`export` 仅在完整校验通过后写入同 revision JSON 与 Markdown 摘要。
- 关键决策：
  - v0.21 的“完整原材料”定义为完整结构化生产材料，不包含网页全文、图片二进制或远程资源快照。
  - `materials_manifest.v1` 是审计与移交入口；`presentation_handoff.v1` 继续是演示下游消费入口。
  - 本版本不新增 Web API，不扩展 `/production`。
  - 导出前必须先校验完整组合；任何必需主线文件缺失、revision 不一致、JSON 无法解析、绝对路径泄漏都阻断导出。
- 验收记录：
  - 新增测试覆盖 manifest 导出、校验、sha256/size、缺文件、坏 JSON、revision 不一致、绝对路径泄漏和 CLI 返回码。
  - 已执行 `git diff --check`、`ruff check src tests`、`mypy src`、`pytest -q`、`npm test`。

## v0.20 Handoff 消费契约与 CI 验收闭环（已完成 ✅）

- 目标：把 v0.19 已经能导出的 Handoff Bundle，推进为下游项目可以稳定读取、校验和自动验收的消费契约。
- 已完成：
  - 新增只读 Handoff 消费校验模块，验证 `presentation_handoff.v1` 的必需字段、revision companion 文件、相对路径约束和证据引用 warning。
  - 新增 `news-ai handoff validate --date YYYY-MM-DD [--revision N] [--json]`，供人工、本机和下游 CI 使用。
  - 新增 `docs/examples/presentation_handoff.v1.example.json` 作为稳定消费者示例。
  - 在 CI 中补齐 Node、`npm ci`、Playwright browser runtime 和 `npm test`。
- 关键决策：
  - v0.20 不升级 handoff 版本，只冻结 `presentation_handoff.v1` 的消费校验面。
  - 校验器只读，不生成、不修复、不修改任何 handoff 产物。
  - 未知 evidence ref 作为 warning，不阻断下游消费；结构错误、revision 不一致、绝对路径泄漏和 companion 文件缺失作为 error。
  - `/production` 继续作为冻结兼容入口，不承载 v0.20 新能力。
- 验收记录：
  - 已执行 `git diff --check`、`ruff check src tests`、`mypy src`、`pytest -q`、`npm test`。
  - 已以单提交合并到 `main`。
- 遗留风险：
  - Handoff 可以被校验和消费，但还缺一层覆盖 `data/` 与 `output/` 全链路结构化材料的 Manifest；该问题进入 v0.21。

## v0.19 通用 Handoff Bundle 与浏览器验收闭环（已完成 ✅）

- 目标：把 `/presentation` 从“可审阅中间产物”推进到“可稳定交接给下游项目”的通用 Handoff Bundle。
- 已完成：
  - 新增 `PresentationHandoffService`，从 ready presentation pack、revisioned Markdown Deck、asset manifest、accepted assets、topic/evidence 引用生成 handoff JSON 与 Markdown。
  - 新增 `POST /api/presentation/export/handoff`，使用 `expected_revision` 做乐观锁保护。
  - `DatePaths` 增加 `presentation_handoff.r{revision}.json` 与 `presentation_handoff.r{revision}.md` 路径。
  - `/presentation` 增加 Handoff 导出按钮、stale 禁用规则和成功文件名反馈。
  - 新增 handoff 服务/API 单元测试、前端契约测试和 Playwright 浏览器验收规格。
  - `playwright.config.ts` 现在收录整个 `tests` 目录，v0.19 浏览器 spec 会实际进入 `npm test`。
  - handoff 导出在失败时会恢复或清理本轮文件，避免留下半套交付物。
  - README 与文档索引在 v0.19 期间曾切到 v0.19 当前计划。
- 关键决策：
  - JSON 是权威结构契约；Markdown handoff 只面向人工审阅。
  - Handoff 只聚合 accepted assets 和证据引用，不复制全文素材库，不绑定 PPT/文章/视频等具体输出形态。
  - 新写入只使用 revisioned 文件名；固定名只允许作为历史兼容 fallback。
  - `/production` 继续作为冻结兼容入口，不承载 v0.19 新能力。
- 验收记录：
  - 已执行 `git diff --check`、`ruff check src tests`、`mypy src`、`pytest -q`，并以单提交合并到 `main`。
  - `npm test` 在当前本机环境缺少 Playwright 可执行文件，属于环境能力缺口；v0.20 将把 browser runtime 安装和 `npm test` 纳入 CI 收口。
- 遗留风险：
  - Handoff 已能导出，但下游消费方仍缺少稳定 validator、fixture 和 CLI 验证入口；该问题进入 v0.20。
  - `/presentation` 浏览器流程仍需要在具备 Playwright runtime 的 CI 或本机环境中持续执行。

## v0.18 Presentation Asset Layer、浏览器验收与 `/production` 冻结（已完成 ✅）

- 目标：在 `/presentation` 上补资产清单与 asset manifest 的审阅层，并将旧 `/production` 冻结为兼容入口。
- 已完成：
  - `PresentationAssetLayer` 接入 `/presentation`，支持资产规划、审核保存与 manifest 导出。
  - `/presentation` 恢复 intent、narrative、block 编辑闭环，并保留 Markdown Deck 导出。
  - `/production` 保留为旧输出适配器兼容页，显示冻结提示但不再承载新产品主线。
  - 新增前端契约测试与 Playwright 配置，用于浏览器验收入口。
- 验收记录：
  - `ruff check src tests`、`mypy src` 与 `pytest -q` 已通过。
  - 浏览器验收需要可用的 Playwright 运行时；若本地环境缺少 `playwright` 可执行文件，这属于环境能力缺口，不是代码实现错误。
- 关键决策：
  - `/production` 不在本轮彻底移除，只做冻结隐藏。
  - `/presentation` 继续作为主线审阅入口，资产层是增量能力，不取代已有编辑闭环。
- 遗留问题：
  - 浏览器真实验收仍应在具备 Playwright 运行时的环境里执行。

## v0.17 Presentation Quality Loop 与 Markdown Deck（已落地 ✅）

- 目标：把 v0.16 的 Presentation Intent Pack 从“可生成、可编辑、可定稿”推进到“可由 LLM 优化、可规则回退、可导出中间 Markdown Deck、可作为下一迭代基线”。
- 已完成：
  - `features/presentation/service.py` 接入 LLM enhancement 路径，并保留规则规划器作为 fallback。
  - LLM 输出会被结构校验、字段约束和 ID/证据引用恢复逻辑限制，避免模型改写权威字段。
  - `PresentationConfig.planner_mode` 支持 `auto` / `rule`，可选择自动 LLM+规则回退或强制规则路径。
  - `export_markdown_deck()` 生成 Marp-compatible Markdown Deck。
  - `POST /api/presentation/export/markdown` 支持 ready 状态导出，受 expected_revision 和 stale synthesis 保护。
  - Markdown Deck 导出响应只返回 `file_name`、`pack_id`、`revision`、`markdown`，不得暴露绝对路径。
  - 新导出文件命名契约冻结为 `output/YYYY-MM-DD/presentation_deck.r{revision}.md`。
- 关键决策：
  - v0.17 不做 PPTX Builder，不引入资产素材层，不把 Markdown Deck 等同于最终 PPT。
  - Presentation Pack 仍是 synthesis 与下游输出之间的可审查中间层。
  - LLM planner 只能增强表达和叙事，不能改变 pack/schema/state 的权威字段。
  - Markdown Deck 是可审核、可交接、可后续消费的中间导出产物。
- 遗留风险：
  - LLM 真实调用受 API key、网络、模型响应格式和限流影响，应继续以规则 fallback 保底。

## v0.16 Presentation Intent Pack（已落地 ✅）

- 目标：在 synthesis 主线之上新增一层可审核、可编辑、可定稿的演示策划包，把信息整合结果转换为可人工干预的内容策划结构。
- 已完成：
  - `features/presentation/schema.py` 定义 PresentationPack、PresentationPackState、Slide、ContentBlock、Intent、Narrative、ValidationResult 等数据模型。
  - `features/presentation/service.py` 实现 plan/get_state/get_pack/save_pack/validate/finalize/check_stale。
  - `serve/api/presentation.py` 提供 state/plan/pack/validate/finalize 等 API。
  - `serve/templates/presentation.html` 提供独立 `/presentation` 页面。
  - `tests/test_v016_presentation.py` 覆盖校验、规划、状态生命周期、revision 冲突、stale 检测、API 错误码和状态转换。
- 关键决策：
  - Presentation Intent Pack 不是 PPTX，不绑定具体输出形态。
  - 校验分两层：结构失败阻断保存，语义失败阻断定稿。
  - 规则保底规划器确保 LLM 不可用时仍有最小可用产出。
  - Revision 版本号作为乐观锁保护协作编辑。
  - State 与 Pack 分离写入，通过 revision 同步。
- 遗留问题：
  - v0.16 初始版本尚未接入 LLM 规划器和 Markdown Deck；已在 v0.17 中补齐。
  - Web UI 的浏览器端交互未自动化测试。

## v0.15 信息获取与整合主线（已落地 ✅）

- 目标：把项目主线从“播报稿 / 音频 / PPT 制作闭环”收敛为“信息获取、人工评审、信息整合”工作台。
- 已完成：
  - 根工作台默认围绕采集、整理、本地化、筛选和信息整合展开。
  - `features/synthesis/` 已落地 schema、service、API 与测试，能够从人工筛选结果生成 `synthesis_pack.json`、`topic_index.json`、`evidence_index.json`。
  - 旧 `/production`、播报稿、音频、PPT 大纲与导出能力保留为兼容输出适配器，不再作为首页主流程完成标准。
- 关键决策：
  - `synthesis` 成为主线交付物，旧制作链路降级为兼容出口。
  - 新主线不复用 `production_state.json` 作为状态权威。
  - 输出形态先从主线中解耦，再决定是否在下游继续生成脚本、音频或 PPT。
- 遗留问题：
  - synthesis 之后需要一层“可审核、可定稿”的内容策划结构；已由 v0.16/v0.17 的 Presentation 层补齐。

## v0.14 系列 产品工作台与 PPT 大纲（已实施 ✅）

- 目标：产品化工作台、设置页、制作页和 PPT 大纲相关能力。
- 已完成：选题决策、兴趣匹配、设置偏好、配置快照、能力注册、路由注册表、制作页阶段式布局、PPT 大纲、图片提示词、风格文件和兼容输出链路。
- 关键决策：根工作台与制作页职责拆分，`/production` 定位为输出适配器。
- 遗留问题：`handlers.py` 仍承担部分业务逻辑；完整迁移到独立 `api/*` 模块属于后续优化。

## v0.13 生产制作编排（已实施 ✅）

- 目标：把选择新闻之后的制作过程编排成完整工作流：翻译、生成单条播报稿、确认、聚合总稿。
- 已完成：production 状态模型、翻译、稿件生成、stale 检测、生产 API 和回归测试。
- 关键决策：制作状态以 `production_state.json` 为权威状态源，`selected.json` 只作内容来源。
- 踩坑与修复：批量加入双源分裂、总稿缺失新闻仍标记 ready、reconcile 只比较 ID、hash 不一致等问题已修复。
- 遗留问题：仍缺少部分真实素材读取和批量失败路径的端到端回归。

## v0.12 基础契约加固（已实施 ✅）

- 目标：收紧 `raw -> candidate -> selected -> news_context -> task_state -> API` 的结构约定，减少字段漂移和类型错配。
- 已完成：RawItem/CandidateItem/SelectedFile/TaskState/API response 等契约校验增强。
- 关键决策：采用显式 schema/validate 思路，但继续沿用 dataclass 体系，不引入额外大依赖。

## v0.11 制作详情页与进度可视化（已实施 ✅）

- 目标：把选择新闻之后的制作过程做成独立页面，集中展示详情、素材、时间线和制作进度。
- 已完成：`/production` 页面、`/api/production-detail` 聚合、素材弹窗、任务进度轮询。
- 踩坑与修复：selected/news_context/任务状态分散，需要后端聚合；idle 阶段轮询不能完全停掉。

## v0.10 PPT 素材增强（已实施 ✅）

- 目标：让最终 PPT 生成阶段利用 feed 中已有作者、标签、事实片段和视觉线索。
- 已完成：采集→候选→PPT 上下文的素材增强链路。
- 关键决策：只改现有数据结构，不新增并行文件；图片候选不作为成功条件。

## v0.9 / v0.9.1 PPT 工作台与真实链路收口（已实施，真实验收仍有风险）

- 目标：把 PPT 制作流程并入工作台，允许网页端触发 Claude Code CLI 和后处理命令。
- 已完成：Agent Runner、命令执行器、日志面板、状态轮询、后处理流水线、陈旧产物检测。
- 关键决策：只开放白名单动作，不执行任意 shell；Agent 与后处理共享长任务锁。
- 踩坑与修复：Claude CLI `--verbose` 缺失、权限误判、`ppt-master` 路径尾随空格等问题已修复。
- 遗留问题：真实工作台端到端导出 PPTX 仍需谨慎验收。

## v0.3~v0.8 早期能力摘要

- v0.3：本地化层，引入 `display_title`、`display_summary`、`translation_status` 和翻译失败逐条降级。
- v0.4：本地 Web 工作台，确立工作台作为默认人工入口，写操作共用任务锁。
- v0.5/v0.5.1：候选池质量提升、去重、评分、来源验证和统计分布。
- v0.6：音频播报闭环，基于 `script_parts.json` 生成分段音频和 `audio_manifest.json`。
- v0.7：PPT 项目包导出，采用 `newsFromAI` 与 `ppt-master` 双仓分工。
- v0.8：PPTX 半自动交接，生成 handoff 和 ppt-master 交接材料。
