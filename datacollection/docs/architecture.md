# 当前架构

```text
config.yaml 中的来源
  -> rss.feeds：官方 RSS + Hacker News 社区线索，自动采集
  -> manual_watchlist：无稳定 RSS 的官方页面，只写入人工检查清单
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

人工检查清单不做网页抓取、变化检测或自动选题。它的作用只是确保 Anthropic、
Mistral 和 Microsoft 等无稳定 RSS 的重要官方页面不会被日常流程遗忘。
