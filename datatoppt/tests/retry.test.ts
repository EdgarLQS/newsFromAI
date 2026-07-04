import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { retryJob } from "../src/jobs/service.ts";
import { renderPresentation } from "../src/render/presentation.ts";
import { buildTimeline } from "../src/pipeline/timeline.ts";
import type { JobConfig, JobState, NewsItem, SlidePlan, SourceRecord } from "../src/types.ts";

test("渲染已完成的失败任务可以只重试 QA 与打包", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-retry-"));
  const id = "retry-job";
  const jobDir = path.join(root, id);
  const outputDir = path.join(jobDir, "output");
  const stagesDir = path.join(jobDir, "stages");
  await fs.mkdir(stagesDir, { recursive: true });
  const config: JobConfig = { reportDate: "2026-07-04", durationSeconds: 1, audience: "公开分享", language: "zh-CN", deckTitle: "测试", templateVersion: "brand-v1" };
  const news: NewsItem[] = [{ id: "news-1", title: "测试", url: "https://example.com", source: "X", summary: "测试" }];
  const slides: SlidePlan[] = [{ number: 1, title: "测试", claim: "测试", newsIds: ["news-1"], visibleText: ["测试"], narration: ["测试播报。"] }];
  const timeline = buildTimeline(slides, 1);
  const sources: SourceRecord[] = [{ newsId: "news-1", title: "测试", url: "https://example.com", source: "X", status: "verified", checkedAt: new Date().toISOString() }];
  await renderPresentation(slides, config, outputDir, sources);
  await fs.writeFile(path.join(outputDir, "subtitles.srt"), "测试");
  await fs.writeFile(path.join(outputDir, "timeline.json"), JSON.stringify(timeline));
  await fs.writeFile(path.join(outputDir, "sources.json"), JSON.stringify(sources));
  await fs.writeFile(path.join(stagesDir, "01-ingest.json"), JSON.stringify(news));
  await fs.writeFile(path.join(stagesDir, "03-script.json"), JSON.stringify(slides));
  await fs.writeFile(path.join(stagesDir, "04-timeline.json"), JSON.stringify(timeline));
  const now = new Date().toISOString();
  const state: JobState = {
    id, status: "failed", createdAt: now, updatedAt: now, jobDir, outputDir,
    stages: ["ingest", "editorial", "script", "timeline", "render", "qa-package"].map((stage, index) => ({ id: stage, status: index < 5 ? "completed" : "pending" })),
    qa: { generatedAt: now, passed: false, checks: [], overrides: [] }, error: "spawn soffice ENOENT",
  };
  await fs.writeFile(path.join(jobDir, "job.json"), JSON.stringify(state));
  const retried = await retryJob(root, id);
  assert.equal(retried.status, "ready");
  await fs.access(path.join(outputDir, "preview.pdf"));
  await fs.access(path.join(outputDir, "release.zip"));
});
