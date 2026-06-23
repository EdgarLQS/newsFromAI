# AI 资讯日报播报系统

每日 AI 资讯从采集、整理到播报的完整工作流。四层架构：Python 爬虫采集 → Python 脚本整理 → Python 本地化 → Claude Code 驱动展示。

> **当前状态**：v0.4 本地工作台已实现，提供 Web UI 作为唯一人工入口。

## 快速导航

- [项目设计与架构说明](CLAUDE.md) — 四层模型、数据路径约定、关键设计决策
- [完整设计文档 v4](docs/2026-06-22-ai-news-broadcast-design.md) — 来源注册表、去重聚类算法、评分规则、展示层交互细节
- [v0.4 本地工作台计划](docs/2026-06-23-v0.4-local-workbench-plan.md) — Web UI 设计方案

## 数据流概览

```
采集层      →  data/YYYY-MM-DD/raw.json
整理层      →  data/YYYY-MM-DD/candidate.json
本地化层    →  data/YYYY-MM-DD/localized_candidate.json
展示层      →  output/YYYY-MM-DD/selected.json
            →  output/YYYY-MM-DD/ppt.html
            →  output/YYYY-MM-DD/script.md
```

## 本地开发

### 环境准备

```bash
# 创建 conda 环境
conda env create -f environment.yml

# 激活环境（推荐，特别是 Windows 交互开发）
conda activate news-from-ai

# 安装项目（开发模式）
pip install -e . --no-deps --no-build-isolation
```

如果使用 `conda run`（适合脚本化执行）：

```bash
conda run -n news-from-ai pip install -e . --no-deps --no-build-isolation
conda run -n news-from-ai ruff check src tests
conda run -n news-from-ai mypy
conda run -n news-from-ai pytest
```

如果环境已存在，更新依赖：

```bash
conda env update -n news-from-ai -f environment.yml --prune
pip install -e . --no-deps --no-build-isolation
```

### Windows 特别说明

- **终端编码**：推荐使用 Windows Terminal，或在 PowerShell 中运行 `chcp 65001` 切换到 UTF-8 代码页
- **环境变量**：可设置 `$env:PYTHONUTF8="1"` 让 Python 使用 UTF-8
- **命令执行**：`conda activate news-from-ai` 后直接使用 `news-ai` 命令，避免 `conda run` 的额外开销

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

## 本地工作台（v0.4 推荐）

v0.4 提供 Web UI 作为日报工作台的唯一人工入口。所有操作（采集、整理、本地化、筛选、保存、生成 PPT 和文稿）都在网页端完成。

### 启动服务

```bash
conda run -n news-from-ai news-ai serve --date 2026-06-23
```

服务默认绑定 `127.0.0.1:8765`，可通过 `--host` 和 `--port` 参数修改。

### 使用流程

1. 打开浏览器访问 `http://127.0.0.1:8765`
2. 点击"开始今日流程"，执行 collect → curate → localize
3. 等待流程完成，候选数据自动刷新
4. 勾选 3-8 条新闻
5. 点击"保存选择"
6. 点击"生成播报"
7. 点击"打开 PPT"在新标签页查看

### 功能特性

- ✅ 状态面板实时显示产物存在状态
- ✅ 长流程进度轮询（每 2 秒更新）
- ✅ 单步重跑（重新采集、重新整理、重新本地化）
- ✅ 高级选项（force 参数控制是否覆盖已有产物）
- ✅ 写任务锁保护（避免并发冲突）
- ✅ 优雅关闭（Ctrl+C 安全停止）
- ✅ 错误友好提示（中文错误信息）

### 常见错误

| 错误 | 原因 | 解决方案 |
|------|------|----------|
| 端口 8765 已被占用 | 另一个服务占用端口 | 使用 `--port` 指定其他端口 |
| 缺少 raw.json | 未运行采集 | 先运行采集或点击"开始今日流程" |
| 缺少 candidate.json | 未运行整理 | 先运行整理 |
| API Key 未设置 | 环境变量未配置 | 设置 `NEWS_FROM_AI_LLM_API_KEY` |
| LLM 超时 | API 响应慢 | 重试或检查网络连接 |

### 注意事项

- 不要同时运行 `daily` 和 `serve` 操作同一天数据，避免文件竞争
- 支持现代浏览器（Chrome、Firefox、Safari、Edge）
- 服务重启后状态回到 idle，文件状态从磁盘重新读取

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

## 本地定时任务

系统支持在本地设置定时任务，每天自动运行完整日报流程。

### Windows 定时任务

Windows 使用任务计划程序（`schtasks`）。

安装定时任务：

```powershell
# 推荐先激活环境（避免 conda run 在某些环境较慢）
conda activate news-from-ai

# 安装定时任务（默认每天 12:00 运行）
news-ai schedule install --time 12:00 --mode auto --count 8
```

查看状态：

```bash
news-ai schedule status
```

卸载定时任务：

```bash
news-ai schedule uninstall
```

**Windows 注意事项**：
- 推荐使用 Windows Terminal 或设置 `$env:PYTHONUTF8="1"` 避免中文乱码
- 定时任务使用 `conda run` 执行，确保 conda 环境可用
- 日志位置：`logs/daily.out.log` 和 `logs/daily.err.log`

### macOS 定时任务

macOS 使用原生 `launchd`。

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

**修改定时时间**：只需修改 `config.yaml` 里的 `schedule.daily_time`，例如改成 `13:30`。
