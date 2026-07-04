import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";

const exec = promisify(execFile);
const HOME = process.env.HOME ?? "";
const PYTHON = process.env.PRESENTATION_PYTHON ?? path.join(HOME, ".cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3");

async function locateSoffice(): Promise<string> {
  if (process.env.SOFFICE) return process.env.SOFFICE;
  const bundled = path.join(HOME, ".cache/codex-runtimes/codex-primary-runtime/dependencies/bin/soffice");
  try { await fs.access(bundled); return bundled; } catch { return "soffice"; }
}

async function locateSlidesTest(): Promise<string> {
  if (process.env.SLIDES_TEST) return process.env.SLIDES_TEST;
  const root = path.join(HOME, ".codex/plugins/cache/openai-primary-runtime/presentations");
  const { stdout } = await exec("find", [root, "-path", "*/skills/presentations/container_tools/slides_test.py", "-print", "-quit"]);
  const found = stdout.trim();
  if (!found) throw new Error("未找到 slides_test.py");
  return found;
}

export async function createPreviewPdf(pptxPath: string, outputDir: string): Promise<string> {
  const tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-pdf-"));
  try {
    const tempPptx = path.join(tempDir, "report.pptx");
    await fs.copyFile(pptxPath, tempPptx);
    const profileUrl = `file://${path.join(tempDir, "profile")}`;
    await exec(await locateSoffice(), [`-env:UserInstallation=${profileUrl}`, "--headless", "--convert-to", "pdf", "--outdir", tempDir, tempPptx], { timeout: 60_000 });
    const target = path.join(outputDir, "preview.pdf");
    await fs.copyFile(path.join(tempDir, "report.pdf"), target);
    return target;
  } finally {
    await fs.rm(tempDir, { recursive: true, force: true });
  }
}

export async function checkPresentationOverflow(pptxPath: string): Promise<{ passed: boolean; detail: string }> {
  try {
    const { stdout } = await exec(PYTHON, [await locateSlidesTest(), pptxPath], { timeout: 60_000 });
    return { passed: /Test passed/.test(stdout), detail: stdout.trim() };
  } catch (error) {
    return { passed: false, detail: error instanceof Error ? error.message : String(error) };
  }
}
