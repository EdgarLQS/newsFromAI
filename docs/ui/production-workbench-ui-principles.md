# 阶段式三栏工作台 UI 设计原则

**版本**：v0.14.5  
**适用范围**：`/production` 生产详情页  
**最后更新**：2026-06-29

---

## 1. 设计目标

将 `/production` 从"三栏 + 标签页"升级为**阶段式三栏工作台**，解决以下问题：

1. **功能堆叠**：v0.13 的新闻制作、v0.14 的 PPT 大纲、v0.15 的 PPT 项目、v0.16 的音频、v0.17 的视频如果继续往同一个页面堆标签页，会导致页面失控
2. **职责混乱**：右侧操作面板混合了所有阶段的操作按钮，用户需要自己判断哪些按钮适用于当前任务
3. **导航缺失**：用户无法快速在"新闻制作 → 总播报稿 → PPT 大纲"之间切换

### 核心原则

**每个阶段只展示当前任务、当前对象、当前动作**。

- 新闻阶段不展示 PPT 大纲按钮
- PPT 阶段不展示翻译/稿件按钮
- 总稿阶段不展示单条新闻操作

---

## 2. 八条 UI 约束

### 约束 1：单页面，但分阶段

同一 `/production` 页面，通过阶段导航切换内容区域，不拆多页面路由。

**理由**：
- 减少页面跳转，保持上下文
- 避免多页面状态同步问题
- 用户可以在同一页面完成所有制作任务

### 约束 2：每个阶段只展示当前任务

- 新闻阶段：中间显示新闻详情（标签页：详情/翻译/稿件），右侧显示新闻操作（翻译/生成稿件/确认/禁用）
- 总稿阶段：中间显示 `script.md` / `script_parts.json` 预览，右侧显示总稿操作（生成/重新生成/复制）
- PPT 阶段：中间显示 PPT 大纲（slide 列表 + 当前 slide 详情），右侧显示 PPT 操作（生成大纲/保存/确认/重新生成提示词）

**理由**：
- 减少认知负担，用户只需关注当前阶段的任务
- 避免误操作（如在新闻阶段点击 PPT 按钮）

### 约束 3：左侧负责对象导航

- 新闻阶段：显示新闻列表（带状态 badge）
- 总稿阶段：显示分段列表（`script_parts.json` 的分段）
- PPT 阶段：显示幻灯片列表（slide 标题 + 状态）

**理由**：
- 左侧始终回答"我可以选择什么"
- 对象列表与当前阶段强相关

### 约束 4：中间负责内容查看与编辑

- 始终回答"我现在在看什么"
- 新闻阶段：新闻详情 + 标签页（详情/翻译/稿件）
- 总稿阶段：总稿预览（Markdown 渲染 + 分段列表）
- PPT 阶段：当前 slide 详情（标题/要点/图片提示词）

**理由**：
- 中间区域是主要内容区，必须清晰展示当前对象
- 编辑能力按阶段提供（新闻阶段可编辑翻译/稿件，PPT 阶段可编辑标题/要点）

### 约束 5：右侧负责当前可用动作

- 每个阶段最多一个主按钮（`.primary`）
- 按钮按阶段收敛，不显示其他阶段的操作
- 技术字段（`source_hash`、`visual_prompt_id`、`slide_id`）放入可折叠的"调试信息"区

**理由**：
- 右侧始终回答"我可以做什么"
- 主按钮突出当前阶段的核心操作

### 约束 6：顶部只显示全局状态

- 阶段导航 + 统计摘要（总数/已确认/总稿状态/大纲状态）
- 不放具体操作按钮
- 返回工作台的链接

**理由**：
- 顶部是全局视图，不应承载具体操作
- 统计摘要帮助用户了解整体进度

### 约束 7：后续能力默认折叠

- v0.15 的"PPT 项目"阶段显示为灰色 disabled 标签，tooltip 显示"v0.15"
- v0.16 的"音频"、v0.17 的"视频"同理

**理由**：
- 提前展示后续能力，让用户知道系统会演进
- 避免用户误以为功能缺失

### 约束 8：技术字段默认隐藏

- `source_hash`、`visual_prompt_id`、`slide_id` 等技术字段放入 `<details><summary>调试信息</summary>...</details>`
- 普通用户无需看到这些字段

**理由**：
- 技术字段只对开发者有用，普通用户会困惑
- 折叠后界面更简洁

---

## 3. 各阶段的左中右定义

### 新闻阶段（stage='news'）

