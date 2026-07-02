# 当前架构

本文只记录当前仍生效的结构，不保留阶段实施过程。

## 目标

`newsFromAI` 的主线是信息获取与整合工作台：采集、整理、本地化、人工筛选、信息整合、演示策划和下游材料交接。

播报稿、音频、PPT HTML、PPT 大纲和 `ppt-master` 相关输出继续作为兼容适配器存在，不再是主流程完成标准。

## 数据流

```text
config.yaml / config.local.yaml
  -> data/YYYY-MM-DD/raw.json
  -> data/YYYY-MM-DD/candidate.json
  -> data/YYYY-MM-DD/localized_candidate.json
  -> output/YYYY-MM-DD/review_decisions.json
  -> output/YYYY-MM-DD/selected.json
  -> output/YYYY-MM-DD/synthesis_pack.json
  -> output/YYYY-MM-DD/topic_index.json
  -> output/YYYY-MM-DD/evidence_index.json
  -> output/YYYY-MM-DD/presentation_pack.json
  -> output/YYYY-MM-DD/presentation_pack_state.json
  -> output/YYYY-MM-DD/presentation_deck.r{revision}.md
  -> output/YYYY-MM-DD/presentation_assets.json
  -> output/YYYY-MM-DD/presentation_asset_manifest.r{revision}.json
  -> output/YYYY-MM-DD/presentation_handoff.r{revision}.json
  -> output/YYYY-MM-DD/presentation_handoff.r{revision}.md
  -> output/YYYY-MM-DD/materials_manifest.r{revision}.json
  -> output/YYYY-MM-DD/materials_manifest.r{revision}.md
  -> output/YYYY-MM-DD/materials_bundle.r{revision}.json
  -> output/YYYY-MM-DD/materials_bundle.r{revision}.md
  -> output/YYYY-MM-DD/resource_snapshots.r{revision}.json
  -> output/YYYY-MM-DD/remote_resources.r{revision}.json
  -> output/YYYY-MM-DD/{production_state.json,event_translations.json,event_scripts.json,script.md,script_parts.json,audio.mp3,ppt.html,ppt_outline.json,image_prompts.json,ppt_style.json}
```

## 页面职责

- `/`：采集、整理、本地化、选题、保存选择、生成信息整合包。
- `/synthesis`：只读整合包预览。
- `/presentation`：演示策划、编辑、定稿、导出 Markdown Deck、Asset Manifest 和 Handoff Bundle。
- `/production`：旧输出适配器兼容入口，冻结，不扩展新功能。

## 稳定契约

- `GET /api/status` 使用 `{date, task, artifacts, stages}`。
- `presentation_handoff.r{revision}.json` 是下游消费契约；同 revision Markdown 只用于人工审阅。
- `materials_manifest.r{revision}.json` 是原材料审计与移交入口。
- `materials_bundle.r{revision}.json` 是完整材料包索引入口。
- 三个 validator 都是只读，不修复、不改写产物。
- 所有写操作共享同一把写任务锁。

## 长期规则

- 运行态和人工配置分离，`config.yaml` 不承载可变产物。
- 下游优先依赖稳定 schema，而不是上游临时页面状态。
- 输出和文档都要避免暴露 API key、绝对路径和完整命令路径。
- 需要旧实现细节时，优先看 `docs/history.md` 或 git 历史。
