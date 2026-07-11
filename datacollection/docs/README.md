# 文档索引

本目录保留长期入口、当前实施计划和阶段 1 之后的详细路线图。

- [product-boundary.md](product-boundary.md)：产品定位、冻结区域、重新开发和删除门禁。
- [architecture.md](architecture.md)：当前系统结构、稳定契约、数据流和安全边界。
- [plan.md](plan.md)：v0.31 当前实施顺序、阶段状态和总体验收标准。
- [post-phase1-roadmap.md](post-phase1-roadmap.md)：阶段 1 收尾到候选生产化、ChatGPT Skill、只读 MCP、UI 收缩和 legacy 决策的详细执行计划。
- [roadmap-implementation-status.md](roadmap-implementation-status.md)：当前分支的实际完成项、真实数据门禁和受阻阶段。
- [candidate-contract.md](candidate-contract.md)：候选字段来源、现有入口、缺口和正式导出规则。
- [legacy-field-mapping.md](legacy-field-mapping.md)：旧 candidate/selected/synthesis 字段到候选 v1 的兼容映射。
- [duplicate-source-audit.md](duplicate-source-audit.md)：`multiSources` 的审计语义、限制和安全使用规则。
- [chatgpt-workflow.md](chatgpt-workflow.md)：ChatGPT Project/Skill 的研究、筛选和内容工作流。
- [chatgpt-project-instructions.md](chatgpt-project-instructions.md)：可直接放入 ChatGPT Project 的固定指令。
- [mcp-app.md](mcp-app.md)：只读 MCP/App 的配置、安全边界、工具和错误契约。
- [chatgpt-validation.md](chatgpt-validation.md)：五类历史样本推荐、验收包和结果记录方法。
- [history.md](history.md)：版本结果、测试基线、关键决策和遗留风险。
- [README.md](README.md)：本目录说明。

候选数据 Schema 和示例位于：

- `../examples/chatgpt-candidates.schema.json`
- `../examples/chatgpt-candidates.example.json`
- `../examples/chatgpt-validation-result.schema.json`
- `../examples/chatgpt-validation-result.example.json`

ChatGPT Skill 位于：

- `../skills/news-from-ai/SKILL.md`

旧计划稿和一次性样板不作为 `docs/` 常驻入口；需要时从 Git 历史恢复。
