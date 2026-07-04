# CLAUDE.md — 父层概览

本仓库包含两个独立子项目，各自有完整的 CLAUDE.md。

**重要规则：**
- 子项目的 CLAUDE.md 在各自目录下，相互独立
- 编辑子项目代码时，切换上下文到对应子目录
- `.gitignore` 已统一配置，覆盖两个子项目

## 快速索引

| 子项目 | 语言 | 入口 | 自己的文档 |
|--------|------|------|-----------|
| `datacollection/` | Python 3.12 | `news-ai serve --date YYYY-MM-DD` | `datacollection/CLAUDE.md` |
| `datatoppt/` | TypeScript (Node 24) | `cd datatoppt && npm start` | `datatoppt/README.md` |

## Git 信息

- 父层 `.git` 保留了 newsFromAI（现 datacollection/）的完整历史
- datatoppt 从 Codex 项目复制而来，作为新的仓库内容
- 使用 `git log --follow datacollection/xxx` 可追溯改名前的历史