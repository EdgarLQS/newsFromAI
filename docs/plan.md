# `/presentation` 新闻整合报告重构实施计划

> **执行要求：** 实施时先使用 `superpowers:test-driven-development`，按任务顺序完成；每个任务均保持未提交，除非用户另行授权提交。

**目标：** 将 `/presentation` 收口为基于现有 Synthesis 产物的完整只读新闻报告，并删除未发布的演示策划、Handoff 和 Materials 链路。

**架构：** `synthesis_pack.json`、`topic_index.json` 和 `evidence_index.json` 继续构成唯一结构化信息层。`/presentation` 只读取 `GET /api/synthesis/pack`，在浏览器中渲染报告并即时生成 Markdown；不新增服务端状态、revision 或导出文件。

**技术栈：** Python 3.12、标准库 HTTP 服务、原生 ES Modules、CSS、pytest、Playwright。

---

## 已确认的产品行为

- `/presentation` 是唯一新闻整合报告页面；删除重复的 `/synthesis` 页面。
- 初始页面只有一个主按钮“展示新闻事实”。加载成功后，同一按钮变为“刷新新闻事实”；失败时仍由同一按钮重试。
- 成功加载后显示普通文字链接“下载 Markdown”，不把它设计成第二个按钮。
- 报告展示现有 Synthesis 中的完整情报信息，不调用模型重新生成或润色，也不补写缺失内容。
- Markdown 在浏览器内即时生成，文件名为 `ai-news-report-YYYY-MM-DD.md`，不写入 `output/`。
- 允许直接删除旧公共接口，不提供兼容层；但不得自动删除用户磁盘中已经存在的旧产物。

## 任务 1：用测试锁定新页面契约

**主要文件：**

- 修改：`tests/test_v018_frontend_contracts.py`
- 修改：`tests/test_v023_synthesis_preview_page.py`
- 修改：`tests/browser/smoke.spec.ts`

- [ ] 将旧 presentation 编辑器断言替换为新契约：模板引用独立的 `presentation.css` 和 `presentation.js`，只存在一个主操作按钮，不再包含重新规划、保存、校验、定稿、资产或 Handoff 控件。
- [ ] 将 `/synthesis` 路由测试改为断言该路由不存在，并断言工作台导航和生成成功跳转均指向 `/presentation`。
- [ ] 增加浏览器测试，通过拦截 `/api/synthesis/pack` 验证初始态、加载态、完整报告、刷新、404/500 重试及 Markdown 下载。
- [ ] 先运行相关测试并确认它们因旧实现而失败：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_v018_frontend_contracts.py \
  tests/test_v023_synthesis_preview_page.py
