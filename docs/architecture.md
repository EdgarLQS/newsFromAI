# 当前架构

本文档描述当前仍生效的系统结构，不记录阶段性实施过程。

## 系统目标

系统目标从“每日 AI 资讯播报与 PPT 制作闭环”调整为“信息获取与整合工作台”。

`newsFromAI` 的核心职责是把分散来源中的 AI 相关信息采集回来，经过清洗、去重、分类、本地化、人工筛选和主题整合，形成可追溯、可复用的信息材料包。

播报稿、音频、PPT HTML、PPT 大纲和 `ppt-master` 项目包继续作为历史兼容能力和可选输出适配器存在，但不再是系统主流程的完成标准。后续文章、PPT、播客、视频、Newsletter 等具体内容成品，建议由独立下游项目消费本项目产出的信息整合包、演示策划包、素材资产清单、通用 Handoff Bundle、原材料 Manifest 或完整 Materials Bundle。

## 核心数据流

```text
来源层
  -> config.yaml / config.local.yaml
  -> source status / source health

采集层
  -> data/YYYY-MM-DD/raw.json

整理层
  -> data/YYYY-MM-DD/candidate.json

理解层
  -> data/YYYY-MM-DD/localized_candidate.json

评审层
  -> output/YYYY-MM-DD/review_decisions.json
  -> output/YYYY-MM-DD/selected.json

整合层（主线 v0.15）
  -> output/YYYY-MM-DD/synthesis_pack.json
  -> output/YYYY-MM-DD/topic_index.json
  -> output/YYYY-MM-DD/evidence_index.json

演示策划层（v0.16~v0.17）
  -> output/YYYY-MM-DD/presentation_pack.json
  -> output/YYYY-MM-DD/presentation_pack_state.json
  -> output/YYYY-MM-DD/presentation_deck.r{revision}.md

素材资产层（v0.18）
  -> output/YYYY-MM-DD/presentation_assets.json
  -> output/YYYY-MM-DD/presentation_asset_manifest.r{revision}.json

交接包层（v0.19）
  -> output/YYYY-MM-DD/presentation_handoff.r{revision}.json
  -> output/YYYY-MM-DD/presentation_handoff.r{revision}.md

原材料清单层（v0.21）
  -> output/YYYY-MM-DD/materials_manifest.r{revision}.json
  -> output/YYYY-MM-DD/materials_manifest.r{revision}.md

完整材料包层（v0.22）
  -> output/YYYY-MM-DD/materials_bundle.r{revision}.json
  -> output/YYYY-MM-DD/materials_bundle.r{revision}.md
  -> output/YYYY-MM-DD/resource_snapshots.r{revision}.json
  -> output/YYYY-MM-DD/remote_resources.r{revision}.json

输出适配器（兼容能力）
  -> output/YYYY-MM-DD/production_state.json
  -> output/YYYY-MM-DD/event_translations.json
  -> output/YYYY-MM-DD/event_scripts.json
  -> output/YYYY-MM-DD/script.md
  -> output/YYYY-MM-DD/script_parts.json
  -> output/YYYY-MM-DD/audio.mp3
  -> output/YYYY-MM-DD/ppt.html
  -> output/YYYY-MM-DD/ppt_outline.json
  -> output/YYYY-MM-DD/image_prompts.json
  -> output/YYYY-MM-DD/ppt_style.json
```

## 当前推荐工作流

1. `news-ai serve --date YYYY-MM-DD`
2. 在根工作台执行 `collect -> curate -> localize/understand`。
3. 浏览候选池，按来源、主题、标签和兴趣筛选信息。
4. 保存人工选择到 `selected.json`。
5. 生成信息整合包：`synthesis_pack.json`、`topic_index.json`、`evidence_index.json`。
6. 进入 `/presentation`，生成、审核、编辑并定稿 presentation pack。
7. 导出 revisioned Markdown Deck。
8. 生成并审核素材资产，导出 revisioned asset manifest。
9. 导出 revisioned Handoff Bundle，交给独立下游项目消费。
10. 导出 Materials Manifest，形成覆盖 `data/` 与 `output/` 主线产物的结构化原材料清单。
11. 导出 Materials Bundle，形成可复现、可校验、可由下游样板读取的完整材料包索引。
12. 如需沿用旧流程，可进入 `/production` 或相关输出适配器。

## 页面职责与下一迭代边界

当前根工作台 `/` 负责候选筛选与生成信息整合包；只读 `/synthesis` 负责整合包预览；`/presentation` 承载演示策划与交接产物审核；`/production` 是冻结兼容入口。

v0.24 将保持现有页面、文件、generation ID、revision、Handoff、Manifest 和 Bundle 权威契约不变，集中改进从采集到 Markdown Deck 的内容质量：Synthesis 从标签分组升级为新闻主线归并，Presentation 根据内容密度规划页序，并在 finalize/export 前阻断重复句、占位文本、空洞结论和无证据 claim。

## Presentation 与 Handoff API

```text
GET  /api/presentation/state                   -> presentation.py
POST /api/presentation/plan                    -> presentation.py
GET  /api/presentation/pack                    -> presentation.py
PUT  /api/presentation/pack                    -> presentation.py
POST /api/presentation/validate                -> presentation.py
POST /api/presentation/finalize                -> presentation.py
POST /api/presentation/export/markdown         -> presentation.py
GET  /api/presentation/assets                  -> presentation.py
POST /api/presentation/assets/plan             -> presentation.py
PUT  /api/presentation/assets                  -> presentation.py
POST /api/presentation/export/asset-manifest   -> presentation.py
POST /api/presentation/export/handoff          -> handoff.py
```

## 状态 API 契约

