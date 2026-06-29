# 版本历史与踩坑

本文档按版本记录做过什么、为什么这么做、踩过哪些坑、还剩什么问题。旧的阶段性计划、进度和修复文档已吸收到这里。

当前已完成版本已进入 v0.16 Presentation Intent Pack。

## v0.16 Presentation Intent Pack（已落地 ✅）

- 目标：在 synthesis 主线之上新增一层可审核、可编辑、可定稿的演示策划包（Presentation Intent Pack），把信息整合结果转换为可人工干预的内容策划结构。
- 已完成：
  - `features/presentation/schema.py`：定义了 PresentationPack、PresentationPackState、Slide、ContentBlock、Intent、Narrative、ValidationResult 等完整数据模型，以及 7 种 slide 类型（cover/agenda/overview/insight/impact/recommendation/appendix）和 4 种 content block 类型（claim/evidence/summary/question）。
  - `features/presentation/service.py`：实现了 PresentationService（plan/get_state/get_pack/save_pack/validate/finalize/check_stale）、两层校验器（结构校验阻断保存、语义校验阻断定稿）、规则保底规划器（6 种默认页 + N 个 insight 页）、revision 冲突保护和 synthesis_generation_id 过期检测。
  - `serve/api/presentation.py`：6 个 API 端点（GET state / POST plan / GET pack / PUT pack / POST validate / POST finalize），写锁保护 POST/PUT。
  - `serve/templates/presentation.html`：完整 Web UI，包含状态面板、slide 编辑器、intent/narrative 切换、校验结果展示、stale 横幅。
  - `serve/router.py` / `serve/handlers.py` / `serve/server.py`：路由注册、PUT 支持。
  - `tests/test_v016_presentation.py`：69 个测试，覆盖校验、规划、状态生命周期、revision 冲突、stale 检测、API 错误码和状态转换。
- 关键决策：
  - Presentation Intent Pack 不是 PPTX，不绑定任何具体输出形态；它是 synthesis 和具体输出（PPT / Markdown deck / 播报稿）之间的中间层。
  - 校验分两层：结构失败阻断保存，语义失败阻断定稿。
  - 规则保底规划器确保 LLM 不可用时仍有最小可用产出。
  - Revision 版本号作为乐观锁保护协作编辑。
  - State 与 Pack 分离写入（两个文件），通过 revision 同步。
  - Web UI 放在独立页面 `/presentation`，不占用根工作台。
- 遗留问题：
  - 当前规划器只有规则保底模式，LLM 规划器尚未接入。
  - Web UI 的浏览器端交互未自动化测试。
  - 输出端（PPT 项目包、Markdown deck）尚未消费 presentation_pack.json。

## v0.15 信息获取与整合主线（已落地 ✅）

- 目标：把项目主线从“播报稿 / 音频 / PPT 制作闭环”收敛为“信息获取、人工评审、信息整合”工作台。
- 已完成：
  - 根工作台默认围绕采集、整理、本地化、筛选和信息整合展开。
  - `features/synthesis/` 已落地 schema、service、API 与测试，能够从人工筛选结果生成 `synthesis_pack.json`、`topic_index.json`、`evidence_index.json`。
  - 旧 `/production`、播报稿、音频、PPT 大纲与导出能力保留为兼容输出适配器，不再作为首页主流程完成标准。
  - 设置与首页叙事转向“信息获取与整合”，为后续中立的内容策划层留出边界。
- 关键决策：
  - `synthesis` 成为主线交付物，旧制作链路降级为兼容出口。
  - 新主线不复用 `production_state.json` 作为状态权威。
  - 输出形态先从主线中解耦，再决定是否在下游继续生成脚本、音频或 PPT。
- 遗留问题：
  - synthesis 之后还缺一层“可审核、可定稿”的内容策划结构，导致信息整合与最终输出之间仍有断层。
  - 旧 `ppt_outline` 能力存在，但它绑定旧 production 语义，不适合作为新主线的中间层。

与 v0.14.5 起点相关的一次性检查、完成总结和报告型文档已归档为废弃入口，不再作为当前事实源；需要时优先查阅本文件和 `docs/README.md` 的归档区。

## v0.3 本地化层

- 目标：把英文候选条目翻译成适合播报和工作台展示的中文内容。
- 已完成：引入 `display_title`、`display_summary`、`translation_status`，增加翻译缓存和失败回退。
- 关键决策：采用逐条降级而不是整批失败；翻译失败允许回退原文继续下游流程。
- 踩坑与修复：纯翻译成功率不是唯一指标，真正影响体验的是“单条失败是否拖垮整天流程”，因此改成逐条状态管理。
- 遗留问题：翻译质量和语言平衡仍是启发式控制，不是严格语义级优化。

