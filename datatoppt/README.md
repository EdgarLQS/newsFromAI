# AI 新闻 PPT Studio（datatoppt）

> 本子项目位于 `newsFromAI` 统一仓库的 `datatoppt/` 目录下，与 `datacollection/`（采集整合工作台）并行管理。
> 父层说明见 [../README.md](../README.md)。

本地一键生成可编辑 PPT、同步 SRT 字幕、页面时间轴、来源清单、预览 PDF、QA 报告和 ZIP 发布包。

## 启动

```bash
./start.sh
```

浏览器打开 `http://127.0.0.1:4310`。停止服务：

```bash
./stop.sh
```

首版使用 Node.js 24 的 TypeScript type stripping，无需额外安装运行依赖。PPT 生成依赖当前 Codex 工作区提供的 `@oai/artifact-tool`，PDF 和版式检查依赖工作区中的 LibreOffice 与演示文稿工具。

## 输入

- 5–10 条已筛选新闻；支持 Markdown 或 JSON。
- 必填：`title`、`url`、`source`、`summary`。
- 可选：`publishedAt`、`author`、`score`、`comments`。
- 示例：[examples/ai-news-2026-07-04.json](examples/ai-news-2026-07-04.json)。

## 输出与门禁

任务输出写入 `data/jobs/<job-id>/output/`。来源无法自动核验时仍会生成预览，但不生成 `release.zip`；在网页填写人工核验原因后才会生成正式发布包。

`report.pptx` 的逐页备注、`subtitles.srt` 和 `timeline.json` 来自同一份结构化讲稿。QA 会检查文字一致性、新闻覆盖、时间闭合、语速、页面渲染和越界。

## 验证

```bash
npm test
```

HTTP 适配层使用 Node 内置服务器。原计划采用 Fastify，但当前环境无法连接 npm registry；业务流水线和 API 路由已与 HTTP 层分离，后续可独立替换，不影响数据接口和测试。
