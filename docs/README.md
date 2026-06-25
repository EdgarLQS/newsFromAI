# 文档索引

本目录只保留当前仍有长期价值的文档入口。阶段性进度播报、重复总结和一次性 agent 执行稿已被吸收或删除。

## 核心文档

- [architecture.md](/Users/edgarlqs/Downloads/newsFromAI/docs/architecture.md)
  - 用途：看当前系统真实结构、数据流、关键 schema、长期生效的设计决策。
  - 适用场景：第一次接手项目、需要确认“现在系统到底怎么工作”。

- [history.md](/Users/edgarlqs/Downloads/newsFromAI/docs/history.md)
  - 用途：按版本查看做过什么、为什么这么做、踩过哪些坑、还有什么遗留问题。
  - 适用场景：排查历史包袱、理解某个设计为什么存在、回忆某个阶段的坑。

- [2026-06-25-v0.9-ppt-workbench-claude-runner-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-25-v0.9-ppt-workbench-claude-runner-plan.md)
  - 用途：最近仍在继续推进的 PPT 工作台与 Claude Runner 计划。
  - 适用场景：处理 `v0.9 / v0.9.1` PPT 真实链路问题。

- [2026-06-25-v0.10-ppt-materials-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-25-v0.10-ppt-materials-plan.md)
  - 用途：下一步 PPT 素材增强计划。
  - 适用场景：让采集和导出流程为最终 PPT 提供作者、标签、事实片段和视觉线索。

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