## v0.4 本地工作台

- 目标：把人工操作收敛到本地 Web UI，终端只负责启动服务。
- 已完成：`serve` 命令、工作台页面、候选浏览、保存选择、生成 PPT 和文稿、后台任务状态管理。
- 关键决策：工作台作为唯一人工入口；所有写操作共用写任务锁；任务状态统一走 API 轮询。
- 踩坑与修复：
  - 初期文档分裂成 progress、completion、fix、final-fix、code-review 多份，信息重复严重。
  - 写锁、幂等性、依赖检查和优雅关闭是 v0.4 里真正影响稳定性的核心点。
  - 修复过 `run_step_task` 和 `render_output_task` 的状态/边界问题，才让手动验收真正可用。
- 遗留问题：工作台成为主入口后，README 和协作文档容易滞后，需要持续同步当前状态。

## v0.5 真实日报质量提升

- 目标：让真实日报输出更像可用产品，而不是仅跑通样例。
- 已完成：改进去重、评分、候选池质量与来源筛选逻辑。
- 关键决策：优先提升内容质量边界，而不是继续堆新功能。
- 踩坑与修复：仅靠来源白名单不够，必须同时约束重复内容、时效性和候选池分布。
- 遗留问题：内容质量仍然依赖配置和启发式规则，需要通过样本数据持续调优。

## v0.5.1 内容池稳定

- 目标：让候选池更稳，并让工作台能直接看到来源与分类分布。
- 已完成：增加来源验证命令和候选池统计分布字段。
- 关键决策：诊断信息直接附着到 `candidate.json` 的 `stats` 字段，而不是另建独立诊断文件。
- 踩坑与修复：当候选质量波动时，先补可解释性比继续猜原因更有效。
- 遗留问题：统计解释了“发生了什么”，但不自动修复来源质量问题。

## v0.6 音频播报闭环

- 目标：在 `script_parts.json` 之后生成完整音频播报。
- 已完成：TTS、分段音频、`audio_manifest.json`、合并 `audio.mp3`、工作台播放。
- 关键决策：不做复杂 provider 抽象；使用 `script_parts_hash` 判断输入是否变化；分段失败时允许整体 `partial`。
- 踩坑与修复：
  - 不能只看最终 `audio.mp3` 是否存在，必须保留每段状态和错误。
  - 输入变更后复用旧音频是高风险坑，因此引入 hash 校验。
  - 曾存在一套超长的 agent-oriented `superpowers` 实施稿，但它对日常协作噪声过大，现已压缩到本历史文档。
- 遗留问题：当前只支持单一路径的 TTS 服务，未来若扩多 provider 需要谨慎扩展。

## v0.7 PPT 项目包导出

- 目标：把日报内容导出成 `ppt-master` 可继续处理的项目包。
- 已完成：事件页优先骨架、`sources/`、`analysis/`、`notes/`、`images/`、`design_spec.md`、`spec_lock.md`。
- 关键决策：采用双仓分工，`newsFromAI` 不重写 PPT 生成器；一个选中新闻默认对应一个事件页。
- 踩坑与修复：音频链路和 PPT 页结构不是天然对齐的，因此先把“可交接项目包”做稳定，再谈更深的闭环。
- 遗留问题：事件页与音频逐页对齐、最终视频输出仍在后续版本处理。

## v0.8 PPTX 半自动交接

- 目标：让项目包可以稳定交给 `ppt-master` 继续生成 `pptx`。
- 已完成：`handoff.md`、`ppt_master_prompt.md`、`ppt_master_manifest.json`、`ppt-master status` 检查。
- 关键决策：当前本机真实存在带尾随空格的 `ppt-master ` 目录时，先兼容并显式提示，不强行静默修正。
- 踩坑与修复：路径问题不只是显示问题，还会影响用户复制路径、工作台提示和后续命令参数。
- 遗留问题：自动驱动 `ppt-master` 仍未完成，只有半自动交接闭环。

## v0.9 PPT 工作台与 Claude Runner

- 目标：把 PPT 制作流程并入工作台，允许网页端触发 Claude Code CLI 和后处理命令。
- 已完成：Agent Runner、命令执行器、日志面板、状态轮询、后处理流水线、陈旧产物检测。
- 关键决策：只开放白名单动作；不执行任意 shell；Agent 与后处理共享长任务锁。
- 踩坑与修复：
  - 状态不能只看退出码，必须结合 `svg_output`、`notes`、`svg_final`、`exports/*.pptx`。
  - 重新导出项目包时旧 SVG/PPTX 可能污染状态，因此引入 `project_hash` 与陈旧检测。
