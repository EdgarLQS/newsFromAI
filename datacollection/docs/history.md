# 版本历史

本文只保留版本结果、关键决策和遗留风险，不重复实施过程。

## 主线演进

- v0.30：双子项目合并到统一仓库。原有 newsFromAI 代码迁入 `datacollection/` 子目录（`git mv` 保留完整 Git 历史），AI News PPT Studio 作为新子项目 `datatoppt/` 纳入管理。父层 `README.md` / `CLAUDE.md` / `.gitignore` 统一管理两个子项目。
- v0.29：SQLite 统一数据库成为新闻、观察、确认、趋势和当日整合状态的唯一事实源。选择决定实时写入 news_store.db，/presentation 成为唯一实时新闻报告页面（每 5 秒轮询 version API）。后台 synthesis worker 处理 pending 摘要任务，支持防抖和恢复。关闭日期时发布不可变快照（review_decisions.json、selected.json、synthesis_pack.json、topic_index.json、evidence_index.json）。旧 Presentation Pack、Assets、Handoff、Materials 功能和演示策划流程删除。MCP 工具改为只读数据库查询。
- v0.28：只读 MCP 查询收口，补齐 `list_dates`、`get_topics`、`search_evidence`、`get_bundle` 和 `get_handoff`；工作台补上跨日趋势只读面板。
- v0.27：研究质量字段进入 synthesis pack，覆盖证据覆盖率、来源独立性、冲突主张和待确认问题。
- v0.26：跨日趋势索引落地，新增 `trend_index.json` 与趋势评分。
- v0.25：Source Adapter 抽象、多源采集和兼容的 `RawItem` 扩展字段落地。
- v0.24：Synthesis 升级为事件级新闻主线，内容密度规划和编辑质量门禁接入 Markdown Deck；采集、整理、本地化的结构化增强延后。
- v0.23：根工作台收口为筛选与生成入口，新增只读 `/synthesis` 预览页。
- v0.22：Materials Bundle 在 Materials Manifest 之上形成可复现、可校验的完整材料包索引。
- v0.21：Materials Manifest 成为原材料审计与移交入口。
- v0.20：Handoff 下游消费校验与 CI 验收收口，只读 validator 固化。
- v0.19：通用 Handoff Bundle 落地。
- v0.18：Presentation Asset Layer、浏览器验收和旧输出适配器冻结。
- v0.17：Presentation 质量闭环和 Markdown Deck。
- v0.16：Presentation Intent Pack。
- v0.15：主线转向信息获取与整合工作台。
- v0.14 系列：产品工作台、设置页、能力注册、路由收口。
- v0.13：生产制作编排。
- v0.12：基础契约加固。
- v0.11：制作详情页与进度可视化。
- v0.10：PPT 素材增强。
- v0.9：PPT 工作台与真实链路收口。

## 目前保留的决策

- 主线边界是信息材料生产，不是 PPTX、文章、视频或 Newsletter 成品生产。
- `news_store.db` 是实时业务状态权威；每日 JSON 仅是关闭日期后的不可变快照。
- `daily_integrations.version` 标识实时数据版本，`snapshot_no` 标识历史修订，两者职责分离。
- `/production` 只保留兼容，不再扩展新功能。

## 仍然存在的风险

- 旧版 `handlers.py` 仍承担一部分兼容逻辑。
- 浏览器真实验收仍依赖可用的 Playwright runtime。
- 跨进程崩溃恢复和真实浏览器流程仍需持续执行人工故障注入验收。

## 归档约定

- 被删掉的计划稿、样板和一次性报告不再作为 `docs/` 常驻入口。
- 需要旧版本细节时，优先从 git 历史恢复。
