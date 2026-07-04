# News From AI — 双子项目工作台

本仓库统一管理两个子项目，覆盖 AI 资讯从采集、筛选、整合到 PPT 制作的全流程。

---

## 项目结构

```
/
├── datacollection/     ← AI 资讯信息采集与整合工作台
├── datatoppt/          ← 智能 PPT 制作与发布流水线
├── README.md           ← 本文件（父层说明）
└── .gitignore          ← 统一忽略规则
```

---

## 子项目说明

### datacollection（采集与整合）

每日 AI 资讯的完整工作台：采集、整理、人工确认、摘要生成、快照发布。

- **语言**: Python 3.12
- **入口**: `news-ai serve --date YYYY-MM-DD`
- **文档**: [datacollection/CLAUDE.md](datacollection/CLAUDE.md) / [datacollection/docs/](datacollection/docs/)
- **状态**: `v0.30`

### datatoppt（AI 新闻 → PPT）

基于输入新闻内容自动生成可编辑 PowerPoint 演示文稿，含字幕、时间线、来源验证和 QA 报告。

- **语言**: TypeScript (Node.js 24)
- **入口**: `cd datatoppt && npm start`
- **端口**: 4310
- **文档**: [datatoppt/README.md](datatoppt/README.md)

---

## 快速开始

```bash
# 采集整合工作台
cd datacollection && ./start.sh

# PPT 工作室（另开终端）
cd datatoppt && npm start
```

详细用法请分别查看各子项目的 CLAUDE.md 或 README。