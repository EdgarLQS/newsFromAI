import fs from "node:fs/promises";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import type { QAReport } from "../types.ts";

const exec = promisify(execFile);
const FILES = ["report.pptx", "subtitles.srt", "timeline.json", "sources.json", "qa-report.html", "qa-report.json", "preview.pdf", "player.html"];

export async function createReleasePackage(outputDir: string, report: QAReport): Promise<string> {
  if (!report.passed) throw new Error("QA 未通过，不能创建正式发布包");
  const zipPath = path.join(outputDir, "release.zip");
  const entries = [...FILES];
  try {
    if ((await fs.stat(path.join(outputDir, "slides"))).isDirectory()) entries.push("slides");
  } catch {
    // Older tests and partial outputs may not have slide images.
  }
  await exec("zip", ["-q", "-r", zipPath, ...entries], { cwd: outputDir });
  return zipPath;
}
