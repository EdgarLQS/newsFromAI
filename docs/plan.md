# v0.30 结构化新闻 JSON 导出实施计划

> **执行要求：** 实施时使用 `superpowers:test-driven-development`，按任务顺序完成；所有修改保持未提交，除非用户另行授权提交。

**目标：** 将 `/presentation` 的 Markdown 下载替换为纯 JSON 下载，输出 5～10 条可直接上传的结构化新闻数据，并确保摘要、本地化和 HN 指标字段满足下游模板要求。

**架构：** 页面继续使用实时 `/api/synthesis/live` 渲染审核视图，新增服务端导出接口负责校验、规范化和下载。摘要质量规则收口在本地化与导出链路，HN 的作者、得分和评论数独立持久化，不再混入摘要文本。

**技术栈：** Python 3.12、SQLite Repository、Python 标准库 HTTP 服务、原生 ES Modules、pytest、Playwright。

---

## 已确认边界

- 下载文件改为纯 JSON 数组，文件扩展名为 `.json`，不再输出 Markdown 标题、统计区块或外围说明。
- `/presentation` 页面保留当前统计、主题和实时轮询展示；只有下载产物变为 JSON。
- 导出条目数必须是 5～10 条；不满足时直接阻断导出，不做静默截断。
- `title`、`url`、`source`、`summary` 必填；`publishedAt`、`author`、`score`、`comments` 可选，空值不输出。
- URL 必须唯一，且只接受 `http`/`https`；重复判断基于规范化 URL。
- `summary` 必须是可直接播报的中文摘要，长度 40～100 个中文字符，不能只包含分数、评论、作者等统计信息。
- HN 的得分和评论写入独立字段，不能再用 `Points / Comments / By` 文本代替摘要。
- 本次仅新增下载 JSON，不包含上传功能。

## 任务 1：定义 JSON 导出契约与服务端校验

**主要文件：**

- 修改：`src/news_from_ai/serve/api/synthesis.py`
- 修改：`src/news_from_ai/features/synthesis/live_view.py`
- 修改：`src/news_from_ai/storage/news_store/repository.py`
- 修改：`src/news_from_ai/storage/news_store/sqlite.py`
- 新增：`tests/test_synthesis_export_api.py`

- [ ] 先增加失败测试，覆盖标准 JSON 数组导出、5/10 边界、数量越界、必填字段缺失、非法 URL、重复 URL 和可选字段省略。
- [ ] 新增 `GET /api/synthesis/export?date=YYYY-MM-DD`，成功时直接返回 JSON 数组，失败时返回 `422` 和字段级问题列表。
- [ ] 导出对象字段固定为 `title`、`url`、`source`、`summary`、`publishedAt`、`author`、`score`、`comments`；禁止输出额外包装层和统计字段。
- [ ] 将 `published_at` 统一转换为 `YYYY-MM-DD`，无效或空日期不输出。
- [ ] 在服务端完成 URL 规范化与唯一性判断，规范化规则与现有去重规则保持一致。
- [ ] Repository 查询补齐导出所需字段，包括作者、来源热度和评论数等元数据。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q tests/test_synthesis_export_api.py
```

## 任务 2：收口摘要质量规则并阻断不合格导出

**主要文件：**

- 修改：`src/news_from_ai/localization/localize.py`
- 修改：`src/news_from_ai/features/synthesis/service.py`
- 修改：`tests/test_localization.py`
- 修改：`tests/test_synthesis_service.py`

- [ ] 先增加失败测试，覆盖 40/100 字边界、纯统计摘要拒绝、旧成功摘要重新处理、中文原摘要复用和 LLM 失败阻断导出。
- [ ] 本地化阶段同时生成可播报中文摘要：基于标题、原摘要和可用正文摘录整理，不允许编造输入中不存在的事实。
- [ ] 中文原摘要如果已经满足长度和内容要求则直接复用；不满足时进入同一摘要整理流程。
- [ ] 已标记成功但不符合新规则的旧摘要需要重新处理；缓存键加入摘要规则版本，避免复用旧结果。
- [ ] 当摘要失败、长度不合格或仅为统计文本时，导出接口必须返回阻断错误，不允许回退到占位摘要。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_localization.py \
  tests/test_synthesis_service.py
```