| 区域 | 内容 |
|------|------|
| **左侧** | 新闻列表（标题 + 状态 badge：pending/confirmed/rejected/disabled） |
| **中间** | 当前新闻的标签页：<br>- 详情 tab：标题/来源/摘要/内容<br>- 翻译 tab：原文 + 译文（可编辑）<br>- 稿件 tab：播报稿（可编辑） |
| **右侧** | 操作按钮：<br>- 主按钮：确认该新闻（`.primary`）<br>- 次按钮：翻译 / 生成稿件 / 保存<br>- 危险按钮：禁用（`.danger`） |

### 总稿阶段（stage='script'）

| 区域 | 内容 |
|------|------|
| **左侧** | 分段列表（`script_parts.json` 的分段，带序号和标题） |
| **中间** | 总稿预览：<br>- Markdown 渲染的 `script.md`<br>- 或分段列表的可视化展示 |
| **右侧** | 操作按钮：<br>- 主按钮：生成总播报稿（`.primary`）<br>- 次按钮：重新生成 / 复制 |

### PPT 阶段（stage='ppt'）

| 区域 | 内容 |
|------|------|
| **左侧** | 幻灯片列表（slide 标题 + 状态 badge：draft/ready/stale） |
| **中间** | 当前 slide 详情：<br>- 标题（可编辑）<br>- 要点列表（可编辑）<br>- 图片提示词（显示 `image_prompts.json` 的 prompt） |
| **右侧** | 操作按钮：<br>- 主按钮：确认 PPT 大纲（`.primary`）<br>- 次按钮：生成大纲 / 保存 / 重新生成提示词<br>- 危险按钮：覆盖重新生成（`.danger`） |

### PPT 项目阶段（stage='ppt-project'，v0.15 启用）

| 区域 | 内容 |
|------|------|
| **左侧** | 项目包文件列表 |
| **中间** | 项目包预览（JSON 结构） |
| **右侧** | 操作按钮：<br>- 主按钮：导出项目包（`.primary`） |

v0.14.5 此阶段显示为灰色 disabled 标签，tooltip 显示"v0.15"。

---

## 4. 按钮层级规范

### 三级按钮体系

| 层级 | CSS 类 | 数量限制 | 用途 |
|------|--------|---------|------|
| **主按钮** | `.action-btn.primary` | 最多 1 个 | 当前阶段的核心操作（确认/生成） |
| **次按钮** | `.action-btn` | 2-3 个 | 辅助操作（翻译/保存/重新生成） |
| **危险按钮** | `.action-btn.danger` | 最多 1 个 | 破坏性操作（禁用/覆盖重新生成） |

### 按阶段示例

**新闻阶段**：
```
[确认该新闻] (primary)
[翻译] [生成稿件] [保存]
[禁用] (danger)
```

**总稿阶段**：
```
[生成总播报稿] (primary)
[重新生成] [复制]
```

**PPT 阶段**：
```
[确认 PPT 大纲] (primary)
[生成大纲] [保存] [重新生成提示词]
[覆盖重新生成] (danger)
```

### 按钮状态

- **disabled**：条件不满足时禁用（如未保存不能确认）
- **loading**：操作进行中显示 loading 状态
- **hidden**：当前阶段不相关的按钮完全隐藏（不显示为 disabled）

---

## 5. 状态 Badge 配色规范

### 颜色语义

| 颜色 | CSS 类 | 语义 | 适用状态 |
|------|--------|------|---------|
| 🟢 绿色 | `badge-ready` | 已完成/已确认 | `ready`、`confirmed`、`done` |
| 🔵 蓝色 | `badge-draft` | 草稿/待处理 | `draft`、`pending`、`not_started` |
| 🟠 橙色 | `badge-stale` | 已过期/需更新 | `stale` |
| 🔴 红色 | `badge-failed` | 失败/错误 | `failed`、`rejected` |
| ⚫ 灰色 | `badge-disabled` | 已禁用/未开始 | `disabled`、`unknown`、`not_needed` |

### 应用示例

```html
<span class="badge badge-ready">已确认</span>
<span class="badge badge-stale">已过期</span>
<span class="badge badge-failed">失败</span>
<span class="badge badge-disabled">已禁用</span>
```

### 一致性要求

- 同一状态在不同阶段使用相同颜色
- 不要在非状态场景使用这些颜色（如标签、分类）
- 颜色语义必须与文字描述一致（不要绿色 badge 写"失败"）

---

## 6. UI 不做清单（v0.14.5）

为避免范围蔓延，v0.14.5 明确不做以下功能：

### 架构层面

- ❌ 不引入 React/Vue 等前端框架（保持原生 JS + HTML）
- ❌ 不拆多页面路由（保持单页面）
- ❌ 不做拖拽排序（新闻列表/slide 列表的排序通过 API 实现）

### 功能层面

