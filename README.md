# News From AI — 双子项目工作台

本仓库统一管理两个子项目，覆盖 AI 资讯从采集、筛选、整合到 PPT 制作的全流程。

---

## 项目结构

```
/
├── datacollection/    ← AI 资讯采集与整合工作台（Python 3.12, v0.30）
├── datatoppt/         ← 智能 PPT 制作与发布流水线（TypeScript / Node 24）
├── dbstore/           ← 5 个 SQLite 数据库统一存放
├── output/            ← 运行时生成产物（gitignored）
│   └── datacollection/
│       ├── data_{date}/       ← 采集/整理/本地化 JSON
│       ├── artifacts_{date}/  ← 合成/演示策划/素材
│       └── logs/              ← 运行日志
├── README.md          ← 本文件（父层说明）
└── .gitignore         ← 统一忽略规则
```

---

## 子项目说明

### datacollection（采集与整合）

每日 AI 资讯的完整工作台：采集、整理、人工确认、摘要生成、快照发布。

- **语言**: Python 3.12
- **入口**: `cd datacollection && ./start.sh`
- **文档**: [datacollection/CLAUDE.md](datacollection/CLAUDE.md) / [datacollection/docs/](datacollection/docs/)
- **状态**: `v0.30`

### datatoppt（AI 新闻 → PPT）

基于输入新闻内容自动生成可编辑 PowerPoint 演示文稿，含字幕、时间线、来源验证和 QA 报告。

- **语言**: TypeScript (Node.js 24)
- **入口**: `cd datatoppt && npm start`
- **端口**: 4310
- **文档**: [datatoppt/README.md](datatoppt/README.md)

---

## 运行时数据目录

| 目录 | 内容 | 说明 |
|------|------|------|
| `dbstore/` | 5 个 SQLite `.db` 文件 | 详见 [dbstore/README.md](dbstore/README.md) |
| `output/datacollection/data_{date}/` | `raw.json`, `candidate.json`, `localized_candidate.json` | 采集/整理/本地化层产物 |
| `output/datacollection/artifacts_{date}/` | `selected.json`, `synthesis_pack.json`, … | 评审/合成/演示策划产物 |
| `output/datacollection/logs/` | 运行日志 | 工作台运行时输出 |

---

## 快速开始

```bash
# 采集整合工作台
cd datacollection && ./start.sh

# PPT 工作室（另开终端）
cd datatoppt && npm start
```

详细用法请分别查看各子项目的 CLAUDE.md 或 README。