# v0.29 数据库实时报告与链路收口实施计划

> **执行要求：** 实施时使用 `superpowers:test-driven-development`，按任务顺序完成；所有修改保持未提交，除非用户另行授权提交。

**目标：** 将 SQLite 建成新闻、确认状态、趋势和每日整合的唯一事实源，将 `/presentation` 收口为唯一实时新闻报告页面，并在稳定切换后删除重复页面及未继续使用的 PresentationPack、Handoff 和 Materials 链路。

**架构：** 业务只依赖 Repository 接口，首期使用 SQLite，后续可增加 PostgreSQL 适配器。采集与人工确认实时写库，`/presentation` 查询数据库当前状态；`selected.json`、`synthesis_pack.json`、`topic_index.json` 和 `evidence_index.json` 只作为完整校验后发布的每日快照，不再驱动页面状态。

**技术栈：** Python 3.12、SQLite、Python 标准库 HTTP 服务、原生 ES Modules、CSS、pytest、Playwright。

---

## 已完成基线与边界

- v0.25 的多源采集、v0.26 的跨日趋势、v0.27 的研究质量和 v0.28 的只读 MCP 已经完成，本计划迁移并保留这些能力，不重复实现。
- `/presentation` 是最终唯一新闻报告页面；数据库实时报告稳定后删除重复的 `/synthesis` 页面。
- 页面自动读取数据库当前数据；人工确认立即改变数量和列表，LLM 摘要异步追赶当前数据版本。
- 同一篇文章重复采集只增加观测记录；同一事件的不同来源分别保留，并聚合到同一个主题。
- 业务日期按 `Asia/Shanghai` 的确认日期确定；当天可编辑，历史日期默认只读，显式修订产生新的快照编号。
- 每日 JSON 快照由“完成今日整合”触发；服务启动或跨日采集时补偿处理未关闭日期。
- 现有旧 JSON 和旧数据库只迁移、不自动删除；冻结的 `/production` 不扩展新功能。
- 首期只实现 SQLite，但不得让业务、API 或页面直接依赖 `sqlite3`；PostgreSQL 后续通过 Repository 适配器接入。

## 目标数据模型

统一数据库默认位于项目根目录 `news_store.db`，包含以下表：

| 表 | 关键约束 | 职责 |
|---|---|---|
| `schema_migrations` | `version` 主键 | 记录数据库结构版本 |
| `sources` | `id` 主键 | 来源身份和启用状态 |
| `collection_runs` | `id` 主键 | 一次完整采集批次 |
| `collection_source_results` | `(run_id, source_id)` 唯一 | 每个来源在批次中的结果 |
| `news_items` | `id` 主键，`dedup_key` 唯一 | 去重后的新闻事实 |
| `news_observations` | `(run_id, news_item_id)` 唯一 | 排名、热度和观察时间 |
| `story_clusters` | `id` 主键 | 跨来源事件身份 |
| `cluster_members` | `(cluster_id, news_item_id)` 唯一 | 主题与多来源证据关系 |
| `daily_integrations` | `business_date` 唯一 | 当日状态、数据版本和快照编号 |
| `integration_items` | `(integration_id, news_item_id)` 唯一 | 确认、拒绝和稍后决定 |
| `synthesis_runs` | `(integration_id, source_version)` 唯一 | 异步摘要任务和结果 |
| `artifact_snapshots` | `(integration_id, snapshot_no)` 唯一 | 不可变快照位置和校验和 |
| `legacy_imports` | `source_path` 主键 | 旧数据幂等导入记录 |

去重键按以下顺序生成：来源外部 ID；去除跟踪参数后的规范化 URL；`source_id + 规范化标题 + 发布日期` 的 SHA-256。SQLite 专属 WAL、busy timeout、事务开启方式和 SQL 占位符只允许出现在 SQLite 适配器中。

## 任务 1：建立数据库模型、迁移器和 Repository 契约

**主要文件：**

- 新增：`src/news_from_ai/storage/news_store/models.py`
- 新增：`src/news_from_ai/storage/news_store/repository.py`
- 新增：`src/news_from_ai/storage/news_store/sqlite.py`
- 新增：`src/news_from_ai/storage/news_store/migrations.py`
- 新增：`src/news_from_ai/storage/news_store/dedup.py`
- 修改：`src/news_from_ai/storage/paths.py`
- 新增：`tests/test_news_store.py`

