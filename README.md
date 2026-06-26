# AI 资讯日报播报系统

每日 AI 资讯从采集、整理、本地化到播报与 PPT 制作的完整工作流。

> 当前状态：`v0.11` 制作详情页与进度可视化已落地，下一步计划是 `v0.12` 基础契约加固。

## 快速入口

- 协作上下文：[CLAUDE.md](/Users/edgarlqs/Downloads/newsFromAI/CLAUDE.md)
- 文档索引：[docs/README.md](/Users/edgarlqs/Downloads/newsFromAI/docs/README.md)
- 当前架构：[docs/architecture.md](/Users/edgarlqs/Downloads/newsFromAI/docs/architecture.md)
- 版本历史：[docs/history.md](/Users/edgarlqs/Downloads/newsFromAI/docs/history.md)
- 当前计划：[docs/2026-06-26-v0.12-contract-foundation-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-26-v0.12-contract-foundation-plan.md)
- 上一计划：[docs/2026-06-26-v0.11-production-page-progress-plan.md](/Users/edgarlqs/Downloads/newsFromAI/docs/2026-06-26-v0.11-production-page-progress-plan.md)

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

启动工作台：

```bash
news-ai serve --date 2026-06-25
```

自动日报：

```bash
news-ai daily --date 2026-06-25 --mode auto --count 8
```

PPT 与音频相关：

```bash
news-ai export-ppt-project --date 2026-06-25
news-ai render-audio --date 2026-06-25
```

## 说明

- 默认人工入口是工作台，不再推荐手动拼接多条 CLI 作为主路径。
- 详细架构、历史决策、踩坑和已删阶段文档的知识沉淀，统一见 `docs/`。
