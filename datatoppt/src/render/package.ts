import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import type { QAReport } from "../types.ts";

const exec = promisify(execFile);
const FILES = ["report.pptx", "subtitles.srt", "timeline.json", "sources.json", "qa-report.html", "qa-report.json", "preview.pdf"];

export async function createReleasePackage(outputDir: string, report: QAReport): Promise<string> {
  if (!report.passed) throw new Error("QA 未通过，不能创建正式发布包");
  const zipPath = path.join(outputDir, "release.zip");
  await exec("zip", ["-q", "-j", zipPath, ...FILES.map((name) => path.join(outputDir, name))]);
  return zipPath;
}
