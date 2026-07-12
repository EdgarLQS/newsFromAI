# 路线图实施状态

> 更新日期：2026-07-12
> 实施分支：`agent/complete-post-phase1-roadmap`
> Draft PR：#3

本文记录 [`post-phase1-roadmap.md`](post-phase1-roadmap.md) 的实际执行结果。它只标记已有代码、测试和文档证据，不把“代码已实现”冒充“真实数据或产品门禁已通过”。

## 1. 总体结论

当前分支已完成可在 Git 仓库内安全实施的里程碑 B、C、D 主要工程工作：

- 候选 v1 正式 Schema、运行时校验和兼容测试；
- 稳定批次引用、ID 作用域、匹配方式和匹配率；
- observation 首次时间、时间精度与最新热度规则；
- 来源族归一和保守跨媒体事件聚类；
- 验证场景日期复用及事件级重复样本判定；
- HN comments metadata 规范化；
- 确定性重放与公开 Schema 同源检查；
- legacy 字段映射；
- 固定 ChatGPT Project 指令与 Skill；
- 最小结构化只读 MCP/App 工具集；
- 参数上限、安全错误、数据库缺失/只读和 hash 不变测试。

2026-07-12 对 v5 本地验收包的复核确认：

- HN 采集适配器别名不再产生假多来源信号；
- Apple/OpenAI 两篇跨媒体报道已进入同一稳定 `event-*` 事件组；
- 文件结构、统计、矩阵与 manifest 一致；
- 仍发现日期级 `first_seen` 覆盖同日精确 observation，以及重复场景错误接受单条多来源候选；
- 本轮代码修正这两个剩余问题，并允许 2026-07-11 同时承担正常、高热和重复验收场景。

以下事项没有被越权执行：

- SQLite schema 修改或数据库合并；
- UI 默认入口隐藏、写 API 删除或停止 legacy 写入；
- `datatoppt` / `ppttovideo` 归档或删除；
- 默认启动永久变更；
- 历史格式读取器删除；
- 自动发布、发送或外部写回。

## 2. 里程碑状态

| 里程碑 | 工程状态 | 产品/真实数据状态 | 当前结论 |
|---|---|---|---|
| A 阶段 1 内容验收 | 验收包、Schema 和执行手册已存在 | 需要重新生成 v6 验收包并完成 ChatGPT 内容验收 | **未通过，继续阻断破坏性阶段** |
| B 候选导出生产化 | 本分支已实现主要工作包 | v6 需复核时间精度、事件重复和重放结果 | **工程完成，真实门禁待验收** |
| C ChatGPT Project/Skill | 固定指令、五步 Skill、输出和降级规则已提交 | 仍需同一验收包重复执行并比较稳定性 | **规范完成，稳定性待验收** |
| D 只读 MCP/App | 六个结构化工具、安全错误和测试已提交 | 仍需真实 ChatGPT 对话验收 | **工程完成，对话门禁待验收** |
| E 新主线运行观察 | 指标和流程已有路线图 | 需要连续真实运行周期 | **未开始** |
| F UI 收缩 | 未修改 | 需要 E 通过、备份验证和用户再次确认 | **阻断** |
| G legacy 决策 | 未修改 | 需要真实比较和用户再次确认 | **阻断** |
| H 数据与版本清理 | 仅修正模块版本元数据为 v0.30.0 | 需要前述阶段稳定、备份和用户再次确认 | **阻断** |

## 3. 候选生产化完成项

### 3.1 Schema 与版本

- Draft 2020-12 运行时校验；
- 实现与公开 `chatgpt-candidates.schema.json` 使用同一结构并有一致性测试；
- `schemaVersion=1.0`；未来版本拒绝；
- 未知字段、类型、URL、日期、长度和必填字段由 Schema 阻断；
- 新导出增加可选兼容字段 `firstSeenPrecision`；
- 早期 v1 fixture 可在兼容窗口内继续读取。

### 3.2 ID 与匹配可观测性

- 主库匹配时：`idScope=global`，使用 `NewsItem.id`；
- 降级时：`idScope=batch`，保留候选槽位 id；
- 每条均生成 `candidateRef=业务日期:候选槽位id`；
- `match.method` 明确为 `dedup_key`、`normalized_url` 或 `fallback`；
- 批次输出候选数、主库匹配数、fallback 数和匹配率；
- 同来源多个规范化 URL 匹配时阻断，不静默选择。

### 3.3 observation 与时间精度规则

