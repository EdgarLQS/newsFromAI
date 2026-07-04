import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { renderPresentation } from "../src/render/presentation.ts";
import type { JobConfig, SlidePlan, SourceRecord } from "../src/types.ts";

const exec = promisify(execFile);
const config: JobConfig = {
  reportDate: "2026-07-04", durationSeconds: 150, audience: "公开分享",
  language: "zh-CN", deckTitle: "AI 新闻报告", templateVersion: "brand-v1",
};
const slides: SlidePlan[] = [
  { number: 1, title: "AI 新闻报告", claim: "从能力展示进入落地检验", newsIds: [], visibleText: ["7 条新闻"], narration: ["大家好。"] },
  { number: 2, title: "结论与跟踪", claim: "工程能力决定差距", newsIds: ["news-1"], visibleText: ["工程稳定性", "风险控制"], narration: ["未来竞争不只看模型能力。"] },
];

test("PPTX 包含与页面数量一致的演讲者备注", async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-render-"));
  const sources: SourceRecord[] = [{ newsId: "news-1", title: "A", url: "https://example.com/source", source: "Example", status: "verified", checkedAt: new Date().toISOString() }];
  const result = await renderPresentation(slides, config, dir, sources);
  const { stdout } = await exec("unzip", ["-l", result.pptxPath]);
  const noteCount = (stdout.match(/ppt\/notesSlides\/notesSlide\d+\.xml/g) ?? []).length;
  const slideCount = (stdout.match(/ppt\/slides\/slide\d+\.xml/g) ?? []).length;
  assert.equal(slideCount, 2);
  assert.equal(noteCount, 2);
  assert.equal(result.previewPaths.length, 2);
  const { stdout: rels } = await exec("unzip", ["-p", result.pptxPath, "ppt/slides/_rels/*.rels"]);
  assert.match(rels, /https:\/\/example\.com\/source/);
});
