import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { approveJob, runJob } from "../src/jobs/service.ts";
import type { JobConfig, JobState } from "../src/types.ts";

const news = Array.from({ length: 5 }, (_, index) => ({
  title: ["Meta Agent 进展", "Wayve 股权回购", "本地 LLM 指南", "LLM 编码工作流", "AI 安全漏洞"][index],
  url: `https://example.com/${index + 1}`,
  source: index === 2 ? "GitHub" : "TechCrunch AI",
  summary: [
    "Agent 开发速度没有按预期加快，稳定落地仍有工程距离。",
    "员工股权流动性成为吸引和留住人才的工具。",
    "开发者关注数据、成本、时延和私有化部署。",
    "工具需要融入测试、调试和协作流程。",
    "同期披露量上升不等于模型导致漏洞增加。",
  ][index],
}));

const config: JobConfig = {
  reportDate: "2026-07-04", durationSeconds: 150, audience: "公开分享",
  language: "zh-CN", deckTitle: "AI 新闻报告", templateVersion: "brand-v1",
};

test("完整任务生成阶段产物与正式发布包", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-job-"));
  const state = await runJob({ format: "json", content: JSON.stringify(news), config }, {
    jobsRoot: root,
    fetcher: async () => new Response("ok", { status: 200 }),
    resolver: async () => [{ address: "93.184.216.34", family: 4 }],
  });
  assert.equal(state.status, "ready");
  assert.equal(state.qa.passed, true);
  for (const name of ["report.pptx", "subtitles.srt", "timeline.json", "sources.json", "qa-report.html", "qa-report.json", "preview.pdf", "player.html", "release.zip"]) {
    await fs.access(path.join(state.outputDir, name));
  }
  const stages = await fs.readdir(path.join(state.jobDir, "stages"));
  assert.ok(stages.length >= 6);
});

test("人工放行未核验来源后创建发布包", async () => {
  const root = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-approve-"));
  const id = "job-1";
  const jobDir = path.join(root, id);
  const outputDir = path.join(jobDir, "output");
  await fs.mkdir(outputDir, { recursive: true });
  const state: JobState = {
    id, status: "review_required", createdAt: new Date().toISOString(), updatedAt: new Date().toISOString(),
    jobDir, outputDir, stages: [],
    qa: { generatedAt: new Date().toISOString(), passed: false, overrides: [], checks: [{ id: "sources", label: "来源核验", passed: false, detail: "存在未核验来源" }] },
  };
  await fs.writeFile(path.join(jobDir, "job.json"), JSON.stringify(state));
  await fs.writeFile(path.join(outputDir, "sources.json"), JSON.stringify([{ newsId: "news-1", title: "A", url: "https://example.com", source: "X", status: "unverified", checkedAt: new Date().toISOString() }]));
  for (const name of ["report.pptx", "subtitles.srt", "timeline.json", "qa-report.html", "qa-report.json", "preview.pdf", "player.html"]) await fs.writeFile(path.join(outputDir, name), name);
  const approved = await approveJob(root, id, "editor", "已人工核验原文");
  assert.equal(approved.status, "ready");
  assert.equal(approved.qa.overrides.length, 1);
  await fs.access(path.join(outputDir, "release.zip"));
});
