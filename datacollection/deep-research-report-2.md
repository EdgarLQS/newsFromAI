# newsFromAI 升级为 AI 内容生产平台的深度研究报告

## 执行摘要

本报告的核心判断是：**newsFromAI 不应继续沿着“新闻采集工具 → 直接生成 PPT/文章”的路径演进，而应明确升级为一个以“知识资产”和“中间协议”为中心的 AI 内容生产平台，也就是 Content Operating System**。在这个目标下，最关键的架构决策不是先接更多 Builder，而是先把 **Intent Pack 层**做成产品级能力：定义 `presentation_pack.v1` 协议、建立 Planner、接入验证体系、明确资产策略，再让 PptxGenJS、python-pptx、Marp 这类工具只做 Builder。这个判断与业界成熟实践的共同点一致：把“结构化内容模型”与“最终渲染器”分离，可以显著提升可复用性、可验证性和跨渠道输出能力。Portable Text、Contentful Content Model、AEM Content Fragments、Pandoc AST 和 Open XML PresentationML 都体现了这种“中间结构先行”的设计哲学。citeturn4search22turn6search2turn6search3turn4search3turn6search5turn6search16

从可执行性看，**最优先的三件事**是：第一，把当前文件型 JSON 流正式抽象为五层能力模型：Capture、Review、Synthesis、Intent Pack、Builder；第二，把系统底座从“文件即主存”升级为“PostgreSQL 为主存，JSON 文件为导入导出协议”，并在必要时通过 `jsonb`、GIN 索引、事务级 advisory lock 以及可选的 JSON Schema 校验扩展，承担系统状态、一致性和并发控制；第三，把仓库形态升级为前后端分离和源码拆分的三层架构：前端工作台、后端 API/Service、数据库与对象资产层。PostgreSQL 官方文档明确支持 `jsonb`、GIN 索引与 advisory lock；PostGIS 提供 `geometry/geography` 类型与空间索引，可作为未来地区热度、来源地理覆盖或地图化能力的可选基础，而不是当前主路径的硬依赖。citeturn3search12turn3search4turn3search5turn3search17turn11search1

从交付顺序看，建议采用**先协议、后 Builder；先 Markdown 验证、后 editable PPTX** 的策略。Marp 官方工具可以快速把 Markdown 转成 HTML/PDF/PPTX，但其官方讨论已经明确：内建 PPTX 更多是“预渲染页”的交付格式，而不是理想的可编辑原生 PPTX；相对地，PptxGenJS 明确支持文字、表格、图表、图片、母版和演讲者备注，python-pptx 则明确支持创建、读取、更新 PPTX 和 notes slide，因此这两条链更适合作为最终 editable PPT Builder。也就是说：**Marp 最适合做预览与中间校验，不适合承担最终“可编辑 PPTX”的主 Builder；PptxGenJS 和 python-pptx 才应该是主战场。** citeturn10search6turn10search8turn12search0turn12search5turn12search9turn12search13turn3search3turn4search0turn4search8

时间线上，建议把未来两个到三个迭代的重心放在协议和数据库落地，而不是继续直接扩容输出模板。一个可执行的节奏是：**v0.15 完成 Synthesis MVP 收口；v0.16 落地 `presentation_pack.v1`、Planner、Validation 与数据库主存；v0.17 完成前后端分离的 Pack 编辑/预览闭环；v0.18 完成 PptxGenJS editable PPTX Builder；v0.19 再扩展 Article Pack/Newsletter Pack；v1.0 再做 Builder 插件化、资产治理和多租户/权限化。** 以单人主导、小范围协作的节奏估算，v0.15 到 v0.19 总体约需 **46–74 人日**，若团队规模更大可并行压缩；但部署环境、团队规模、是否必须保留现有文件为只读，当前均**未指定**，因此工期结论仅能作为粗略规划。citeturn9view0turn7view0turn3search12turn3search4turn12search0turn4search0

## 研究边界与关键假设

截至 **2026-06-29（America/Los_Angeles）**，公开访问 `https://github.com/EdgarLQS/newsFromAI` 返回 404；同时，公开可见的 GitHub 用户主页显示 `EdgarLQS` 当前公开可见仓库入口存在，但无法从公开页面直接确认 `newsFromAI` 为可抓取公共仓库。因此，本报告**无法通过公开 Web 对 newsFromAI 私有源码做逐文件核验**；凡涉及 `selection`、`synthesis`、`serve/api/synthesis.py`、`tests/test_synthesis_service.py`、`DatePaths` 等项目内现状的描述，均以你在本次对话中已明确提供的现状为工作前提，并统一标记为“**待仓内复核**”。citeturn9view0turn7view0

本报告采用以下输入边界。已明确输入包括：你希望把项目从“新闻采集工具”升级为“AI 内容生产平台 / Content Operating System”；你认可五层能力划分 Capture / Review / Synthesis / Intent Pack / Builder；你新增了约束“前后端分离、PostgreSQL+PostGIS、三层架构、源码拆分”；你已经明确了 `presentation_pack.v1` 是近期最重要的中间协议。**未指定项**包括：部署环境、团队规模、是否必须保留现有文件为只读、数据库是否可安装扩展、前端技术栈、鉴权与多租户是否在首版进入。下面所有“推荐方案”都会明确指出对这些未指定项的依赖。

为了避免把“私有仓内现状”和“行业可验证事实”混在一起，本文将证据分成两类：**项目内现状证据**采用“用户前序提供、待仓内复核”的方式表述；**行业与技术能力事实**则尽量引用官方文档、官方标准或官方项目 README，例如 PostgreSQL、PostGIS、JSON Schema、PptxGenJS、python-pptx、Marp、Contentful、AEM、Portable Text、Pandoc 与微软 Open XML 文档。citeturn3search6turn3search12turn3search5turn12search0turn4search0turn10search2turn6search2turn6search3turn4search22turn4search3turn6search5

## 当前状态评估

### 项目现状判断

基于你前序消息中已经给出的项目现状，当前 newsFromAI 已经不只是“抓新闻”，而是大致具备了以下四类能力，**但这些能力仍停留在“文件驱动 + 服务拼接”的阶段**，尚未进入真正的“内容操作系统”状态。

| 维度 | 已知现状 | 研判 | 主要差距 |
|---|---|---|---|
| Selection | 已有 selection / review 相关能力，`selected.json` 已被定义为进入后续整合层的人工确认结果 | 说明 Review 层雏形已存在 | 仍像“步骤输出文件”，而不是可审计业务实体 |
| Synthesis | 已有 `SynthesisService`，从 `selected.json` 生成 `synthesis_pack.json`、`topic_index.json`、`evidence_index.json` 的雏形 | 说明知识整合层方向正确，且已经关注 traceability | 仍缺 timeline / impact / open_questions / recommended_use 等完整领域模型 |
| API | 已有 synthesis API，如构建、读取 state / pack / topics / evidence | 说明系统已经向服务形态迈出一步 | API 契约仍偏“文件接口的 HTTP 包装”，不是清晰的业务资源模型 |
| 测试 | 已有 service 级测试、幂等/回退等测试意识 | 说明工程质量基础不错 | 还缺 contract、API、数据库、Builder 输出一致性和 UI 验收测试 |
| 存储 | 当前主线仍以 JSON 文件流为主 | 对本地工作台非常友好 | 多用户、一致性、查询、审计、权限、回滚和分析能力都不够 |
| Builder | 目前方向已经开始意识到 Builder 不该承担 Planner | 架构判断是对的 | 中间协议尚未制度化，Builder 仍可能被迫承接内容决策 |

