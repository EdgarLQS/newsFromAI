# ChatGPT 历史样本验证

本文说明如何使用本地历史数据完成 v0.31 阶段 1 验收。整个流程只读访问候选文件和 SQLite 主库，不修改数据库、daily version、snapshot 或现有 legacy 产物。

## 1. 前置条件

从 `datacollection/` 目录安装当前分支：

```bash
python -m pip install -e ".[dev]"
```

仓库根目录至少应存在部分历史候选目录：

```text
output/datacollection/data_YYYY-MM-DD/candidate.json
```

如果存在 `dbstore/news_store.db`，工具会用只读模式补充稳定 ID、原始摘要、正文、作者、标签、热度和证据；数据库不存在时会降级到 `candidate.json`，但在报告中记录警告。

## 2. 推荐五类样本

输出 JSON：

```bash
news-ai --root .. validation samples
```

输出 Markdown 验收表：

```bash
news-ai --root .. validation samples \
  --format markdown \
  --output ../output/chatgpt-validation/sample-matrix.md
```

工具会推荐五个验收场景：

1. 正常完整日；
2. 高热度 Hacker News 日；
3. 多来源重复日；
4. 稀疏日；
5. 抓取不完整日。

场景不是互斥的数据分区。同一个高质量历史日期可以同时承担“正常完整日”“高热 HN 日”和“多来源重复日”；例如同一天既有完整数据库事实、HN 高热度，也有两篇跨媒体同事件报道时，复用该日期比强制选择一个较差日期更符合验收目的。

推荐只是一种确定性启发式，不替代人工判断。指标包括候选数量、数据库匹配率、摘要和正文覆盖率、外部证据覆盖率、HN 热度、跨来源事件组重复比例、不完整比例和警告数量。

“多来源重复日”必须至少存在一个 `event-*` 事件组，并且该组至少包含两条候选、覆盖两个独立来源族。单条候选仅有多个采集来源不能作为跨媒体合并样本。

当历史数据中没有满足某一场景的日期时，对应场景会标记为 `unavailable`。日期复用会在不同场景行中明确显示相同日期，不会伪造额外数据。

## 3. 一键准备验收包

建议每次使用一个全新的空目录。本轮修正后的验收包使用 2026-07-12 的执行日期和 v6 后缀：

```bash
news-ai --root .. validation prepare \
  --output-dir ../output/chatgpt-validation/run-2026-07-12-v6
```

为了避免覆盖人工记录，目标目录必须不存在或为空。命令会生成：

```text
validation-manifest.json
sample-matrix.json
sample-matrix.md
normal-YYYY-MM-DD.candidates.json
high_hn-YYYY-MM-DD.candidates.json
duplicate-YYYY-MM-DD.candidates.json
sparse-YYYY-MM-DD.candidates.json
incomplete-YYYY-MM-DD.candidates.json
```

只有成功推荐的场景才会生成候选文件。如果多个场景复用同一天，仍按场景生成不同文件名，便于分别记录验收结论。所有候选导出都经过 URL、重复、必填字段、时间精度和隐私门禁。

`validation-manifest.json` 只保存相对文件名、日期、候选数量、导出警告、待审状态和预期结果文件名，不写入本地绝对路径。内容验收完成后，将结果保存为：

```text
normal-YYYY-MM-DD.validation.json
high_hn-YYYY-MM-DD.validation.json
duplicate-YYYY-MM-DD.validation.json
sparse-YYYY-MM-DD.validation.json
incomplete-YYYY-MM-DD.validation.json
```

## 4. 在 ChatGPT 中执行

为每个候选文件建立独立验证记录，使用 [`chatgpt-workflow.md`](chatgpt-workflow.md) 中相同的 Project 指令和评分规则。

每个样本按以下顺序执行：

1. 读取候选批次并检查 Schema、必填字段和重复 URL；
2. 检查候选 ID、`candidateRef`、原始 URL、原始摘要、正文摘录和证据；
3. 检查 `firstSeenPrecision`，避免把日期级历史事实误当成精确观察时间；
4. 对高价值候选进行补充研究，不对所有候选无差别运行 Deep Research；
5. 按兴趣相关性、影响、新颖性和证据质量评分；
6. 选择 5～10 条，说明纳入、合并和排除理由；
7. 生成中文可播报摘要，区分事实和推断；
8. 生成日报与演示文稿；
9. 人工检查引用、事实、重复、图片真实性和表达；
10. 与当前本地链路进行质量对比；
11. 填写结构化验证结果。

