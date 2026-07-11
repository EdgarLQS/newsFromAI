import fs from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { parseNewsInput, parseProjectData, parseProjectDir } from "../pipeline/ingest.ts";
import { createSlidePlan } from "../pipeline/editorial.ts";
import { fitNarrationToDuration } from "../pipeline/script.ts";
import { buildTimeline, renderSrt } from "../pipeline/timeline.ts";
import { verifySources } from "../pipeline/sources.ts";
import { evaluateQa, canPublish } from "../pipeline/qa.ts";
import { createPreviewPdf, checkPresentationOverflow } from "../render/preview.ts";
import { writeQaReports } from "../render/qa-report.ts";
import { createReleasePackage } from "../render/package.ts";
import { writePreviewPlayer } from "../render/player.ts";
import type { JobConfig, JobState, QAReport } from "../types.ts";

interface JobInput { format: "markdown" | "json"; content: string; config: JobConfig }
interface JobOptions {
  jobsRoot?: string;
  fetcher?: typeof fetch;
  resolver?: (host: string) => Promise<Array<{ address: string; family: number }>>;
}

const STAGES = ["ingest", "editorial", "script", "timeline", "render", "qa-package"];

async function writeJson(filePath: string, value: unknown) {
  await fs.writeFile(filePath, `${JSON.stringify(value, null, 2)}\n`);
}

async function readJson<T>(filePath: string): Promise<T> {
  return JSON.parse(await fs.readFile(filePath, "utf8")) as T;
}

function initialState(id: string, jobDir: string): JobState {
  const now = new Date().toISOString();
  return {
    id, status: "running", createdAt: now, updatedAt: now, jobDir, outputDir: path.join(jobDir, "output"),
    stages: STAGES.map((stage) => ({ id: stage, status: "pending" })),
    qa: { generatedAt: now, passed: false, checks: [], overrides: [] },
  };
}

async function saveState(state: JobState) {
  state.updatedAt = new Date().toISOString();
  await writeJson(path.join(state.jobDir, "job.json"), state);
}

async function stage(state: JobState, index: number, work: () => Promise<unknown>) {
  state.stages[index].status = "running";
  await saveState(state);
  try {
    const value = await work();
    state.stages[index].status = "completed";
    await writeJson(path.join(state.jobDir, "stages", `${String(index + 1).padStart(2, "0")}-${STAGES[index]}.json`), value);
    await saveState(state);
    return value;
  } catch (error) {
    state.stages[index].status = "failed";
    state.stages[index].detail = error instanceof Error ? error.message : String(error);
    throw error;
  }
}

function addArtifactChecks(report: QAReport, data: { pages: number; previews: number; pdf: boolean; overflow: { passed: boolean; detail: string }; chars: number; duration: number }) {
  const rate = data.chars / data.duration;
  report.checks.push(
    { id: "render", label: "页面渲染", passed: data.pages === data.previews && data.pdf, detail: `${data.previews}/${data.pages} 页预览，PDF ${data.pdf ? "已生成" : "缺失"}` },
    { id: "overflow", label: "页面越界", passed: data.overflow.passed, detail: data.overflow.detail },
    { id: "speech-rate", label: "播报语速", passed: rate >= 4.68 && rate <= 5.72, detail: `${data.chars} 字，${rate.toFixed(2)} 字/秒` },
  );
  report.passed = report.checks.every((check) => check.passed);
}

