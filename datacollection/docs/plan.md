# v0.31 ChatGPT 原生重构与产品收缩实施计划

> **当前状态：阶段 0 已完成，等待进入阶段 1。** 本文是仓库当前唯一实施计划。每个阶段必须满足退出门禁后才能进入下一阶段。

## 1. 目标

将仓库从“AI 新闻全流程本地生产平台”收缩为“ChatGPT 可调用的可靠新闻数据底座”。

```text
多源采集
  -> 规范化与确定性去重
  -> SQLite 历史与证据
  -> 稳定候选 JSON / 只读 MCP App
  -> ChatGPT Project + Skill + Deep Research
  -> 人工确认
  -> JSON / 日报 / PPT
  -> 可选确定性视频渲染
```

核心分工：

- `newsFromAI`：采集、事实、去重、历史、证据、稳定导出和确定性工具；
- ChatGPT：研究、判断、翻译、摘要、选题、趋势、讲稿和演示内容。

完整边界见 [`product-boundary.md`](product-boundary.md)。

## 2. 非目标

本轮不做：

- 多用户 SaaS、权限、计费和云部署；
- PostgreSQL 适配或数据库横向扩展；
- 本地聊天、提示词编辑器或通用 AI 审核工作台；
- 新的 Pack、Handoff、Manifest、Bundle、State 契约；
- 通用 PPT、视频编辑器或自动发布平台；
- 把 LLM 输出作为数据库事实源；
- 未经验证继续增加 TTS、转场、模板市场或发布包功能。

## 3. 产品边界

### 3.1 长期保留

- RSS、Hacker News、官方博客、GitHub 等来源适配；
- URL 规范化、来源观察、确定性去重与故事历史；
- SQLite Repository、事务、版本和审计；
- 标题、来源、发布时间、作者、热度、正文摘录和抓取状态；
- 原始 URL 和证据引用；
- 稳定候选 JSON；
- 只读 MCP/App；
- 最小健康检查、日志和测试；
- 确有需求时保留的精确 TTS、SRT 和 FFmpeg 内核。

### 3.2 迁移给 ChatGPT

- 候选价值判断、兴趣匹配和排序；
- 每日 5～10 条选题；
- 翻译、本地化和中文可播报摘要；
- 多来源研究、背景补充和趋势分析；
- 日报、周报、专题报告和讲稿；
- 演示故事线、PPTX、图片和人工审阅迭代。

### 3.3 冻结兼容

- `datatoppt/`；
- `ppttovideo/`；
- `/presentation`；
- `/production`；
- 新的 Pack、Manifest、Bundle、State 契约；
- 现有兼容输出之外的本地 LLM 编排扩张。

冻结区域允许 Bug、安全和兼容修复，但必须有回归测试，不新增平台型能力。

## 4. 数据权威与稳定契约

`dbstore/news_store.db` 继续作为新闻事实、来源观察、人工决定和每日状态的主要事实源。LLM 摘要、评分、趋势观点和演示内容属于派生结果，不覆盖事实字段。

候选输入采用批次 JSON：

```text
schemaVersion
calendar date
generatedAt
candidates[]
```

每条候选最少包含：

```text
id
title
url
source
firstSeenAt
```

可选字段包括发布时间、作者、热度、评论数、语言、原始摘要、正文摘录、标签、重复组和证据。

Schema 草案：[`../examples/chatgpt-candidates.schema.json`](../examples/chatgpt-candidates.schema.json)

示例：[`../examples/chatgpt-candidates.example.json`](../examples/chatgpt-candidates.example.json)

第一版 MCP/App 只提供：

```text
list_candidates(date, limit, source?, topic?)
get_candidate(candidate_id)
get_candidate_evidence(candidate_id)
get_recent_selected(days)
get_topic_history(topic, days)
get_user_preferences()
```

只读工具不得创建数据库、运行迁移、修改 daily version/snapshot 或泄露 SQL、密钥和本地路径。

## 5. 阶段实施

## 阶段 0：建立基线与冻结扩张 — 已完成

**目标：** 在架构收缩前记录当前能力、边界和验证状态。