- 遗留问题：虽然单元/API 测试通过，但真实链路还需要补丁收口。

## v0.9.1 真实链路收口

- 目标：把 v0.9 从”代码和测试已落地”推进到”真实端到端可用”。
- 已完成：修复全部三项端点问题，全量测试 267 passed, 4 skipped。
- 关键决策：把真实验收作为完成标准，不再以单元测试全绿替代端到端可用。
- 踩坑与修复：
  - **`--verbose` 缺失**：Claude CLI 要求 `-p --verbose --output-format stream-json` 组合，
    缺少 `--verbose` 会直接报错退出。在 `_build_command()` 中添加 `--verbose` 解决。
  - **权限误判**：`_check_permission_issue()` 原关键字列表含宽泛的 `”allow”` 和 `”permission”`，
    会被日志头的 `--permission-mode`（含 “permission”）以及正文中的 `allowedTools`、
    `allowlist` 等触发误报。修复方式：① 跳过 `#` 开头的日志头行；② 移除宽泛词，仅保留
    `permission denied`、`blocked by permission`、`requires permission` 等多词短语。
  - **路径尾随空格**：`resolve_ppt_master_root()` 的 rstrip 修复需要覆盖两点：
    ① config 分支的前置 `exists()` 探测要先 rstrip 再判定，否则带尾随空格的配置永远不会
    匹配到真实的干净目录；② config 已由之前的 `”/path/ppt-master “` 修正为 `”/path/ppt-master”`。
  - 新增 12 项测试覆盖以上三种修复（`TestBuildCommand`、`TestCheckPermissionIssue`、
    `TestResolvePptMasterRoot`）。
- 遗留问题：真实工作台验收（`news-ai serve --date YYYY-MM-DD` 端到端导出 PPTX）尚未执行。

## v0.10 PPT 素材增强

- 目标：让最终 PPT 生成阶段能利用 feed 中已有的作者、标签、事实片段和视觉线索，而不是只依赖标题和摘要。
- 已完成：采集→候选→PPT 上下文的完整素材增强链路（292 项测试通过）。
- 关键决策：
  - 只改现有数据结构，不新增并行文件；统一增强 `analysis/news_context.json`。
  - `tags/authors` 是主要增量，优先提取。
  - `content_text` 降为”有则保留”（比 summary 长度 ≥1.5x 才保留）。
  - 图片候选不强制，但覆盖 `media_content`、`media_thumbnail`、图片 enclosures、图片 MIME links 四种来源。
  - `external_links` 只保留合法 `http(s)` 链接，按 `rel` 过滤掉 `self/hub/alternate` 等 feed 内部链接。
  - 候选池只带轻量摘要（`content_excerpt` 最长 150 字），不放大段全文。
- 踩坑与修复：
  - `_extract_content_text` 中 `c.get(“value”, “”).strip()` 在 value=None 时崩溃 → 改为 `(c.get(“value”) or “”).strip()`。
  - `build_rule_enriched_context` 的 `entities` 用 `set` 去重导致顺序不确定 → 改用列表推导（`[source] + [a for a in authors if a != source]`），同时去掉死分支。
  - `external_links` 的 URL 规范化检查大小写敏感且会破坏协议相对 URL → 改为只保留 `http://` 和 `https://` 开头链接。
  - `image_candidates` 在常见 RSS 中长期为空 → 补上 `media_thumbnail` 和图片 type links。
  - 新字段通过三轮 code review 闭环（data gap、质量门禁、URL 规范化、图片覆盖）。
- 新增 7 个接口字段（RawItem: tags/authors/content_text/external_links/image_candidates；CandidateItem: 同 + has_materials/content_excerpt；NewsContextItem: 同 + content_excerpt/external_links/image_candidates），均向后兼容。
- 遗留问题：真实 RSS 源若再出现更非常规的字段形态，部分素材仍可能抓不到。不阻塞当前版本。

## v0.11 制作详情页与进度可视化（已实施 ✅）

- 目标：把”选择新闻”之后的制作过程做成独立页面，集中展示新闻详情、素材、时间线和制作进度。
- 状态：已实施。305 项测试通过，ruff 零告警。
- 新增文件：
  - `production.html` - 独立制作详情页页面，包含产物状态网格、流程时间线、新闻列表、素材弹窗、任务进度轮询。
  - `test_task_state_partial.py` - 进度字段单元测试。