### 差距与风险

**最大的优点**是：你已经把系统主线从“直接做成品”收敛到了“先形成知识材料包”。这是方向上最关键的一步，因为一旦系统把 `selected` 到 `synthesis_pack` 这一段做成稳定、可追溯的知识层，后续无论要做 PPT、文章、Newsletter、播客稿还是视频脚本，都可以在其上抽象各自的 Intent Pack，而不用重新解决采集、筛选、归因与证据链问题。

**最大的风险**也很明确：如果此时继续沿着“在现有 Synthesis 后直接接 PPT 生成”的路线推进，项目会再次把“内容策划”的责任丢给 Builder 或 LLM prompt。那样短期看会很快，长期则会形成新的技术债：内容逻辑不可复用、不可验证、不可审计、不可稳定回归，最终 Builder 与 Planner 混成一团，系统无法演进为真正的平台。

### 待仓内复核的核查清单

由于当前无法直接抓取私有仓，本报告建议你把以下文件作为**第一轮仓内核查入口**，并把核查结果补充到后续实施文档中。它们是最适合承载“现状评估”的位置：

| 优先核查文件 | 目的 | 应确认的问题 |
|---|---|---|
| `README.md` | 项目定位、主流程、版本状态 | 是否仍混杂“资讯播报/PPT 生成工具”旧叙事 |
| `docs/architecture*.md` 或类似架构文档 | 数据流与能力边界 | 是否已显式出现五层模型与 Intent Pack |
| `src/.../features/selection/*` | Review 语义 | Review 决策是否已抽象成领域对象而非文件状态 |
| `src/.../features/synthesis/*` | Synthesis 领域模型 | 是否包含 topic/fact/evidence 之外的 timeline/impact/open_questions |
| `src/.../serve/api/synthesis.py` | API 资源化程度 | 是否仍以文件路径/文件状态为中心 |
| `tests/test_synthesis_service.py` | 当前质量基线 | 是否覆盖幂等、降级、traceability、空输入、错误恢复 |
| `storage/paths.py` 或 `DatePaths` | 存储模式 | 是否仍以 output/date 目录为权威状态 |

### 当前阶段的架构结论

在目前这个阶段，**你不需要重写已存在的 selection / synthesis 代码**。更好的策略是把它们**重新归位**：

- selection 归位为 **Review 层**
- synthesis 归位为 **Knowledge Synthesis 层**
- 当前 API 归位为 **初代 Service API**
- 当前 JSON 文件归位为 **协议载体 / 迁移源 / 导入导出格式**
- 下一步新增的重点，不是更多最终输出，而是 **Intent Pack + 数据主存 + 前后端拆分**

这个判断与行业实践是一致的：结构化内容系统通常会把“采集/录入”“结构化内容”“渠道渲染”分开，而不是让前端页面或渲染器反向定义内容本身。Contentful 用 content model 管内容结构，AEM 用 Content Fragment model 管结构化内容，Portable Text 用开放块级协议承载结构化内容，Pandoc 用 AST 作为文档中间表示，Open XML 的 PresentationML 则把 PPT 的最终可编辑结构表达为标准化文档部件。citeturn6search2turn6search3turn4search22turn4search3turn6search5turn6search16

## 目标架构设计

### 总体设计原则

建议把 newsFromAI 的目标架构定义为：

> **一个前后端分离、数据库主存、五层业务能力清晰、Builder 插件化的本地优先 AI Content Operating System。**

这里的“本地优先”并不意味着继续以文件作为系统权威状态，而是指：系统仍然可以把 JSON/Markdown/PPTX 作为导入导出载体，并支持本地部署或单机运行；但在业务一致性层面，权威状态应交给 PostgreSQL。PostgreSQL 官方文档将 `jsonb` 定位为可索引、可查询的二进制 JSON 类型，并支持 GIN 等索引机制；同时，显式文档也提供了 advisory lock，用来实现应用级并发控制。对一个需要“构建任务”“幂等”“避免并发重复生成”的内容平台，这是比文件锁更稳健的基础设施。citeturn3search12turn3search4

### 五层能力与三层部署的组合关系

业务上建议坚持五层模型，部署上则采用经典三层架构。两者并不冲突，反而是正交关系。

| 视角 | 层级 | 说明 |
|---|---|---|
| 业务能力层 | Capture | RSS / Web / API / 手工录入，负责产生原始材料 |
| 业务能力层 | Review | 人工筛选、标注、否决、优先级与意图反馈 |
| 业务能力层 | Synthesis | topic / fact / evidence / timeline / impact / open questions 等知识整合 |
| 业务能力层 | Intent Pack | 形成 `presentation_pack.v1`、`article_pack.v1` 等中间协议 |
| 业务能力层 | Builder | Markdown / HTML / PptxGenJS / python-pptx / Marp 等实际构建器 |
| 部署层 | 前端层 | 工作台、选择、Pack 预览、审核、构建任务状态、人工修订 |
| 部署层 | 应用层 | API、领域服务、任务调度、策略、校验、鉴权 |
| 部署层 | 数据层 | PostgreSQL、PostGIS、对象资产、日志、缓存、搜索（可后置） |

### 推荐的逻辑组件

| 组件 | 建议职责 | 关键输入 | 关键输出 |
|---|---|---|---|
| Capture Service | 采集、规范化、去重、来源管理 | feeds / urls / webhook / manual input | `captured_item` |
| Review Service | 人工筛选与标签反馈 | captured items | `review_decision`、`selected_item` |
| Synthesis Service | 生成知识包 | selected items | `synthesis_pack`、topics、facts、evidence |
| Planner Service | 生成内容意图包 | synthesis pack + user intent | `intent_pack` / `presentation_pack.v1` |
| Validation Service | 协议校验、资产策略、约束规则 | pack / asset refs | validation result |
| Builder Service | 调度插件化构建器 | validated pack + theme + output target | artifact / build manifest |
| Asset Service | 图像/图表/引用/证据资产治理 | uploads / generated assets | asset records |
| Task Service | 构建、重试、锁、审计 | job requests | runs / logs / statuses |

### 前后端分离与源码拆分

建议采用**源码拆分而非单体脚本目录继续膨胀**。最现实的形态有两种：一个 monorepo，或多个仓库。若团队规模较小，更推荐 monorepo，但内部 package 边界要清晰。

```text
apps/
  web/                     # 前端工作台
  api/                     # 后端 API
packages/
  schemas/                 # JSON Schema、OpenAPI、TS/Python 模型
  domain/                  # 领域对象与纯业务规则
  builders/                # Builder 插件接口与实现
  planner/                 # intent planner
  validation/              # pack validation / asset policy
  shared/                  # 通用工具
infra/
  db/                      # migration / seed / DDL
  docker/                  # 本地部署
docs/
  architecture/
  api/
```