npx playwright test tests/browser/smoke.spec.ts
```

## 任务 2：实现只读完整报告和 Markdown 下载

**主要文件：**

- 重写：`src/news_from_ai/serve/templates/presentation.html`
- 新增：`src/news_from_ai/serve/static/css/presentation.css`
- 新增：`src/news_from_ai/serve/static/js/pages/presentation.js`

- [ ] 将模板缩减为报告标题、日期/状态说明、返回工作台链接、唯一主按钮、隐藏的 Markdown 下载链接及报告挂载节点；模板不使用内联事件处理器或内联脚本。
- [ ] 在 `presentation.js` 中以小函数拆分 `normalizePack`、页面状态切换、报告 DOM 构建、Markdown 构建和下载；单个函数尽量不超过 50 行。
- [ ] 点击主按钮时调用 `apiGet("/api/synthesis/pack")`；加载期间禁用按钮，成功后显示报告与下载链接，空包和异常均显示明确原因并保留同一重试按钮。
- [ ] 报告章节顺序固定为：摘要统计、跨主题洞察、逐主题事实与证据、影响/风险/机会、冲突与待确认问题、建议行动、研究质量。
- [ ] 每个主题展示现有字段：标题、摘要、重要性、实体、事件类型、关键事实、来源名称、来源 URL、置信度、验证状态、证据摘录、重要原因、影响对象、风险、机会、冲突主张、未解问题、观察项和推荐用途；空数组和空字段不渲染。
- [ ] 所有不可信展示文本使用 `textContent` 创建 DOM；外链只接受 `http:` 或 `https:`，并设置 `target="_blank"` 与 `rel="noopener noreferrer"`。
- [ ] 页面和 Markdown 使用同一规范化数据对象；Markdown 正确转义标题、列表文本和链接目标，并保持与页面相同的章节与信息顺序。
- [ ] 使用 `Blob` 和临时 object URL 下载 `text/markdown;charset=utf-8`，下载后释放 URL；日期缺失时使用 `current` 作为文件名日期段。
- [ ] 验证 JavaScript 语法及新页面测试：

```bash
node --check src/news_from_ai/serve/static/js/pages/presentation.js
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_v018_frontend_contracts.py
npx playwright test tests/browser/smoke.spec.ts
```

## 任务 3：合并页面入口并清理旧 Web 操作

**主要文件：**

- 修改：`src/news_from_ai/serve/api/pages.py`
- 修改：`src/news_from_ai/serve/router.py`
- 修改：`src/news_from_ai/serve/templates/workbench.html`
- 修改：`src/news_from_ai/serve/static/js/pages/workbench.js`
- 删除：`src/news_from_ai/serve/templates/synthesis.html`
- 删除：`src/news_from_ai/serve/static/css/synthesis.css`
- 删除：`src/news_from_ai/serve/static/js/pages/synthesis.js`
- 删除：`src/news_from_ai/serve/api/presentation.py`
- 删除：`src/news_from_ai/serve/api/handoff.py`

- [ ] 保留 `GET /presentation` 页面路由，移除 `GET /synthesis` 页面路由及其模板加载逻辑。
- [ ] 工作台中的“整合预览”入口和同步/异步 Synthesis 成功跳转统一改为 `/presentation`。
- [ ] 从路由聚合器删除 presentation 与 handoff API 注册；确认所有 `/api/presentation/*` 和 `/api/presentation/export/*` 路由均不再暴露。
- [ ] 删除旧 synthesis 页面资源，并用 `rg` 检查模板、静态脚本和路由中不存在残留 `/synthesis` 导航或 presentation 写接口引用。
- [ ] 运行页面、路由和工作台相关回归测试。

## 任务 4：删除演示、Handoff 和 Materials 领域链路

**主要文件：**

- 删除：`src/news_from_ai/features/presentation/`
- 删除：`src/news_from_ai/features/materials_manifest.py`
- 删除：`src/news_from_ai/features/materials_bundle.py`
- 修改：`src/news_from_ai/features/editorial_quality.py`
- 修改：`src/news_from_ai/storage/paths.py`
- 修改：`src/news_from_ai/serve/api/status.py`
- 修改：`src/news_from_ai/serve/api_validation.py`

- [ ] 删除 presentation schema/service/assets/handoff/validator，以及 Materials Manifest/Bundle 的导出和校验实现。
- [ ] 从 `editorial_quality.py` 删除只为 PresentationPack 服务的规划、校验和质量计算逻辑；保留 Synthesis 主题增强、证据质量和跨主题洞察能力。
- [ ] 从 `DatePaths` 删除 presentation、deck、asset、handoff、materials 相关属性与 revision 解析，保留 Synthesis、趋势和冻结的 legacy production 路径。
- [ ] 从 `/api/status` 及其响应校验器删除对应 artifacts 和 stages；Synthesis ready 仍要求 `synthesis_pack.json`、`topic_index.json`、`evidence_index.json` 完整存在。
- [ ] 删除以旧产物为测试目标的 Presentation、Handoff、Materials 测试；将仍有价值的 Synthesis 研究质量用例迁移到 Synthesis 测试中，不以删测试代替保留核心质量行为。
- [ ] 使用以下搜索确认生产代码不再导入被删除模块：

```bash
rg -n "features\.presentation|materials_manifest|materials_bundle|presentation_handoff|presentation_pack_state" src tests
```

预期结果仅允许出现在明确说明历史的文档或测试夹具迁移说明中，生产代码必须为零。

## 任务 5：收口 CLI、MCP 和状态契约

**主要文件：**

- 修改：`pyproject.toml`
- 删除：`src/news_from_ai/cli_v020.py`
- 修改：`src/news_from_ai/mcp/server.py`
- 修改：`tests/test_mcp_v028.py`
- 修改：`tests/test_contract_v012.py`
- 修改：`tests/test_serve_api.py`

- [ ] 将 `news-ai` 入口点直接指向 `news_from_ai.cli:main`，删除 `handoff`、`materials` 命令包装器及其 CLI 测试。
- [ ] MCP 删除 `get_bundle` 和 `get_handoff`，保留 `list_dates`、`get_topics`、`search_evidence`。
- [ ] `list_dates` 只根据 selected 和 Synthesis 产物报告可用日期，不再读取或返回 revision、presentation state 或 materials bundle。
- [ ] 更新状态 API、MCP 和 CLI 的契约测试，明确被删除命令、工具和字段不再存在。
- [ ] 运行 CLI、MCP、状态 API 及 Synthesis 相关测试，确认删除链路未影响采集、筛选和整合主流程。

## 任务 6：同步稳定文档和冻结页面文案

**主要文件：**

- 修改：`README.md`
- 修改：`docs/architecture.md`
- 修改：`docs/history.md`
- 修改：`src/news_from_ai/serve/templates/production.html`

- [ ] 将主数据流更新为 `RawItem -> CandidateItem -> Synthesis`，删除 presentation/handoff/materials 产物和 CLI 说明。
- [ ] 记录 `/presentation` 为完整只读报告入口，Markdown 为浏览器即时下载，不是服务端权威产物。
- [ ] 在历史文档中说明未发布的演示与 Materials 设计已被 Synthesis 直接展示方案取代；不要把旧契约继续描述为当前稳定能力。
- [ ] 更新冻结的 `/production` 说明，移除指向已删除 assets/handoff 能力的文案，但不新增制作功能。
- [ ] 用 `rg` 检查 README、架构、当前计划以外的有效文档没有把已删除链路描述为当前能力。

## 任务 7：完整验证与人工验收

- [ ] 执行完整门禁：

```bash
git diff --check
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run --extra dev ruff check src tests
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run --extra dev mypy src
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q
npm test
```

- [ ] 在真实浏览器中验证 `/presentation`：初始只有一个主按钮；点击后完整渲染当天报告；刷新不产生服务端文件；来源链接安全；下载文件名和内容正确。
- [ ] 模拟无 Synthesis、损坏响应和服务器错误，确认页面给出原因且同一按钮可重试，不出现第二个主操作。
- [ ] 比较页面与下载 Markdown，确认章节、事实、来源、分析、建议和质量指标一致。
- [ ] 审查最终差异，确认没有删除 legacy production 的冻结能力、没有自动清理用户旧产物、没有泄漏绝对路径或本地命令。

## 完成标准

- `/presentation` 只负责展示现有新闻整合结果和下载同内容 Markdown。
- `/synthesis`、PresentationPack、Assets、Handoff、Materials、revision 及其公开入口均已删除，无生产代码残留引用。
- Synthesis 的事实、证据质量和 MCP 基础查询能力保持可用。
- 所有自动化门禁通过，并完成人工浏览器验收。