- 关键决策：
  - 新增 `/production` 作为制作详情页。
  - 新增 `/api/production-detail` 聚合详情数据。
  - `TaskState` 增加进度字段（`progress_percent`、`current_step_index`、`total_steps`、`step_label`），但 Agent / ppt-master 进度仍保持独立展示。
  - 素材优先读 `analysis/news_context.json`，缺失时回退 `selected.items`。
  - `news_context.json` 的 `NewsContextItem` 使用 `item_id` 作主键，handler 按该键匹配后合并 selected item 的展示字段（`title`/`source_name`/`url`）和 news_context 的增强字段（`tags`/`authors`/`content_excerpt`）。
- 踩坑与修复：
  - `selected.json`、`news_context.json`、PPT 项目包和各类任务状态分散在不同层，详情页需要聚合而不是让前端自己拼文件。
  - 普通流程和 Agent 流程的进度粒度不同，不能强行合并成一个总进度条。
  - `news_context.json` 的 `NewsContextItem.item_id` 键与 handler 中 `ctx_item.get(“id”)` 不匹配，导致素材映射永远为空（修正在 handler 改为 `get(“item_id”)`）。
  - 详情页进度轮询在 idle 时完全停掉，页面先打开后任务启动无法捕捉进度（修正为 idle 阶段 5s 慢速心跳）。
- 素材弹窗的 href 嵌入原始 URL，无 scheme 白名单，加入 `safeUrl()` 函数放行仅 `http:`/`https:`，同时增加 `rel=”noopener noreferrer”`。

## v0.12 基础契约加固（已实施 ✅）

- 目标：收紧 `raw -> candidate -> selected -> news_context -> task_state -> API` 的结构约定，减少字段漂移和类型错配。
- 已完成：494 项测试通过，ruff 零告警，mypy 通过。
- 关键决策：采用显式 schema / validate 思路，但继续沿用 dataclass 体系，不引入 `pydantic` / `jsonschema`。
- 具体成果：
  - `RawItem` 增加 `validate()` classmethod，作为采集入口校验。
  - `CandidateItem.from_dict`、`SelectedFile.from_dict` 增加类型检查和有限标准化。
  - `selected.json` 保持旧格式兼容，不拒绝历史文件。
  - API 返回结构校验走独立 helper（`api_validation.py`），不把验证逻辑散在各个 handler 里。
  - `TaskState` 增加进度字段（`progress_percent`、`current_step_index`、`total_steps`、`step_label`）。
  - `CandidateFile.from_dict` 深度校验嵌套的 items 类型。
- 踩坑与修复：`api_validation.py` 中 `check_status_response` 和 `check_production_detail_response` 需要随 API 变化同步更新；部分模型 from_dict 的 `int()` 强转会把 None 变成 0 而无法检测缺失值，改成 `_ensure_positive_int` 后能正确拦截。

## v0.13 生产制作编排（已实施 ✅）

- 目标：把"选择新闻"之后的制作过程编排成完整的制作工作流：翻译、生成单条播报稿、确认、聚合总稿。
- 状态：已实施。494 项测试通过，ruff 零告警，mypy 通过。7 项 P1/P2 缺陷在代码审查中修复。
- 新增文件：
  - `production/state.py` — `production_state.json` 的读写与操作（initialize/reconcile/add_items/disable/restore/reorder/confirm）
  - `production/models.py` — `ProductionState`, `TranslationItem`, `EventScript` 数据模型及严格类型校验
  - `production/translation.py` — 单条新闻按需翻译
  - `production/script_builder.py` — 单条 200 字中文播报稿生成
  - `production/stale.py` — 下游产物过期检测（`check_script_stale`、`mark_stale_on_*`）
  - `production/__init__.py`
  - `test_production_v013.py` — 40 项制作编排测试
- 新增 API 端点：
  - `GET /api/production/state` — 获取制作项目完整状态
  - `GET /api/production/progress` — 获取制作进度
  - `POST /api/production/items/add` — 从候选池加入新闻
  - `POST /api/production/items/disable` — 禁用新闻
  - `POST /api/production/items/restore` — 恢复已禁用的新闻
  - `POST /api/production/items/reorder` — 调整新闻顺序
  - `POST /api/production/items/translate` — 单条新闻按需翻译
  - `POST /api/production/items/save-script` — 保存人工编辑的播报稿
  - `POST /api/production/items/confirm` — 确认单条新闻
  - `POST /api/production/generate-final-script` — 生成总播报稿