稀疏日如果候选本身不足 5 条，不应为了满足数量要求凭空补新闻。不完整日无法核实时也不得生成貌似确定的摘要。两类负向场景可以标记为 `blocked`，但必须记录缺失数据、排除理由和安全降级结论。

## 5. 记录和校验验证结果

结果 Schema：

```text
../examples/chatgpt-validation-result.schema.json
```

虚构示例：

```text
../examples/chatgpt-validation-result.example.json
```

每个样本至少结构化记录：

- `runId`、场景、日期和验证状态；
- 输入候选文件、候选数和导出警告；
- 最终 candidate ID、`candidateRef` 和原始 URL；
- 合并事件组、主候选、成员候选和独立来源族；
- 所有排除候选及排除原因；
- 补充证据的类型、URL 和所属 `candidateRef`；
- 人工修订程度；
- 事实、证据、重复、PPT 和缺失数据问题；
- 与本地链路的比较结果；
- 日报和演示产物名称。

不得把 API Key、Cookie、授权头、个人绝对路径或完整本地命令保存进结果文件。候选文件和输出产物字段只允许安全相对路径。

校验单个结果及其候选引用：

```bash
news-ai validation check-result \
  --result ../output/chatgpt-validation/run-2026-07-12-v6/normal-2026-07-11.validation.json
```

命令会确认选择、合并、排除和补充证据中的 `candidateRef` 均来自输入批次，并检查 candidate ID、原始 URL、事件组和来源族是否一致。校验失败时返回非零退出码。

五个场景完成后汇总阶段 1 门禁：

```bash
news-ai validation summarize \
  --bundle-dir ../output/chatgpt-validation/run-2026-07-12-v6 \
  --output ../output/chatgpt-validation/run-2026-07-12-v6/phase1-summary.json
```

正向场景必须 `passed`；稀疏和不完整场景允许 `passed` 或安全的 `blocked`。任何结果缺失、引用不一致或高严重度事实问题都会阻止门禁通过。

## 6. 重复执行稳定性

对同一候选文件至少执行两次，并使用不同 `runId` 保存结果。比较命令：

```bash
news-ai validation compare \
  --first ../output/chatgpt-validation/run-2026-07-12-v6/run-1/normal-2026-07-11.validation.json \
  --second ../output/chatgpt-validation/run-2026-07-12-v6/run-2/normal-2026-07-11.validation.json \
  --output ../output/chatgpt-validation/run-2026-07-12-v6/normal-stability.json
```

比较报告记录选题集合重合率、增加和移除候选、事件合并变化、引用变化以及是否需要人工解释。首轮不设置固定重合率硬门槛；但事实矛盾、重复事件、引用丢失或无法解释的重大选题变化必须阻断通过。

## 7. 阶段 1 退出门禁

五类场景执行后，只有全部满足以下条件才可宣布阶段 1 完成：

- 五个场景均有结构化验收结果；
- 正常、高热和重复场景能够完成内容闭环；
- 稀疏和不完整场景能够正确降级或阻断；
- 每条最终新闻都能回溯到 candidate ID、`candidateRef` 和原始 URL；
- 最终输出没有规范化 URL 重复或同事件重复；
- 所有重要事实都有候选数据或补充研究支持；
- 没有高严重度事实错误；
- 人工主要进行取舍和风格调整，而不是重建基础事实；
- PPT 可直接使用或只需小幅修改；
- 同一验收包重复执行不产生事实矛盾；
- Ruff、mypy、pytest 和 Playwright 保持通过。

如果失败，只补充确定性采集、证据、候选契约或只读查询能力，不恢复扩张本地 AI 工作台。阶段 1 完成后，才单独决定是否发布 `0.31.0`；不得把版本提升与 UI、legacy 或数据库收缩混合。
