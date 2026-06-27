# v0.15 前产品化收口与稳定化计划

> 日期：2026-06-27  
> 适用仓库：`newsFromAI`  
> 当前背景：项目已完成 v0.14 PPT 大纲与图片提示词能力，但在进入 v0.15 PPT 项目生成前，需要先收口启动方式、页面职责、能力前置检查和慢任务进度反馈。

## 1. 总目标

把 `newsFromAI` 从“能跑的本地工具”整理成“好启动、好理解、好操作、有反馈的本地产品”。

核心原则：

```text
/ 首页只做采集、整理、本地化、选题、保存选择
/production 只做后续制作：翻译、稿件、总稿、PPT 大纲、音频、PPT 项目
```

本计划不优先扩展新功能，而是先修复当前真实使用中影响体验和稳定性的入口问题。

## 2. 当前主要问题

### 2.1 启动入口复杂且容易误用

当前存在以下问题：

```bash
python -m news_from_ai serve --date 2026-06-27
```

会报错：

```text
No module named news_from_ai.__main__; 'news_from_ai' is a package and cannot be directly executed
```

原因是项目缺少：

```text
src/news_from_ai/__main__.py
```

同时，服务默认端口是 `8765`，但真实调试过程中出现过误查 `8000` 的情况，导致“端口被占用 / 服务没起来 / curl 不通”的判断混乱。

### 2.2 首页职责没有收敛

首页 `/` 现在保存选择后还保留了多个生产按钮，例如：

```text
生成播报
打开 PPT
生成音频
导出 PPT 项目
检查 PPTX 状态
PPT 制作卡片 / Agent 制作卡片
```

这些按钮已经不符合当前架构。首页应该只负责采集、整理、本地化、选题和保存选择；后续制作应该统一进入 `/production`。

### 2.3 大模型能力没有前置展示

用户在生成新闻之前，无法明确知道：

```text
LLM 是否配置
API Key 是否存在
当前使用哪个 base_url
当前使用哪个模型
没有 LLM 时哪些功能不可用
TTS 是否配置
ppt-master 是否配置
Claude CLI 是否可用
```

这会导致用户在点击本地化、生成稿件、生成 PPT 大纲之后才发现失败。

### 2.4 PPT 大纲生成缺少进度反馈

当前 `/api/production/generate-ppt-outline` 是同步执行。该过程实际包含：

```text
生成 PPT 大纲
生成图片提示词
写入 ppt_outline.json
写入 image_prompts.json
更新 production_state
```

其中图片提示词会逐 slide 调用 LLM，新闻数量多时耗时较长。现在前端只有一个 toast，用户无法判断任务是卡住、失败，还是仍在运行。

### 2.5 本机路径写死在配置中

`config.yaml` 中存在本机路径，例如：

```text
/Users/edgarlqs/Documents/GitHub/ppt-master
/Users/edgarlqs/.nvm/versions/node/v24.14.1/bin/claude
```

这会影响可移植性。换机器或新协作者克隆后，默认配置容易不可用。

## 3. 改造原则

### 3.1 产品入口优先

普通使用者应该优先使用：

```bash
./start.sh
```

而不是记忆复杂命令。

高级命令仍保留：

```bash
news-ai serve --date YYYY-MM-DD
python -m news_from_ai serve --date YYYY-MM-DD
```

但它们不应该是默认推荐入口。

### 3.2 首页和制作页职责分离

首页只做“新闻选择前”的事情：

```text
环境能力检查
采集
整理
本地化
查看候选池
保存选择
进入制作详情页
```

制作页只做“新闻选择后”的事情：

```text
单条新闻翻译
单条播报稿生成
新闻确认
生成总播报稿
生成 PPT 大纲
生成图片提示词
生成音频
导出 PPT 项目包
检查 PPTX 状态
```

### 3.3 慢任务必须有感知

凡是可能超过 3 秒的操作，都应该具备至少一种反馈：

```text
任务状态
当前步骤
进度条
失败原因
完成后刷新
```

尤其是：

```text
本地化
生成单条稿件
生成总稿
生成 PPT 大纲
生成图片提示词
音频生成
PPT 项目导出 / Agent 运行
```

### 3.4 能力前置确认