// Shared pipeline: runs stages 1-5 after ingest. Returns { news, sources, slides, rendered, timeline }.
async function runPipeline(
  state: JobState,
  news: Awaited<ReturnType<typeof parseNewsInput>>,
  config: JobConfig,
  options: JobOptions,
) {
  const sources = await verifySources(news, options.fetcher, options.resolver);
  const planned = await stage(state, 1, async () => createSlidePlan(news, config)) as ReturnType<typeof createSlidePlan>;
  const slides = await stage(state, 2, async () => fitNarrationToDuration(planned, config.durationSeconds)) as ReturnType<typeof fitNarrationToDuration>;
  const timeline = await stage(state, 3, async () => buildTimeline(slides, config.durationSeconds)) as ReturnType<typeof buildTimeline>;
  const rendered = await stage(state, 4, async () => {
    const { renderPresentation } = await import("../render/presentation.ts");
    return renderPresentation(slides, config, state.outputDir, sources);
  }) as { pptxPath: string; previewPaths: string[] };
  await fs.writeFile(path.join(state.outputDir, "subtitles.srt"), renderSrt(timeline.cues));
  await writeJson(path.join(state.outputDir, "timeline.json"), timeline);
  await writeJson(path.join(state.outputDir, "sources.json"), sources);
  await writePreviewPlayer(state.outputDir);
  await createPreviewPdf(rendered.pptxPath, state.outputDir);
  const overflow = await checkPresentationOverflow(rendered.pptxPath);
  state.qa = await stage(state, 5, async () => {
    const report = evaluateQa({ sources, timeline, expectedNewsIds: news.map((item) => item.id), coveredNewsIds: slides.flatMap((slide) => slide.newsIds), notes: slides.map((slide) => slide.narration.join("")) });
    addArtifactChecks(report, { pages: slides.length, previews: rendered.previewPaths.length, pdf: true, overflow, chars: slides.flatMap((slide) => slide.narration).join("").replace(/\s/g, "").length, duration: config.durationSeconds });
    await writeQaReports(state.outputDir, report);
    if (canPublish(report)) await createReleasePackage(state.outputDir, report);
    return report;
  }) as QAReport;
  state.status = state.qa.passed ? "ready" : "review_required";
  return { news, sources, slides, rendered, timeline };
}

// Shared job setup: create dirs, run pipeline, handle errors
async function runJobWithSetup(
  state: JobState,
  ingestWork: () => Promise<Awaited<ReturnType<typeof parseNewsInput>>>,
  config: JobConfig,
  options: JobOptions,
): Promise<JobState> {
  await fs.mkdir(path.join(state.jobDir, "stages"), { recursive: true });
  await fs.mkdir(state.outputDir, { recursive: true });
  await saveState(state);
  try {
    const news = await stage(state, 0, ingestWork);
    await runPipeline(state, news, config, options);
  } catch (error) {
    state.status = "failed";
    state.error = error instanceof Error ? error.message : String(error);
  }
  await saveState(state);
  return state;
}

function createJobState(jobsRoot: string): JobState {
  const id = randomUUID();
  const jobDir = path.join(jobsRoot, id);
  const state = initialState(id, jobDir);
  return state;
}

export async function runJob(input: JobInput, options: JobOptions = {}): Promise<JobState> {
  const jobsRoot = path.resolve(options.jobsRoot ?? "data/jobs");
  const state = createJobState(jobsRoot);
  return runJobWithSetup(state, async () => {
    const items = parseNewsInput(input.content, input.format);
    if (items.length < 5 || items.length > 10) throw new Error("首版仅支持 5–10 条新闻");
    return items;
  }, input.config, options);
}

export async function runJobFromProject(projectPath: string, config: JobConfig, options: JobOptions = {}): Promise<JobState> {
  const jobsRoot = path.resolve(options.jobsRoot ?? "data/jobs");
  const state = createJobState(jobsRoot);
  state.projectPath = projectPath;
  return runJobWithSetup(state, async () => {
    const items = await parseProjectDir(projectPath);
    if (items.length < 3 || items.length > 12) throw new Error(`项目需包含 3–12 条新闻，当前 ${items.length} 条`);
    return items;
  }, config, options);
}

export async function runJobFromProjectData(sources: unknown[], contexts: unknown[] | null, config: JobConfig, options: JobOptions = {}): Promise<JobState> {
  const jobsRoot = path.resolve(options.jobsRoot ?? "data/jobs");
  const state = createJobState(jobsRoot);
  return runJobWithSetup(state, async () => {
    const items = parseProjectData(sources as any, contexts as any);
    if (items.length < 3 || items.length > 12) throw new Error(`项目需包含 3–12 条新闻，当前 ${items.length} 条`);
    return items;
  }, config, options);
}