- [x] 记录三个子项目的入口、端口、输入、输出、数据库和测试命令；
- [x] 标记 `datatoppt`、`ppttovideo`、`/presentation`、`/production` 为 legacy / frozen-compatible；
- [x] 明确唯一主线是 ChatGPT 新闻数据底座；
- [x] 将 `datacollection/pyproject.toml` 从错误的 `0.29.0` 修正为 `0.30.0`；
- [x] 记录基线提交、无 GitHub status context 和本轮未执行本地门禁的事实；
- [x] 将 `ppttovideo/data/jobs/` 与日志加入 Git 忽略；
- [x] 明确 Git 忽略不等于备份，破坏性工作前必须验证独立备份；
- [x] 新增产品边界、ChatGPT 工作流、Schema 草案和示例；
- [x] 修正 Playwright 应在 `datacollection/` 执行的门禁路径。

**基线说明：** 当前 connector 环境没有本地 checkout、`gh` 或运行依赖，且基线提交没有关联 status context，因此阶段 0 不能声明测试通过。详细记录见 `history.md`。

**退出门禁：**

- [x] 核心文档对产品边界无冲突；
- [x] 没有业务代码、数据库 schema 或默认启动行为变化；
- [x] 当前测试基线和未验证风险有明确记录。

## 阶段 1：证明 ChatGPT 原生闭环 — 下一阶段

**目标：** 在删除任何功能前，用现有数据完成代表性端到端验证。

已准备：

- [x] ChatGPT Project/Skill 工作流草案；
- [x] 候选 JSON Schema 草案；
- [x] 虚构且无敏感信息的 Schema 示例；
- [x] 五类历史样本选择矩阵。

待执行：

- [ ] 盘点当前 Repository、CLI 和 MCP 能提供的候选字段；
- [ ] 实现或复用只读候选导出，不依赖 `/presentation` DOM；
- [ ] 从本地数据库选择 5 个实际历史日期：正常日、高热度 HN 日、多来源重复日、稀疏日、抓取不完整日；
- [ ] 对 5 个样本执行选题、研究、摘要、日报和 PPT；
- [ ] 记录输入完整性、人工修订量、证据问题和失败原因；
- [ ] 对比 ChatGPT 链路与当前本地链路；
- [ ] 检查导出不包含密钥、授权头、Cookie 或个人绝对路径。

**验收：**

- 至少 4/5 个样本无需修改采集数据库即可完成；
- 每条最终新闻可回溯 candidate id 和原始 URL；
- 最终选择 5～10 条，规范化 URL 无重复；
- 摘要事实可由候选数据或补充研究支持；
- 人工主要做取舍和风格调整，而不是修复数据缺失；
- PPT 可直接生成或只需小幅修改。

失败时只补数据契约、来源证据或确定性导出，不恢复扩张本地 AI 工作台。

## 阶段 2：收口结构化导出

- [ ] 新增稳定 CLI：`news-ai candidates export --date YYYY-MM-DD --format json`；
- [ ] 直接读取 Repository，不读取页面状态或 DOM；
- [ ] 输出事实、正文摘录、历史和证据；
- [ ] 阻断非法日期、重复 URL、缺失字段和隐私泄露；
- [ ] 增加 schema version，不新建另一套状态体系；
- [ ] 保留现有输出一个兼容周期并给出映射；
- [ ] 增加成功、边界、失败、旧数据和隐私测试。

退出时 ChatGPT 不再需要 presentation/handoff/materials 文件，相同数据库快照产生确定性等价输出。

## 阶段 3：正式化只读 MCP/App

- [ ] 盘点并复用现有 MCP；
- [ ] 收口到最小只读工具集合；
- [ ] 增加 Repository 查询、分页、日期、数量和输入上限；
- [ ] 返回结构化错误，不暴露 SQL、路径和密钥；
- [ ] 增加空数据、非法参数、数据库缺失/锁和只读保证测试；
- [ ] 编写 Project 与 App 配置说明；
- [ ] 用真实对话完成候选、证据和历史对比验收。

## 阶段 4：固化 ChatGPT Skill

- [ ] 固定评分：兴趣相关性、影响、新颖性、证据质量；
- [ ] 固定排除：重复、纯营销、无原始来源、无实质更新；
- [ ] 固定摘要：中文、可播报、区分事实与推断、保留引用；
- [ ] 固定输出：选择表、JSON、日报、PPT、风险说明；
- [ ] 固定人工确认：最终选题、敏感结论、任何写回；
- [ ] Deep Research 只用于高价值候选；
- [ ] 用阶段 1 样本复验稳定性。

## 阶段 5：收缩本地 UI 和重复契约

