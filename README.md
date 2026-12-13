# newsFromAI · 公共信息采集

每天北京时间 07:17 由 GitHub Actions 采集公开 RSS、Atom、GitHub Releases 和智谱更新页。只保留公开元数据，按原文链接去重。无需模型、数据库或 API 密钥。

- [读取最新快照](public/latest.json)
- [编辑公开来源](sources.yaml)
- [手动采集](https://github.com/EdgarLQS/newsFromAI/actions/workflows/news-handoff.yml)

## 日常使用

在上方「手动采集」选择 main → Run workflow。定时和主分支配置更新仍自动保存。

| 模式 | 用途 | 写入快照 |
|---|---|---|
| check | 离线检查 YAML、重复 ID、地址和字段 | 否 |
| preview（手动默认） | 实际请求来源，在运行摘要查看每个来源通过筛选的条数和失败原因 | 否 |
| collect | 检查、采集、去重、保存 | 是 |

摘要里的 0 可表示没有符合时间窗口与链接规则的条目。HTTP 404 请核实地址。超时、连接失败和 HTTP 502–504 自动再试一次。单源故障不会阻止其他来源产出。Papers with Code Daily 返回 404，已保留原地址并停用。

## 增加来源

在 sources.yaml 中追加一项，提交到 main 即触发。同一来源不重复配置。必填 id、name、url，默认 type 为 rss，max_age_days 为 2。enabled: false 可临时停用。id 唯一，max_age_days 表示按发布时间向前回溯的天数。GitHub 项目可使用 https://github.com/OWNER/REPO/releases.atom 。web 类型只实现了智谱日期锚点解析。

```yaml
- id: example
  name: 示例
  type: rss
  url: https://example.org/feed.xml
  max_age_days: 2
```

## 数据格式

版本 1 的 date 是北京时间日期，generated_at 是 UTC 生成时间。failed_sources 列出请求或解析失败的来源。items 仅包含 title、url、source、source_id、published_at。无可靠日期、未来时间、非 HTTPS、含登录信息或查询参数的链接均跳过。无符合条件的数据时保留上一份快照，使用者应检查时间。

## 本地运行

使用 Python 3.12，在仓库根目录执行以下命令。最后一步更新 public/latest.json。

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s scripts
python scripts/public_feed.py --mode check
python scripts/public_feed.py --mode preview
python scripts/public_feed.py --mode collect
```

采集任务只有读取仓库的权限，写入任务仅在 main 上提交快照。请勿提交私人订阅、令牌、个人阅读记录或本地导出文件。旧版编辑包、正文处理、数据库和发布工具已移除。
