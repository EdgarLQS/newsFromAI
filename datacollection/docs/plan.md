# v0.31 ChatGPT 原生重构与产品收缩实施计划

> **当前状态：阶段 0 已完成；阶段 1 的代码、自动门禁和验收工具已完成，等待用户本机真实历史数据的五类 ChatGPT 验收。** 在真实样本门禁通过前，不进入 UI 删除、数据库迁移、默认启动调整或 legacy 归档。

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
- 未经验证增加 TTS、转场、模板市场或发布包功能。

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

## 4. 数据权威与候选契约

`dbstore/news_store.db` 是新闻事实、来源观察、人工决定和每日状态的主要事实源。LLM 摘要、评分、趋势观点和演示内容属于派生结果，不覆盖事实字段。

候选批次结构：

```text
schemaVersion
date
generatedAt
candidates[]
```

每条候选必填：

```text
id
title
url
source
firstSeenAt
```

可选字段包括发布时间、作者、热度、评论数、语言、原始摘要、正文摘录、标签、重复组和证据。

- Schema：[`../examples/chatgpt-candidates.schema.json`](../examples/chatgpt-candidates.schema.json)
- 示例：[`../examples/chatgpt-candidates.example.json`](../examples/chatgpt-candidates.example.json)
- 字段盘点：[`candidate-contract.md`](candidate-contract.md)

过渡规则：

- `candidate.json` 定义当天候选成员关系；
- `news_store.db` 补充稳定 ID、原始事实、正文、作者、标签、热度和证据；
- 主库不存在或单条无法匹配时，只读降级到候选文件并输出警告；
- 不读取 `/presentation` DOM、Handoff、Manifest 或 Bundle；
- 不创建数据库、不运行迁移、不修改 daily version 或 snapshot；
- 不导出 display title/summary、本地评分、密钥或个人路径。

## 5. 阶段实施

## 阶段 0：建立基线与冻结扩张 — 已完成

- [x] 记录三个子项目入口、端口、输入、输出、数据库和测试命令；
- [x] 标记 `datatoppt`、`ppttovideo`、`/presentation`、`/production` 为 legacy / frozen-compatible；
- [x] 明确唯一主线是 ChatGPT 新闻数据底座；
- [x] 将包版本从错误的 `0.29.0` 修正为 `0.30.0`；
- [x] 补充运行产物忽略和备份规则；
- [x] 新增产品边界、ChatGPT 工作流、候选 Schema 和示例；
- [x] 修正文档中的测试执行目录。

阶段 0 没有修改数据库 schema、默认启动行为或 legacy 功能。

## 阶段 1：证明 ChatGPT 原生闭环 — 真实数据验收待执行

### 5.1 已完成：数据接口

- [x] 盘点 Repository、CandidateFile、现有 API、CLI 和 MCP 字段；
- [x] 记录候选文件与主库的字段映射和缺口；
- [x] 修复 MCP 在 monorepo 中错误查找根目录 `news_store.db` 的问题；
- [x] MCP 优先读取 `dbstore/news_store.db`，保留旧根目录布局一个兼容周期；
- [x] 实现只读候选导出，不依赖 Presentation/Handoff/Materials；
- [x] 新增 `news-ai --root .. candidates export --date YYYY-MM-DD`；
- [x] 支持标准输出和 `--output` 原子写入；
- [x] 数据库不存在时不创建数据库；
- [x] 阻断非法日期、日期不一致、非法 URL 和规范化重复 URL；
- [x] 正文限制 6000 字符，摘要限制 2000 字符；
- [x] 阻断个人绝对路径、显式密钥/授权信息和敏感 URL 查询参数；
- [x] 保证旧命令继续转发到原 `cli.main`；
- [x] `python -m news_from_ai` 与安装后的 `news-ai` 使用同一入口。

### 5.2 已完成：历史样本自动化

- [x] 新增五类历史样本推荐：正常、高热 HN、重复、稀疏、不完整；
- [x] 推荐日期互不重复，不足时明确标记 `unavailable`；
- [x] 指标包括数据库匹配、摘要/正文/证据覆盖、HN 热度、重复和不完整比例；
- [x] 新增 `news-ai --root .. validation samples`；
- [x] 支持 JSON 和 Markdown 验收矩阵；
- [x] 新增 `news-ai --root .. validation prepare --output-dir ...`；
- [x] 一键生成 manifest、矩阵和各场景候选 JSON；
- [x] 验收包拒绝覆盖非空目录；
- [x] manifest 不记录本地绝对路径；
- [x] 新增验证结果 Schema、虚构示例和本地执行手册。

### 5.3 已完成：代码与自动门禁

- [x] 将不会执行的 `datacollection/.github/workflows/ci.yml` 迁移到仓库根目录；
- [x] 根 workflow 覆盖 `main`、`agent/**` 和面向 `main` 的 PR；
- [x] 配置 Python 3.12、Node 24、Ruff、mypy、pytest 和 Playwright；
- [x] 修复 SQLite 父目录创建、合仓路径断言、写锁重复释放和回调类型问题；
- [x] 新增候选导出、隐私、MCP 路径、样本推荐和验收包测试；
- [x] whitespace 检查通过；
- [x] Ruff 通过；
- [x] mypy：137 个源文件无错误；
- [x] pytest：1066 通过、4 跳过；
- [x] Playwright：2 通过；
- [x] Python job 与浏览器 job 均成功。

