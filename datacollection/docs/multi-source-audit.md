# 多来源重复审计字段

候选导出从阶段 1 起可包含可选字段 `multiSources`：

```json
{
  "duplicateGroupId": "cluster-example",
  "multiSources": ["hacker-news", "techcrunch-ai"]
}
```

## 语义

- 字段来源为 `CandidateItem.multi_sources`；
- 输出时去除空值与重复值，并保留首次出现顺序；
- 最多输出 20 个来源标识；
- 列表长度大于 1 时，构成样本推荐器所使用的“多来源重复”可审计信号；
- 单一来源也可以输出，用于明确区分单来源与多来源候选。

`multiSources` 当前保存来源标识或名称，不承诺每项都对应可访问 URL。需要逐来源核验时，应结合候选的 `evidence` 和在线研究，不得从字符串标识编造来源链接。

## 与其他字段的关系

- `duplicateGroupId` 表示候选所属的故事或聚类；
- `multiSources` 表示整理阶段观察到的来源集合；
- `repeat_count` 表示重复观察次数，不能单独作为同日多来源重复证据；
- `evidence` 保存实际可访问的原始或补充链接。

## 验收要求

ChatGPT 在处理“多来源重复日”时，应能直接从候选 JSON 中定位 `multiSources` 长度大于 1 的候选。若矩阵报告存在多来源候选，但导出文件没有对应字段，应判定契约验收失败。
