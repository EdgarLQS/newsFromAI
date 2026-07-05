# CLAUDE.md — 父层概览（双子项目）

本仓库将一个 AI 信息采集整合项目与一个 AI 新闻 PPT 制作项目统一管理。

## 项目结构

```
/
├── datacollection/     ← AI 资讯信息采集与整合工作台（Python 3.12）
│   ├── src/            ← 源码
│   ├── tests/          ← 测试（72 个）
│   ├── docs/           ← 文档
│   ├── CLAUDE.md       ← 子项目详细上下文
│   └── AGENTS.md       ← 协作规则
│
├── datatoppt/          ← AI 新闻 PPT 制作流水线（TypeScript, Node 24）
│   ├── src/            ← 源码
│   ├── tests/          ← 测试（11 个）
│   ├── public/         ← 前端页面
│   └── README.md       ← 说明
│
├── dbstore/            ← SQLite 数据库统一存放（gitignored *.db）
│   ├── README.md       ← 各 DB 用途说明
│   ├── news_store.db
│   ├── runtime_status.db / seen_titles.db / story_clusters.db / translation_cache.db
│
├── output/             ← 运行时生成产物（gitignored）
│   └── datacollection/
│       ├── data_{date}/         ← 采集/整理/本地化 JSON
│       ├── artifacts_{date}/    ← 合成/演示策划等产物
│       ├── logs/                ← 运行日志
│       └── user_preferences.json
│
├── README.md           ← 父层说明
└── .gitignore          ← 统一忽略规则
```

## 快速入口

| 子项目 | 入口命令 | 自己的文档 |
|--------|----------|-----------|
| `datacollection/` | `cd datacollection && ./start.sh` | `datacollection/CLAUDE.md` |
| `datatoppt/` | `cd datatoppt && npm start` | `datatoppt/README.md` |

## 重要规则

- 子项目的 CLAUDE.md 在各自目录下，相互独立。编辑子项目代码时切换上下文到对应子目录。
- `.gitignore` 已统一配置，覆盖两个子项目。
- 父层 `.git` 保留了 `datacollection/` 的完整历史（`git log --follow datacollection/xxx` 可追溯改名前的历史）。
- `datatoppt` 从独立的 Codex 项目复制而来，无独立 Git 历史。

## 环境

- Python 3.12 / conda 环境: `news-from-ai`
- Node.js 24（TypeScript type stripping）
- conda 路径: `/Users/edgarlqs/miniforge3/bin/conda`

```bash
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai ruff check datacollection/src datacollection/tests
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai mypy datacollection/src
/Users/edgarlqs/miniforge3/bin/conda run -n news-from-ai python -m pytest datacollection/tests
cd datatoppt && npm test
```