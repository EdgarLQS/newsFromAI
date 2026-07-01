# AI 信息获取与整合工作台

每日 AI 资讯从采集、整理、本地化、人工筛选到信息整合包的完整工作流。演示策划包、Markdown Deck、素材资产清单、通用 Handoff Bundle、Materials Manifest 和 Materials Bundle 是当前稳定中间产物；播报稿、音频、旧 PPT 输出继续作为兼容输出适配器保留。

> 当前状态：`v0.23` 已将信息整合预览拆为独立 `/synthesis` 页面，并收口根工作台的重复详情区域；`v0.22` 的 `materials_bundle.v1` 继续作为稳定材料层保留。
> 当前计划：`v0.24` 将从采集到 Markdown Deck 建立端到端内容质量闭环，重点解决标签主题过碎、重复正文、低信息密度和占位结论。

## 快速入口

- 协作上下文：[CLAUDE.md](CLAUDE.md)
- 文档索引：[docs/README.md](docs/README.md)
- 当前架构：[docs/architecture.md](docs/architecture.md)
- 版本历史：[docs/history.md](docs/history.md)
- v0.24 实施计划：[docs/2026-07-01-v0.24-end-to-end-editorial-quality-loop-plan.md](docs/2026-07-01-v0.24-end-to-end-editorial-quality-loop-plan.md)
- v0.23 实施计划：[docs/2026-07-01-v0.23-synthesis-preview-page-plan.md](docs/2026-07-01-v0.23-synthesis-preview-page-plan.md)
- v0.22 实施计划：[docs/2026-06-30-v0.22-materials-bundle-downstream-acceptance-plan.md](docs/2026-06-30-v0.22-materials-bundle-downstream-acceptance-plan.md)
- v0.21 实施计划：[docs/2026-06-30-v0.21-materials-manifest-plan.md](docs/2026-06-30-v0.21-materials-manifest-plan.md)
- v0.20 实施计划：[docs/2026-06-30-v0.20-handoff-consumer-contract-and-ci-plan.md](docs/2026-06-30-v0.20-handoff-consumer-contract-and-ci-plan.md)
- v0.19 实施计划：[docs/2026-06-30-v0.19-handoff-browser-acceptance-plan.md](docs/2026-06-30-v0.19-handoff-browser-acceptance-plan.md)
- v0.18 实施计划：[docs/2026-06-30-v0.18-presentation-asset-layer-browser-acceptance-production-freeze-plan.md](docs/2026-06-30-v0.18-presentation-asset-layer-browser-acceptance-production-freeze-plan.md)

## 数据流