- 关键决策：
  - 制作状态以 `production_state.json` 为权威状态源，`selected.json` 只作内容来源。
  - reconciled：重新保存 selected 时保留已有制作进度，只同步新增/移除的条目。
  - 翻译和稿件分文件存储（`event_translations.json`、`event_scripts.json`），不混入 `production_state.json`。
  - 总稿基于 `event_scripts.json` 中 `confirmed` 的条目聚合，不依赖单独的脚本生成步骤。
  - 总稿和单条脚本都带 `source_hash` 用于 stale 检测。
  - `final_script_status` 由总稿生成任务管理，不在旧 render 接口中设置。
- P1/P2 缺陷修复（7 项）：
  1. **批量加入双源分裂**：`add_items` 改为两阶段（先全量校验→再原子化写入），`_sync_added_items_to_selected` 返回 bool 失败不吞掉。
  2. **总稿缺失新闻标记 ready**：验证全部 enabled 均 confirmed + 稿件非空，不满足则 `final_script_status=failed`。
  3. **reconcile 只比较 ID**：`ProductionItemState` 新增 `source_hash`，reconcile 比较 hash 变化时重置 review/script 状态。
  4. **production 模型契约**：添加 5 个严格校验函数 + 4 组状态枚举 frozenset。
  5. **stale 检测 + hash 不一致**：hash 统一使用原始内容（非翻译后），stale 函数全部接入 handler 流程调用。
  6. **总稿失败未写入权威源**：所有中断/异常路径添加 `set_final_script_status("failed")`，cancel 检查提前到 ready 之前。
  7. **news_context 导入和字段**：已使用正确导入路径和 `content_excerpt`。
- 踩坑与修复：
  - `production_state.json` 和 `selected.json` 可能因编辑顺序不同而不同步，需要 reconcile 时智能合并。
  - `add_items` 如果边处理边保存，部分失败时状态已写但 selected 未同步→改为全量校验后再保存。
  - `source_hash` 使用译文标题会在英文条目接入后被永久判定为 stale→改为使用原始 content 字段。
  - handler 导入 `NewsContextItem` 时用了不存在的 `news_from_ai.models.news_context` 路径，异常被捕获所以测试看起来正常但素材始终降级。
- 遗留问题：
  - 缺少成功总稿、批量部分失败、reconcile 内容变化、真实 news_context 素材读取等回归测试。

## v0.14 PPT 大纲与图片提示词（已实施 ✅）

- 目标：把确认后的新闻和播报稿转换成可审查、可编辑、可交给 ppt-master 的 PPT 内容结构和视觉提示词。
- 状态：已实施。545 项测试通过，ruff/mypy 零告警。新增 51 个测试。
- 新增模块：
  - `ppt_outline/models.py` — PptSlide/PptOutlineFile/ImagePromptItem/ImagePromptsFile/PptStyleFile 数据模型
  - `ppt_outline/validators.py` — 三层校验（validate_ppt_outline/validate_image_prompts/validate_save_ppt_outline_request）
  - `ppt_outline/outline_builder.py` — LLM 驱动的 PPT 大纲生成（cover/key_signals/news_event/outro）
  - `ppt_outline/image_prompt_builder.py` — 逐 slide LLM 生成中英文视觉提示词
  - `ppt_outline/style.py` — 默认风格配置（ai_news_editorial，蓝白灰 16:9）
- 新增文件路径：
  - `output/YYYY-MM-DD/ppt_outline.json`
  - `output/YYYY-MM-DD/image_prompts.json`
  - `output/YYYY-MM-DD/ppt_style.json`
- 新增 API 端点：
  - `POST /api/production/generate-ppt-outline` — 同步生成 PPT 大纲 + 图片提示词
  - `POST /api/production/save-ppt-outline` — 保存人工编辑后的大纲，级联标记 prompts stale
  - `POST /api/production/confirm-ppt-outline` — 确认大纲（校验 outline + prompts 完整性）
  - `POST /api/production/regenerate-image-prompts` — 重新生成提示词，状态回 draft
- 关键决策：
  - `production_state.ppt_outline_status` 为唯一权威源，`ppt_outline.json` 不存储 outline_status。
  - 阶段式三栏布局：全局状态 → 阶段导航 → 左侧对象列表 → 中间内容 → 右侧动作。
  - 制作能力统一归属 `/production`，根工作台移除旧生产按钮和 PPT Agent JS。
  - stale 级联：items/add/disable/restore/reorder/save-script/generate-script/generate-final-script 自动触发 PPT 大纲 stale。
  - v0.14 只接受 status=not_generated 的 prompt 参与确认，stale prompt 拒绝确认。
  - 图片提示词只支持查看和重新生成，不提供逐条编辑保存接口。