## 任务 3：拆分并持久化 HN 作者、得分和评论

**主要文件：**

- 修改：`src/news_from_ai/acquisition/hn_fetcher.py`
- 修改：`src/news_from_ai/acquisition/adapter.py`
- 修改：`src/news_from_ai/cli.py`
- 修改：`tests/test_hn_source_adapter.py`
- 新增：`tests/test_hn_export_metadata.py`

- [ ] 先增加失败测试，覆盖 HN 作者、得分、评论独立落库，重复采集更新指标，以及旧 `Points / Comments / By` 文本的兼容解析。
- [ ] 采集 HN 时将作者写入 `authors`，得分写入 `source_heat`，评论数写入新闻 metadata；摘要不再使用统计拼接文本。
- [ ] 对旧数据导出增加兼容解析：如果历史摘要仍是旧统计格式，可提取作者、得分和评论，但摘要本身视为不合格，需重新本地化后才能导出。
- [ ] 保持新闻事实字段不被热度指标覆盖；重复采集仅更新指标和观测信息。
- [ ] 多作者使用 `、` 连接；得分和评论仅在存在非负整数时输出。
- [ ] 运行并确认通过：

```bash
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q \
  tests/test_hn_source_adapter.py \
  tests/test_hn_export_metadata.py
```

## 任务 4：替换 `/presentation` 下载行为为 JSON

**主要文件：**

- 修改：`src/news_from_ai/serve/static/js/pages/presentation.js`
- 修改：`src/news_from_ai/serve/templates/presentation.html`
- 修改：`tests/test_v018_frontend_contracts.py`
- 修改：`tests/browser/smoke.spec.ts`

- [ ] 先更新前端契约测试，确认下载按钮文案改为“下载 JSON”，并移除旧 Markdown DOM 导出路径。
- [ ] 页面下载时改为请求 `GET /api/synthesis/export`，成功后下载 `ai-news-report-YYYY-MM-DD.json`。
- [ ] 导出失败时显示明确错误提示，不生成文件，也不保留旧 Markdown 回退逻辑。
- [ ] 保留页面现有统计、主题、轮询和原文链接展示，不改变 `/presentation` 的审核布局。
- [ ] 前端只消费服务端校验后的 JSON，不在浏览器端自行补字段或做静默修复。
- [ ] 运行并确认通过：

```bash
node --check src/news_from_ai/serve/static/js/pages/presentation.js
UV_CACHE_DIR=/tmp/news_from_ai_uv_cache uv run pytest -q tests/test_v018_frontend_contracts.py
npx playwright test tests/browser/smoke.spec.ts
```

## 任务 5：更新文档与导出使用说明

**主要文件：**

- 修改：`README.md`
- 修改：`docs/architecture.md`
- 修改：`docs/history.md`

- [ ] 更新 README 和架构文档，将 `/presentation` 下载格式从 Markdown 改为 JSON，并说明 JSON 为上传页面的目标格式。
- [ ] 在历史文档记录 v0.30 的导出格式切换、摘要规则收口和 HN 元数据拆分。
- [ ] 确认文档不再声明“下载 Markdown”或把 HN 分数评论视为摘要内容。

## 完整验证门禁

判断“可提交”前必须执行并人工复核以下门禁：

```bash
git diff --check
ruff check src tests
mypy src
pytest -q
npm test
node --check src/news_from_ai/serve/static/js/pages/presentation.js
```

除自动化测试外，还需人工验证以下流程：

- `/presentation` 下载 JSON 成功时，文件内容为 5～10 条数组，且无外围区块。
- 条目包含原文链接，URL 唯一，HN 得分与评论出现在独立字段。
- 摘要不合格、条目数量不足或重复 URL 时，页面提示明确错误且不下载文件。
- 页面统计、主题、轮询、刷新和历史日期查看行为与当前版本一致。

## 完成标准

- `/presentation` 的下载产物满足用户提供的 JSON 模板要求。
- 导出接口对数量、URL、必填字段和摘要质量执行阻断校验。
- HN 作者、得分、评论独立存储并在导出中正确映射。
- 文档、测试和前端文案同步到 JSON 导出语义，无遗留 Markdown 下载入口。
