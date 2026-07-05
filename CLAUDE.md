# CLAUDE.md — 父层概览（双子项目）

本仓库将一个 AI 信息采集整合项目与一个 AI 新闻 PPT 制作项目统一管理。

## 快速索引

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