如果你更偏向 Python 后端，可以把 `packages/domain`、`packages/planner`、`packages/validation` 放到 Python 包中；如果前端是 TypeScript，`packages/schemas` 可通过 JSON Schema/OpenAPI 同时生成 TS 与 Python 模型。JSON Schema 官方文档强调 Schema 的价值并不仅是校验，也包括文档化和交互控制；这非常适合作为前后端契约与 Builder 契约的统一来源。citeturn3search6turn5search3turn5search8

### 数据流设计

建议把数据流从当前的“文件链路”升级为“数据库主存 + 文件副产物”：

```text
来源采集
→ captured_item
→ 人工 review 决策
→ selected_item
→ synthesis_pack / topic / fact / evidence
→ intent_pack
→ validation_result
→ build_job
→ artifact
```

文件不会消失，但角色会变化：

- JSON 文件：从“系统唯一真相”变成“导入导出协议”
- Markdown：从“最终靠 prompt 拼出来的文稿”变成“Builder 的预测试产物”
- PPTX：从“直接从新闻转出来的终产物”变成“对 `presentation_pack.v1` 的渲染结果”

### PostgreSQL 与 PostGIS 存储模型

PostgreSQL 是主存；PostGIS **建议安装但首阶段不强依赖**。PostGIS 官方文档明确说明其在 PostgreSQL 中提供 `geometry`/`geography` 类型与 GiST 基础的空间索引能力；如果将来需要做来源区域热度图、发布主体地理分布、事件地点聚合或地图可视化，就能直接承接。如果这些需求短期并不存在，那么 geometry 列可以先保持 nullable，不应阻塞 Content OS 核心能力。citeturn3search5turn3search17

下面是一个可执行的表模型骨架：

```sql
create table source_feed (
  id uuid primary key,
  source_type text not null,              -- rss/web/api/manual
  name text not null,
  config_json jsonb not null default '{}'::jsonb,
  active boolean not null default true,
  created_at timestamptz not null default now()
);

create table captured_item (
  id uuid primary key,
  source_feed_id uuid references source_feed(id),
  external_id text,
  source_url text,
  title text,
  language text,
  published_at timestamptz,
  raw_payload jsonb not null,
  normalized_json jsonb not null,
  dedupe_key text,
  origin_geom geometry(Point, 4326),      -- 可选
  created_at timestamptz not null default now()
);

create table review_decision (
  id uuid primary key,
  captured_item_id uuid not null references captured_item(id),
  decision text not null,                 -- selected/rejected/deferred
  reason text,
  tags text[] not null default '{}',
  reviewer text,
  feedback_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table synthesis_pack (
  id uuid primary key,
  generation_id text not null unique,
  pack_json jsonb not null,
  schema_version text not null,
  status text not null,                   -- ready/failed/stale
  trace_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table synthesis_fact (
  id uuid primary key,
  synthesis_pack_id uuid not null references synthesis_pack(id),
  fact_id text not null,
  topic_key text not null,
  fact_text text not null,
  confidence numeric(4,3),
  fact_json jsonb not null,
  unique (synthesis_pack_id, fact_id)
);

create table evidence (
  id uuid primary key,
  synthesis_pack_id uuid not null references synthesis_pack(id),
  fact_id text not null,
  item_id uuid references captured_item(id),
  source_url text,
  excerpt text,
  evidence_json jsonb not null,
  created_at timestamptz not null default now()
);

create table intent_pack (
  id uuid primary key,
  pack_type text not null,                -- presentation/article/newsletter
  schema_version text not null,
  source_synthesis_pack_id uuid not null references synthesis_pack(id),
  intent_json jsonb not null,
  status text not null default 'draft',
  validation_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);

create table build_job (
  id uuid primary key,
  intent_pack_id uuid not null references intent_pack(id),
  builder_name text not null,             -- markdown/pptxgenjs/python-pptx/marp
  builder_version text not null,
  config_json jsonb not null default '{}'::jsonb,
  status text not null,                   -- queued/running/succeeded/failed
  output_manifest jsonb not null default '{}'::jsonb,
  started_at timestamptz,
  finished_at timestamptz,
  created_at timestamptz not null default now()
);

create table asset (
  id uuid primary key,
  asset_type text not null,               -- image/chart/file/reference
  uri text,
  sha256 text,
  metadata_json jsonb not null default '{}'::jsonb,
  license_json jsonb not null default '{}'::jsonb,
  focal_geom geometry(Point, 4326),       -- 可选
  created_at timestamptz not null default now()
);
```

### JSONB 与约束策略

在 PostgreSQL 中，`jsonb` 很适合作为 pack、trace 和 builder 配置的主体存储，因为它兼顾了模式弹性与索引能力。官方文档明确指出，`jsonb` 可以用 GIN 索引高效搜索键与键值对。对你这个系统来说，最适合放 `jsonb` 的并不是所有业务表，而是那些**版本明显、字段演进快、需要保留原始上下文**的实体，比如 `pack_json`、`validation_json`、`trace_json`、`output_manifest`。citeturn3search12

如果你的部署环境允许安装扩展，可以考虑用 `pg_jsonschema` 给 `intent_pack.intent_json` 或 `synthesis_pack.pack_json` 增加 CHECK 约束。该扩展公开文档表明，它可以对 PostgreSQL 的 `json` / `jsonb` 列执行 JSON Schema 校验，通常与 CHECK 约束结合使用。若托管环境不支持扩展，则必须至少在应用层与 CI 层执行同样的 Schema 校验。citeturn11search1turn11search9

### 文件主存与数据库主存的对比

| 维度 | 文件型 JSON 主存 | PostgreSQL 主存 |
|---|---|---|
| 本地观察与可读性 | 很强；肉眼可读，适合早期原型 | 需要管理工具或 API |
| 并发与写锁 | 脆弱；通常依赖进程内/文件锁 | 可结合事务、唯一约束、advisory lock，更稳健 citeturn3search4 |
| 查询与分析 | 弱；跨文件聚合困难 | 强；`jsonb`、普通列、索引可混合查询 citeturn3search12 |
| 审计与历史 | 常靠追加文件或目录快照 | 可通过版本表、审计表、触发器、快照表处理 |
| 关系完整性 | 依赖应用代码维护 | 外键、唯一约束、CHECK 约束天然支持 |
| 前后端分离支持 | 弱；文件路径容易泄漏到 API | 强；数据库资源模型更适合服务化 |
| 多用户协作 | 差；锁冲突和覆盖风险高 | 好；事务和状态机更易控 |
| Builder 消费 | 简单；直接读文件 | 通过 pack export 更规范 |
| 迁移成本 | 低起步，高后期债务 | 中等起步，长期收益高 |

综合来看，**文件流最适合作为迁移来源与导入导出格式，不适合作为 Content OS 的长期权威状态**。这不是因为 JSON 文件不好，而是因为一旦你要做“前后端分离、任务锁、人工审核、Pack 编辑、Builder 重跑、版本审计和多格式构建”，数据库带来的是系统级收益，而不是单点优化。citeturn3search12turn3search4turn11search1

## Presentation Pack 设计