- 踩坑与修复（代码审查发现的 10 项 Bug 均已修复并附加回归测试）：
  1. **script_parts 传入 list 类型崩溃**：`outline_builder._compute_source_hash` 能处理 list/dict 两种 script_parts 结构。
  2. **save-outline 未覆盖 prompts 全部 status**：保存大纲时将所有 prompt（含 generated 和无 status 字段的）标记为 stale。
  3. **confirm 缺失 production_state 时崩溃**：确认时校验 production_state 存在，缺失时返回具体错误。
  4. **add-items 未触发 PPT stale 级联**：`_production_add_items` 末尾调用 `mark_ppt_outline_stale_if_needed`。
  5. **style_name 参数未传递**：`get_style` 在未知风格名时正确回退默认风。
  6. **regenerate-image-prompts 未更新状态为 draft**：regenerate 后在 handler 中调用 `set_ppt_outline_status("draft")`。
  7. **损坏的 image_prompts.json 让 confirm 整个崩溃**：confirm 中读取 prompts 文件时用 try/except 包裹，损坏时返回清晰错误。
  8. **save-outline 未更新 updated_at**：保存时始终覆盖 updated_at 为当前时间。
  9. **save-outline 未通过模型校验**：保存前通过 `PptOutlineFile.from_dict` 校验数据完整性（含拒绝 outline_status 字段）。
  10. **stale prompts 仍可通过 confirm**：`validate_image_prompts` 检查每个 news_event slide 的 prompt 状态，stale 则拒绝确认。
- 遗留问题：
  - PPT 大纲/图片提示词尚未与 `ppt-master` 项目包生成对接（属于 v0.15 范围）。
  - `image_prompts.json` 的 `generated`/`selected`/`rejected` 状态为预留值，v0.14 未实际写入。
  - `image_prompt_builder` 逐 slide 串行调用 LLM，新闻数量多时耗时较长，未实现批量并发。

## v0.14.7 选题工作台与设置页（已实施 ✅）

- 目标：升级选题工作台（三列布局、兴趣匹配、预览面板），新增设置页（7 个标签页），增加播报稿长度预设器。
- 状态：已实施。760 项测试通过，ruff/mypy 零告警。新增 26 个测试。
- 新增模块：
  - `features/selection/` — SelectionService（保存决策、发布选择、候选快照校验）、InterestMatcher（标签权重评分 0-10，屏蔽标签扣 5 分）
  - `features/settings/` — save_user_preferences/load_user_preferences（三级回退：user_preferences.json → 空）、save_config_local（config.local.yaml 原子写入，白名单控制），load_script_preferences（预设设计器）
  - `serve/api/status.py`、`pipeline.py`、`selection.py`、`production.py`、`audio.py`、`ppt_project.py`、`settings.py` — 占位模块，预留路由迁移（实际逻辑仍在 handlers.py）
  - `serve/context.py` — PluginRegistry + ServeContext + create_serve_context（已接入 server.py）
  - `serve/router.py` — register_routes 函数（已接入 server.py `_init_serve_context`）
- 新增 API 端点：
  - `GET /api/selection/candidates` — 返回带兴趣评分的候选列表
  - `GET /api/selection/decisions` — 返回已保存的评选决策列表
  - `POST /api/selection/decision` — 保存单条决定（added/not_interested/later），支持 tags_feedback
  - `POST /api/selection/publish` — 发布选择（生成 selected.json + review_decisions.json），含 candidate 快照校验
  - `POST /api/selection/migrate` — 从旧 selected.json 迁移到新 review_decisions 格式
  - `GET /api/settings/preferences` — 读取用户偏好（兴趣权重、屏蔽标签、播报稿预设）
  - `POST /api/settings/preferences` — 保存用户偏好到 data/user_preferences.json
  - `GET /api/settings/capabilities/test` — 测试 LLM/TTS 连接（LLM 和 TTS 均改为真实 HTTP 调用）
  - `POST /api/settings/config` — 保存白名单配置到 config.local.yaml（ppt_master/agent_runner/interests/llm）
- 新增文件（前端）：
  - `serve/static/js/core/api.js` — apiGet/apiPost 封装
  - `serve/static/js/core/dom.js` — $/$$ 选择器封装
  - `serve/static/js/core/toast.js` — showToast 工具
  - `serve/static/js/pages/workbench.js` — 三列工作台（筛选面板、候选列表、预览面板），兴趣徽章，决策按钮
  - `serve/static/js/pages/settings.js` — 7 个标签页（兴趣/LLM/TTS/Agent/PPT/播报稿/来源），配置保存
  - `serve/static/js/pages/production.js` — 制作页 JS（从 production.html inline 提取为独立文件）
  - `serve/static/css/base.css`、`workbench.css`、`production.css`、`settings.css`
  - `serve/templates/settings.html` — 设置页模板
