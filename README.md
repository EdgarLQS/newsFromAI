# AI 资讯日报播报系统

每日 AI 资讯从采集、整理、本地化到播报、PPT 大纲、图片提示词与 PPT 制作交接的完整工作流。

> 当前状态：`v0.14.7` 产品工作台已实施；正在规划 `v0.14.8` 产品工作台收口与服务模块化，完成后进入 `v0.15` PPT 项目生成。

## 快速入口

- 协作上下文：[CLAUDE.md](CLAUDE.md)
- 文档索引：[docs/README.md](docs/README.md)
- 当前架构：[docs/architecture.md](docs/architecture.md)
- 版本历史：[docs/history.md](docs/history.md)
- 当前计划：[docs/2026-06-28-v0.14.8-product-workbench-closure-plan.md](docs/2026-06-28-v0.14.8-product-workbench-closure-plan.md)
- 上一计划：[docs/2026-06-28-v0.14.7-product-workbench-plan.md](docs/2026-06-28-v0.14.7-product-workbench-plan.md)

## 数据流

```text
采集层      -> data/YYYY-MM-DD/raw.json
整理层      -> data/YYYY-MM-DD/candidate.json
本地化层    -> data/YYYY-MM-DD/localized_candidate.json
展示层      -> output/YYYY-MM-DD/selected.json
            -> output/YYYY-MM-DD/ppt.html
            -> output/YYYY-MM-DD/script.md
            -> output/YYYY-MM-DD/script_parts.json
            -> output/YYYY-MM-DD/audio.mp3
制作层      -> output/YYYY-MM-DD/production_state.json
            -> output/YYYY-MM-DD/event_translations.json
            -> output/YYYY-MM-DD/event_scripts.json
PPT 大纲层  -> output/YYYY-MM-DD/ppt_outline.json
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
pytest tests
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

自动日报：

```bash
news-ai daily --date 2026-06-27 --mode auto --count 8
```

PPT 与音频相关：

```bash
news-ai export-ppt-project --date 2026-06-27
news-ai render-audio --date 2026-06-27
```

## 说明

- 默认人工入口是工作台，不再推荐手动拼接多条 CLI 作为主路径。
- 详细架构、历史决策、踩坑和已删阶段文档的知识沉淀，统一见 `docs/`。