### 设计原则

`presentation_pack.v1` 的目标不是替代 PPTX，而是成为**“可计划、可验证、可渲染”的中间协议**。这与 Portable Text 与 Pandoc AST 的思路相似：先把内容抽象成稳定的结构化表示，再渲染成不同输出格式。Portable Text 明确把富文本和自定义对象表示为可扩展的 JSON 结构；Pandoc 则把文档看作中间抽象语法树，可以从多种源格式转换到多种目标格式。`presentation_pack.v1` 应当吸收这种思想，但必须加入内容策划语义、证据引用和演示文稿布局提示。citeturn4search22turn4search2turn4search3turn4search7

因此，`presentation_pack.v1` 最少要解决六个问题：**讲给谁、在什么场景讲、核心论点是什么、每页承担什么叙事角色、每页引用哪些证据、每页允许使用什么资产与版式。** 如果这些语义不进入协议，Planner 就无法被验证，Builder 也无法保证输出一致性。

### 最小可用 JSON Schema 草案

下面这份 Schema 采用 JSON Schema Draft 2020-12 风格。JSON Schema 官方文档明确支持 `required`、`additionalProperties`、条件校验与模块化 structuring，这足够支撑 `presentation_pack.v1` 的首版。citeturn3search6turn5search0turn5search8turn5search9

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "https://newsfromai.dev/schema/presentation_pack.v1.json",
  "title": "presentation_pack.v1",
  "type": "object",
  "required": [
    "schema_version",
    "pack_id",
    "source_synthesis_generation_id",
    "intent",
    "narrative",
    "slides",
    "asset_policy",
    "validation"
  ],
  "additionalProperties": false,
  "properties": {
    "schema_version": {
      "const": "presentation_pack.v1"
    },
    "pack_id": {
      "type": "string",
      "minLength": 1
    },
    "source_synthesis_generation_id": {
      "type": "string",
      "minLength": 1
    },
    "created_at": {
      "type": "string",
      "format": "date-time"
    },
    "intent": {
      "type": "object",
      "required": [
        "audience",
        "scenario",
        "goal",
        "tone",
        "duration_minutes",
        "slide_count"
      ],
      "additionalProperties": false,
      "properties": {
        "audience": { "type": "string" },
        "scenario": { "type": "string" },
        "goal": { "type": "string" },
        "tone": { "type": "string" },
        "duration_minutes": { "type": "integer", "minimum": 1 },
        "slide_count": { "type": "integer", "minimum": 1, "maximum": 50 },
        "language": { "type": "string", "default": "zh-CN" },
        "brand_profile": { "type": "string" }
      }
    },
    "narrative": {
      "type": "object",
      "required": ["title", "thesis", "structure"],
      "additionalProperties": false,
      "properties": {
        "title": { "type": "string" },
        "subtitle": { "type": "string" },
        "thesis": { "type": "string" },
        "structure": {
          "type": "array",
          "items": { "type": "string" },
          "minItems": 1
        }
      }
    },
    "slides": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": [
          "slide_id",
          "role",
          "title",
          "body_blocks",
          "evidence_refs",
          "layout_hint"
        ],
        "additionalProperties": false,
        "properties": {
          "slide_id": { "type": "string" },
          "role": {
            "type": "string",
            "enum": [
              "cover",
              "agenda",
              "context",
              "insight",
              "comparison",
              "timeline",
              "impact",
              "recommendation",
              "closing",
              "appendix"
            ]
          },
          "title": { "type": "string" },
          "subtitle": { "type": "string" },
          "key_message": { "type": "string" },
          "body_blocks": {
            "type": "array",
            "items": {
              "type": "object",
              "required": ["type", "content"],
              "additionalProperties": false,
              "properties": {
                "type": {
                  "type": "string",
                  "enum": ["paragraph", "bullet_list", "quote", "metric", "table_stub"]
                },
                "content": {},
                "note": { "type": "string" }
              }
            }
          },
          "visual": {
            "type": "object",
            "additionalProperties": false,
            "properties": {
              "type": {
                "type": "string",
                "enum": ["none", "image", "chart", "diagram", "table"]
              },
              "asset_ref": { "type": "string" },
              "description": { "type": "string" },
              "chart_spec": { "type": "object" }
            }
          },
          "evidence_refs": {
            "type": "array",
            "items": { "type": "string" }
          },
          "speaker_notes": { "type": "string" },
          "layout_hint": {
            "type": "string",
            "enum": [
              "cover",
              "title_body",
              "title_body_visual",
              "two_column",
              "timeline",
              "quote",
              "data_card",
              "closing"
            ]
          },
          "style_hint": {
            "type": "object",
            "additionalProperties": false,
            "properties": {
              "emphasis": { "type": "string" },
              "density": { "type": "string", "enum": ["low", "medium", "high"] }
            }
          }
        }
      }
    },
    "asset_policy": {
      "type": "object",
      "required": [
        "image_usage",
        "chart_usage",
        "citation_required"
      ],
      "additionalProperties": false,
      "properties": {
        "image_usage": {
          "type": "string",
          "enum": [
            "only_verified_assets",
            "verified_or_generated",
            "generated_only",
            "no_images"
          ]
        },
        "chart_usage": {
          "type": "string",
          "enum": [
            "must_have_data_source",
            "derived_from_pack_only",
            "disallow"
          ]
        },
        "citation_required": { "type": "boolean" },
        "allow_llm_generated_images": { "type": "boolean" },
        "logo_policy": { "type": "string" }
      }
    },
    "validation": {
      "type": "object",
      "required": [
        "required_evidence_for_claims",
        "max_bullets_per_slide",
        "max_words_per_slide"
      ],
      "additionalProperties": false,
      "properties": {
        "required_evidence_for_claims": { "type": "boolean" },
        "max_bullets_per_slide": { "type": "integer", "minimum": 1, "maximum": 10 },
        "max_words_per_slide": { "type": "integer", "minimum": 10, "maximum": 200 },
        "strict_slide_count": { "type": "boolean" },
        "disallow_orphan_visuals": { "type": "boolean" }
      }
    },
    "traceability": {
      "type": "object",
      "additionalProperties": false,
      "properties": {
        "planner_run_id": { "type": "string" },
        "reviewer": { "type": "string" },
        "source_selected_ids": {
          "type": "array",
          "items": { "type": "string" }
        }
      }
    }
  }
}
```

### 示例实例

```json
{
  "schema_version": "presentation_pack.v1",
  "pack_id": "pres-2026-06-29-001",
  "source_synthesis_generation_id": "syn-2026-06-29-001",
  "created_at": "2026-06-29T10:30:00Z",
  "intent": {
    "audience": "技术管理者",
    "scenario": "内部周会分享",
    "goal": "用 10 分钟解释当日 AI 领域最值得关注的变化与影响",
    "tone": "专业、简洁、判断明确",
    "duration_minutes": 10,
    "slide_count": 8,
    "language": "zh-CN",
    "brand_profile": "default_internal"
  },
  "narrative": {
    "title": "AI 行业关键变化简报",
    "subtitle": "基于 newsFromAI 当日知识整合包",
    "thesis": "本轮变化的核心，不是单点模型发布，而是能力产品化、入口平台化与成本结构重排。",
    "structure": ["背景", "关键变化", "影响", "建议"]
  },
  "slides": [
    {
      "slide_id": "s01",
      "role": "cover",
      "title": "AI 行业关键变化简报",
      "subtitle": "2026-06-29",
      "body_blocks": [],
      "visual": {
        "type": "none",
        "description": "封面不使用外部图片"
      },
      "evidence_refs": [],
      "speaker_notes": "开场只讲三件最重要的变化，不追求信息罗列。",
      "layout_hint": "cover"
    },
    {
      "slide_id": "s02",
      "role": "insight",
      "title": "趋势一：模型能力继续产品化",
      "key_message": "竞争焦点正在从模型分数转向 API、Agent 和工作流能力。",
      "body_blocks": [
        {
          "type": "bullet_list",
          "content": [
            "多家厂商的新能力已被包装为 API 与工作流原子能力。",
            "评估维度从单次对话质量，转向接入成本、稳定性和业务可集成性。"
          ]
        }
      ],
      "visual": {
        "type": "diagram",
        "description": "模型能力 → API → Agent → 工作流 的转化路径"
      },
      "evidence_refs": ["fact-0001", "fact-0002"],
      "speaker_notes": "这里要强调竞争位置变化，而不是否认模型层价值。",
      "layout_hint": "title_body_visual",
      "style_hint": {
        "emphasis": "insight_first",
        "density": "medium"
      }
    },
    {
      "slide_id": "s03",
      "role": "impact",
      "title": "这对企业团队意味着什么",
      "key_message": "采购与建设重心将从‘试最强模型’转向‘选最稳内容管线’。",
      "body_blocks": [
        {
          "type": "paragraph",
          "content": "如果内容生产链路无法沉淀为可验证的结构化资产，后续很难形成规模化输出。"
        }
      ],
      "visual": {
        "type": "chart",
        "description": "内容生产链路成熟度示意图",
        "chart_spec": {
          "chart_type": "bar",
          "data_ref": "chart-data-001"
        }
      },
      "evidence_refs": ["fact-0010", "fact-0012"],
      "speaker_notes": "从工具思维切换到操作系统思维。",
      "layout_hint": "title_body_visual"
    }
  ],
  "asset_policy": {
    "image_usage": "verified_or_generated",
    "chart_usage": "must_have_data_source",
    "citation_required": true,
    "allow_llm_generated_images": false,
    "logo_policy": "internal_brand_only"
  },
  "validation": {
    "required_evidence_for_claims": true,
    "max_bullets_per_slide": 5,
    "max_words_per_slide": 80,
    "strict_slide_count": true,
    "disallow_orphan_visuals": true
  },
  "traceability": {
    "planner_run_id": "planner-2026-06-29-01",
    "reviewer": "edgar",
    "source_selected_ids": ["sel-001", "sel-019", "sel-033"]
  }
}
```

### Validation 规则建议

建议把校验分成三层，而不是只做 JSON Schema 结构校验。

| 校验层 | 目的 | 示例规则 |
|---|---|---|
| 结构校验 | 字段是否齐全、类型是否正确 | `schema_version` 必须等于 `presentation_pack.v1` |
| 语义校验 | 是否符合演示逻辑 | `slide_count` 与 `slides.length` 一致；`cover` 最多一个 |
| 治理校验 | 是否满足证据链与资产合规 | `key_message` 存在时必须有 `evidence_refs`；`chart` 必须有 `data_ref`；`image_usage=no_images` 时不得引用 image |

建议首版至少实现以下规则：

1. `slides.length` 必须等于 `intent.slide_count`
2. `role=cover` 只能出现一次，且必须出现在第一页
3. 任一 `key_message` 非空的 slide，若 `validation.required_evidence_for_claims=true`，则 `evidence_refs` 不得为空
4. `visual.type=chart` 时必须存在 `chart_spec`
5. `visual.type=image` 时必须存在 `asset_ref`
6. `max_bullets_per_slide` 与 `max_words_per_slide` 必须在 Planner 输出后再次验证
7. `disallow_orphan_visuals=true` 时，任何视觉要素都必须有 `description` 或与 `body_blocks` 有语义对应
8. `chart_usage=must_have_data_source` 时，图表定义必须指向 `data_ref` 或 evidence-backed dataset
9. 若 `strict_slide_count=true`，Builder 不得自行增减页
10. 所有 `evidence_refs` 必须能在数据库中追溯到 `synthesis_fact` / `evidence`

这些规则的价值在于：**Planner 出错时，系统能在 Builder 之前失败；Builder 出错时，系统能判断是渲染故障而不是内容策划故障。**

### Asset Policy 要点

资产策略是 Content OS 和“随便生成个 PPT”的分水岭。AEM Content Fragments 与 Contentful 都强调“结构化内容”和“可复用资产/字段模型”的边界，而不是把全部呈现逻辑塞进终端页面；你的系统也需要类似的治理面。citeturn6search2turn6search3turn6search11

建议首版资产策略至少覆盖：

| 策略域 | 要点 |
|---|---|
| 图片来源 | 仅允许“已验证外部素材”或“平台内生成素材”；默认不直接抓未知版权图片 |
| 图表来源 | 必须可追溯到内部数据集、evidence 或显式计算结果 |
| Logo / 品牌 | 默认只允许平台或企业许可 Logo |
| 引用展示 | 支持脚注 / 末尾附录 / speaker notes 三种展示方式 |
| 备注区用途 | 备注区写给讲者，不承担核心证据全文堆砌 |
| 图片生成 | 是否允许 LLM 生成图像必须是显式策略，而不是隐式默认 |
| 引文长度 | 防止 Builder 直接塞入过长原文，避免阅读体验差与版权风险 |

### 数据库存储建议

如果 `presentation_pack.v1` 作为 `intent_pack.intent_json` 存储，推荐如下方式：

```sql
create table intent_pack (
  id uuid primary key,
  pack_type text not null check (pack_type in ('presentation', 'article', 'newsletter')),
  schema_version text not null,
  source_synthesis_pack_id uuid not null references synthesis_pack(id),
  intent_json jsonb not null,
  status text not null default 'draft',
  validation_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create index idx_intent_pack_type_version on intent_pack(pack_type, schema_version);
create index idx_intent_pack_json_gin on intent_pack using gin(intent_json jsonb_path_ops);
```

若环境支持 `pg_jsonschema`，可以加：

```sql
alter table intent_pack
add constraint chk_presentation_pack_schema
check (
  pack_type <> 'presentation'
  or jsonb_matches_schema(
    '{
      "type": "object",
      "required": ["schema_version", "pack_id", "intent", "narrative", "slides"],
      "properties": {
        "schema_version": { "const": "presentation_pack.v1" },
        "slides": { "type": "array", "minItems": 1 }
      }
    }'::json,
    intent_json
  )
);
```

官方扩展文档明确支持把 JSON Schema 校验与 CHECK 约束组合使用；这可以把“协议失真”在入库时就拦下来。citeturn11search1turn11search9

## Planner 与 Builder 分工

### 架构边界

这一部分的核心结论非常明确：**Planner 决定“讲什么、怎么讲、讲给谁、每页承载什么逻辑”；Builder 只负责“怎么渲染成目标格式”**。这与 Open XML PresentationML、PptxGenJS、python-pptx、Marp 各自的定位也一致：它们都是结构或渲染工具，而不是内容策划系统。PptxGenJS 明确强调自己是程序化创建 PowerPoint 的库，支持文字、图表、表格、图片、母版与演讲者备注；python-pptx 明确强调自己可以创建、读取、更新 PPTX，并支持 notes slide；Marp 则更偏向 Markdown 到静态 HTML/PDF/PPTX 的转换生态。citeturn12search0turn12search5turn12search9turn12search13turn3search3turn4search0turn4search8turn10search2turn10search6

### Planner 的推荐流程

建议把 Planner 明确设计成一个“**规则优先、LLM 增强、人工可介入、全程可追溯**”的流程。不要把 Planner 设计成单次 prompt 黑盒。

Planner 可拆为以下步骤：

| 阶段 | 主要动作 | 是否可纯规则 | 是否需要人工 |
|---|---|---|---|
| 读取输入 | 读取 synthesis pack、用户意图、目标页数、目标受众 | 是 | 否 |
| 主题筛选 | 选择最相关 topic / fact / impact | 是 | 可选 |
| 叙事规划 | 生成 thesis、章节结构、每页角色 | 可部分规则 | 建议可 review |
| 页级编排 | 分配每页标题、关键句、正文块、visual hint | 可规则+模板 | 是，建议 |
| 引证挂载 | 将 claims 绑定到 fact/evidence refs | 是 | 必须可复核 |
| 资产策略应用 | 判断图片、图表、Logo 是否允许 | 是 | 可选 |
| Pack 校验 | 结构/语义/治理校验 | 是 | 否 |
| 人工微调 | 调标题、删页、换顺序、标红问题页 | 否 | 是 |
| 定稿提交 | 进入 Builder 阶段 | 是 | 是 |

### LLM 增强与降级策略

LLM 在 Planner 中最合适的位置，不是“从头生成 PPT”，而是做以下增强任务：

- 主题合并：把相近 facts 聚成更好的叙事主题
- 标题润色：提升 slide title、key message、speaker notes 的表达质量
- 叙事重排：在给定页数与受众约束下优化结构
- 开放问题生成：为 expert audience 生成 open questions
- 推荐用法：为不同场景给出 recommended use

但这些增强必须围绕**已经存在的结构化事实**进行，而不能替代事实来源本身。降级策略建议如下：

| 场景 | 处理方式 |
|---|---|
| LLM 不可用 | 直接走规则 Planner，确保仍可生成可用 `presentation_pack.v1` |
| LLM 输出无法通过校验 | 丢弃 LLM 输出，保留规则版 |
| LLM 生成了无 evidence 的强结论 | 标记为 draft only，不允许进入 ready |
| LLM 生成页数超标 | 自动回退到规则裁剪 |
| LLM 与人工编辑冲突 | 以人工修改为准，并记录 traceability |

这实际上和你现在对 synthesis 的“规则路径优先、LLM 增强可降级”的判断是一脉相承的。**Planner 的稳定性，必须先依赖规则和校验，而不是凭模型状态。**

### 人机流程与可追溯性

建议在前端工作台中把 Planner 设计成一个“草案生成—审核—定稿”的流程，而不是一键生成不可控结果：

1. 用户选择 `synthesis_pack`
2. 填写受众、场景、目标页数、语气、品牌 profile
3. 生成 Planner draft
4. 校验器高亮错误页、缺证据页、超字数页
5. 人工编辑标题、顺序、页角色、speaker notes
6. 通过后再提交 Builder

为了保证 traceability，每条页级 claim 至少要能追到：

- `slide_id`
- `evidence_ref`
- `fact_id`
- `captured_item_id`
- `source_url`
- `planner_run_id`
- `reviewer`
- `builder_name` / `builder_version`

### Builder 接口规范

建议 Builder 做成插件化接口，每个 Builder 都只消费统一的 `presentation_pack.v1`。

下面给出一个简化的接口约定：

```ts
export interface BuilderPlugin {
  name: string;                      // "markdown" | "pptxgenjs" | "python-pptx" | "marp"
  version: string;
  supports(packType: string, schemaVersion: string): boolean;
  validateInput(pack: unknown): Promise<ValidationResult>;
  build(input: {
    pack: PresentationPackV1;
    themeProfile?: string;
    assetResolver?: AssetResolver;
    outputDir: string;
  }): Promise<BuildResult>;
}

