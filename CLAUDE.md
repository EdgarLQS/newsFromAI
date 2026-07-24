# 仓库上下文

本仓库只服务个人 AI 资讯自媒体的每日编辑流程。

开始修改前阅读：

1. `README.md`
2. `docs/specs/2026-07-19-editorial-publishing-pivot.md`
3. `datacollection/AGENTS.md`
4. `datacollection/docs/architecture.md`
5. `docs/workflows/daily-ai-news-editorial-and-canva.md`

本地代码负责采集、正文提取、去重、历史关联和候选导出；ChatGPT/Codex
负责事实核查、增量选题和分析文件。只有作者明确要求后，才制作平台内容或
外部 Canva 设计；作者终审并手动发布。

不要重新加入 Web 工作台、自动发布、调度、本地 LLM、PPT、TTS 或视频能力，
除非多个真实发布周期证明存在必须由确定性代码解决的缺口。

`dbstore/` 和 `output/` 是运行数据。修改、迁移或删除前必须先做独立备份并
验证可读取。
