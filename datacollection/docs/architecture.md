# 当前架构

```text
config.yaml 中的来源
  -> rss.feeds：官方 RSS、研究论文、评测、事故和社区线索，自动采集
  -> manual_watchlist：无稳定 RSS 的官方页面、论文和评测页，只写入人工检查清单
  -> enrichment：原始页面正文与元数据
  -> news_store：新闻事实和观察历史
  -> inbox：规范化和确定性去重，不筛选、不评分、不截断
  -> candidate export：隐私与契约校验，并标注发布台账中的同事件记录
  -> editorial pack：candidates.json + candidates.md
  -> ChatGPT/Codex：核查、选题和平台草稿
  -> 作者：终审、手动发布和每周反馈记录
```

公开 interface 只有：

```bash
news-ai prepare --date YYYY-MM-DD
```

内部仍暂时使用 `runtime_status.db`、`seen_titles.db` 和 `story_clusters.db` 保持
采集与历史兼容。它们是下一阶段可深挖的实现细节，不应出现在公开 interface。
`translation_cache.db` 已没有代码调用，保留的现有文件只是运行历史。

`output/editorial/publication-ledger.csv` 和 `weekly-feedback.md` 是作者手工维护的
最小状态，不引入内容管理系统或新的写命令。发布历史只作为人工选题提示，
不会自动过滤候选，因此同一事件的重要进展仍可进入编辑环节。

每个自动来源可以声明 `source_role`：`primary`、`discovery`、`benchmark`、
`research` 或 `incident`。角色只描述采集用途，不代表事实已经核查；候选导出使用
`sourceRole` 保留该边界。旧候选缺失该字段时默认 `primary`。

人工检查清单不做网页抓取、变化检测或自动选题。它的作用是确保 Anthropic、Mistral、
Microsoft、Hugging Face 和 LMArena 等无稳定 RSS 的重要页面不会被日常流程遗忘。
