import test from "node:test";
import assert from "node:assert/strict";
import { parseNewsInput } from "../src/pipeline/ingest.ts";

const expected = [{
  id: "news-1",
  title: "Meta Agent 进展未达预期",
  url: "https://example.com/meta",
  source: "TechCrunch AI",
  summary: "Agent 开发速度没有按预期加快。",
}];

test("Markdown 与 JSON 规范化为相同新闻数据", () => {
  const markdown = `## Meta Agent 进展未达预期\n- URL: https://example.com/meta\n- 来源: TechCrunch AI\n> Agent 开发速度没有按预期加快。`;
  const json = JSON.stringify(expected.map(({ id: _, ...item }) => item));
  assert.deepEqual(parseNewsInput(markdown, "markdown"), expected);
  assert.deepEqual(parseNewsInput(json, "json"), expected);
});

test("缺少必填字段时拒绝输入", () => {
  assert.throws(
    () => parseNewsInput('[{"title":"缺少链接","source":"X","summary":"Y"}]', "json"),
    /url/,
  );
});

test("重复 URL 时拒绝输入", () => {
  const duplicated = JSON.stringify([
    { title: "A", url: "https://example.com/a", source: "X", summary: "A" },
    { title: "B", url: "https://example.com/a", source: "Y", summary: "B" },
  ]);
  assert.throws(() => parseNewsInput(duplicated, "json"), /重复/);
});

test("支持原始报告中的 Markdown 链接格式", () => {
  const markdown = `## 📌 Meta Agent 进展未达预期\n- [中文标题](https://example.com/meta) (TechCrunch AI)\n> Agent 开发速度没有按预期加快。`;
  assert.deepEqual(parseNewsInput(markdown, "markdown"), expected);
});
