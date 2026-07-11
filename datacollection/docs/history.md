# 版本历史

本文只保留版本结果、关键决策、验证基线和遗留风险，不重复实施过程。

## 主线演进

- **v0.31（进行中）**：产品方向收缩为“ChatGPT 可调用的可靠新闻数据底座”。确定性采集、规范化、去重、SQLite、证据、稳定导出和只读 MCP 保留为主线；研究、判断、摘要、选题和演示迁移到 ChatGPT。新增候选导出、隐私门禁、历史样本推荐、验收包、验证结果契约和根级 CI。`datatoppt/`、`ppttovideo/`、`/presentation`、`/production` 进入 legacy / frozen-compatible；当前仍不删除实现、不修改数据库 schema、不调整默认启动。
- **v0.30**：代码迁入统一仓库并形成三个子项目：原 newsFromAI 位于 `datacollection/`，AI News PPT Studio 位于 `datatoppt/`，PPT 转视频工具位于 `ppttovideo/`。统一根启动器、端口配置、运行目录和 Git 忽略规则；新增正文提取、图片候选、作者、标签和 datacollection 到 datatoppt 的 enrichment 数据流。
- **v0.29**：SQLite 统一数据库成为新闻、观察、确认、趋势和当日整合状态的唯一事实源。选择决定实时写入 `news_store.db`，`/presentation` 成为实时新闻报告页面，后台 synthesis worker 处理 pending 摘要任务；关闭日期时发布不可变快照。MCP 工具改为只读数据库查询。
- v0.28：只读 MCP 查询收口，补齐日期、主题、证据、bundle 和 handoff 查询；工作台增加跨日趋势只读面板。
- v0.27：研究质量字段进入 synthesis pack，覆盖证据覆盖率、来源独立性、冲突主张和待确认问题。
- v0.26：跨日趋势索引落地，新增 `trend_index.json` 与趋势评分。
- v0.25：Source Adapter 抽象、多源采集和兼容 `RawItem` 扩展字段落地。
- v0.24：Synthesis 升级为事件级新闻主线，内容密度规划和编辑质量门禁接入 Markdown Deck。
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

## v0.31 阶段 0 基线

基线日期：**2026-07-11**。

- 基线分支：`agent/chatgpt-native-refocus-plan`
- 分支起点：`main` 提交 `c647dece5eebe5f090e8f9e6e572eebe11fe4632`
- 阶段 0 前版本漂移：文档为 v0.30，`pyproject.toml` 仍错误标记为 `0.29.0`
- 当前服务：datacollection 4310、datatoppt 4311、ppttovideo 4312
- 根启动器：`./start.sh` 仍默认启动三个服务，本阶段不改变该行为
- 基线提交没有关联 status context；这表示未报告状态，不表示测试通过
- 阶段 0 通过 GitHub connector 完成，因此当时不能运行本地门禁

## v0.31 阶段 1 CI 基线

Draft PR：`#2 refactor: establish ChatGPT-native news data workflow`。

首次启用根级 workflow 后，真实门禁暴露出：

- Ruff：8 个新文件格式和 import 排序问题；
- mypy：通过，137 个源文件无错误；
- pytest：1033 通过、32 失败、4 跳过；
- Playwright：2 个浏览器验收通过。

32 个 Python 失败经分类后主要来自：

1. `SQLiteNewsRepository` 写模式未创建数据库父目录，临时根目录下无法打开 `dbstore/news_store.db`；
2. 合仓后运行目录已迁移至 `output/datacollection/...`，部分测试仍断言旧路径；
3. `datacollection/README.md` 缺失；
4. 写锁清理存在重复释放竞争，成功请求可能在 `finally` 中变成 500；
5. 写锁释放改为返回状态后，异步回调协议仍错误限定为只能返回 `None`。

已实施：

- 写模式连接前创建数据库父目录，并增加嵌套路径回归测试；
- 更新候选、选择、音频、趋势、设置、合成和快照测试的权威路径；
- 新增 `datacollection/README.md`；
- 将写锁释放改为幂等清理并增加重复释放测试；
- 将完成回调协议改为允许忽略任意返回值；
- Ruff、mypy、pytest 与 Playwright 分为可独立诊断的根级 CI job，失败日志作为短期 artifact 保存。

最终自动门禁基线来自工作流运行 `29148649751`：

- whitespace：通过；
- Ruff：`All checks passed!`；
- mypy：`Success: no issues found in 137 source files`；
- pytest：`1066 passed, 4 skipped in 8.33s`；
- Playwright：`2 passed (2.8s)`；
- Python job 与 Playwright job 均成功。

这证明阶段 1 的代码、测试和浏览器自动门禁已经通过。阶段 1 尚未完成的是被 Git 忽略的真实历史数据验收：必须在用户本机使用 `output/datacollection/` 与 `dbstore/news_store.db` 生成五类样本并完成 ChatGPT 质量对比。

## 当前保留的决策

- 主线边界是新闻数据、证据和可追溯历史，不是 PPTX、文章、视频或 Newsletter 成品生产。
- `news_store.db` 是实时业务状态主要事实源；每日 JSON 是兼容导出或关闭日期后的不可变快照。
- `daily_integrations.version` 标识实时数据版本，`snapshot_no` 标识历史修订，两者职责分离。
- MCP/App 第一版只读，不创建数据库、不运行迁移、不改变版本。
- `datatoppt/`、`ppttovideo/`、`/presentation` 与 `/production` 仅保持兼容，不扩展新功能。
- 收缩顺序固定为：停止新增、隐藏入口、停止写入、保留只读、删除实现。
- 删除 legacy、修改数据库 schema、增加 MCP 写工具或永久移除服务必须再次获得用户确认。

## 数据保护基线

以下运行数据被 Git 忽略，不属于版本历史：

- `dbstore/*.db`
- `output/`
- `datatoppt/data/jobs/`
- `ppttovideo/data/jobs/`
- 各子项目日志目录

Git 忽略不等于备份。当前仓库没有在本阶段建立自动备份系统；任何破坏性迁移前必须先执行独立备份并验证可读取。

## 仍然存在的风险

- `handlers.py` 仍承担一部分兼容逻辑。
- `/presentation`、`/production` 和多层历史契约仍扩大维护面。
- 媒体链路依赖 FFmpeg、FFprobe、TTS 配置和本地工具。
- 根级 CI 已建立，但尚未配置为受保护分支的强制 required check。
- 真实历史数据库和运行输出被 Git 忽略，无法仅靠仓库 CI 完成五类内容质量验收。
- 历史 README、计划或代码注释可能仍包含迁移前路径和旧产品定位，需要持续检索。
- `dbstore/README.md` 中的数据库大小和行数是某一时点快照，不应被视为持续准确的运行指标。

## 归档约定

- 被替换的计划稿、样板和一次性报告不再作为 `docs/` 常驻入口。
- 需要旧版本细节时，优先从 Git 历史恢复。
- legacy 代码在归档前必须保留最后可用输入、输出、环境、测试和恢复说明。
