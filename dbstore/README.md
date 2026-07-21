# 运行数据库

本目录是运行数据，不属于 Git 历史；`.gitignore` 不是备份。

- `news_store.db`：新闻事实、来源和采集观察，持久保留。
- `runtime_status.db`：来源运行状态，可重建。
- `seen_titles.db`：跨日期标题去重，删除后可能短期重复。
- `story_clusters.db`：事件历史和后续关联，当前仍由确定性整理使用。
- `translation_cache.db`：旧版本遗留，当前代码不再读取。

修改、迁移或删除任何数据库前，必须复制到仓库外并对备份执行 SQLite
`PRAGMA quick_check`。收缩前的数据库说明可从 Git 标签
`archive/pre-editorial-pivot-2026-07-19` 恢复。