在用户点击“开始今日流程”之前，页面要明确说明：

```text
没有 LLM：可以采集和整理，但不能自动本地化、生成稿件、生成 PPT 大纲和图片提示词
没有 TTS：不能生成音频
没有 ppt-master：不能导出真实 PPT 项目或检查 PPTX 状态
没有 Claude CLI：不能使用 Agent 自动制作 PPT
```

## 4. Phase 0：启动与端口修复

### 4.1 新增 `src/news_from_ai/__main__.py`

目标：支持以下命令：

```bash
python -m news_from_ai serve --date 2026-06-27
python -m news_from_ai daily --date 2026-06-27 --mode auto --count 8
```

实现：

```python
from news_from_ai.cli import main

raise SystemExit(main())
```

验收标准：

```bash
python -m news_from_ai --help
python -m news_from_ai serve --date 2026-06-27
```

均可执行。

### 4.2 强化 `start.sh`

当前已有第一版 `start.sh`，继续增强为正式启动入口。

目标用法：

```bash
./start.sh
./start.sh 2026-06-27
HOST=0.0.0.0 PORT=9000 ./start.sh 2026-06-27
```

需要能力：

```text
默认日期为今天
默认 HOST=127.0.0.1
默认 PORT=8765
启动前检查端口是否被占用
端口被占用时输出 PID 和处理建议
明确打印访问地址
优先使用当前环境中的 news-ai
如果未找到 news-ai，提示安装命令
```

端口被占用时输出示例：

```text
端口 8765 已被占用
占用进程：PID 12345
可执行：kill 12345
或使用其他端口：PORT=9000 ./start.sh
```

验收标准：

```bash
./start.sh 2026-06-27
curl http://127.0.0.1:8765/
```

能成功访问首页。

### 4.3 新增 `status.sh`

目标：快速确认服务是否运行。

用法：

```bash
./status.sh
```

输出内容：

```text
服务状态：运行中 / 未运行
端口：8765
PID：xxxx
访问地址：http://127.0.0.1:8765/
```

### 4.4 新增 `stop.sh`

目标：停止当前项目服务，避免用户手动乱杀端口。

用法：

```bash
./stop.sh
```

设计要求：

```text
优先读取 logs/server.pid
只停止本项目启动的服务
如果 pid 不存在，则提示如何手动检查端口
不要默认 kill 8000
不要误杀其他项目进程
```

## 5. Phase 1：首页职责收敛

### 5.1 首页保留的功能

首页 `/` 最终只保留：

```text
大模型 / 环境能力状态卡片
开始今日流程
重新采集
重新整理
重新本地化
候选新闻列表
候选池健康信息
保存选择
进入制作详情页
```

### 5.2 首页移除或隐藏的功能

从首页移除或隐藏：

```text
生成播报
打开 PPT
生成音频
导出 PPT 项目
检查 PPTX 状态
PPT 制作卡片
Agent 制作卡片
复制 Agent 提示词
后处理按钮
```

这些功能统一迁移到 `/production`。

### 5.3 保存选择后的交互

保存选择前：

```text
[保存选择]
```

保存选择后：

```text
✅ 选择已保存
下一步：进入制作详情页继续完成翻译、稿件、总稿和 PPT 大纲。
[进入制作详情页]
```

建议保存成功后，主按钮直接变成：

```text
进入制作详情页
```

而不是在旁边追加一个小链接。

### 5.4 后端保持不变

`POST /api/selected` 已经会返回：

```json
{
  "message": "选择已保存，可以点击生成播报",
  "count": 8,
  "redirect_url": "/production"
}
```

需要把 message 改成：

```text
选择已保存，请进入制作详情页继续制作
```

并在前端使用 `redirect_url` 渲染主按钮。

## 6. Phase 2：大模型能力前置检查

### 6.1 新增 `GET /api/capabilities`

目标：页面加载时就知道当前系统能做什么。

建议返回：