```text
采集层      -> data/YYYY-MM-DD/raw.json
整理层      -> data/YYYY-MM-DD/candidate.json
本地化层    -> data/YYYY-MM-DD/localized_candidate.json
评审层      -> output/YYYY-MM-DD/review_decisions.json
             -> output/YYYY-MM-DD/selected.json
整合层      -> output/YYYY-MM-DD/synthesis_pack.json
             -> output/YYYY-MM-DD/topic_index.json
             -> output/YYYY-MM-DD/evidence_index.json
演示策划层  -> output/YYYY-MM-DD/presentation_pack.json
             -> output/YYYY-MM-DD/presentation_pack_state.json
             -> output/YYYY-MM-DD/presentation_deck.r{revision}.md
素材资产层  -> output/YYYY-MM-DD/presentation_assets.json
             -> output/YYYY-MM-DD/presentation_asset_manifest.r{revision}.json
交接包层    -> output/YYYY-MM-DD/presentation_handoff.r{revision}.json
             -> output/YYYY-MM-DD/presentation_handoff.r{revision}.md
原材料清单层 -> output/YYYY-MM-DD/materials_manifest.r{revision}.json
             -> output/YYYY-MM-DD/materials_manifest.r{revision}.md
完整材料包层 -> output/YYYY-MM-DD/materials_bundle.r{revision}.json
             -> output/YYYY-MM-DD/materials_bundle.r{revision}.md
兼容输出适配器 -> output/YYYY-MM-DD/script.md
             -> output/YYYY-MM-DD/script_parts.json
             -> output/YYYY-MM-DD/audio.mp3
             -> output/YYYY-MM-DD/ppt.html
             -> output/YYYY-MM-DD/ppt_outline.json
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
pytest -m "not integration and not slow" -q
pytest tests
npm test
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

自动采集与整理：

```bash
news-ai daily --date 2026-06-27 --mode auto --count 8
```

Handoff 下游消费校验（只读，不生成、不修改产物）：

```bash
news-ai handoff validate --date 2026-06-27
news-ai handoff validate --date 2026-06-27 --revision 3
news-ai handoff validate --date 2026-06-27 --json
```

原材料 Manifest 导出与校验：

```bash
news-ai materials export --date 2026-06-27
news-ai materials export --date 2026-06-27 --revision 3
news-ai materials validate --date 2026-06-27
news-ai materials validate --date 2026-06-27 --revision 3
news-ai materials validate --date 2026-06-27 --json
```

完整 Materials Bundle 导出与校验：

```bash
news-ai materials bundle --date 2026-06-27
news-ai materials bundle --date 2026-06-27 --revision 3
news-ai materials bundle --date 2026-06-27 --json
news-ai materials bundle validate --date 2026-06-27
news-ai materials bundle validate --date 2026-06-27 --revision 3
news-ai materials bundle validate --date 2026-06-27 --json
```

可选兼容输出适配器：

```bash
news-ai export-ppt-project --date 2026-06-27
news-ai render-audio --date 2026-06-27
```

## 说明

- 默认人工入口是信息工作台和 `/presentation`，不再推荐手动拼接多条 CLI 作为主路径。
- 本项目主线只负责信息获取、筛选与整合，以及演示策划包、Markdown Deck、素材资产清单、通用 Handoff Bundle、Materials Manifest 和 Materials Bundle；具体输出形态建议由独立下游项目承接。
- `news-ai handoff validate` 是只读消费者校验入口，优先读取 `presentation_pack_state.json.revision`，否则扫描最大 `presentation_handoff.r*.json` revision。
- `news-ai materials validate` 是只读原材料包校验入口，不生成、不修复、不修改任何产物。
- `news-ai materials export` 在完整校验通过后写入同 revision 的 JSON 与 Markdown 摘要。
- `news-ai materials bundle validate` 是只读完整材料包校验入口，会检测 Bundle 快照中的 sha256/size 是否与当前文件一致。
- `news-ai materials bundle` 在完整校验通过后写入同 revision 的 JSON 与 Markdown 摘要，失败时不保留本轮半套 Bundle 文件。
- `/presentation` 当前尚未接入 Materials Bundle readiness 展示与导出按钮；本轮先完成后端 Bundle、CLI、下游样板和测试闭环。
- Markdown Deck 文件命名契约为 `output/YYYY-MM-DD/presentation_deck.r{revision}.md`。
- Asset Manifest 文件命名契约为 `output/YYYY-MM-DD/presentation_asset_manifest.r{revision}.json`。
- Handoff Bundle 文件命名契约为 `output/YYYY-MM-DD/presentation_handoff.r{revision}.json` 和 `output/YYYY-MM-DD/presentation_handoff.r{revision}.md`。
- Materials Manifest 文件命名契约为 `output/YYYY-MM-DD/materials_manifest.r{revision}.json` 和 `output/YYYY-MM-DD/materials_manifest.r{revision}.md`。
- Materials Bundle 文件命名契约为 `output/YYYY-MM-DD/materials_bundle.r{revision}.json` 和 `output/YYYY-MM-DD/materials_bundle.r{revision}.md`。
- `/production` 是旧输出适配器兼容入口，保留直接访问但不再扩展。
- 详细架构、历史决策、踩坑和已删阶段文档的知识沉淀，统一见 `docs/`。