- `GET /api/status` 的当前权威结构是 `{date, task, artifacts, stages}`。
- `task` 是当前后台任务状态，包含 `status`、`task_type`、`step`、`message`、`error`、进度字段等。
- `artifacts` 只表达文件或目录是否存在，字段名必须直接对应产物名，例如 `raw_json`、`candidate_json`、`localized_candidate_json`、`selected_json`、`synthesis_pack_json`。
- `stages` 表达业务阶段状态，取值限定为 `ready`、`missing`、`partial`。
- 前端不得再读取 `has_collect`、`has_curate`、`has_localized`、`has_selection`、`has_synthesis` 这类混合阶段语义的旧字段。

## Handoff 契约

- `presentation_handoff.r{revision}.json` 是 v0.19 的权威下游交接契约。
- `presentation_handoff.r{revision}.md` 是同 revision 的人工审阅摘要。
- Handoff 聚合 presentation pack、Markdown Deck、asset manifest、accepted assets、slide/block/asset 级证据引用和质量提示。
- Handoff 不绑定 PPT、文章、视频或 Newsletter 等具体输出形态。
- `POST /api/presentation/export/handoff` 只在 ready、非 stale、revision 匹配且依赖产物齐全时成功。
- API 响应只返回相对文件名和结构化数据。
- v0.20 起，Handoff 下游消费应先通过只读 validator 校验 `presentation_handoff.v1`、同 revision companion 文件、相对路径约束和证据引用 warning。

## Materials Manifest 契约（v0.21）

- `materials_manifest.r{revision}.json` 是结构化原材料审计与移交入口，同 revision Markdown 摘要用于人工审阅。
- Manifest 覆盖 `data/YYYY-MM-DD/` 与 `output/YYYY-MM-DD/` 中的主线产物，包括 raw、candidate、localized candidate、review decisions、selected、synthesis、topic/evidence、presentation、asset manifest 和 handoff。
- Manifest 只记录相对路径、存在性、size、sha256、关键统计和 readiness，不复制完整 JSON 内容。
- revision 复用 `presentation_pack_state.json.revision`，不新增独立 materials revision。
- `news-ai materials validate` 是只读校验入口；`news-ai materials export` 仅在完整校验通过后写入同 revision JSON 与 Markdown 摘要。
- 本层不抓取网页全文，不下载图片二进制，不新增 Web API。

## Materials Bundle 契约（v0.22）

- `materials_bundle.r{revision}.json` 是完整材料包索引入口，同 revision Markdown 摘要用于人工审阅。
- Bundle 复用 `presentation_pack_state.json.revision`，不新增第二套 revision 权威。
- Bundle 覆盖 Materials Manifest、Handoff、Markdown Deck、Asset Manifest、presentation assets、synthesis/topic/evidence、selected/review decisions，以及 raw/candidate/localized candidate。
- Bundle 只记录相对路径、文件存在性、size、sha256、entrypoints、resources、summary、readiness 和 validation，不内联网页全文或图片二进制。
- `news-ai materials bundle validate` 是只读校验入口，会检测已导出 Bundle 快照中的 sha256/size 是否与当前文件一致。
- `news-ai materials bundle` 仅在完整校验通过后写入同 revision JSON 与 Markdown 摘要；失败时不保留本轮半套产物，覆盖失败时保留旧产物。
- `docs/examples/materials_bundle_consumer.py` 是最小下游消费样板，用于证明独立读取器可通过 Bundle entrypoints 找到 Handoff、Markdown Deck 和 Asset Manifest。
- 当前 v0.22 已完成后端 Bundle、CLI、下游样板和测试；`/presentation` 的 Materials Bundle readiness 展示、导出 API/UI 与 Playwright 浏览器验收仍是后续遗留项。

## 关键设计决策

- `newsFromAI` 的核心产品边界是信息材料生产，不是内容成品生产。
- 配置态和运行态分离：人工配置留在 `config.yaml`，自动状态进入数据目录或轻量状态文件。
- 候选 schema 稳定优先，下游逻辑尽量依赖 schema 而不是上游临时细节。
- 素材增强优先利用 RSS feed 已有字段，不默认抓全文网页。
- 工作台所有写操作共享同一把写任务锁，避免文件竞争。
- 信息整合包必须尽量保留证据链，避免只产出不可追溯的摘要。
- Presentation Intent Pack、Markdown Deck、Asset Manifest 和 Handoff Bundle 都不是 PPTX，不绑定具体输出形态。
- Materials Manifest 是审计和移交清单，不替代任何现有权威数据文件。
- Materials Bundle 是可复现材料包索引，不替代 Manifest/Handoff 等已有权威文件，也不新增独立 revision。
- PPT 采用双仓协作，不在 `newsFromAI` 中重写 `ppt-master` 能力。

## 当前已知风险

- `/production`、PPT、音频能力仍可用，但如果继续放在默认入口，会干扰“信息获取与整合”的产品定位。
- `ppt-master` 路径历史上出现过尾随空格目录，路径规范化需要谨慎处理。
- README、文档索引、历史和架构必须始终同步当前版本状态，避免入口信息滞后。
- `handlers.py` 仍承担部分业务逻辑；路由表分发已投产，但部分 `api/*` 模块仍指向 handlers 方法。完整迁移到独立模块属于后续优化。
- 浏览器真实验收依赖可用的 Playwright runtime；v0.20 已把 runtime 安装、本地服务启动和 `npm test` 纳入 CI。
- Materials Bundle 已覆盖结构化主线材料索引；网页全文、图片二进制和真实远程资源快照仍属于后续独立规划。
- `/presentation` 尚未接入 Materials Bundle 导出 API/UI，浏览器验收需在后续版本补齐。
- 根工作台的信息详情与整合预览目前仍共用右侧面板；v0.23 将删除重复详情展示并把整合预览迁移到独立只读页面。