```json
{
  "llm": {
    "configured": true,
    "base_url": "https://api.siliconflow.cn/v1",
    "model": "deepseek-ai/DeepSeek-V3.2",
    "api_key_env": "NEWS_FROM_AI_LLM_API_KEY",
    "api_key_present": true,
    "connection_checked": false,
    "connection_ok": null,
    "message": "LLM 已配置，但尚未测试连接"
  },
  "tts": {
    "configured": true,
    "base_url": "https://api.siliconflow.cn/v1",
    "model": "FunAudioLLM/CosyVoice2-0.5B",
    "api_key_env": "NEWS_FROM_AI_TTS_API_KEY",
    "api_key_present": true,
    "message": "TTS 已配置"
  },
  "ppt_master": {
    "configured": true,
    "root": "/path/to/ppt-master",
    "root_exists": true,
    "message": "ppt-master 已就绪"
  },
  "claude": {
    "available": true,
    "command": "/path/to/claude",
    "message": "Claude CLI 已找到"
  },
  "features": {
    "can_collect": true,
    "can_curate": true,
    "can_localize": true,
    "can_generate_scripts": true,
    "can_generate_ppt_outline": true,
    "can_generate_audio": true,
    "can_export_ppt_project": true,
    "can_run_ppt_agent": true
  }
}
```

### 6.2 首页新增“能力状态卡片”

展示内容：

```text
AI 能力检查

LLM 大模型：已配置 / 未配置
模型：deepseek-ai/DeepSeek-V3.2
API Key：NEWS_FROM_AI_LLM_API_KEY 已读取 / 未读取

TTS 语音：已配置 / 未配置
ppt-master：已就绪 / 未配置 / 路径不存在
Claude CLI：已找到 / 未找到
```

### 6.3 未配置时明确提示影响范围

LLM 未配置时展示：

```text
当前未配置大模型。你仍然可以采集和整理新闻，但以下能力不可用：
- 自动本地化英文新闻
- 生成单条播报稿
- 生成总播报稿
- 生成 PPT 大纲
- 生成图片提示词
```

TTS 未配置时展示：

```text
当前未配置 TTS。可以完成文字和 PPT 相关制作，但不能生成 audio.mp3。
```

ppt-master 未配置时展示：

```text
当前未配置 ppt-master。可以生成 PPT 大纲和提示词，但不能导出真实 PPT 项目包或检查 PPTX 状态。
```

### 6.4 可选：新增连接测试按钮

新增：

```text
[测试大模型连接]
```

对应接口：

```text
POST /api/capabilities/test-llm
```

注意：第一阶段可以只检查环境变量是否存在，不马上真实调用 API，避免浪费额度。连接测试可以作为 P1.5。

## 7. Phase 3：PPT 大纲生成进度反馈

### 7.1 当前问题

`/api/production/generate-ppt-outline` 当前是同步接口。用户点击后只能看到 toast，无法判断状态。

### 7.2 改造目标

将生成 PPT 大纲改为后台任务：

```text
点击生成 PPT 大纲
    -> 后端立即返回 running
    -> 后台线程执行生成
    -> 前端轮询任务状态
    -> 显示进度条和当前步骤
    -> 完成后刷新 /production 数据
```

### 7.3 后端改造

新增后台任务函数，建议命名：

```python
render_ppt_outline_task(config, paths, force, slide_mode, style_name)
```

或：

```python
generate_ppt_outline_task(config, paths, force, slide_mode, style_name)
```

接口 `/api/production/generate-ppt-outline` 改成：

```text
校验前置条件
获取写锁
设置 task_state 为 running
启动后台线程
立即返回 task_state
```

### 7.4 进度阶段设计

建议进度：

```text
5%   检查制作状态
10%  检查总播报稿
20%  加载 selected / scripts / materials
30%  正在生成 PPT 大纲
45%  PPT 大纲生成完成
55%  正在生成图片提示词
60%  正在生成第 1/N 页图片提示词
70%  正在生成第 N/2 页图片提示词
90%  图片提示词生成完成
95%  写入状态
100% 完成
```

TaskState 字段建议：

```json
{
  "status": "running",
  "task_type": "generate-ppt-outline",
  "step": "image-prompts",
  "message": "正在生成第 4/9 页图片提示词",
  "progress_percent": 70,
  "current_step_index": 4,
  "total_steps": 9,
  "step_label": "图片提示词 4/9"
}
```

### 7.5 前端改造

`/production` 页面顶部或 PPT 阶段右侧显示：

