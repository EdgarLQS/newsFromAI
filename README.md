# AI 信息获取与整合工作台

每日 AI 资讯从采集、整理、人工确认到实时报告和每日快照的完整工作流。`news_store.db` 是新闻、观察、确认、趋势和当日整合状态的唯一事实源；播报稿、音频和旧 PPT 输出仅作为冻结兼容适配器保留。

> 当前状态：`v0.29` 已切换到 SQLite Repository、实时 `/presentation` 报告、异步摘要和不可变每日 Synthesis 快照。

## 快速入口

- 协作上下文：[CLAUDE.md](CLAUDE.md)
- 文档索引：[docs/README.md](docs/README.md)
- 当前架构：[docs/architecture.md](docs/architecture.md)
- 当前计划：[docs/plan.md](docs/plan.md)
- 版本历史：[docs/history.md](docs/history.md)

## 数据流

```text
采集与整理   -> news_store.db
人工确认     -> daily_integrations + integration_items
实时报告     -> /presentation + /api/synthesis/live
每日快照     -> output/YYYY-MM-DD/snapshots/r{snapshot_no}/
              -> review_decisions.json / selected.json
              -> synthesis_pack.json / topic_index.json / evidence_index.json
兼容输出适配器 -> output/YYYY-MM-DD/script.md
             -> output/YYYY-MM-DD/script_parts.json
             -> output/YYYY-MM-DD/audio.mp3
             -> output/YYYY-MM-DD/ppt.html
             -> output/YYYY-MM-DD/ppt_outline.json
             -> output/YYYY-MM-DD/image_prompts.json
             -> output/YYYY-MM-DD/ppt_style.json
```

## 本地开发

```bash
conda env create -f environment.yml
conda activate news-from-ai
pip install -e . --no-deps --no-build-isolation
ruff check src tests
mypy src
pytest -m "not integration and not slow" -q
pytest tests
npm test
```

## 推荐工作流

启动工作台（默认监听 127.0.0.1:8765，仅本机访问）：

```bash
./start.sh
```

查看帮助：

```bash
./start.sh --help
```

指定日期启动：

```bash
./start.sh 2026-06-27
```

自定义地址与端口：

```bash
HOST=0.0.0.0 PORT=9000 ./start.sh 2026-06-27
```

**⚠️ 安全警告**：使用 `HOST=0.0.0.0` 会将无认证的服务接口暴露到局域网，仅在可信网络中使用。当前接口可写入文件并触发 LLM/TTS/Agent 操作。

服务管理：

```bash
./status.sh              # 查看服务状态
./stop.sh                # 停止服务
./doctor.sh              # 诊断环境问题
```

自动采集与整理：

```bash
news-ai daily --date 2026-06-27 --mode auto --count 8
```

旧数据迁移（不移动或删除原文件）：

```bash
news-ai storage migrate-json --all-dates --dry-run
news-ai storage migrate-json --all-dates
```

可选兼容输出适配器：

```bash
news-ai export-ppt-project --date 2026-06-27
news-ai render-audio --date 2026-06-27
```

## 说明

- 默认人工入口是信息工作台和 `/presentation`；`/synthesis` 页面已移除，Synthesis API 保留。
- 页面读取数据库实时状态；顶层 JSON 只是关闭日期后发布的兼容快照。
- 只读 MCP 查询数据库，不创建、迁移或修改数据库。
- `/production` 是旧输出适配器兼容入口，保留直接访问但不再扩展。
- 详细架构、历史决策和归档说明统一见 `docs/`。
