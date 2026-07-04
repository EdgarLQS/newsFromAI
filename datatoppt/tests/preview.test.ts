import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { createPreviewPdf } from "../src/render/preview.ts";
import { renderPresentation } from "../src/render/presentation.ts";
import type { JobConfig, SlidePlan } from "../src/types.ts";

test("服务 PATH 不含 soffice 时仍能生成预览 PDF", async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-preview-"));
  const config: JobConfig = { reportDate: "2026-07-04", durationSeconds: 60, audience: "公开分享", language: "zh-CN", deckTitle: "测试", templateVersion: "brand-v1" };
  const slides: SlidePlan[] = [{ number: 1, title: "测试", claim: "测试结论", newsIds: [], visibleText: ["测试"], narration: ["测试播报。"] }];
  const rendered = await renderPresentation(slides, config, dir);
  const originalPath = process.env.PATH;
  process.env.PATH = "/usr/bin:/bin";
  try {
    const pdf = await createPreviewPdf(rendered.pptxPath, dir);
    const stat = await fs.stat(pdf);
    assert.ok(stat.size > 0);
  } finally {
    process.env.PATH = originalPath;
  }
});