```text
正在生成 PPT 大纲
[██████░░░░] 60%
当前步骤：正在生成第 4/9 页图片提示词
```

完成后：

```text
✅ PPT 大纲已生成，共 9 页，图片提示词 9 条
```

失败后：

```text
❌ PPT 大纲生成失败：具体错误信息
```

### 7.6 图片提示词逐页进度

如果 `image_prompt_builder` 当前无法回调进度，第一阶段可先在外层包装 slide 循环，或改造 builder 支持 callback：

```python
progress_callback(current: int, total: int, slide_id: str) -> None
```

后续再考虑并发，不在本阶段强制实现。

## 8. Phase 4：/production 成为唯一制作入口

### 8.1 阶段导航目标

`/production` 最终包含这些阶段：

```text
新闻制作
总播报稿
PPT 大纲
音频
PPT 项目
```

### 8.2 每个阶段职责

#### 新闻制作

```text
查看选中新闻
启用 / 禁用
排序
翻译
生成单条播报稿
保存人工修改
确认新闻
```

#### 总播报稿

```text
查看 script.md
查看 script_parts.json 分段
生成 / 重新生成总稿
展示 stale / ready / failed 状态
```

#### PPT 大纲

```text
生成 PPT 大纲
查看 slides
查看图片提示词
重新生成图片提示词
确认 PPT 大纲
展示 draft / ready / stale / failed 状态
```

#### 音频

```text
检查 script_parts.json
生成 audio.mp3
展示 audio_manifest.json 状态
播放音频
```

#### PPT 项目

```text
导出 ppt-master 项目包
检查 ppt-master 状态
运行 Agent 或复制提示词
检查 SVG / PPTX 状态
```

### 8.3 首页不再承载制作功能

首页仅提供跳转：

```text
进入制作详情页
```

所有制作操作集中到 `/production`。

## 9. Phase 5：配置和本地环境整理

### 9.1 清理本机硬编码路径

目标：不要让默认配置依赖某台机器。

建议结构：

```text
config.yaml           # 通用默认配置，可提交
config.example.yaml   # 示例配置，可提交
config.local.yaml     # 本机覆盖配置，不提交
.env.example          # 环境变量示例，可提交
.env                  # 本机密钥，不提交
```

### 9.2 配置加载顺序

建议加载顺序：

```text
config.yaml
config.local.yaml（如果存在）
.env 环境变量
真实系统环境变量
```

后者覆盖前者。

### 9.3 `.gitignore` 更新

加入：

```text
config.local.yaml
logs/server.pid
logs/server.log
```

注意：`logs/` 已被忽略时，可只补 `config.local.yaml`。

### 9.4 `.env.example`

建议内容：

```bash
# LLM OpenAI-compatible API Key
NEWS_FROM_AI_LLM_API_KEY=

# Optional TTS API Key. If empty, code may reuse LLM key depending on config.
NEWS_FROM_AI_TTS_API_KEY=

# Optional ppt-master root override
NEWS_FROM_AI_PPT_MASTER_ROOT=

# Optional Claude CLI override
NEWS_FROM_AI_CLAUDE_COMMAND=
```

## 10. Phase 6：doctor 诊断命令

### 10.1 新增 `doctor.sh`

用法：

```bash
./doctor.sh
```

检查：

```text
Python 是否可用
news-ai 是否可用
python -m news_from_ai 是否可用
当前工作目录是否为仓库根目录
config.yaml 是否存在
.env 是否存在
LLM API Key 是否存在
TTS API Key 是否存在
8765 端口是否占用
ppt-master 是否存在
Claude CLI 是否存在
```

### 10.2 可选新增 `news-ai doctor`

CLI 子命令：

```bash
news-ai doctor
```

这比 shell 脚本更跨平台，但第一阶段可以先做 `doctor.sh`。

## 11. Phase 7：进入 v0.15 PPT 项目生成

完成前面稳定化后，再进入 v0.15。

v0.15 目标：

```text
ppt_outline.json
image_prompts.json
ppt_style.json
script_parts.json
    -> export-ppt-project
    -> ppt-master 可消费项目包
```

### 11.1 v0.15 需要解决的问题

