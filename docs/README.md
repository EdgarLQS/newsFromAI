# 文档索引

本目录只保留当前仍有长期价值的文档入口。阶段性进度播报、重复总结和一次性 agent 执行稿已被吸收或删除。

## 核心文档

- [architecture.md](architecture.md)
  - 用途：看当前系统真实结构、数据流、关键 schema、长期生效的设计决策。
  - 适用场景：第一次接手项目、需要确认“现在系统到底怎么工作”。

- [history.md](history.md)
  - 用途：按版本查看做过什么、为什么这么做、踩过哪些坑、还有什么遗留问题。
  - 适用场景：排查历史包袱、理解某个设计为什么存在、回忆某个阶段的坑。

- [2026-06-30-v0.17-stabilization-and-doc-freeze-plan.md](2026-06-30-v0.17-stabilization-and-doc-freeze-plan.md)
  - 用途：当前 v0.17 稳定化收口与文档冻结计划。
  - 适用场景：v0.17 功能主体已完成后，冻结版本事实、导出产物命名契约和验收风险边界。

- [2026-06-29-v0.17-presentation-quality-loop-and-markdown-deck-plan.md](2026-06-29-v0.17-presentation-quality-loop-and-markdown-deck-plan.md)
  - 用途：已完成的 v0.17 Presentation 策划质量闭环与 Markdown Deck 导出实施计划。
  - 适用场景：回看 LLM planner、规则回退、Markdown Deck 导出和 `/presentation` 质量闭环的设计来源。

- [2026-06-28-v0.15-information-intake-synthesis-plan.md](2026-06-28-v0.15-information-intake-synthesis-plan.md)
  - 用途：v0.15 信息获取与整合工作台调整计划。
  - 适用场景：理解为什么项目主线从播报/PPT 制作转向来源、候选、事实、证据链和信息整合包；旧输出仅作为兼容层保留。

- [2026-06-28-v0.14.8-product-workbench-closure-plan.md](2026-06-28-v0.14.8-product-workbench-closure-plan.md)
  - 用途：v0.14.8 产品工作台收口与服务模块化实施计划。
  - 适用场景：理解设置与稿件偏好契约、能力注册、真实 API 路由和前端遗留清理的完成依据。

- [2026-06-28-v0.14.7-product-workbench-plan.md](2026-06-28-v0.14.7-product-workbench-plan.md)
  - 用途：v0.14.7 选题工作台、设置页和播报稿配置的实施依据。
  - 适用场景：理解 v0.14.8 所收口能力的原始产品契约。

- [2026-06-27-v0.14.6-productization-stabilization-plan.md](2026-06-27-v0.14.6-productization-stabilization-plan.md)
  - 用途：产品化收口与稳定化计划。
  - 适用场景：理解 v0.14.6 的服务生命周期管理、诊断命令、配置合并、能力检查等功能。

- [2026-06-27-v0.14.6-ppt-background-task-artifact-consistency-plan.md](2026-06-27-v0.14.6-ppt-background-task-artifact-consistency-plan.md)
  - 用途：v0.14.6 批次 F 的详细实施计划。
  - 适用场景：实施 PPT 大纲后台任务、逐页进度、任务恢复和多产物一致性保护。

- [2026-06-28-v0.14-ppt-outline-image-prompt-plan.md](2026-06-28-v0.14-ppt-outline-image-prompt-plan.md)
  - 用途：PPT 大纲图片提示词计划。
  - 适用场景：理解历史 PPT 大纲和视觉提示词能力；v0.15 之后它属于输出适配器或下游项目参考。

- [2026-06-27-v0.13-production-composer-plan.md](2026-06-27-v0.13-production-composer-plan.md)
  - 用途：制作编排页的计划与实现参考。
  - 适用场景：理解 `/production` 制作工作流（翻译→稿件→确认→总稿）、production API 设计、P1/P2 缺陷修复历程。

- [2026-06-26-v0.12-contract-foundation-plan.md](2026-06-26-v0.12-contract-foundation-plan.md)
  - 用途：基础契约加固计划。
  - 适用场景：准备开始 v0.12 实现，或需要收紧 `raw -> candidate -> selected -> news_context -> task_state -> API` 的结构约定。

- [2026-06-26-v0.11-production-page-progress-plan.md](2026-06-26-v0.11-production-page-progress-plan.md)
  - 用途：制作详情页与进度可视化的已实施计划。
  - 适用场景：回看 `/production`、任务进度和素材聚合的设计来源。

- [2026-06-25-v0.10-ppt-materials-plan.md](2026-06-25-v0.10-ppt-materials-plan.md)
  - 用途：PPT 素材增强计划与实现参考。
  - 适用场景：理解 v0.10 素材字段的设计意图、关键决策和测试覆盖要求。

- [2026-06-25-v0.9-ppt-workbench-claude-runner-plan.md](2026-06-25-v0.9-ppt-workbench-claude-runner-plan.md)
  - 用途：PPT 工作台与 Claude Runner 的真实链路计划。
  - 适用场景：处理 `v0.9 / v0.9.1` PPT 真实链路问题。

## 已归档 / 废弃文档

这些文档保留在仓库中作为历史痕迹，但不再作为新协作者入口，也不再维护为“当前事实”。

- `2026-06-27-productization-stabilization-plan.md`
  - 状态：已删除，旧稿内容已由 `2026-06-27-v0.14.6-productization-stabilization-plan.md` 吸收。
  - 建议：不要再作为入口引用。

- `2026-06-29-v0.14.5-codebase-foundation-check-plan.md`
  - 状态：已删除，一次性检查计划内容已吸收到历史文档。
  - 建议：仅在回看 v0.14.5 起点时参考历史摘要。

- `reports/v0.14.5-codebase-check-report.md`
  - 状态：已删除，报告型一次性文档。
  - 建议：不作为日常入口。

- `v0.14.5-completion-summary.md`
  - 状态：已删除，完成总结型一次性文档。
  - 建议：版本事实以 `history.md` 为准。

## 入口建议

新协作者默认阅读顺序：

1. `README.md`
2. `CLAUDE.md`
3. `docs/architecture.md`
4. `docs/2026-06-30-v0.17-stabilization-and-doc-freeze-plan.md`
5. `docs/history.md`

## 维护规则

- 新迭代默认只新增一份计划文档。
- 某个版本完成后，把“目标 / 已完成 / 决策 / 踩坑 / 遗留问题”写入 `history.md`。
- 不再新增 `progress-report`、`fix-report`、`completion-summary`、`final-fix-summary` 这类并行文档。