export interface BuildResult {
  artifacts: Array<{
    kind: "md" | "pptx" | "html" | "pdf" | "manifest";
    path: string;
    sha256: string;
  }>;
  warnings: string[];
  trace: Record<string, unknown>;
}
```

### 各 Builder 的定位建议

| Builder | 定位 | 适合做什么 | 不适合做什么 |
|---|---|---|---|
| Markdown Builder | 首选验证器 | 快速预览、回归测试、人工审稿 | 最终交付 |
| Marp Builder | 预览与静态分发 | HTML/PDF/PPTX 展示 | 原生 editable PPTX 主链 |
| PptxGenJS Builder | Node 侧主力 Builder | 可编辑 PPTX、母版、表格、图表、备注 | 复杂 Office 逆向 |
| python-pptx Builder | Python 侧主力/补位 | 生成、读取、更新现有 PPTX、notes slide | 前端内联浏览 |
| OpenXML 直写 | 后期高级能力 | 复杂模板复用、细粒度控制 | 首版工程效率 |

为什么 Marp 不该承担最终 editable PPTX 主链？因为 Marp 官方 README 虽然支持 `--pptx` 导出，但官方说明与讨论都表明这类 PPTX 更多是“渲染页+备注”的共享方式，而不是适合再次编辑的原生布局；社区讨论也明确指出默认 PPTX 由预渲染 slide page 组成。相反，PptxGenJS 与 python-pptx 都是面向 PowerPoint 结构对象工作的工具，更适合落到“可编辑”这一目标。citeturn10search6turn10search8turn10search10turn12search0turn3search3turn4search0turn4search8

### 从 selected 到 editable PPT 的完整流程

```mermaid
flowchart TD
    A[selected_items] --> B[Synthesis Service]
    B --> C[synthesis_pack]
    C --> D[Planner Input Form]
    D --> E[Planner Service]
    E --> F[presentation_pack.v1 draft]
    F --> G[Validation Service]
    G -->|通过| H[Human Review UI]
    G -->|不通过| E
    H -->|修订后定稿| I[presentation_pack.v1 ready]
    I --> J[Builder Dispatcher]
    J --> K[Markdown Builder]
    J --> L[PptxGenJS Builder]
    J --> M[python-pptx Builder]
    J --> N[Marp Builder]
    K --> O[preview.md]
    L --> P[editable.pptx]
    M --> P
    N --> Q[preview.html/pdf/pptx]
    P --> R[Artifact Registry]
    O --> R
    Q --> R