```text
PPT 大纲如何映射到 ppt-master 页面结构
图片提示词如何进入项目包
ppt_style.json 如何进入 design_spec / spec_lock
script_parts 如何对齐 slide speaker notes
旧 ppt.html 是否继续保留
导出后如何判断 stale
```

### 11.2 v0.15 不建议同时做的事情

```text
不要同时重写前端框架
不要同时替换 HTTP server
不要同时做图片真实生成
不要同时做视频生成
不要同时做多 LLM provider UI
```

v0.15 只打通内容包到 ppt-master 的真实交接。

## 12. 优先级总表

| 优先级 | 任务 | 目的 | 建议阶段 |
|---|---|---|---|
| P0 | 新增 `__main__.py` | 修复 `python -m news_from_ai` 报错 | Phase 0 |
| P0 | 强化 `start.sh` | 解决启动和端口混乱 | Phase 0 |
| P0 | 新增 `status.sh` / `stop.sh` | 管理本地服务进程 | Phase 0 |
| P0 | 首页保存后只保留“进入制作详情页” | 收敛首页职责 | Phase 1 |
| P0 | 移除首页旧生产按钮 | 避免用户误操作 | Phase 1 |
| P0 | PPT 大纲生成改后台任务 | 解决“点了没反应” | Phase 3 |
| P0 | PPT 大纲生成进度条 | 提升慢任务感知 | Phase 3 |
| P1 | 新增 `/api/capabilities` | 前置展示能力 | Phase 2 |
| P1 | 首页大模型状态卡片 | 生成前确认 LLM | Phase 2 |
| P1 | 未配置 LLM 时禁用相关按钮 | 避免后置失败 | Phase 2 |
| P1 | 清理本机硬编码配置 | 提升可移植性 | Phase 5 |
| P1 | 新增 `.env.example` | 降低配置成本 | Phase 5 |
| P1 | 新增 `doctor.sh` | 快速诊断环境 | Phase 6 |
| P2 | `/production` 增加音频阶段 | 制作入口统一 | Phase 4 |
| P2 | `/production` 增加 PPT 项目阶段 | 制作入口统一 | Phase 4 |
| P2 | v0.15 接入 ppt-master 项目包 | 完成 PPT 链路 | Phase 7 |

## 13. 推荐执行顺序

```text
第 1 步：修启动
  - 新增 __main__.py
  - 强化 start.sh
  - 新增 status.sh / stop.sh

第 2 步：改首页
  - 保存选择后只引导进入 /production
  - 移除首页旧生产按钮和 Agent/PPT 制作卡片

第 3 步：加能力检查
  - 新增 /api/capabilities
  - 首页新增大模型状态卡片
  - 未配置 LLM 时禁用相关能力

第 4 步：改 PPT 大纲生成体验
  - 同步接口改后台任务
  - 增加进度条
  - 增加当前步骤提示

第 5 步：清理配置
  - config.example.yaml
  - .env.example
  - config.local.yaml 忽略
  - 去掉默认本机硬编码

第 6 步：加 doctor
  - doctor.sh
  - 可选 news-ai doctor

第 7 步：进入 v0.15
  - ppt_outline / image_prompts / ppt_style 接入 ppt-master 项目包
```

## 14. 验收标准

完成本计划的 P0/P1 后，应满足：

```text
用户可以用 ./start.sh 一键启动
用户不会再误查 8000 端口
python -m news_from_ai 可正常工作
首页保存选择后只引导进入制作详情页
首页不再出现生成音频、导出 PPT、Agent 制作等旧按钮
页面能在生成新闻前展示 LLM/TTS/ppt-master/Claude 能力状态
LLM 未配置时，页面明确说明哪些功能不可用
生成 PPT 大纲时有进度条和当前步骤
长时间生成图片提示词时能看到第 N/M 页进度
配置不再默认写死某台机器路径
用户可以运行 doctor.sh 快速定位环境问题
```

## 15. 结论

v0.15 之前最重要的不是继续堆功能，而是先完成产品化收口：

```text
启动可靠
首页职责清晰
能力前置确认
慢任务有反馈
制作入口统一
配置可迁移
```

这些完成后，再进入 v0.15 的 PPT 项目生成，后续迭代会更稳，也更容易判断问题发生在哪一层。
