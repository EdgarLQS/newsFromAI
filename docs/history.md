# 版本历史

本文只保留版本结果、关键决策和遗留风险，不重复实施过程。

## 主线演进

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
- `presentation_handoff.r{revision}.json`、`materials_manifest.r{revision}.json`、`materials_bundle.r{revision}.json` 分别承担交接、审计和完整材料包索引职责。
- `presentation_pack_state.json.revision` 继续作为 revision 权威，不再新增平行权威。
- `/production` 只保留兼容，不再扩展新功能。

## 仍然存在的风险

- 旧版 `handlers.py` 仍承担一部分兼容逻辑。
- 浏览器真实验收仍依赖可用的 Playwright runtime。
- `/presentation` 的 Materials Bundle 导出入口和浏览器验收仍有后续收口项。

## 归档约定

- 被删掉的计划稿、样板和一次性报告不再作为 `docs/` 常驻入口。
- 需要旧版本细节时，优先从 git 历史恢复。
