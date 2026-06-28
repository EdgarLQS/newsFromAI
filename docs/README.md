# 文档索引

本目录只保留当前仍有长期价值的文档入口。阶段性进度播报、重复总结和一次性 agent 执行稿已被吸收或删除。

## 核心文档

- [architecture.md](/Users/edgarlqs/Downloads/newsFromAI/docs/architecture.md)
  - 用途：看当前系统真实结构、数据流、关键 schema、长期生效的设计决策。
  - 适用场景：第一次接手项目、需要确认”现在系统到底怎么工作”。

- [history.md](/Users/edgarlqs/Downloads/newsFromAI/docs/history.md)
  - 用途：按版本查看做过什么、为什么这么做、踩过哪些坑、还有什么遗留问题。
  - 适用场景：排查历史包袱、理解某个设计为什么存在、回忆某个阶段的坑。

- [2026-06-28-v0.14.8-product-workbench-closure-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-28-v0.14.8-product-workbench-closure-plan.md)
  - 用途：当前 v0.14.8 产品工作台收口与服务模块化实施计划。
  - 适用场景：补齐设置与稿件偏好契约、完成能力注册、迁移真实 API 路由并清理前端遗留实现。

- [2026-06-28-v0.14.7-product-workbench-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-28-v0.14.7-product-workbench-plan.md)
  - 用途：v0.14.7 选题工作台、设置页和播报稿配置的实施依据。
  - 适用场景：理解 v0.14.8 所收口能力的原始产品契约。

- [2026-06-27-v0.14.6-productization-stabilization-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-27-v0.14.6-productization-stabilization-plan.md)
  - 用途：产品化收口与稳定化计划。
  - 适用场景：理解 v0.14.6 的服务生命周期管理、诊断命令、配置合并、能力检查等功能。

- [2026-06-27-v0.14.6-ppt-background-task-artifact-consistency-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-27-v0.14.6-ppt-background-task-artifact-consistency-plan.md)
  - 用途：v0.14.6 批次 F 的详细实施计划。
  - 适用场景：实施 PPT 大纲后台任务、逐页进度、任务恢复和多产物一致性保护。

- [2026-06-28-v0.14-ppt-outline-image-prompt-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-28-v0.14-ppt-outline-image-prompt-plan.md)
  - 用途：PPT 大纲图片提示词计划。
  - 适用场景：在 PPT 生成阶段加入视觉设计指导，为每页大纲匹配图片提示词。

- [2026-06-27-v0.13-production-composer-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-27-v0.13-production-composer-plan.md)
  - 用途：制作编排页的计划与实现参考。
  - 适用场景：理解 `/production` 制作工作流（翻译→稿件→确认→总稿）、production API 设计、P1/P2 缺陷修复历程。

- [2026-06-26-v0.12-contract-foundation-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-26-v0.12-contract-foundation-plan.md)
  - 用途：基础契约加固计划。
  - 适用场景：准备开始 v0.12 实现，或需要收紧 `raw -> candidate -> selected -> news_context -> task_state -> API` 的结构约定。

- [2026-06-26-v0.11-production-page-progress-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-26-v0.11-production-page-progress-plan.md)
  - 用途：制作详情页与进度可视化的已实施计划。
  - 适用场景：回看 `/production`、任务进度和素材聚合的设计来源。

- [2026-06-25-v0.10-ppt-materials-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-25-v0.10-ppt-materials-plan.md)
  - 用途：PPT 素材增强计划与实现参考。
  - 适用场景：理解 v0.10 素材字段的设计意图、关键决策和测试覆盖要求。

- [2026-06-25-v0.9-ppt-workbench-claude-runner-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-25-v0.9-ppt-workbench-claude-runner-plan.md)
  - 用途：PPT 工作台与 Claude Runner 的真实链路计划。
  - 适用场景：处理 `v0.9 / v0.9.1` PPT 真实链路问题。

## 入口建议

新协作者默认阅读顺序：

1. `README.md`
2. `CLAUDE.md`
3. `docs/architecture.md`
4. `docs/history.md`

## 维护规则

- 新迭代默认只新增一份计划文档。
- 某个版本完成后，把“目标 / 已完成 / 决策 / 踩坑 / 遗留问题”写入 `history.md`。
- 不再新增 `progress-report`、`fix-report`、`completion-summary`、`final-fix-summary` 这类并行文档。