export async function readJob(jobsRoot: string, id: string): Promise<JobState> {
  return readJson<JobState>(path.join(jobsRoot, id, "job.json"));
}

export async function retryJob(jobsRoot: string, id: string): Promise<JobState> {
  const state = await readJob(path.resolve(jobsRoot), id);
  const renderStage = state.stages.find((item) => item.id === "render");
  const qaStage = state.stages.find((item) => item.id === "qa-package");
  if (renderStage?.status !== "completed" || !qaStage) throw new Error("只有已完成渲染的任务可以重试 QA 与打包");
  qaStage.status = "running";
  state.status = "running";
  state.error = undefined;
  await saveState(state);
  try {
    const stages = path.join(state.jobDir, "stages");
    const news = await readJson<ReturnType<typeof parseNewsInput>>(path.join(stages, "01-ingest.json"));
    const slides = await readJson<ReturnType<typeof fitNarrationToDuration>>(path.join(stages, "03-script.json"));
    const timeline = await readJson<ReturnType<typeof buildTimeline>>(path.join(stages, "04-timeline.json"));
    const sources = await readJson<Awaited<ReturnType<typeof verifySources>>>(path.join(state.outputDir, "sources.json"));
    await createPreviewPdf(path.join(state.outputDir, "report.pptx"), state.outputDir);
    await writePreviewPlayer(state.outputDir);
    const overflow = await checkPresentationOverflow(path.join(state.outputDir, "report.pptx"));
    const previews = (await fs.readdir(path.join(state.outputDir, "slides"))).filter((name) => name.endsWith(".png")).length;
    const report = evaluateQa({ sources, timeline, expectedNewsIds: news.map((item) => item.id), coveredNewsIds: slides.flatMap((slide) => slide.newsIds), notes: slides.map((slide) => slide.narration.join("")) });
    const chars = slides.flatMap((slide) => slide.narration).join("").replace(/\s/g, "").length;
    addArtifactChecks(report, { pages: slides.length, previews, pdf: true, overflow, chars, duration: timeline.durationMs / 1000 });
    state.qa = report;
    await writeQaReports(state.outputDir, report);
    if (canPublish(report)) await createReleasePackage(state.outputDir, report);
    qaStage.status = "completed";
    state.status = report.passed ? "ready" : "review_required";
  } catch (error) {
    qaStage.status = "failed";
    state.status = "failed";
    state.error = error instanceof Error ? error.message : String(error);
  }
  await saveState(state);
  return state;
}

export async function approveJob(jobsRoot: string, id: string, operator: string, reason: string): Promise<JobState> {
  if (!operator.trim() || !reason.trim()) throw new Error("人工放行必须填写操作者和原因");
  const state = await readJob(jobsRoot, id);
  const sourcesPath = path.join(state.outputDir, "sources.json");
  const sources = JSON.parse(await fs.readFile(sourcesPath, "utf8")) as Array<{ status: string; override?: { operator: string; reason: string; at: string } }>;
  const override = { operator: operator.trim(), reason: reason.trim(), at: new Date().toISOString() };
  for (const source of sources) if (source.status === "unverified") source.override = override;
  await writeJson(sourcesPath, sources);
  const sourceCheck = state.qa.checks.find((check) => check.id === "sources");
  if (sourceCheck) Object.assign(sourceCheck, { passed: true, detail: "未核验来源已人工放行" });
  state.qa.overrides.push(override);
  state.qa.passed = state.qa.checks.every((check) => check.passed);
  await writeQaReports(state.outputDir, state.qa);
  await writePreviewPlayer(state.outputDir);
  if (state.qa.passed) await createReleasePackage(state.outputDir, state.qa);
  state.status = state.qa.passed ? "ready" : "review_required";
  await saveState(state);
  return state;
}