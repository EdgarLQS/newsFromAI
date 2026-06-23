# AI 资讯日报播报系统

每日 AI 资讯从采集、整理到播报的完整工作流。三层架构：Python 爬虫采集 → Python 脚本整理 → Claude Code 驱动展示。

> **当前状态**：v0.1 MVP 骨架已完成，v0.2 增加自动筛选与 macOS 定时日报。

## 快速导航

- [项目设计与架构说明](CLAUDE.md) — 三层模型、数据路径约定、关键设计决策
- [完整设计文档 v4](docs/2026-06-22-ai-news-broadcast-design.md) — 来源注册表、去重聚类算法、评分规则、展示层交互细节

## 数据流概览

```
采集层  →  data/YYYY-MM-DD/raw.json
整理层  →  data/YYYY-MM-DD/candidate.json
展示层  →  output/YYYY-MM-DD/selected.json
        →  output/YYYY-MM-DD/ppt.html
        →  output/YYYY-MM-DD/script.md
```

## 本地开发

```bash
conda env create -f environment.yml
conda run -n news-from-ai python -m pip install -e . --no-deps --no-build-isolation
conda run -n news-from-ai ruff check src tests
conda run -n news-from-ai mypy
conda run -n news-from-ai pytest
```

如果环境已存在，更新依赖：

```bash
conda env update -n news-from-ai -f environment.yml --prune
conda run -n news-from-ai python -m pip install -e . --no-deps --no-build-isolation
```

常用质量检查：

```bash
conda run -n news-from-ai ruff check src tests
conda run -n news-from-ai mypy
conda run -n news-from-ai pytest
```

## MVP 命令

```bash
conda run -n news-from-ai news-ai collect --date 2026-06-23
conda run -n news-from-ai news-ai curate --date 2026-06-23
conda run -n news-from-ai news-ai render-selection --date 2026-06-23
conda run -n news-from-ai news-ai render-output --date 2026-06-23
```

也可以先执行手动日报流程：

```bash
conda run -n news-from-ai news-ai run --date 2026-06-23
```

`run` 会完成采集、整理和筛选页生成。用户在筛选页导出 `selected.json` 后，再执行 `render-output` 生成 PPT 和播报稿。

如果浏览器把 `selected.json` 下载到了其他目录，可以显式传入：

```bash
conda run -n news-from-ai news-ai render-output --date 2026-06-23 --selected ~/Downloads/selected.json
```

## 自动日报

自动筛选会从 `candidate.json` 中按分数、优先级、事件状态、新鲜度和发布时间选择新闻，并写入 `output/YYYY-MM-DD/selected.json`。

```bash
conda run -n news-from-ai news-ai auto-select --date 2026-06-23 --count 8
conda run -n news-from-ai news-ai render-output --date 2026-06-23
```

完整自动流程：

```bash
conda run -n news-from-ai news-ai daily --date 2026-06-23 --mode auto --count 8
```

手动筛选流程也可以使用 `daily`：

```bash
conda run -n news-from-ai news-ai daily --date 2026-06-23 --mode manual
```

## macOS 定时任务

定时任务使用 macOS 原生 `launchd`。默认方案是每天 12:00 自动运行完整日报，生成筛选结果、PPT 页面和播报稿。
如果要改时间，只需要修改 `config.yaml` 里的 `schedule.daily_time`，例如改成 `13:30`。

安装定时任务：

```bash
conda run -n news-from-ai news-ai schedule install --time 12:00 --mode auto --count 8
```

查看状态：

```bash
conda run -n news-from-ai news-ai schedule status
```

卸载定时任务：

```bash
conda run -n news-from-ai news-ai schedule uninstall
```

定时任务日志会写入：

```text
logs/daily.out.log
logs/daily.err.log
```