```

## 数据迁移、测试与路线图

### 数据迁移与兼容策略

迁移策略建议采用**双轨制**，而不是“文件立刻废弃”。具体说：在一段过渡期内，数据库是主写入目标，文件是导出副产物；旧链路可保留只读导入能力。这样既不会一下子推倒既有流程，也不会继续强化文件主存。

#### 迁移原则

| 原则 | 含义 |
|---|---|
| 数据主存切换 | 所有新状态先写 PG，再按需导出 JSON |
| 文件兼容保留 | 现有 `raw/candidate/selected/synthesis_pack/...` 保留导入器与只读查看器 |
| 契约先行 | 先定义 `synthesis_pack` 和 `presentation_pack.v1` 契约，再迁移 |
| 可回滚 | 数据导入应可幂等、可重跑、可标记来源批次 |
| 先读后写 | 第一阶段先把历史 JSON 导入 PG，不急于删除文件生成逻辑 |

#### 建议迁移表

| 现有文件 | 目标表 | 迁移方式 | 兼容策略 |
|---|---|---|---|
| `raw.json` | `captured_item.raw_payload` | 全量导入 | 保留导出 |
| `candidate.json` | `captured_item.normalized_json` | 合并导入 | 保留只读导入 |
| `localized_candidate.json` | `captured_item.normalized_json` 的语言分支或版本表 | 规范化导入 | 视业务决定是否单独表 |
| `review_decisions.json` | `review_decision` | 一条一条映射 | 保留审计导出 |
| `selected.json` | `selected_item` 或由 `review_decision/selected` 视图生成 | 推荐派生而非重复存 | 文件可保留为导出快照 |
| `synthesis_pack.json` | `synthesis_pack.pack_json` | 直接导入 | 保留 pack export |
| `topic_index.json` | `synthesis_fact` / topic 相关表或 `pack_json` 派生视图 | 推荐关系化 + 派生 cache | 不再作为权威 |
| `evidence_index.json` | `evidence` | 结构化导入 | 保留导出 |
| `presentation_pack.v1.json` | `intent_pack.intent_json` | 新增 | 作为 Builder 输入导出 |

#### 迁移里程碑

| 里程碑 | 目标 | 交付物 |
|---|---|---|
| M1 | 数据字典冻结 | ERD、字段说明、迁移映射表 |
| M2 | 历史 JSON 导入器 | import CLI、批次日志、幂等规则 |
| M3 | API 改写为优先读 PG | 新读路径、旧文件回退 |
| M4 | 新写入统一入 PG | 写 API、任务锁、事务边界 |
| M5 | 文件只作为 export | export CLI、兼容文档 |
| M6 | 旧文件链只读化 | deprecation 文档、观察期结束 |

#### 回滚策略

回滚不要做成“删库回文件”，而要做成“入口回退、数据保留”：

- 数据迁移批次带 `migration_batch_id`
- 导入幂等键采用 `(source, logical_id, batch)` 或更稳健的业务键
- 读路径支持 feature flag：`READ_FROM_DB=true|false`
- 写路径支持 feature flag：`WRITE_TO_DB=true|false`
- 导出器可以从 PG 恢复旧 JSON 树，作为紧急回退产物

### 写锁、幂等与并发建议

PostgreSQL 官方文档对 advisory lock 的说明很明确：可以使用会话级或事务级 advisory lock。对 `build_job` 和 `planner_run` 这类“同一 pack 同一 builder 不应并发重复生成”的场景，更建议采用**事务级 advisory lock + 唯一约束 + 任务状态机**。citeturn3search4

示例思路：

```sql
-- 同一 intent_pack + builder_name + builder_version + config_hash 唯一
create unique index uq_build_job_identity
on build_job(intent_pack_id, builder_name, builder_version, md5(config_json::text));
```

- 进入 build 前，先尝试获取 `(intent_pack_id, builder_hash)` 对应 advisory lock
- 获取失败就直接返回“已在运行”
- 获取成功再检查是否已有 succeeded artifact
- 若有且配置未变，直接返回已有 artifact，实现幂等

### 测试与验收标准

建议把测试体系分成五个层级，而不是只做 service 单测。

#### 测试清单

| 层级 | 应覆盖内容 | 示例 |
|---|---|---|
| 单元测试 | 纯函数、schema validator、规则裁剪 | 超字数页被 reject |
| 集成测试 | service + db + lock + tx | 两个 build 请求不会重复产出 |
| API 测试 | REST 资源契约、错误码、幂等 | 同 pack 重复提交 build 返回相同 job 或冲突码 |
| UI 测试 | human review 编辑流程 | 证据缺失页被高亮且无法“定稿” |
| Contract 测试 | `presentation_pack.v1`、builder input/output manifest | builder 升级后旧 pack 仍能通过兼容层 |

#### 推荐测试用例

| 类型 | 用例 | 期望结果 |
|---|---|---|
| Synthesis | `selected` 为空 | 返回失败状态，不生成 ready pack |
| Synthesis | 同样输入连跑两次 | generation 结果幂等或版本可解释 |
| Planner | 指定 8 页，但输出 10 页 | validation fail |
| Planner | 某页有 `key_message` 但无 `evidence_refs` | validation fail |
| Planner | LLM 不可用 | 自动降级到规则版并保留 trace |
| Builder | PptxGenJS 构建中断 | job 进入 failed，可重试 |
| Builder | Markdown 与 PPT 标题不一致 | builder consistency test fail |
| API | 并发触发相同 build | 一个成功，一个拿到冲突/复用响应 |
| API | 非法 schema_version | 422 / validation error |
| UI | 人工修改 slide 后再重建 | 标记“builder rerun”而不是重新 planner 覆盖 |
| Contract | `presentation_pack.v1` 到 `v1.1` | 旧 pack 通过兼容层或明确 rejection |

#### Builder 输出一致性验收

对 editable PPTX Builder，建议制定最少验收标准：

1. 页数与 `slides.length` 完全一致  
2. slide title 与 pack 一致  
3. `speaker_notes` 已写入备注区  
4. `chart` / `table` / `image` 均成功渲染，不出现 silent drop  
5. 母版或主题应用正确  
6. 同一输入相同配置下，生成结果语义一致  
7. artifact manifest 含 checksum、builder version、pack id  
8. 生成后可被 PowerPoint 打开且可编辑文本框内容

这个标准之所以重要，是因为 PptxGenJS 和 python-pptx 都是结构性构建库，理论上比基于截图或页面渲染的方式更可控；而 Marp 的官方 PPTX 文档与讨论恰恰说明，若目标是“再次编辑”，就必须谨慎对待其导出路径。citeturn10search6turn10search8turn12search0turn4search0

### 分阶段实施路线图

下面给出一个保守但可执行的阶段划分。由于**团队规模未指定**，工时以“1 位熟悉全栈与架构的主导开发”为基准估算；若前后端、数据库、Builder 可并行，由多个开发分摊，则日历时间可以缩短。

| 版本 | 目标 | 关键交付物 | 粗略人日 |
|---|---|---|---|
| v0.15 | 收口 Knowledge Synthesis MVP | `synthesis_pack` 数据字典、topic/fact/evidence 补齐、仓内核查结果、现有 API 清理 | 6–10 |
| v0.16 | 落地 `presentation_pack.v1` 与数据库主存 | JSON Schema、PG DDL、导入器、Planner 初版、Validation Service | 10–16 |
| v0.17 | 前后端分离与 Pack 编辑工作台 | Web 工作台、Pack 编辑器、审核流、API 资源化、任务状态页 | 10–16 |
| v0.18 | Editable PPTX Builder | PptxGenJS Builder、python-pptx 备选 Builder、artifact manifest、回归用例 | 8–14 |
| v0.19 | 多 Pack 扩展与治理 | Article Pack、Asset Policy、Builder 插件机制、兼容层 | 8–12 |
| v1.0 | 平台化收口 | 权限、审计、版本策略、监控、运维文档、发布基线 | 4–6 |

#### 每阶段的重点风险与缓解

| 版本 | 风险 | 缓解 |
|---|---|---|
| v0.15 | 仓内文档与代码状态不一致 | 先做现状核查与术语统一 |
| v0.16 | Schema 反复变动，导致前后端和 Builder 一起动 | 先冻结最小字段集，新增只扩展不重命名 |
| v0.17 | 前后端拆分导致 API 爆炸 | 先围绕资源模型，不围绕页面动作建 API |
| v0.18 | PPTX 可编辑性不达标 | 先做 Markdown 回归，再做 PptxGenJS；python-pptx 作为补位 |
| v0.19 | Pack 类型扩展导致模型失控 | 共享基础字段，差异字段分 pack-specific schema |

#### 优先级清单

如果只能按顺序做最重要的事，建议优先级如下：

| 优先级 | 事项 |
|---|---|
| P0 | 仓内核查当前 selection / synthesis / API / tests 现状，统一术语 |
| P0 | 定义 `presentation_pack.v1` 最小协议并冻结字段 |
| P0 | 建 PostgreSQL 主存骨架与 JSON 导入器 |
| P1 | 落地 Validation Service 与 Pack 编辑工作台 |
| P1 | 实现 Markdown Builder 做协议验证 |
| P1 | 实现 PptxGenJS editable PPTX Builder |
| P2 | 引入 python-pptx Builder 作为模板补位 |
| P2 | 扩展 Article Pack / Newsletter Pack |
| P3 | 再考虑更复杂资产编排、搜索、权限、多租户 |

## 基准、结论与推荐

### 可参考的五类实践

#### Portable Text

Portable Text 是一个开放的“结构化块内容”规范，支持把富文本、图片、代码块以及自定义对象都表示为 JSON，并在不同渲染环境中使用。它非常适合作为 `body_blocks`、`speaker_notes` 或通用富文本字段的设计参考。可借鉴之处是：**内容结构独立于渲染目标**、对象可扩展、前端渲染灵活。不可直接照搬之处是：Portable Text 关注的是内容块表达，不内建“页级叙事角色”“证据引用”“演示约束”。citeturn4search22turn4search2turn4search6turn4search30

#### Contentful Content Model

Contentful 把内容建模看成内容类型、字段与引用关系的组合，并强调内容模型要为一致性、复用性和有效管理服务。你可以借鉴它的地方是：**先定义内容类型，再定义编辑和交付流程**；这对应到 newsFromAI，就是先定义 `synthesis_pack`、`presentation_pack.v1` 等内容类型，再做 UI 和 Builder。不可直接照搬之处是：Contentful 是通用 Headless CMS，不负责事实证据链、LLM 降级与可编辑 PPT 构建。citeturn6search2turn6search6turn6search10turn6search22

#### Adobe Experience Manager Content Fragments

AEM Content Fragments 明确区分“结构化内容”与“带布局的 Experience Fragment”，并支持 JSON 交付。你最应该借鉴的是这个边界：**Content Fragment 是内容，Experience Fragment 是带布局的消费形态**。对应到本项目，`Synthesis Pack` 或 `Intent Pack` 是 Content Fragment，最终 PPT/文章页面才是 Experience 层。不可直接照搬之处是：AEM 更偏企业内容管理和多渠道交付，实施成本高，且与你的本地优先/开发者驱动路线不同。citeturn6search3turn6search7turn6search11turn6search23

#### Pandoc AST

Pandoc 的价值不在于某个具体输出格式，而在于它把文档转换建立在统一中间表示之上。对 newsFromAI 来说，最值得借鉴的是：**不要直接从采集结果跳到成品，而要把中间表示做成第一公民**。不可直接照搬之处是：Pandoc AST 偏文档语法转换，不承担“证据链”“内容策划”“页级角色”“资产政策”等业务语义。citeturn4search3turn4search7turn4search27

#### Open XML PresentationML

微软 Open XML 文档说明了 PresentationML 与 OPC 的结构化模型，这意味着 PPTX 不是黑盒二进制，而是**标准化的可编辑文档结构**。这给你的直接启示是：最终 editable PPTX 应被视为一种标准输出契约，而不是“截图拼接的容器”。PptxGenJS 输出 OOXML，python-pptx 则直接面向 PPTX 结构对象，因此二者都适合做 Builder。不可直接照搬之处是：直接手写 Open XML 过于底层，首版性价比不高。citeturn6search5turn6search6turn6search8turn6search13turn12search0turn4search0

### 最终结论

综合你的现状、目标和约束，本报告给出的最终结论是：

**newsFromAI 已经具备从“采集工具”升级为“Content Operating System”的核心前提，但平台化升级能否成功，取决于你是否把“中间协议”而不是“最终成品”当作第一优先级。**

更具体地说，下一阶段最应该做的不是：

- 继续直接从 `synthesis_pack` 生成 PPT
- 扩更多最终输出模板
- 让 Codex 或 Builder 承担内容策划

而是应该做：

- 把现有能力用五层模型重新归位
- 建 PostgreSQL 主存与迁移通路
- 定义并冻结 `presentation_pack.v1`
- 落地 Planner、Validation 与人工 review 闭环
- 用 Markdown Builder 先验证，再用 PptxGenJS / python-pptx 生成 editable PPTX

### 推荐决策

我建议你把这组决策写进项目下一版的正式架构文档：

| 决策项 | 推荐 |
|---|---|
| 项目定位 | `newsFromAI = AI Content Operating System` |
| 主价值 | 把分散信息转化为可追溯、可策划、可渲染的内容资产 |
| 权威状态 | PostgreSQL 为主存；JSON 文件仅作导入导出与兼容 |
| 业务分层 | Capture / Review / Synthesis / Intent Pack / Builder |
| 部署分层 | 前后端分离 + 三层架构 |
| 近期核心 | `presentation_pack.v1` + Planner + Validation |
| Builder 策略 | Markdown 先行验证，PptxGenJS / python-pptx 承担 editable PPTX |
| LLM 角色 | 增强 Planner，不直接替代规则与校验 |
| PostGIS | 建议安装，首期可选使用，不阻塞主业务 |

如果只能给一句最重要的建议，那就是：

**先把 `presentation_pack.v1` 做成系统级资产，再去做任何“生成 PPT/文章”的动作。**

这一步做对了，newsFromAI 才会从“一个会抓取和生成内容的工具”，升级为“一个能稳定管理知识、策划内容、控制构建质量的内容操作系统”。