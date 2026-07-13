# 只读 MCP/App 配置与工具契约

## 1. 安全边界

- MCP 只读打开既有 `dbstore/news_store.db`；
- 数据库不存在时返回 `not_found`，不创建文件；
- 不运行迁移、不修改 daily version、不写 snapshot；
- `NEWS_AI_ROOT` 固定允许读取的项目根目录；服务启动后工具参数不能越过该根目录；
- 错误不返回 SQL、堆栈、绝对路径、Cookie、Authorization 或密钥；
- 所有列表都有数量上限，所有日期、ID、topic 和 source 都有格式或长度限制。

## 2. 启动

在 `datacollection` 可编辑安装完成后，从仓库根目录运行现有 MCP 入口。App 配置应设置：

```text
NEWS_AI_ROOT=<newsFromAI 仓库根目录>
transport=stdio
```

不要把个人绝对路径、环境变量值或密钥提交到仓库。具体客户端的命令与环境配置保存在用户本机。

## 3. v1 结构化工具

### `list_candidates(date, limit=20, source?, topic?)`

返回指定业务日期的候选批次、匹配统计和 warnings。`limit` 为 1～100；source/topic 最长 100 字符。

### `get_candidate(date, candidate_id)`

按数据库 id、批次槽位 id 或 `candidateRef` 查询单条候选。日期必填，因为旧槽位 id 可能跨日期复用。

### `get_candidate_evidence(date, candidate_id)`

返回原始 URL 和 evidence，不猜测来源 URL。

### `get_recent_selected(days=7, limit=50)`

返回最近可用业务日期中的人工确认条目。`days` 为 1～365，`limit` 为 1～100。

### `get_topic_history(topic, days=30, limit=50)`

在人工确认历史中按标题、来源、标签和聚类主题查询，不拼接 SQL。

### `get_user_preferences()`

只返回安全的兴趣权重、屏蔽标签和脚本偏好，不返回配置路径或密钥。

## 4. 结构化响应

成功：

```json
{
  "ok": true,
  "data": {},
  "warnings": []
}
```

失败：

```json
{
  "ok": false,
  "error": {
    "code": "invalid_argument",
    "message": "安全、可展示的错误说明"
  }
}
```

错误码：

- `invalid_argument`：日期、数量、ID 或过滤条件无效；
- `invalid_candidate_batch`：候选文件、Schema、URL 或隐私门禁失败；
- `not_found`：数据库、日期或候选不存在；
- `database_locked`：SQLite 暂时锁定；
- `database_error`：SQLite 损坏或无法只读查询；
- `internal_error`：未分类只读失败，不透出内部异常。

## 5. 兼容工具

`list_dates`、`get_topics` 和 `search_evidence` 暂时保留字符串输出一个兼容周期。新 ChatGPT Project/Skill 优先使用结构化 v1 工具。

## 6. 验收矩阵

必须覆盖：正常查询、空数据、非法日期、超大 limit、数据库不存在、数据库锁定、损坏数据库、不完整字段、旧数据库位置、SQL 注入样式输入、秘密与绝对路径泄露、查询前后数据库 hash 不变。

真实 ChatGPT 对话验收使用：

```text
../examples/mcp-dialogue-acceptance.schema.json
```

每份记录至少包含 10 次代表性调用，六个结构化工具必须全部出现；正常查询、空数据、非法日期、非法 ID、数据库锁和数据库缺失属于强制场景。只记录工具名、场景、结构稳定性、参数上限和安全错误检查结果，不保存完整响应或本地配置。

查询前后分别计算 `dbstore/news_store.db` 的 SHA-256，并将结果写入 `databaseHashBefore` 和 `databaseHashAfter`。校验命令：

```bash
news-ai observation check-mcp \
  --record ../output/mcp-acceptance/session-1.json \
  --output ../output/mcp-acceptance/session-1-check.json
```

数据库 hash 变化、结构化工具覆盖不足、代表场景缺失、参数上限未验证或错误泄露检查未通过时，命令返回非零退出码。完整执行方法见 [`production-observation.md`](production-observation.md)。
