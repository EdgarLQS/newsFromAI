# OpenAI 过去一周（2026-09-05 ~ 09-11）信息汇总

> 整理自本仓库每日采集包（`output/editorial/2026-09-0*/candidates.json`），业务日期 09-07～09-11。
> 每条标注来源、角色（primary=官方一手 / discovery=线索需回源 / incident=事故）、发布时间（UTC，北京时间 = UTC+8）。
> ⚠️ = discovery 或争议性内容，正式使用前必须回到官方/当事人一手来源核验。

---

## 〇、本周主线一句话

**一个更强的模型（GPT-6 Astra）→ 发布即挤爆自身产能（Pro 订阅暂停）→ 用它做 Science（千禧难题、量子、抗菌分子）→ 用它做 Platform（Agents API、语音、金融、政府）→ 同时被质疑"偷了人类的发现"（一周两起指控）。**

---

## 一、大事记：GPT-6 Astra 发布（本周主线）

| 时间(UTC) | 事件 | 链接 |
|---|---|---|
| 09-08 22:06 | **GPT-6 Astra 在 Amazon Bedrock 正式可用**（第三方官方确认，早于 OpenAI 产品页） | https://aws.amazon.com/blogs/machine-learning/take-on-your-most-ambitious-work-with-gpt-6-astra-on-amazon-bedrock/ |
| 09-09 11:00 | **OpenAI 官方产品页：GPT-6 Astra: The next generation in intelligence for work**（面向企业，高级推理、computer use、写作与设计判断力）⭐ | https://openai.com/index/gpt-6-astra-next-generation-work |
| 09-09 22:37 | **Codex 0.154.0 稳定版**：GPT-6 Astra 进入模型选择器与 Bedrock 目录；实验性 worktree 支持 | https://github.com/openai/codex/releases/tag/rust-v0.154.0 |
| 09-10 20:59 | ⚠️ **OpenAI 因 Astra 需求暂停 Pro（$200/月）注册**（TechCrunch 报道；Sottiaux 在 X 宣布） | https://techcrunch.com/2026/09/10/openai-puts-pro-subscriptions-on-hold-due-to-astra-demand/ |
| 09-10 06:01 | **OpenAI Status 事故**：ChatGPT Project 直链打不开（Conversations 降级，已定位/缓解中） | https://status.openai.com//incidents/01M24HYC9SX2Q4471EVMY6EXQE |

**Astra 相关第三方生态适配**（均为 official release）：
- Vercel AI SDK `@ai-sdk/openai` 2.0.125 / 3.0.109 / 4.0.60（09-05）——`feat(openai): add GPT-6 reasoning configuration updates`
  - https://github.com/vercel/ai/releases/tag/%40ai-sdk%2Fopenai%404.0.60
- LangChain `langchain-openai==1.6.2`（09-09）——`fix(openai): add GPT-6 Astra reasoning efforts`
  - https://github.com/langchain-ai/langchain/releases/tag/langchain-openai%3D%3D1.6.2
- OpenAI「The Work Now Within Reach」（09-08）——经济叙事，预告并定位 Astra：全球最智能与最对齐的模型，每周 10 亿+ 活跃用户、250 万企业
  - https://openai.com/index/the-work-now-within-reach

---

## 二、本周 OpenAI 官方新闻全清单（按时间倒序）

### 09-10/09-11（周五采集，发布多为 09-10）

| 标题 | 发布(UTC) | 链接 |
|---|---|---|
| **Introducing the Agents API** — 基于 Codex harness 的托管云 Agent：编排、长会话、工具调用 ⭐ | 09-10 00:00 | https://openai.com/index/introducing-the-agents-api |
| **Build more natural voice experiences with GPT-Live-1 in the API** — 全双工语音、更强指令遵循、自定义音色、电话支持 ⭐ | 09-10 00:00 | https://openai.com/index/introducing-gpt-live-1-in-the-api |
| **Introducing ChatGPT for Financial Services** — 内置金融数据 + GPT-6 Astra | 09-10 07:00 | https://openai.com/index/introducing-chatgpt-financial-services |
| **Expanding AI access and cyber defense for federal, state, local, and tribal governments** — 与 GSA 合作：政府 $0 授权费、使用费 5 折、扩展网络防御 | 09-10 07:00 | https://openai.com/index/expanding-ai-access-us-government |
| **Now everyone can put data to work** — ChatGPT Work 里的 Data agent：连公司数据、自然语言出交互式仪表盘 | 09-10 15:00 | https://openai.com/index/put-data-to-work |
| **How a researcher uses Codex and ChatGPT to search for new antimicrobial molecules** — César de la Fuente 实验室：用 Codex/ChatGPT 搜索活体与灭绝基因组找抗菌候选 | 09-10 16:00 | https://openai.com/index/using-codex-chatgpt-to-search-for-new-antimicrobials |

