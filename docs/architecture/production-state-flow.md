# v0.14 生产制作状态流转图

本文档描述 v0.14 生产制作系统的状态流转机制，帮助理解各状态之间的关系和级联规则。

## 核心原则

1. **production_state.json 为唯一权威源**：所有状态（item 级别和全局级别）都存储在此文件中
2. **状态与内容分离**：状态在 production_state.json，内容在独立的文件中（translations、scripts、ppt_outline 等）
3. **stale 级联**：上游变更会导致下游状态变为 stale

## 状态流转全景图

```
┌─────────────────────────────────────────────────────────────────────┐
│                    production_state.json (权威源)                      │
├─────────────────────────────────────────────────────────────────────┤
│  items[]:                                                           │
│    ├── item_id                                                      │
│    ├── enabled: boolean                                             │
│    ├── order: int                                                   │
│    ├── translation_status: not_requested | done | failed | stale    │
│    ├── script_status: not_started | draft | confirmed | stale       │
│    ├── review_status: pending | confirmed | rejected                │
│    └── source_hash: string (用于检测源内容变更)                        │
│                                                                     │
│  final_script_status: not_started | ready | stale | failed          │
│  ppt_outline_status: not_started | draft | ready | stale | failed   │
└─────────────────────────────────────────────────────────────────────┘
```

## Item 级别状态流转

### 翻译状态 (translation_status)

```
not_requested ──[翻译]──> done ──[源内容变更]──> stale
     │                     │                       │
     │                     └──[失败]──> failed      │
     │                                             │
     └─────────────────────────────────────────────┘
                    [重新翻译]
```

**触发条件**：
- `not_requested` → `done`：调用 `/api/production/items/translate` 成功
- `done` → `stale`：源内容变更（source_hash 不匹配）
- `done` → `failed`：翻译过程出错

**级联影响**：
- 翻译变为 `stale` 时，如果 script_status 为 `draft` 或 `confirmed`，也会变为 `stale`

### 播报稿状态 (script_status)

```
not_started ──[生成]──> draft ──[确认]──> confirmed
     │                   │                    │
     │                   │                    └──[源内容变更]──> stale
     │                   │                                       │
     │                   └──[失败]──> failed                     │
     │                                                           │
     └───────────────────────────────────────────────────────────┘
                              [重新生成]
```

**触发条件**：
- `not_started` → `draft`：调用 `/api/production/items/generate-script` 成功
- `draft` → `confirmed`：调用 `/api/production/items/confirm` 成功
- `draft` → `stale`：源内容变更（source_hash 不匹配）或翻译变为 stale
- `confirmed` → `stale`：源内容变更

**级联影响**：
- script_status 变为 `stale` 时，需要重新确认才能参与总稿生成
- 如果 final_script_status 为 `ready`，会变为 `stale`

### 确认状态 (review_status)

```
pending ──[确认]──> confirmed
   │                    │
   │                    └──[源内容变更]──> pending (重置)
   │
   └──[拒绝]──> rejected
```

**触发条件**：
- `pending` → `confirmed`：调用 `/api/production/items/confirm` 成功（同时 script_status 也变为 confirmed）
- `confirmed` → `pending`：源内容变更导致 script_status 变为 stale

**注意**：review_status 和 script_status 是同步的，确认时两者同时更新。

## 全局状态流转

### 总播报稿状态 (final_script_status)

```
not_started ──[生成]──> ready ──[源内容变更]──> stale
     │                     │                       │
     │                     └──[失败]──> failed      │
     │                                             │
     └─────────────────────────────────────────────┘
                         [重新生成]
```

**触发条件**：
- `not_started` → `ready`：所有 enabled 的 item 的 script_status 都为 `confirmed`
- `ready` → `stale`：任一 item 的 script_status 变为 `stale`

**前置条件**：
- 所有 enabled 的 item 必须 `confirmed`（review_status = confirmed）
- 所有 enabled 的 item 必须有有效的 script（script_status = confirmed）

### PPT 大纲状态 (ppt_outline_status)

```
not_started ──[生成]──> draft ──[确认]──> ready ──[源内容变更]──> stale
     │                     │                    │                       │
     │                     │                    └──[失败]──> failed      │
     │                     │                                            │
     │                     └──[保存编辑]──> draft                       │
     │                                                                │
     └────────────────────────────────────────────────────────────────┘
                                    [重新生成]
```

**触发条件**：
- `not_started` → `draft`：调用 `/api/production/generate-ppt-outline` 成功
- `draft` → `ready`：调用 `/api/production/confirm-ppt-outline` 成功
- `draft` → `stale`：final_script_status 变为 stale 或 item 内容变更
- `ready` → `stale`：源内容变更