- [ ] 先增加失败测试，锁定建库、重复执行迁移、Repository 基本读写、事务回滚和并发版本递增行为。
- [ ] 使用不可变领域模型定义新闻、观测、每日整合、决定、摘要任务和快照元数据；时间在领域层使用 UTC `datetime`，由适配器负责持久化编码。
- [ ] 定义面向业务动作的 Repository 协议，不暴露 SQL、连接对象或 SQLite row。
- [ ] 实现 SQLite schema migration；启用 foreign keys、WAL 和有限 busy timeout，不依赖 SQLite 以外的业务语义。
- [ ] 实现 `make_dedup_key` 和 URL 规范化：主机名小写、删除 fragment、默认端口和 `utm_*`、`fbclid`、`gclid` 等跟踪参数。
- [ ] 为 `DatePaths` 增加 `news_store_db`，保留旧数据库路径供迁移读取。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q tests/test_news_store.py
```

## 任务 2：将采集、去重和趋势迁移到统一数据库

**主要文件：**

- 修改：`src/news_from_ai/acquisition/adapter.py`
- 修改：`src/news_from_ai/curation/pipeline.py`
- 修改：`src/news_from_ai/curation/clusters.py`
- 修改：`src/news_from_ai/trend/compute.py`
- 修改：`src/news_from_ai/cli.py`
- 修改：`tests/test_cli_collect_v025.py`
- 修改：`tests/test_trend_v026.py`

- [ ] 先增加失败测试：同一来源重复采集不新增 `news_items`，但新增 observation；不同来源相同事件保留独立新闻并进入同一 cluster。
- [ ] 每次采集创建 `collection_runs`，每个来源写 `collection_source_results`；单来源失败不回滚其他来源结果。
- [ ] 将 RawItem 及候选展示所需字段写入 `news_items`；来源专属扩展放入经过编码边界处理的 metadata。
- [ ] 将原 `seen_titles.db`、`story_clusters.db` 的读写改为 Repository；趋势计算只通过 Repository 读取 cluster 和 observation。
- [ ] `raw.json`、`candidate.json` 和 `localized_candidate.json` 在迁移期继续作为兼容导出，但不再作为页面或业务状态权威。
- [ ] 保持 v0.25–v0.28 现有 API 字段、排序稳定性、错误隔离和趋势状态语义。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_cli_collect_v025.py \
  tests/test_hn_source_adapter.py \
  tests/test_trend_v026.py
```

## 任务 3：将人工确认改为数据库短事务

**主要文件：**

- 修改：`src/news_from_ai/features/selection/service.py`
- 修改：`src/news_from_ai/serve/api/selection.py`
- 修改：`src/news_from_ai/serve/static/js/pages/workbench.js`
- 修改：`tests/test_v0147_selection_api.py`
- 修改：`tests/test_v0147_fixes.py`

- [ ] 先增加回归测试，复现“加入整合后选择内容变化但生成 ID 不变，旧整合包仍被判断为最新”的当前缺陷。
- [ ] `GET /api/selection/candidates` 从 Repository 返回当前候选及决定，不再拼装 JSON 状态。
- [ ] `POST /api/selection/decision` 在一个事务中 UPSERT 当天决定、递增 `daily_integrations.version`，并创建或合并当前版本的 pending synthesis run。
- [ ] 确认、取消确认、拒绝和稍后看都必须同步更新当天成员关系；空选择是合法状态，不保留幽灵 selected 条目。
- [ ] 简单决定不占用全局长任务锁；并发由 Repository 事务保证，不允许 version 丢失。
- [ ] API 成功响应返回当天 `business_date`、新 `version`、已确认数量和决定状态；工作台用响应立即更新状态。
- [ ] 将按钮提示改为“已加入当前整合，摘要更新中”，避免暗示已发布 JSON 快照已经更新。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_v0147_selection_api.py \
  tests/test_v0147_fixes.py