- 精确 observation、`NewsItem.observed_at`、创建和抓取时间标记为 `datetime`；
- 仅有业务日期的候选历史事实标记为 `date`；
- 同一自然日存在精确事实时，不再由日期级 UTC 零点覆盖；
- 日期级事实只有在其日期早于所有精确事实时才优先；
- `firstSeenPrecision=date` 时强制使用 UTC 零点；
- 晚于历史批次的事实截断到 `generatedAt` 并输出 warning；
- `sourceHeat` 使用时间最新且非负有效的 observation；
- observation 时间相同时按 `run_id` 稳定排序；
- 无 schema 迁移，所有查询只读。

### 3.4 来源族、事件组与验证样本

- HN API、HN 抓取器及相关别名统一为 `hacker-news`；
- TechCrunch 相关别名统一为 `techcrunch`；
- 跨媒体标题只有满足保守词项重合阈值时才生成 `event-{date}-{hash}`；
- 多来源重复样本必须是同一 `event-*` 组中至少两条候选且覆盖两个来源族；
- 单条候选仅有多个采集来源不再算重复日；
- 正常、高热和重复场景可以复用同一个历史日期；
- 稀疏和不完整场景仍由各自指标独立选择。

### 3.5 确定性和兼容

- 相同数据库和候选输入产生相同 payload；
- 无效 `generated_at` 使用业务日期 UTC 零点，不使用当前时间；
- HN `comment_count` / `num_comments` 兼容读取并统一导出为 `comments`；
- HTML 实体在事实文本中确定性解码；
- legacy 字段映射见 [`legacy-field-mapping.md`](legacy-field-mapping.md)。

## 4. ChatGPT Project/Skill 完成项

- Project 固定指令见 [`chatgpt-project-instructions.md`](chatgpt-project-instructions.md)；
- Skill 位于 `../skills/news-from-ai/SKILL.md`；
- 固定步骤：输入验证 → 聚类去重 → 评分选择 → 高价值研究 → 输出与人工复核；
- 固定评分、排除、中文摘要、引用、风险和降级规则；
- 网页提示注入防护；
- 发布、发送、写回和敏感结论必须人工确认。

## 5. 只读 MCP/App 完成项

结构化工具：

```text
list_candidates(date, limit, source?, topic?)
get_candidate(date, candidate_id)
get_candidate_evidence(date, candidate_id)
get_recent_selected(days, limit)
get_topic_history(topic, days, limit)
get_user_preferences()
```

已实现：

- 所有查询只读；
- 数据库不存在时不创建；
- 日期、ID、过滤条件、days 和 limit 上限；
- 结构化 `invalid_argument`、`not_found`、`database_locked`、`database_error` 等错误；
- 不泄露 SQL、堆栈、绝对路径和秘密；
- 查询前后数据库 hash 不变测试；
- 旧字符串工具保留一个兼容周期。

配置说明见 [`mcp-app.md`](mcp-app.md)。

## 6. 仍需在用户本机执行的门禁

真实数据位于 Git 忽略目录，GitHub Actions 无法访问：

```text
output/datacollection/
dbstore/news_store.db
```

在用户本机生成最新验收包：

```bash
cd datacollection
python -m pip install -e ".[dev]"
news-ai --root .. validation prepare \
  --output-dir ../output/chatgpt-validation/run-2026-07-12-v6
```

这里的 `2026-07-12` 是验收包执行日期。候选文件中的 `2026-07-11` 等日期是历史业务样本日期，不应改写。

然后完成：

1. 正常完整日、高热 HN 日和多来源重复日允许复用同一高质量日期；
2. 验证跨来源事件组至少包含两条独立候选；
3. 验证 `firstSeenAt` 和 `firstSeenPrecision` 与 observation 精度一致；
4. 稀疏日按真实数量降级；
5. 不完整日拒绝编造并记录补证需求；
6. 每类填写结构化验证结果；
7. 同一验收包至少重复两次，比较选题、事实和引用稳定性；
8. 用真实 ChatGPT 对话调用 MCP 查询候选、证据和历史；
9. 形成阶段 1 决策报告；
10. 连续真实周期记录指标，作为进入 UI 收缩的证据。

## 7. 进入后续阶段的条件

只有完成上述真实门禁并再次获得用户确认，才可以另开独立分支执行：

- 默认导航隐藏；
- 停止 legacy 新写入；
- 历史只读化；
- legacy 子项目保留、压缩或归档；
- 数据库审计、迁移或合并；
- 新版本 migration notes 和恢复演练。

本分支不把这些动作与候选/MCP 生产化混在同一个 PR 中。