**级联影响**：
- ppt_outline_status 变为 `stale` 时，image_prompts 也会变为 stale

## Stale 级联规则

```
源内容变更（selected.json 中的 item 内容变化）
    │
    ├──> translation_status = stale
    │       │
    │       └──> script_status = stale (如果已生成)
    │               │
    │               └──> final_script_status = stale (如果已生成)
    │                       │
    │                       └──> ppt_outline_status = stale (如果已生成)
    │                               │
    │                               └──> image_prompts = stale
    │
    └──> 重新计算 source_hash
```

**检测方法**：
1. 比较 item 的 source_hash 与 selected.json 中对应 item 的内容哈希
2. 如果不匹配，触发 stale 级联

**级联顺序**：
1. translation_status → stale
2. script_status → stale（如果已生成）
3. final_script_status → stale（如果已生成）
4. ppt_outline_status → stale（如果已生成）
5. image_prompts → stale

## 状态查询 API

| API | 返回内容 |
|-----|---------|
| `GET /api/production-detail` | 完整的 production_state + 关联数据（translations、scripts、ppt_outline 等） |
| `GET /api/production/state` | 仅 production_state.json 内容 |
| `GET /api/production/progress` | 进度统计（已选、已确认、已生成等数量） |

## 状态写入 API

| API | 影响的状态 |
|-----|-----------|
| `POST /api/production/items/translate` | translation_status: not_requested/done/stale → done/failed |
| `POST /api/production/items/generate-script` | script_status: not_started/stale → draft/failed |
| `POST /api/production/items/confirm` | script_status: draft → confirmed; review_status: pending → confirmed |
| `POST /api/production/items/save-script` | script_status: confirmed → draft (撤销确认) |
| `POST /api/production/items/disable` | enabled: true → false (触发 final_script 重新检查) |
| `POST /api/production/items/restore` | enabled: false → true (触发 stale 检查) |
| `POST /api/production/generate-final-script` | final_script_status: not_started/stale → ready/failed |
| `POST /api/production/generate-ppt-outline` | ppt_outline_status: not_started/stale → draft/failed |
| `POST /api/production/confirm-ppt-outline` | ppt_outline_status: draft → ready |
| `POST /api/production/regenerate-image-prompts` | image_prompts: 重新生成 |

## 状态一致性保证

1. **原子写入**：使用 `write_json_atomic` 确保 production_state.json 不会被截断
2. **写锁机制**：所有写操作共享同一把写任务锁，冲突返回 409
3. **状态同步**：状态更新时同步更新对应的内容文件（translations、scripts 等）
4. **哈希校验**：通过 source_hash 检测源内容变更，触发 stale 级联

## 常见场景

### 场景 1：翻译后生成播报稿

```
1. item.translation_status = not_requested
2. 调用 /api/production/items/translate
3. translation_status = done, 生成 event_translations.json
4. 调用 /api/production/items/generate-script
5. script_status = draft, 生成 event_scripts.json
6. 调用 /api/production/items/confirm
7. script_status = confirmed, review_status = confirmed
```

### 场景 2：源内容变更导致 stale

```
1. 所有状态都是 ready/confirmed
2. 用户在工作台修改了 selected.json 中的 item 内容
3. 重新加载 production 页面，触发 stale 检查
4. 发现 source_hash 不匹配
5. translation_status → stale
6. script_status → stale
7. final_script_status → stale
8. ppt_outline_status → stale
9. 需要重新生成所有下游产物
```

### 场景 3：禁用 item 后恢复

```
1. item.enabled = true, 所有状态已确认
2. 调用 /api/production/items/disable
3. item.enabled = false
4. final_script 重新检查，可能变为 stale（如果 item 是关键内容）
5. 调用 /api/production/items/restore
6. item.enabled = true
7. 触发 stale 检查，如果源内容已变更则变为 stale
```

## 调试技巧

1. 查看 production_state.json 中的 status 字段
2. 对比 selected.json 中的 item 内容与 production_state.json 中的 source_hash
3. 使用 `/api/production-detail` API 查看完整的状态和关联数据
4. 检查 event_translations.json、event_scripts.json 等文件是否存在且内容正确

## 相关文档

- [架构文档](./architecture.md)
- [v0.14 计划文档](../2026-06-28-v0.14-ppt-outline-image-prompt-plan.md)
- [v0.15 输入契约](../contracts/v0.15-ppt-master-input-contract.md)