npm test
```

## 任务 4：实现可恢复的异步 Synthesis 和实时查询 API

**主要文件：**

- 修改：`src/news_from_ai/features/synthesis/service.py`
- 新增：`src/news_from_ai/features/synthesis/worker.py`
- 新增：`src/news_from_ai/features/synthesis/live_view.py`
- 修改：`src/news_from_ai/serve/api/synthesis.py`
- 修改：`src/news_from_ai/serve/server.py`
- 修改：`tests/test_synthesis_service.py`
- 新增：`tests/test_synthesis_live_api.py`

- [ ] 先增加失败测试，覆盖数据立即可见、摘要版本落后、连续决定合并、任务失败重试、过期任务竞争和服务重启恢复。
- [ ] 新增 `GET /api/synthesis/live?date=YYYY-MM-DD`，返回日期、open/closed 状态、version、更新时间、实时主题和新闻，以及 `pending|ready|failed` 摘要状态。
- [ ] 新增 `GET /api/synthesis/version?date=YYYY-MM-DD`，只返回日期、version、更新时间和摘要状态，供页面轮询。
- [ ] 规则主题直接来自当前 integration items 和 cluster；只有 `source_version == daily_integrations.version` 的 LLM 摘要可以标记 ready 并展示。
- [ ] 后台使用单 worker 处理数据库中的 pending run；连续决定防抖并合并到最新 version，启动时把遗留 running 任务安全恢复为 pending。
- [ ] 保留 `POST /api/synthesis/build` 作为当前版本的显式重试入口；人工决定成功不依赖 LLM 成功。
- [ ] `GET /api/synthesis/pack`、topics 和 evidence 在切换完成前继续读取已发布快照，不混入未发布实时数据。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_synthesis_service.py \
  tests/test_synthesis_live_api.py \
  tests/test_research_quality_v027.py
```

## 任务 5：实现每日快照、关闭日期和历史修订

**主要文件：**

- 新增：`src/news_from_ai/features/synthesis/snapshot.py`
- 修改：`src/news_from_ai/serve/api/synthesis.py`
- 修改：`src/news_from_ai/storage/paths.py`
- 新增：`tests/test_synthesis_snapshot.py`

- [ ] 先增加失败测试，覆盖摘要未就绪时拒绝关闭、完整发布、生成失败保留旧快照、跨日补偿和历史 reopen。
- [ ] 新增 `POST /api/synthesis/close`；只有当前 version 的摘要 ready 时才允许关闭，否则返回可识别的 409 错误。
- [ ] 在临时目录生成 `review_decisions.json`、`selected.json`、`synthesis_pack.json`、`topic_index.json` 和 `evidence_index.json`，完整校验后一次发布。
- [ ] 不可变快照写入 `output/<date>/snapshots/r<snapshot_no>/`，随后原子更新顶层兼容文件；数据库记录相对路径、source version 和 SHA-256。
- [ ] 新增 `POST /api/synthesis/reopen`；只允许显式修订历史日期，并递增 snapshot number，不覆盖旧快照。
- [ ] 服务启动或新一天首次采集时处理旧 open 日期；摘要失败则保留 open 并报告原因，不发布半套文件。
- [ ] 不建立与 `production_state.json` 竞争的制作状态；快照编号仅由 `daily_integrations` 管理。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_synthesis_snapshot.py \
  tests/test_synthesis_service.py
