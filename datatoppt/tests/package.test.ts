import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { createReleasePackage } from "../src/render/package.ts";
import type { QAReport } from "../src/types.ts";

const exec = promisify(execFile);
const names = ["report.pptx", "subtitles.srt", "timeline.json", "sources.json", "qa-report.html", "qa-report.json", "preview.pdf", "player.html"];

test("通过 QA 后发布包包含全部固定文件", async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-package-"));
  await Promise.all(names.map((name) => fs.writeFile(path.join(dir, name), name)));
  await fs.mkdir(path.join(dir, "slides"));
  await fs.writeFile(path.join(dir, "slides", "slide-01.png"), "png");
  const report: QAReport = { generatedAt: new Date().toISOString(), passed: true, checks: [], overrides: [] };
  const zipPath = await createReleasePackage(dir, report);
  const { stdout } = await exec("unzip", ["-l", zipPath]);
  for (const name of names) assert.ok(stdout.includes(name), `${name} 缺失`);
  assert.ok(stdout.includes("slides/slide-01.png"), "slides/slide-01.png 缺失");
});

test("QA 未通过时拒绝创建正式发布包", async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-package-"));
  const report: QAReport = { generatedAt: new Date().toISOString(), passed: false, checks: [], overrides: [] };
  await assert.rejects(() => createReleasePackage(dir, report), /QA/);
});