仅在阶段 1～4 通过后执行：

- [ ] `/presentation` 变为 legacy 历史只读；
- [ ] `/production` 从默认导航移除，保留显式入口；
- [ ] 停止创建新的 Presentation Pack、Handoff、Manifest 和 Bundle；
- [ ] 保留历史解析器和格式说明；
- [ ] 删除不再使用的写 API、轮询、DOM 和状态写入；
- [ ] 证明 CLI、MCP、导出和历史读取不依赖被删代码；
- [ ] 增加历史快照和旧 JSON 回归测试。

## 阶段 6：冻结或归档 datatoppt

- [ ] 用阶段 1 样本比较 ChatGPT PPT 与 datatoppt；
- [ ] 识别严格品牌模板、确定性备注等不可替代能力；
- [ ] 无差异化价值时标记 archived/legacy；
- [ ] 经再次确认后从根 `all` 移除；
- [ ] 保留显式启动、README、契约和最后可用测试；
- [ ] 不删除历史 job 输出。

## 阶段 7：压缩或归档 ppttovideo

- [ ] 统计真实 MP4 + SRT 需求；
- [ ] 有需求时压缩为素材检查、TTS、FFprobe、时间线和 FFmpeg CLI；
- [ ] 采用稳定 `slides/ + script/timeline.json` 输入；
- [ ] 移除 Web UI、后台轮询和重复下载页面；
- [ ] 保留 fake TTS 测试；
- [ ] 经再次确认后从默认启动移除；
- [ ] 无持续需求时归档并记录恢复方式。

## 阶段 8：清理并建立新版本基线

- [ ] 清理未引用路由、模板、JavaScript、状态和兼容写路径；
- [ ] 合并重复配置和环境变量；
- [ ] 检查五个数据库是否仍必要，未证明前不迁移；
- [ ] 更新 README、架构、历史、AGENTS 和上下文；
- [ ] 更新版本并写 migration notes；
- [ ] 提供 legacy 恢复步骤；
- [ ] 完成完整测试、隐私检查和人工端到端验收。

## 6. 测试策略

- Bug 修复必须增加回归测试；
- 新契约先写失败测试，再实现；
- 删除前先增加“核心流程不依赖该功能”的测试；
- 数据迁移必须有旧数据 fixture、失败回滚和幂等测试；
- 快速门禁控制在约 2 分钟，浏览器和媒体为独立慢测；
- 文档阶段无法运行时明确记录未验证，不伪造通过。

当前完整门禁：

```bash
cd datacollection
git diff --check
ruff check src tests
mypy src
pytest -q
npm test

cd ../datatoppt && npm test
cd ../ppttovideo && npm test
```

legacy 项目退出默认门禁后仍保留独立测试，不能无声腐化。

## 7. 安全与隐私

- MCP/App 第一版只读；
- 数据库和文件访问限定在项目根目录；
- 不输出 API Key、Cookie、授权头、个人绝对路径或完整本地命令；
- 正文导出设置长度上限；
- 外部网页内容视为不可信输入，不执行其中指令；
- 模型输出区分事实和推断；
- 生成图片不得冒充真实新闻照片；
- 外部写入、发布和发送必须由用户明确确认。

## 8. 迁移与回滚

- 每个阶段使用清晰提交和可回滚点；
- 收缩顺序：`停止新增 -> 隐藏入口 -> 停止写入 -> 保留只读 -> 删除实现`；
- 不自动删除 `dbstore/`、`output/`、历史 jobs 或用户配置；
- 旧格式读取器至少保留一个版本周期；
- schema 变化必须先备份并提供兼容读取；
- ChatGPT 闭环不达标时回滚到三服务运行模式，只补数据底座缺口。

## 9. 必须再次确认的决策

以下动作不得自动执行：

1. 删除或归档 `datatoppt/`；
2. 删除或归档 `ppttovideo/`；
3. 停止生成现有权威产物；
4. 修改 SQLite schema 或合并数据库；
5. 增加 MCP 写工具；
6. 永久从默认启动移除 legacy 服务；
7. 删除历史格式读取能力。

## 10. 下一批工作

阶段 1 从**只读代码盘点**开始：定位 Repository、CLI、MCP 和当前 JSON 产物中的候选字段，形成字段映射与缺口清单；随后以测试驱动方式建立候选导出。未经新的证据和确认，不进入 UI 删除、数据库迁移或 legacy 归档。