```

## 任务 6：迁移 `/presentation` 为唯一实时新闻报告页面

**主要文件：**

- 修改：`src/news_from_ai/serve/templates/presentation.html`
- 新增：`src/news_from_ai/serve/static/css/presentation.css`
- 新增：`src/news_from_ai/serve/static/js/pages/presentation.js`
- 修改：`tests/test_v018_frontend_contracts.py`
- 修改：`tests/browser/smoke.spec.ts`

- [ ] 先更新页面契约测试：页面只保留“刷新新闻事实”一个主按钮、日期/版本/摘要状态、Markdown 下载链接和报告挂载节点。
- [ ] 页面打开后自动调用 live API；每 5 秒调用 version API，仅在 version 变化时重新读取完整报告。
- [ ] 报告章节固定为：摘要统计、跨主题洞察、逐主题事实与证据、影响/风险/机会、冲突与待确认问题、建议行动、研究质量。
- [ ] 同一事件显示为一个主题，保留每条来源、URL、置信度、验证状态和证据摘录；摘要 pending 或 failed 时展示明确状态，不复用旧摘要冒充当前结果。
- [ ] 页面和 Markdown 使用同一规范化对象；Markdown 在浏览器即时生成，文件名为 `ai-news-report-YYYY-MM-DD.md`，不写服务端文件。
- [ ] 所有不可信展示文本使用 `textContent`；外链只接受 `http:` 或 `https:`，并设置 `target="_blank"` 和 `rel="noopener noreferrer"`。
- [ ] 销毁页面或切换日期时停止轮询；避免重复 timer、并发请求和离开页面后的 DOM 更新。
- [ ] 运行并确认通过：

```bash
node --check src/news_from_ai/serve/static/js/pages/presentation.js
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q tests/test_v018_frontend_contracts.py
npx playwright test tests/browser/smoke.spec.ts
```

## 任务 7：合并页面入口并删除重复 `/synthesis` 页面

**主要文件：**

- 修改：`src/news_from_ai/serve/api/pages.py`
- 修改：`src/news_from_ai/serve/templates/workbench.html`
- 修改：`src/news_from_ai/serve/static/js/pages/workbench.js`
- 删除：`src/news_from_ai/serve/templates/synthesis.html`
- 删除：`src/news_from_ai/serve/static/css/synthesis.css`
- 删除：`src/news_from_ai/serve/static/js/pages/synthesis.js`
- 修改：`tests/test_v023_synthesis_preview_page.py`

- [ ] 将工作台报告入口及整合成功跳转统一改为 `/presentation`。
- [ ] 删除 `GET /synthesis` 页面路由和静态资源，但保留 `/api/synthesis/*` 领域接口。
- [ ] 检查 hash 直达、浏览器前进/后退、刷新、轮询恢复和已删除 DOM 的遗留引用。
- [ ] 使用搜索确认生产页面中没有残留 `/synthesis` 导航：

```bash
rg -n 'href="/synthesis"|location\.(assign|href).*synthesis|templates/synthesis' src tests
```

- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_v023_synthesis_preview_page.py \
  tests/test_v018_frontend_contracts.py
npm test
```

## 任务 8：幂等导入现有 JSON 和旧 SQLite 数据

**主要文件：**

- 新增：`src/news_from_ai/storage/news_store/legacy_import.py`
- 修改：`src/news_from_ai/cli.py`
- 新增：`tests/test_storage_migrate_cli.py`

- [ ] 先增加失败测试，覆盖 dry-run、首次导入、重复执行、文件哈希冲突、单日期事务回滚和导入后数据等价性。
- [ ] 新增命令：

```bash
news-ai storage migrate-json --all-dates --dry-run
news-ai storage migrate-json --all-dates
```

- [ ] 导入 raw、candidate、localized candidate、review decisions、selected、synthesis pack、topic/evidence index、seen、cluster 和趋势数据。
- [ ] `legacy_imports` 记录相对路径、SHA-256 和导入时间；相同哈希跳过，不同哈希停止并给出处理建议。
- [ ] 每个日期独立事务；损坏文件不能留下半导入日期，也不能影响其他已完成日期。
- [ ] 迁移命令不修改、不移动、不删除旧文件；数据库校验通过后再切换页面和业务读取，不保留长期 JSON fallback。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q tests/test_storage_migrate_cli.py
```

## 任务 9：删除旧 Presentation、Handoff 和 Materials 链路

**主要文件：**

- 删除：`src/news_from_ai/features/presentation/`
- 删除：`src/news_from_ai/features/materials_manifest.py`
- 删除：`src/news_from_ai/features/materials_bundle.py`
- 删除：`src/news_from_ai/serve/api/presentation.py`
- 删除：`src/news_from_ai/serve/api/handoff.py`
- 修改：`src/news_from_ai/features/editorial_quality.py`
- 修改：`src/news_from_ai/serve/api/status.py`
- 修改：`src/news_from_ai/serve/api_validation.py`

- [ ] 先调整契约测试，锁定保留的 Synthesis、研究质量、趋势和冻结 production 能力，再删除旧领域代码。
- [ ] 删除 PresentationPack、Deck、Assets、Handoff、Materials 的服务端实现、路由、状态字段和导出入口。
- [ ] 从 `editorial_quality.py` 删除只服务于 PresentationPack 的规划逻辑；保留 Synthesis 主题增强、证据质量和跨主题洞察。
- [ ] 从 `DatePaths` 删除旧 presentation/handoff/materials 路径，但不得删除 Synthesis 快照路径和冻结 production 路径。
- [ ] 删除对应测试时，将仍有价值的证据质量、路径安全和完整组合校验迁移到 Synthesis 快照测试，不以删测试代替保留行为。
- [ ] 不自动删除用户磁盘中已经存在的旧产物。
- [ ] 使用搜索确认生产代码没有残留导入：

```bash
rg -n "features\.presentation|materials_manifest|materials_bundle|presentation_handoff|presentation_pack_state" src tests
```

## 任务 10：收口 CLI、MCP 和公共状态契约

**主要文件：**

- 修改：`pyproject.toml`
- 删除：`src/news_from_ai/cli_v020.py`
- 修改：`src/news_from_ai/mcp/server.py`
- 修改：`tests/test_mcp_v028.py`
- 修改：`tests/test_mcp_security_v028.py`
- 修改：`tests/test_contract_v012.py`
- 修改：`tests/test_serve_api.py`

- [ ] 将 `news-ai` 入口直接指向 `news_from_ai.cli:main`，把 storage migration 命令合入主 CLI。
- [ ] 删除 handoff、materials 命令和 MCP 的 `get_bundle`、`get_handoff`。
- [ ] 保留 `list_dates`、`get_topics`、`search_evidence`，改为通过只读 Repository 查询，不触发采集、生成、修复或版本更新。
- [ ] `list_dates` 返回数据库中的 integration 日期、open/closed 状态和当前 version，不再依赖旧下游 revision。
- [ ] 状态 API 只报告数据库、Synthesis 快照和冻结 production 的有效状态，不暴露数据库绝对路径或连接信息。
- [ ] 保持 MCP 根目录权限边界、路径越界拒绝、损坏数据处理和敏感信息过滤。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_mcp_v028.py \
  tests/test_mcp_security_v028.py \
  tests/test_contract_v012.py \
  tests/test_serve_api.py
```

## 任务 11：同步稳定文档

**主要文件：**

- 修改：`README.md`
- 修改：`docs/architecture.md`
- 修改：`docs/history.md`
- 修改：`docs/README.md`
- 修改：`src/news_from_ai/serve/templates/production.html`

- [ ] README 将当前数据流更新为“采集入库 → 人工确认 → 实时报告 → 每日 Synthesis 快照”，并记录 storage migration 命令。
- [ ] `docs/architecture.md` 记录数据库事实源、Repository 边界、实时与快照语义、日期/version/snapshot number 权威及 PostgreSQL 适配方式。
- [ ] `docs/history.md` 保留 v0.25–v0.28 已完成结果；v0.29 完成后记录数据库切换、页面收口和旧领域删除，不复制实施过程。
- [ ] `docs/README.md` 继续只索引一份当前计划；不得新增平行进度报告或完成总结。
- [ ] 更新冻结 production 文案，删除指向已移除 Handoff/Materials 的说明，但不增加制作功能。

## 任务 12：完整验证与人工验收

- [ ] 执行完整门禁：

```bash
git diff --check
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run --extra dev ruff check src tests
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run --extra dev mypy src
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q
npm test
```

- [ ] 在真实浏览器中验证：重复采集去重、加入与取消整合、跨标签页 5 秒刷新、日期切换、摘要 pending/ready/failed、Markdown 下载和历史只读。
- [ ] 模拟并发确认、服务重启、摘要失败、快照发布失败和跨日补偿，确认无丢失更新、旧摘要冒充或半套产物。
- [ ] 对迁移前后逐日期比较新闻数、确认数、主题数、事实数和来源 URL，确认迁移等价且旧文件未改变。
- [ ] 检查 `/presentation` 的 hash 直达、前进/后退、刷新后轮询、已删除 DOM 引用和按钮状态。
- [ ] 审查最终差异中的兼容性、安全暴露、迁移断层、文档漂移和测试缺口；自动化测试通过不能替代该审查。

## 完成标准

- SQLite 是新闻、观察、确认、趋势和当日整合状态的唯一事实源。
- `/presentation` 是唯一实时新闻报告页面；`/synthesis` 页面已删除，Synthesis API 和研究质量能力保留。
- 人工确认后实时报告立即更新，LLM 摘要异步追赶且版本可判定。
- 每日快照完整、可校验、不可变，失败时保留上一套完整结果。
- 旧 PresentationPack、Assets、Handoff、Materials 及其公共入口无生产代码残留。
- 基础只读 MCP、趋势、多源采集和冻结 production 保持可用。
- 后续 PostgreSQL 只需新增 Repository 适配器和迁移实现，不需要改写业务、API 或页面。
- 完整自动化门禁和真实浏览器验收全部通过。
