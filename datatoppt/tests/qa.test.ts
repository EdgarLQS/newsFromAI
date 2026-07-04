import test from "node:test";
import assert from "node:assert/strict";
import { evaluateQa, canPublish } from "../src/pipeline/qa.ts";
import type { SourceRecord, Timeline } from "../src/types.ts";

const timeline: Timeline = {
  durationMs: 150_000,
  cues: [{ index: 1, text: "测试字幕。", startMs: 0, endMs: 150_000, slideNumber: 1 }],
  slides: [{ number: 1, startMs: 0, endMs: 150_000 }],
};

test("未核验来源阻止正式发布", () => {
  const sources: SourceRecord[] = [{
    newsId: "news-1", title: "A", url: "https://example.com/a", source: "X",
    status: "unverified", checkedAt: "2026-07-04T00:00:00.000Z",
  }];
  const report = evaluateQa({ sources, timeline, expectedNewsIds: ["news-1"], coveredNewsIds: ["news-1"], notes: ["测试字幕。"] });
  assert.equal(canPublish(report), false);
  assert.ok(report.checks.some((check) => check.id === "sources" && !check.passed));
});

test("人工放行后允许发布并保留审计记录", () => {
  const sources: SourceRecord[] = [{
    newsId: "news-1", title: "A", url: "https://example.com/a", source: "X",
    status: "unverified", checkedAt: "2026-07-04T00:00:00.000Z",
    override: { operator: "editor", reason: "已人工打开核验", at: "2026-07-04T01:00:00.000Z" },
  }];
  const report = evaluateQa({ sources, timeline, expectedNewsIds: ["news-1"], coveredNewsIds: ["news-1"], notes: ["测试字幕。"] });
  assert.equal(canPublish(report), true);
  assert.equal(report.overrides.length, 1);
});