### 09-09（周三采集，发布多为 09-08）

| 标题 | 发布(UTC) | 链接 |
|---|---|---|
| **On the Navier–Stokes Millennium Prize Problem** — 宣称内部模型（强于 GPT-6 Astra）解出千禧难题之一，附写作稿 + **Lean 形式化证明** ⭐⚠️ | 09-08 10:00 | https://openai.com/index/navier-stokes-solution |
| **Introducing ChatGPT Images 2.5** — 新一代图像模型：更锐细节、更精准局部编辑、延迟 -50%；新增 Sketch/模板/图上批注/分享 prompt ⭐ | 09-08 11:30 | https://openai.com/index/introducing-chatgpt-images-2-5 |
| **How GPT-5.6 Sol helps run quantum computing experiments** — MIT 研究员用 GPT-5.6 Sol + Codex 自主跑量子比特测量/校准 | 09-08 17:00 | https://openai.com/index/codex-quantum-computing-experiments |
| **Funding grants for new research into AI and teen development** — $500 万美元青少年研究基金 | 09-08 09:00 | https://openai.com/index/teen-development-research-grants |
| **OpenAI expands initiatives to support journalism from classrooms to newsrooms** | 09-08 00:00 | https://openai.com/index/supporting-journalism-from-classrooms-to-newsrooms |
| **1Password increases engineering productivity 21% with Codex** — 企业案例 | 09-08 00:00 | https://openai.com/index/1password |

### 09-07（周一采集，发布多为 09-06/09-07）

| 标题 | 发布(UTC) | 链接 |
|---|---|---|
| **An Alien Mind** — 首席科学家 Jakub Pachocki 谈越来越强的 AI 与对齐挑战，呼吁更强护栏与国际协调 ⭐ | 09-06 09:00 | https://openai.com/index/an-alien-mind |
| **Research acceleration: The view inside OpenAI** — 首度披露内部 coding agents 数据（agent 使用、实验速度、任务复杂度、研究加速）⭐ | 09-06 08:00 | https://openai.com/index/research-acceleration-view-inside-openai |
| **Supporting independent journalism in Ukraine** — 与 AIRPPU、WAN-IFRA 合作，支持乌克兰独立新闻 | 09-07 00:00 | https://openai.com/index/supporting-independent-journalism-in-ukraine |

---

## 三、争议与报道（discovery，⚠️ 需回一手源）

| 事件 | 来源 | 链接 |
|---|---|---|
| ⚠️ **Navier–Stokes 抢功争议（第一起）**：NYU 教授 Tristan Buckmaster 称其与 Anthropic 数学家 Levent Alpöge 的未公开进展"被传给 OpenAI"，OpenAI 抢先发布完整证明；对其"何时开始/人工投入"回应含糊；估算一周 3000 亿输出 token、约 $2250 万算力 | TechCrunch 09-08 17:32 | https://techcrunch.com/2026/09/08/openai-fought-dirty-on-career-making-math-problem-says-nyu-mathematician/ |
| ⚠️ **"OpenAI 可能又偷了一个大证明"（第二起）**：数学家 Andreas Thom 发 Mastodon 长帖，称 OpenAI 或把其与 Gábor Kun 未发表的 Gromov soficity 猜想工作训练进了 Astra；转述者称若三起指控坐实将是"科学史上最大的学术丑闻之一" | HN 线索（原帖为 Mastodon，需找 Thom 原帖） | https://twitter.com/ValerioCapraro/status/2097791836269977996 |
| ⚠️ **Paul Christiano（"AI doomer"）加入 OpenAI 基金会董事会** 及安全与安保委员会（官方页为 primary：https://openai.com/index/paul-christiano-joins-openai-foundation-board） | TechCrunch 09-09 22:25 | https://techcrunch.com/2026/09/09/openai-adds-a-prominent-ai-doomer-to-its-board-of-directors/ |
| ⚠️ **OpenAI 暂停 Pro 订阅**（见第一节） | TechCrunch 09-10 20:59 | https://techcrunch.com/2026/09/10/openai-puts-pro-subscriptions-on-hold-due-to-astra-demand/ |
| ⚠️ **Astra 编码之争**：Armin Ronacher（Flask 作者）观点文「Astra for Coding: Why Are We Doing This Again?」——现阶段无法用它做真正的软件工程（个人观点） | HN 线索 09-07 | https://lucumr.pocoo.org/2026/9/7/astra-why/ |

