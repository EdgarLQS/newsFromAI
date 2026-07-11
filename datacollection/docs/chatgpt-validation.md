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

工具会尽量推荐五个互不重复的日期：

1. 正常完整日；
2. 高热度 Hacker News 日；
3. 多来源重复日；
4. 稀疏日；
5. 抓取不完整日。

推荐只是一种确定性启发式，不替代人工判断。指标包括候选数量、数据库匹配率、摘要和正文覆盖率、外部证据覆盖率、HN 热度、重复比例、不完整比例和警告数量。

当历史日期不足或没有满足场景的数据时，对应场景会标记为 `unavailable`，不会重复使用同一天伪造五个样本。

## 3. 一键准备验收包

建议每次使用一个全新的空目录：

```bash
news-ai --root .. validation prepare \
  --output-dir ../output/chatgpt-validation/run-2026-07-11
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

只有成功推荐的场景才会生成候选文件。所有候选导出都经过 URL、重复、必填字段和隐私门禁。

`validation-manifest.json` 只保存相对文件名、日期、候选数量、导出警告和待审状态，不写入本地绝对路径。

## 4. 在 ChatGPT 中执行

为每个候选文件建立独立验证记录，使用 [`chatgpt-workflow.md`](chatgpt-workflow.md) 中相同的 Project 指令和评分规则。

每个样本按以下顺序执行：

1. 读取候选批次并检查 Schema、必填字段和重复 URL；
2. 检查候选 ID、原始 URL、原始摘要、正文摘录和证据；
3. 对高价值候选进行补充研究，不对所有候选无差别运行 Deep Research；
4. 按兴趣相关性、影响、新颖性和证据质量评分；
5. 选择 5～10 条，说明纳入和排除理由；
6. 生成中文可播报摘要，区分事实和推断；
7. 生成日报与演示文稿；
8. 人工检查引用、事实、重复、图片真实性和表达；
9. 与当前本地链路进行质量对比；
10. 填写结构化验证结果。

稀疏日如果候选本身不足 5 条，不应为了满足数量要求凭空补新闻。应将结果标为 `blocked` 或明确记录需要外部补充采集。

## 5. 记录验证结果

结果 Schema：

```text
../examples/chatgpt-validation-result.schema.json
```

虚构示例：

```text
../examples/chatgpt-validation-result.example.json
```

每个样本至少记录：

- 场景和日期；
- 验证状态：`passed`、`failed` 或 `blocked`；
- 输入候选文件、候选数和导出警告；
- 最终 candidate ID 和原始 URL；
- 人工修订程度；
- 事实问题、证据问题和缺失数据；
- 与本地链路的比较结果；
- 日报和演示产物名称。

不得把 API Key、Cookie、授权头、个人绝对路径或完整本地命令保存进结果文件。

## 6. 阶段 1 退出门禁

五类样本执行后，只有满足以下条件才能进入 UI 收缩或 legacy 归档：

- 至少 4/5 个样本无需修改采集数据库即可完成；
- 每条最终新闻都能回溯导出 candidate ID 和原始 URL；
- 正常样本最终选择 5～10 条，规范化 URL 无重复；
- 摘要事实能由候选数据或补充研究支持；
- 人工主要进行取舍和风格调整，而不是修复基础数据缺失；
- PPT 可直接生成或只需小幅人工修改；
- Ruff、mypy、pytest 和 Playwright 通过，或所有失败均已证明是既有问题且有明确记录。

如果失败，只补充确定性采集、证据、候选契约或只读查询能力，不恢复扩张本地 AI 工作台。