- 新增产物路径：
  - `data/user_preferences.json` — 用户偏好（兴趣权重、屏蔽标签、播报稿预设）
  - `output/YYYY-MM-DD/review_decisions.json` — 评选决策列表（含 selection_generation_id）
- 关键决策：
  - `config.yaml` 管人工配置，SQLite 运行库管运行态，不混在一起。
  - 候选池边界固定为 `raw -> candidate -> selected`，下游只依赖候选 schema。
  - Review decisions 采用 list 结构（非 dict），方便前端筛选和排序。
  - SelectionService 在 publish 时校验 candidate 快照，防止决策过期。
  - InterestMatcher 基于标签权重打分，blocked_tags 标签权重强制 -5。
  - `config.local.yaml` 配置写入采用白名单（CONFIG_LOCAL_WHITELIST），防止非法 key 污染配置文件。
  - Config 优先级链：`config.yaml` → `config.local.yaml` → `data/user_preferences.json`。
  - settings 页的 API key 仅本次会话使用，不会保存到配置文件（提示已写在 UI 上）。
  - 静态文件服务采用 MIME 白名单，拒绝 `.exe`/`.sh`/`.py`/`.env`，路径遍历通过 `Path.resolve()` + 前缀检查防御。
  - 生产页 JS 因大量依赖 inline onclick 属性，提取为普通 `<script>`（非 module）；后续改用事件委托后再升级为 ES 模块。
- 踩坑与修复：
  1. **do_HEAD 缺失**：服务器缺少 HEAD 请求处理，客户端检测失败。新增 `do_HEAD()` 方法，返回正确的 Content-Type 和 Content-Length。
  2. **_test_tts 仅为 key 存在性检查**：原实现只检查 API key 是否存在，不实际调用 TTS 服务。改为真实 HTTP GET `{base_url}/models`。
  3. **production.html 硬编码 200 字**：稿件长度固化为 200 字。新增 `<select id="scriptLengthSelector">`，通过 `target_length`/`output_purpose` 参数传给后端。
  4. **workbench.js 未使用新 selection API**：仍用旧 `/api/candidate` 和 `/api/selected`。改为调用 `/api/selection/candidates` 和 `/api/selection/publish`，增加兴趣徽章、决策按钮、预览面板。
  5. **_test_tts 测试非环境隔离**：测试访问真实环境变量导致 HTTP 调用失败。改用 `patch.dict("os.environ", {}, clear=True)` 隔离。
  6. **save_config_local 前端未接线**：settings.js 中 LLM/Agent/PPT 保存按钮只显示 toast，不实际保存。新增 `POST /api/settings/config` 端点 + 接线。
  7. **production.js 不存在**：所有生产页 JS 内联在 production.html 中。提取为独立 `/static/js/pages/production.js` 文件。
