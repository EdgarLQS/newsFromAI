# 文档索引

本目录保留长期入口、当前工程状态、真实数据验收记录和合并后的执行计划。

## 当前入口

- [README.md](README.md)：本目录说明和文档维护约定。
- [product-boundary.md](product-boundary.md)：产品定位、冻结区域、重新开发和删除门禁。
- [architecture.md](architecture.md)：当前系统结构、稳定契约、数据流和安全边界。
- [roadmap-implementation-status.md](roadmap-implementation-status.md)：PR #3 的最终工程状态、v6 数据层结论和受阻阶段。
- [phase1-v6-data-acceptance.md](phase1-v6-data-acceptance.md)：2026-07-12 v6 真实历史数据的数据层验收记录。
- [post-merge-validation-and-observation-plan.md](post-merge-validation-and-observation-plan.md)：合并后的内容验收、MCP 对话和连续生产观察计划。

## 契约和使用说明

- [candidate-contract.md](candidate-contract.md)：候选字段来源、正式导出、时间精度、来源族和事件组规则。
- [legacy-field-mapping.md](legacy-field-mapping.md)：旧 candidate/selected/synthesis 字段到候选 v1 的兼容映射。
- [duplicate-source-audit.md](duplicate-source-audit.md)：`multiSources` 的审计语义、限制和安全使用规则。
- [chatgpt-workflow.md](chatgpt-workflow.md)：ChatGPT Project/Skill 的研究、筛选和内容工作流。
- [chatgpt-project-instructions.md](chatgpt-project-instructions.md)：可直接放入 ChatGPT Project 的固定指令。
- [mcp-app.md](mcp-app.md)：只读 MCP/App 的配置、安全边界、工具和错误契约。
- [chatgpt-validation.md](chatgpt-validation.md)：五类历史样本、验收包、结构化结果和重复执行记录方法。
- [production-observation.md](production-observation.md)：生产日指标、确定性重放、观察周期和 MCP 对话验收方法。
- [history.md](history.md)：版本结果、测试基线、关键决策和遗留风险。

## 历史计划

- [plan.md](plan.md)：v0.31 原始总计划和阶段设计。部分早期状态已被最新状态文档取代。
- [post-phase1-roadmap.md](post-phase1-roadmap.md)：PR #3 实施前的详细路线图。关于正常样本不可用、场景日期互斥和里程碑 B～D 未实施的描述属于历史基线。

发生冲突时，按以下优先级解释：

```text
roadmap-implementation-status.md
  -> phase1-v6-data-acceptance.md
  -> post-merge-validation-and-observation-plan.md
  -> plan.md / post-phase1-roadmap.md 历史基线
```

## Schema 和示例

- `../examples/chatgpt-candidates.schema.json`
- `../examples/chatgpt-candidates.example.json`
- `../examples/chatgpt-validation-result.schema.json`
- `../examples/chatgpt-validation-result.example.json`
- `../examples/production-observation.schema.json`
- `../examples/mcp-dialogue-acceptance.schema.json`

ChatGPT Skill 位于：

- `../skills/news-from-ai/SKILL.md`

旧计划稿和一次性样板不作为新的执行依据；需要时从 Git 历史恢复。