**其他 OpenAI 相关上下文（非官方口径提及）**：
- ⚠️ TechCrunch 多篇文章提及 OpenAI「Hugging Face 泄露」安全事件（AI 能力超出人类的安全警示案例）——需回 OpenAI 官方安全说明核验。

---

## 四、工程/平台发布（official primary）

### OpenAI Codex Releases
- **0.154.0 稳定版**（09-09 22:37）：GPT-6 Astra 进模型选择器 + Amazon Bedrock 目录；实验性 worktree（隔离 checkout、`--worktree` / `/worktree`）
  https://github.com/openai/codex/releases/tag/rust-v0.154.0
- 0.154.0 alpha 序列（09-07 ~ 09-10）：alpha.4 / .5 / .6 / .7 / .8 / .8.1 / .9 / .10 / .10.1 / .10.2 / .11 / .6.1 / .6.2
- 0.155.0 alpha 序列（09-11）：alpha.1 / .2 / .2.3 / .3 / .3.1 ~ .3.6
- Windows 原生语音 CI 构建（voice-cygwin，09-10）：https://github.com/openai/codex/releases/tag/voice-cygwin-108b38cf67cbb731

### OpenAI Agents SDK Releases
- **v0.22.2**（09-09 12:36）：图像生成工具选项支持；UnixLocal 文件 API symlink 竞态修复；会话压缩链修复
  https://github.com/openai/openai-agents-python/releases/tag/v0.22.2
- **v0.22.1**（09-08 09:18）：web search 支持图片结果；可自定义输出 guardrail 拦截文案；MCP 工具级 server-wide guardrails；可配置 Unix-local 沙箱环境
  https://github.com/openai/openai-agents-python/releases/tag/v0.22.1

### 服务状态
- **incident**：ChatGPT Project 直链打不开（09-10，Conversations 降级，缓解中）
  https://status.openai.com//incidents/01M24HYC9SX2Q4471EVMY6EXQE

---

## 五、故事线（供写作参考）

1. **Astra 一周**：09-08 Bedrock GA（第三方先落地）→ 09-09 官方发布 + Codex 稳定版 → 09-10 Pro 暂停注册（供不应求）→ 09-11 生态铺开。**最强模型发布即挤爆产能**是本周最有画面感的事实。
2. **Agent 平台化**：Agents API + GPT-Live-1 语音 + Data agent + 金融/政府垂直版，OpenAI 从"聊天产品"转向"Agent 平台"。
3. **AI for Science**：Navier-Stokes 证明、GPT-5.6 Sol 量子实验、抗菌分子——AI 开始系统性"解题"。
4. **学术伦理疑云**：Buckmaster（09-09）→ Thom（09-10）两起"偷证明"指控，均未获 OpenAI 正面回应；与 Christiano 入局安全委员会形成张力。
5. **安全/治理姿态**：Christiano 入董事会、Lehane 政策文、Status 事故、Hugging Face 泄露引用——能力放大与风险叙事同步。

---

## 六、待核查清单（正式发布前必做）

1. Navier-Stokes 证明：回到 https://openai.com/index/navier-stokes-solution 官方表述（是否为"正式解决/已接受"）；Lean 证明是否可公开复核。
2. 第一起争议：Buckmaster 原始声明 + Alpöge 说法；第二起：Andreas Thom 原始 Mastodon 帖（当前只有转述链接）。
3. Pro 暂停：Sottiaux 的 X 原帖（https://x.com 搜其账号）确认措辞与恢复时间。
4. "Hugging Face 泄露"：OpenAI 官方安全说明，避免只引 TechCrunch。
5. 发布时间均为 UTC；对外发布建议换算北京时间并注明时区。

---

*数据源：output/editorial/2026-09-07 ~ 2026-09-11/candidates.json + candidates.md；09-05/09-06 为周末，无标准采集包。*