自动门禁基线：GitHub Actions run `29148649751`，提交 `d186cd2ddf82c73e17ebe35fb8259958b550f5e4`。详细演进和修复分类见 [`history.md`](history.md)。

### 5.4 待执行：用户本机真实数据验收

真实运行数据位于 Git 忽略目录，仓库 CI 无法访问：

```text
output/datacollection/
dbstore/news_store.db
```

在用户本机执行：

```bash
cd datacollection
python -m pip install -e ".[dev]"
news-ai --root .. validation prepare \
  --output-dir ../output/chatgpt-validation/run-YYYY-MM-DD
```

然后：

- [ ] 检查真实候选与主库匹配率；
- [ ] 确认可编辑安装后的新命令可用；
- [ ] 执行正常完整日；
- [ ] 执行高热度 HN 日；
- [ ] 执行多来源重复日；
- [ ] 执行稀疏日；
- [ ] 执行抓取不完整或证据冲突日；
- [ ] 为每个样本填写结构化验证结果；
- [ ] 记录输入完整性、人工修订量、事实问题、证据问题和失败原因；
- [ ] 对比 ChatGPT 链路与当前本地链路。

完整操作见 [`chatgpt-validation.md`](chatgpt-validation.md)。

### 5.5 阶段 1 退出门禁

- 至少 4/5 个样本无需修改采集数据库即可完成；
- 每条最终新闻可回溯导出 ID 和原始 URL；
- 正常样本最终选择 5～10 条，规范化 URL 无重复；
- 摘要事实可由候选数据或补充研究支持；
- 人工主要做取舍和风格调整，而不是修复数据缺失；
- PPT 可直接生成或只需小幅修改；
- 自动门禁保持通过。

失败时只补数据契约、来源证据或确定性导出，不恢复扩张本地 AI 工作台。

## 阶段 2：候选导出生产化

仅在阶段 1 真实样本退出门禁通过后继续：

- [ ] 根据真实匹配率调整匹配策略；
- [ ] 明确同一来源多次 observation 的热度和首次时间规则；
- [ ] 规范化 HN comments metadata 键；
- [ ] 增加正式 Schema 自动校验或等价契约测试；
- [ ] 提供旧 candidate/selected/synthesis 输出字段映射；
- [ ] 验证相同数据库与候选快照产生确定性等价输出；
- [ ] 评估是否将候选成员关系同步到现有 metadata；
- [ ] 未经再次确认不新增表、不修改 schema。

## 阶段 3：正式化只读 MCP/App

第一版目标工具：

```text
list_candidates(date, limit, source?, topic?)
get_candidate(candidate_id)
get_candidate_evidence(candidate_id)
get_recent_selected(days)
get_topic_history(topic, days)
get_user_preferences()
```

任务：

- [ ] 收口到最小结构化只读工具集合；
- [ ] 增加分页、日期、数量和输入上限；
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

主线门禁：

```bash
cd datacollection
git diff --check
ruff check src tests
mypy src
pytest -q
npm test
```

legacy 独立门禁：

```bash
cd datatoppt && npm test
cd ../ppttovideo && npm test
```

原则：

- Bug 修复必须增加回归测试；
- 新契约先写失败测试，再实现；
- 删除前先增加“核心流程不依赖该功能”的测试；
- 数据迁移必须有旧数据 fixture、失败回滚和幂等测试；
- 快速门禁控制在约 2 分钟，浏览器和媒体为独立慢测；
- 无法运行时明确记录未验证，不伪造通过。

## 7. 安全、迁移与回滚

- MCP/App 第一版只读；
- 数据库和文件访问限定在项目根目录内；
- 不向 ChatGPT 输出 API Key、Cookie、授权头、个人绝对路径或完整本地命令；
- 正文导出设置长度上限；
- 外部网页内容视为不可信输入；
- 生成图片不得冒充真实新闻照片；
- 外部写入、发布或发送必须由用户明确确认；
- 收缩顺序固定为：停止新增 → 隐藏入口 → 停止写入 → 保留只读 → 删除实现；
- 不自动删除 `dbstore/`、`output/`、历史 jobs 或用户配置；
- 旧格式读取器至少保留一个版本周期；
- 数据库变化必须先备份并提供兼容读取；
- 若 ChatGPT 闭环失败，回滚到当前三服务运行模式，只补数据底座缺口。

## 8. 必须再次确认的决策

以下动作不得自动执行：

1. 删除或归档 `datatoppt/`；
2. 删除或归档 `ppttovideo/`；
3. 停止生成任何现有权威产物；
4. 修改 SQLite schema 或合并数据库；
5. 增加 MCP 写工具；
6. 从默认启动中永久移除 legacy 服务；
7. 删除历史文件解析能力。