- 遗留问题：
  - `serve/api/*.py` 仍为占位模块，实际逻辑全部在 `handlers.py`（v0.15 迁移）。
  - PluginRegistry + ServeContext 已在 v0.14.7 接入 server.py（`_init_serve_context` + register_routes），但路由逻辑迁移到 api/* 模块仍待 v0.15。
  - `selection_generation_id` 已在 v0.14.7 写入 `production_state.json`（模型字段 + to_dict/from_dict + initialize_from_selected/reconcile 传播）。
  - 文档（CLAUDE.md / architecture.md）需持续同步。无需再次更新本文档。

## v0.14.8 产品工作台收口与服务模块化（2026-06-28）

- 目标：补齐 v0.14.7 尚未闭环的设置、稿件偏好、能力注册与页面模块化，迁移 Web 服务从单体 handlers.py 到可测试的路由和服务边界。
- 已完成：
  - 设置偏好 API 改为部分更新：新建 `features/settings/service.py`，`save_user_preferences()` 只合并提交的 section，不抹除未出现的 section。
  - 前端 settings.js 的 `saveInterests()` 只发 `interest_weights + blocked_tags`，`saveScriptPrefs()` 只发 `script_generation`。
  - 新增 `features/production/script_options.py` — 稿件参数解析服务，五级优先级链：请求值 → 条目上次值 → 用户默认值 → 项目默认值 → 兼容默认值。
  - EventScript 新增 `target_length` 和 `output_purpose` 向后兼容字段；缺失时默认 `200 / daily_briefing`，超出范围自动钳制。
  - `save_script()` 支持接收和持久化 `target_length`/`output_purpose`；`build_event_script()` 向下传递 `output_purpose`。
  - 新增配置安全快照 API：`GET /api/settings/config` 返回脱敏配置（无 API Key、无绝对路径、无命令路径）。
  - settings.js 新增 `loadConfigSnapshot()` 和 `saveTTSConfig()`；settings.html 新增 TTS 保存按钮。
  - `"tts"` 加入 `CONFIG_LOCAL_WHITELIST`，允许 TTS 非密钥配置写入 `config.local.yaml`。
  - PluginRegistry 从空占位升级为真实适配层：注册 5 个内置插件（LLMPlugin, TTSPlugin, AgentPlugin, PptExportPlugin, InterestPlugin），实现 `describe()` 和 `check()` 接口。
  - 设计并实现路由表系统（`router.py`）：支持 EXACT + PREFIX 匹配，`register_route()` / `get_route_handler()` / `needs_full_path()`。
  - 迁移 3 个模块为真实路由实现：`status.py`（2 端点，状态检测 + 能力查询）、`settings.py`（5 端点，偏好 + 配置 + 测试）、`selection.py`（5 端点，SelectionService 接入）。
  - 为 4 个模块完成路由表注册（指向现有 handlers.py 方法）：`pipeline.py`（3 端点）、`audio.py`（1 端点）、`ppt_project.py`（10 端点，含 PREFIX 匹配日志路径）、`production.py`（14 端点）。
  - server.py 的 `_init_serve_context()` 注册内置插件后调用 `register_routes()`；`NewsRequestHandler` 将 `serve_context` 传入 `APIHandler()`。
  - handlers.py 的 `_handle_get()`/`_handle_post()` 优先检查路由表，命中后直接分发，未命中回退到旧 if/elif 链。
  - 删除 workbench.html 的 730 行 `window.__WORKBENCH_USE_LEGACY__` 内联旧脚本。
  - production.js（1254 行）拆分为 4 个 ES module：`production-state.js`（状态管理）、`production-api.js`（API 层）、`production-render.js`（渲染）、`production.js`（入口 + 事件委托）。
  - production.html 移除全部内联 onclick（8+ 处），改用 `data-action` 属性 + 事件委托；script 标签从普通 `<script>` 升级为 `<script type="module">`。
  - DeepSeek 预设默认模型统一为 `deepseek-v4-flash`；SiliconFlow 预设继续使用 `deepseek-ai/DeepSeek-V3.2`，设置页预设回填与配置快照保持一致。
- 关键决策：
  - 路由表作为过渡方案：先注册已有 handlers 的方法名，后续逐步把逻辑迁移到 api/* 模块。
  - 稿件参数优先级链明确分层，不把长度反推用途的逻辑留在前端。
  - PluginRegistry 保持最小接口（`id/enabled/describe/check`），业务流程不插件化。
  - 配置快照的安全原则：字段级别判断是否脱敏，不依赖整段过滤器。
  - 生产页 JS 直接升级为 ES module + 事件委托，不再保留普通 `<script>` 和 inline onclick。
- 踩坑与修复：
  1. **前端保存按钮覆盖其它偏好**：`saveInterests()` 把所有 section 提交到后端，后端全量替换。改为前端只发所属 section + 后端部分合并（`save_user_preferences` merge 而非 replace）。
  2. **DatePaths root 类型不匹配**：测试中 `root=str(tmp_path)` 传 string 但 `DatePaths` 期望 `Path`。修正为 `tmp_path`。
  3. **Edit 替换重叠**：多次修改 handlers.py 的 `generate_script` 部分时，一次编辑删除了 import 块，另一次编辑在不同行添加新的 import，造成部分重复。手动读取确认无重复。
  4. **workbench.html 遗留空白差异**：删除 730 行内联脚本时，Exact Edit 因不可见空白字符失败。改用 Python `content.index()` + `re.search()` 定位后替换。
  5. **production.js 语法检查**：`Function(code)` 无法 parse ES module imports。改用 `node --input-type=module`。
- 遗留问题：
  - `handlers.py` 仍包含业务逻辑，`api/*` 模块从指向方法到包含逻辑的完整迁移留在 v0.15+。
  - production page 的 `window._transTabData` 模式后续可通过 Store 或 Reactivity 替代。
  - 浏览器真实验证（hash 导航、任务恢复、阶段切换）尚未自动化。
  - 总稿生成的回归测试仍需补充（成功总稿、批量部分失败、reconcile 内容变化、news_context 素材读取）。