- ❌ 不做 slide 深度编辑器（标题/要点内联编辑除外）
- ❌ 不做图片资产选择器（图片提示词只读显示）
- ❌ 不做 ppt-master 运行面板（v0.15 范围）
- ❌ 不做音频/视频真实功能（v0.16/v0.17 范围）
- ❌ 不做主题换肤（保持当前样式）

### 交互层面

- ❌ 不做自动跳转阶段（用户必须手动切换阶段）
- ❌ 不做键盘快捷键（v0.15+ 可选）
- ❌ 不做撤销/重做（v0.15+ 可选）

---

## 7. 后续阶段扩展指南

### v0.15：PPT 项目阶段

**启用条件**：`ppt_outline_status == "confirmed"`

**左侧**：
- 项目包文件列表（`ppt-master-project/input/*.json`）

**中间**：
- 项目包预览（JSON 结构可视化）

**右侧**：
- 主按钮：导出项目包（`.primary`）
- 次按钮：刷新 / 打开 ppt-master

**实现要点**：
- 新增 `/api/production/export-ppt-master-project` 端点
- 导出前校验 `ppt_outline_status == "confirmed"`
- 导出后在项目包目录生成 `ppt-master-project/input/` 文件

### v0.16：音频阶段

**启用条件**：`script_parts.json` 存在

**左侧**：
- 音频分段列表（对应 `script_parts.json` 的分段）

**中间**：
- 音频播放器 + 波形可视化

**右侧**：
- 主按钮：生成音频（`.primary`）
- 次按钮：重新生成 / 下载

**实现要点**：
- 新增 `/api/production/generate-audio` 端点
- 调用 TTS API 生成音频
- 存储到 `output/YYYY-MM-DD/audio/`

### v0.17：视频阶段

**启用条件**：PPT + 音频均已生成

**左侧**：
- 视频时间线（slide + 音频对齐）

**中间**：
- 视频预览播放器

**右侧**：
- 主按钮：生成视频（`.primary`）
- 次按钮：重新生成 / 下载

**实现要点**：
- 新增 `/api/production/generate-video` 端点
- 调用视频合成工具（如 FFmpeg）
- 组合 PPT 图片 + 音频生成视频

---

## 8. 实施检查清单

### v0.14.5 必须完成

- [ ] 顶部增加阶段导航栏（4 个标签，前 3 个可用，PPT 项目灰色 disabled）
- [ ] 阶段切换时切换中间区域内容
- [ ] 右侧按钮按阶段收敛
- [ ] 统一状态 badge 颜色语义
- [ ] 技术字段折叠（`<details>` 标签）
- [ ] 可选：使用 `location.hash` 记录当前阶段（如 `/production#news`）

### v0.14.5 不做

- [ ] 左侧面板按阶段切换（属于 v0.14.6 或 v0.15-pre）
- [ ] 总稿阶段左侧分段选择
- [ ] PPT 阶段左侧 slide 列表联动

---

## 附录：阶段导航交互设计

### 导航栏位置

```
┌──────────────────────────────────────────────────────────────┐
│ 顶部：全局状态 + 日期 + 返回工作台                            │
├──────────────────────────────────────────────────────────────┤
│ 阶段导航：[新闻制作] [总播报稿] [PPT 大纲] [PPT 项目 - v0.15] │
├──────────────────────────────────────────────────────────────┤
│ 主内容区（左中右三栏）                                        │
└──────────────────────────────────────────────────────────────┘
```

### 标签样式

- **当前阶段**：`.stage-tab.active`（加粗 + 下划线）
- **可用阶段**：`.stage-tab`（可点击）
- **禁用阶段**：`.stage-tab.disabled`（灰色 + tooltip）

### 切换逻辑

```javascript
function switchStage(stage) {
  // 1. 更新导航栏激活状态
  document.querySelectorAll('.stage-tab').forEach(tab => {
    tab.classList.toggle('active', tab.dataset.stage === stage);
  });
  
  // 2. 切换中间区域内容
  document.querySelectorAll('.stage-content').forEach(content => {
    content.style.display = content.dataset.stage === stage ? 'block' : 'none';
  });
  
  // 3. 切换右侧按钮
  document.querySelectorAll('.stage-actions').forEach(actions => {
    actions.style.display = actions.dataset.stage === stage ? 'block' : 'none';
  });
  
  // 4. 更新 URL hash（可选）
  if (location.hash !== `#${stage}`) {
    history.replaceState(null, '', `#${stage}`);
  }
}
```

### 页面加载逻辑

```javascript
// 页面加载时恢复阶段状态
window.addEventListener('DOMContentLoaded', () => {
  const stage = location.hash.replace('#', '') || 'news';
  switchStage(stage);
});
```

---

*本文档为 v0.14.5 UI 阶段式重构的设计原则，后续实施必须遵循。*
