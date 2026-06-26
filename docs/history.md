# 版本历史与踩坑

本文档按版本记录做过什么、为什么这么做、踩过哪些坑、还剩什么问题。旧的阶段性计划、进度和修复文档已吸收到这里。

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

## v0.12 基础契约加固（计划）

- 目标：收紧 `raw -> candidate -> selected -> news_context -> task_state -> API` 的结构约定，减少字段漂移和类型错配。
- 计划方向：优先加固 `CandidateItem.from_dict`、`SelectedFile.from_dict`、`NewsContextItem.from_dict`、`TaskState` 和 API 返回结构。
- 关键决策：采用显式 schema / validate 思路，但继续沿用 dataclass 体系，不引入 `pydantic` / `jsonschema`。
- 具体取向：
  - `RawItem` 增加 `validate()` classmethod，作为采集入口校验。
  - `CandidateItem.from_dict` 只做有限标准化，能安全转换的值就转，不能安全转换的直接抛 `TypeError`。
  - `selected.json` 保持旧格式兼容，不拒绝历史文件。
  - API 返回结构校验走独立 helper，不把验证逻辑散在各个 handler 里。
- 遗留问题：这轮还没开始实现，重点是先把契约收口，再进入代码改造。
