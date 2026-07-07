import assert from "node:assert/strict";
import { mkdir, mkdtemp, readdir, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { JobService } from "../src/jobs/service.ts";
import type { InspectionReport, QaReport } from "../src/types.ts";
import { sampleTimeline } from "./helpers.ts";

const originalKey = process.env.NEWS_FROM_AI_TTS_API_KEY;

test.beforeEach(() => {
  process.env.NEWS_FROM_AI_TTS_API_KEY = "test-key";
});

test.after(() => {
  if (originalKey === undefined) delete process.env.NEWS_FROM_AI_TTS_API_KEY;
  else process.env.NEWS_FROM_AI_TTS_API_KEY = originalKey;
});

function passedReport(sourceDir: string): InspectionReport {
  return {
    sourceDir,
    passed: true,
    checks: [],
    timeline: sampleTimeline,
    slides: [
      { number: 1, path: path.join(sourceDir, "slides", "slide-01.png"), width: 320, height: 180 },
      { number: 2, path: path.join(sourceDir, "slides", "slide-02.png"), width: 320, height: 180 },
    ],
  };
}

async function makeService(root: string, overrides = {}) {
  return new JobService({
    jobsRoot: path.join(root, "jobs"),
    dependencies: {
      inspectSource: async (sourceDir) => passedReport(sourceDir),
      synthesizeSlides: async (_timeline, audioDir) => {
        const paths = [path.join(audioDir, "slide-001.mp3"), path.join(audioDir, "slide-002.mp3")];
        for (const file of paths) await writeFile(file, "mp3");
        return paths;
      },
      narrationBySlide: (timeline) => timeline.slides.map((slide) => ({ slideNumber: slide.number, text: `第 ${slide.number} 页` })),
      measureAudioSegments: async (inputs) => inputs.map((input) => ({ ...input, durationMs: input.slideNumber === 1 ? 3000 : 5000 })),
      retimeTimeline: () => ({
        durationMs: 8000,
        slides: [{ number: 1, startMs: 0, endMs: 3000 }, { number: 2, startMs: 3000, endMs: 8000 }],
        cues: [{ index: 1, text: "字幕", startMs: 0, endMs: 8000, slideNumber: 1 }, { index: 2, text: "字幕", startMs: 3000, endMs: 8000, slideNumber: 2 }],
      }),
      renderSrt: () => "1\n00:00:00,000 --> 00:00:08,000\n字幕\n",
      composeVideo: async ({ outputDir }) => {
        const videoPath = path.join(outputDir, "video.mp4");
        const audioPath = path.join(outputDir, "narration.m4a");
        await writeFile(videoPath, "video");
        await writeFile(audioPath, "audio");
        return { videoPath, audioPath };
      },
      validateOutputs: async () => ({ passed: true, generatedAt: new Date().toISOString(), checks: [] }) as QaReport,
      ...overrides,
    },
  });
}

test("创建任务后按阶段生成全部产物", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-job-"));
  const sourceDir = path.join(root, "source");
  await mkdir(sourceDir, { recursive: true });
  const service = await makeService(root);
  const state = await service.createJob(sourceDir);
  assert.equal(state.status, "queued");
  await service.waitForJob(state.id);
  const ready = await service.readJob(state.id);
  assert.equal(ready.status, "ready");
  for (const name of ["video.mp4", "subtitles.srt", "narration.m4a", "timeline.json", "qa-report.json"]) {
    assert.equal(ready.artifacts[name], true);
  }
});

test("创建前重新检查且不为不完整素材建任务", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-job-"));
  const jobsRoot = path.join(root, "jobs");
  await mkdir(jobsRoot, { recursive: true });
  const sourceDir = path.join(root, "source");
  const service = await makeService(root, {
    inspectSource: async () => ({ sourceDir, passed: false, checks: [{ id: "slides", label: "页面图片", status: "missing", detail: "缺少 slide-02.png" }], slides: [] }),
  });
  await assert.rejects(service.createJob(sourceDir), /素材检查未通过/);
  assert.deepEqual(await readdir(jobsRoot), []);
});

test("缺少 TTS Key 时创建任务失败且不进入后台生成", async () => {
  delete process.env.NEWS_FROM_AI_TTS_API_KEY;
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-job-"));
  const sourceDir = path.join(root, "source");
  await mkdir(sourceDir, { recursive: true });
  let synthesizeCalled = false;
  const service = await makeService(root, {
    synthesizeSlides: async () => {
      synthesizeCalled = true;
      return [];
    },
  });
  await assert.rejects(service.createJob(sourceDir), /NEWS_FROM_AI_TTS_API_KEY/);
  assert.equal(synthesizeCalled, false);
});

test("任务使用创建时读取到的 TTS Key", async () => {
  process.env.NEWS_FROM_AI_TTS_API_KEY = "frozen-key";
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-job-"));
  const sourceDir = path.join(root, "source");
  await mkdir(sourceDir, { recursive: true });
  let observedKey = "";
  const service = await makeService(root, {
    synthesizeSlides: async (_timeline, audioDir, options) => {
      observedKey = options.apiKey;
      const paths = [path.join(audioDir, "slide-001.mp3"), path.join(audioDir, "slide-002.mp3")];
      for (const file of paths) await writeFile(file, "mp3");
      return paths;
    },
  });
  const state = await service.createJob(sourceDir);
  process.env.NEWS_FROM_AI_TTS_API_KEY = "changed-key";
  await service.waitForJob(state.id);
  assert.equal(observedKey, "frozen-key");
});

test("失败状态包含阶段、原因和建议", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-job-"));
  const sourceDir = path.join(root, "source");
  await mkdir(sourceDir, { recursive: true });
  const service = await makeService(root, {
    synthesizeSlides: async () => { throw new Error("第 2 页 TTS 失败，请重试"); },
  });
  const state = await service.createJob(sourceDir);
  await service.waitForJob(state.id);
  const failed = await service.readJob(state.id);
  assert.equal(failed.status, "failed");
  assert.match(failed.error!, /synthesizing.*第 2 页.*重试/);
});

test("TTS 产物数量异常时任务失败而不是继续渲染", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-job-"));
  const sourceDir = path.join(root, "source");
  await mkdir(sourceDir, { recursive: true });
  const service = await makeService(root, {
    synthesizeSlides: async (_timeline, audioDir) => {
      const onlyPath = path.join(audioDir, "slide-001.mp3");
      await writeFile(onlyPath, "mp3");
      return [onlyPath];
    },
  });
  const state = await service.createJob(sourceDir);
  await service.waitForJob(state.id);
  const failed = await service.readJob(state.id);
  assert.equal(failed.status, "failed");
  assert.match(failed.error!, /synthesizing.*产物数量异常/);
});
