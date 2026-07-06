# News From AI — 三子项目工作台

本仓库统一管理三个子项目，覆盖 AI 资讯从采集、筛选、整合、PPT 制作到视频生成的全流程。

---

## 项目结构

```
/
├── datacollection/    ← AI 资讯采集与整合工作台（Python 3.12, v0.30）
├── datatoppt/         ← 智能 PPT 制作与发布流水线（TypeScript / Node 24）
├── ppttovideo/        ← datatoppt 输出转视频工作台（TypeScript / Node 24）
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
- **入口**: `cd datatoppt && ./start.sh`
- **端口**: 4311
- **停止**: `cd datatoppt && ./stop.sh`
- **文档**: [datatoppt/README.md](datatoppt/README.md)

### ppttovideo（datatoppt 输出 → MP4 + SRT）

检查 datatoppt 原始 `output/`，按页生成 TTS 旁白，用真实音频时长重排时间轴，输出无内嵌字幕的 MP4 与独立 SRT。

- **语言**: TypeScript (Node.js 24)
- **入口**: `cd ppttovideo && ./start.sh`
- **端口**: 4312
- **停止**: `cd ppttovideo && ./stop.sh`
- **输入**: `datatoppt/data/jobs/<id>/output/` 中的 `timeline.json` 与 `slides/slide-*.png`
- **文档**: [ppttovideo/README.md](ppttovideo/README.md)

---

## 运行时数据目录

| 目录 | 内容 | 说明 |
|------|------|------|
| `dbstore/` | 5 个 SQLite `.db` 文件 | 详见 [dbstore/README.md](dbstore/README.md) |
| `output/datacollection/data_{date}/` | `raw.json`, `candidate.json`, `localized_candidate.json` | 采集/整理/本地化层产物 |
| `output/datacollection/artifacts_{date}/` | `selected.json`, `synthesis_pack.json`, … | 评审/合成/演示策划产物 |
| `output/datacollection/logs/` | 运行日志 | 工作台运行时输出 |
| `ppttovideo/data/jobs/<id>/output/` | `video.mp4`, `subtitles.srt`, `narration.m4a`, `timeline.json`, `qa-report.json` | PPT 转视频运行时产物（gitignored） |

---

## 快速开始

```bash
# 一键启动全部工作台
./start.sh

# 单独启动某个工作台
./start.sh datacollection 2026-07-06
./start.sh datatoppt
./start.sh ppttovideo

# 一键关闭全部工作台
./stop.sh
```

详细用法请分别查看各子项目的 CLAUDE.md 或 README。
