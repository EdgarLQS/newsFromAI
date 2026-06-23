# AI 资讯日报播报系统

每日 AI 资讯从采集、整理到播报的完整工作流。三层架构：Python 爬虫采集 → Python 脚本整理 → Claude Code 驱动展示。

> **当前状态**：设计阶段，即将进入 MVP 开发。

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
