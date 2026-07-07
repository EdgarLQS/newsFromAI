import { access, mkdir, readFile, rename, writeFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { inspectSource } from "../inspection/service.ts";
import { composeVideo, measureAudioSegments, validateOutputs } from "../media/video.ts";
import { renderSrt, retimeTimeline } from "../timeline/retime.ts";
import { narrationBySlide, synthesizeSlides, type TtsOptions } from "../tts/client.ts";
import type { AudioSegment, InspectionReport, JobState, QaReport, SourceTimeline } from "../types.ts";

const ARTIFACTS = ["video.mp4", "subtitles.srt", "narration.m4a", "timeline.json", "qa-report.json"] as const;
const DEFAULT_JOBS_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../data/jobs");
const TTS_API_KEY_ENV = "NEWS_FROM_AI_TTS_API_KEY";
type ArtifactName = typeof ARTIFACTS[number];

export interface JobDependencies {
  inspectSource: (sourceDir: string) => Promise<InspectionReport>;
  synthesizeSlides: (timeline: SourceTimeline, audioDir: string, options: TtsOptions) => Promise<string[]>;
  narrationBySlide: (timeline: SourceTimeline) => Array<{ slideNumber: number; text: string }>;
  measureAudioSegments: (inputs: Array<{ slideNumber: number; text: string; path: string }>) => Promise<AudioSegment[]>;
  retimeTimeline: (source: SourceTimeline, durations: Array<{ slideNumber: number; durationMs: number }>) => SourceTimeline;
  renderSrt: (cues: SourceTimeline["cues"]) => string;
  composeVideo: (args: { slides: InspectionReport["slides"]; audioSegments: AudioSegment[]; workDir: string; outputDir: string }) => Promise<{ videoPath: string; audioPath: string }>;
  validateOutputs: (args: { videoPath: string; audioPath: string; timeline: SourceTimeline; expectedWidth: number; expectedHeight: number }) => Promise<QaReport>;
}

export class JobService {
  private jobsRoot: string;
  private dependencies: JobDependencies;
  private running = new Map<string, Promise<void>>();

  constructor(options: { jobsRoot?: string; dependencies?: Partial<JobDependencies> } = {}) {
    this.jobsRoot = path.resolve(options.jobsRoot ?? DEFAULT_JOBS_ROOT);
    this.dependencies = {
      inspectSource,
      synthesizeSlides,
      narrationBySlide,
      measureAudioSegments,
      retimeTimeline,
      renderSrt,
      composeVideo,
      validateOutputs,
      ...options.dependencies,
    };
  }

  async inspect(sourceDir: string): Promise<InspectionReport> {
    return this.dependencies.inspectSource(sourceDir);
  }

  async createJob(sourceDir: string): Promise<JobState> {
    const report = await this.inspect(sourceDir);
    if (!report.passed || !report.timeline) {
      throw new Error(`素材检查未通过：${summarizeFailedChecks(report)}`);
    }
    const ttsApiKey = readRequiredTtsApiKey();

    await mkdir(this.jobsRoot, { recursive: true });
    const id = crypto.randomUUID();
    const jobDir = path.join(this.jobsRoot, id);
    const outputDir = path.join(jobDir, "output");
    await mkdir(path.join(jobDir, "audio"), { recursive: true });
    await mkdir(path.join(jobDir, "work"), { recursive: true });
    await mkdir(outputDir, { recursive: true });

    const now = new Date().toISOString();
    const state: JobState = {
      id,
      sourceDir,
      jobDir,
      outputDir,
      status: "queued",
      createdAt: now,
      updatedAt: now,
      artifacts: Object.fromEntries(ARTIFACTS.map((name) => [name, false])),
    };
    await this.writeState(state);
    const promise = this.runJob(state, report, ttsApiKey).finally(() => this.running.delete(id));
    this.running.set(id, promise);
    return state;
  }

  async readJob(id: string): Promise<JobState> {
    return JSON.parse(await readFile(path.join(this.jobsRoot, id, "job.json"), "utf8")) as JobState;
  }

  async waitForJob(id: string): Promise<void> {
    const promise = this.running.get(id);
    if (promise) await promise;
  }

  async resolveArtifact(id: string, name: string): Promise<string> {
    if (!ARTIFACTS.includes(name as ArtifactName) || name.includes("/") || name.includes("\\")) {
      throw new Error("不允许下载该文件。");
    }
    const state = await this.readJob(id);
    const filePath = path.join(state.outputDir, name);
    await access(filePath);
    return filePath;
  }

  private async runJob(initialState: JobState, report: InspectionReport, ttsApiKey: string): Promise<void> {
    let state = initialState;
    let stage: JobState["status"] = "queued";
    try {
      const timeline = report.timeline!;
      const audioDir = path.join(state.jobDir, "audio");
      const workDir = path.join(state.jobDir, "work");

      stage = "synthesizing";
      state = await this.updateState(state, { status: stage });
      const audioPaths = await this.dependencies.synthesizeSlides(timeline, audioDir, {
        apiKey: ttsApiKey,
        baseUrl: process.env.PPT_TO_VIDEO_TTS_BASE_URL,
        model: process.env.PPT_TO_VIDEO_TTS_MODEL,
        voice: process.env.PPT_TO_VIDEO_TTS_VOICE,
      });
      const narrations = this.dependencies.narrationBySlide(timeline);
      if (audioPaths.length !== narrations.length || audioPaths.some((item) => typeof item !== "string" || item.length === 0)) {
        throw new Error(`TTS 产物数量异常：期望 ${narrations.length} 个，实际 ${audioPaths.length} 个。请重试。`);
      }
      const audioInputs = narrations.map((item, index) => ({ ...item, path: audioPaths[index] }));
      const audioSegments = await this.dependencies.measureAudioSegments(audioInputs);

      stage = "retiming";
      state = await this.updateState(state, { status: stage });
      const retimed = this.dependencies.retimeTimeline(timeline, audioSegments.map((segment) => ({
        slideNumber: segment.slideNumber,
        durationMs: segment.durationMs,
      })));
      await writeFile(path.join(state.outputDir, "timeline.json"), `${JSON.stringify(retimed, null, 2)}\n`, "utf8");
      await writeFile(path.join(state.outputDir, "subtitles.srt"), this.dependencies.renderSrt(retimed.cues), "utf8");
      state = await this.refreshArtifacts(state);

      stage = "rendering";
      state = await this.updateState(state, { status: stage });
      const outputs = await this.dependencies.composeVideo({
        slides: report.slides,
        audioSegments,
        workDir,
        outputDir: state.outputDir,
      });
      state = await this.refreshArtifacts(state);

      stage = "validating";
      state = await this.updateState(state, { status: stage });
      const firstSlide = report.slides[0];
      if (!firstSlide) throw new Error("素材检查通过但没有可用页面图片。请重新检查源目录。");
      const qa = await this.dependencies.validateOutputs({
        videoPath: outputs.videoPath,
        audioPath: outputs.audioPath,
        timeline: retimed,
        expectedWidth: firstSlide.width,
        expectedHeight: firstSlide.height,
      });
      await writeFile(path.join(state.outputDir, "qa-report.json"), `${JSON.stringify(qa, null, 2)}\n`, "utf8");
      state = await this.refreshArtifacts(state);
      if (!qa.passed) {
        throw new Error(`QA 校验未通过：${qa.checks.filter((item) => !item.passed).map((item) => item.detail).join("；")}`);
      }
      await this.updateState(state, { status: "ready" });
    } catch (error) {
      await this.updateState(state, {
        status: "failed",
        error: `${stage}: ${(error as Error).message}。请修复后重试。`,
      });
    }
  }

  private async refreshArtifacts(state: JobState): Promise<JobState> {
    const artifacts: Record<string, boolean> = {};
    for (const name of ARTIFACTS) {
      try {
        await access(path.join(state.outputDir, name));
        artifacts[name] = true;
      } catch {
        artifacts[name] = false;
      }
    }
    return this.updateState(state, { artifacts });
  }

  private async updateState(state: JobState, patch: Partial<JobState>): Promise<JobState> {
    const next = { ...state, ...patch, updatedAt: new Date().toISOString() };
    await this.writeState(next);
    return next;
  }

  private async writeState(state: JobState): Promise<void> {
    const statePath = path.join(state.jobDir, "job.json");
    const tmpPath = `${statePath}.tmp`;
    await writeFile(tmpPath, `${JSON.stringify(state, null, 2)}\n`, "utf8");
    await rename(tmpPath, statePath);
  }
}

function readRequiredTtsApiKey(): string {
  const apiKey = process.env[TTS_API_KEY_ENV]?.trim();
  if (!apiKey) {
    throw new Error(`缺少 ${TTS_API_KEY_ENV}。语音由 ppttovideo 在生成任务中创建，请设置该环境变量后重启服务，再重新创建任务。`);
  }
  return apiKey;
}

function summarizeFailedChecks(report: InspectionReport): string {
  return report.checks
    .filter((item) => item.status === "missing" || item.status === "invalid")
    .map((item) => `${item.label}: ${item.detail}`)
    .join("；") || "未知错误";
}
