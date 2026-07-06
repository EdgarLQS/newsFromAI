import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { inspectSource } from "../src/inspection/service.ts";
import { fakeProbeRunner, makeSourceFixture } from "./helpers.ts";

const originalKey = process.env.NEWS_FROM_AI_TTS_API_KEY;

test.beforeEach(() => {
  process.env.NEWS_FROM_AI_TTS_API_KEY = "test-key";
});

test.after(() => {
  if (originalKey === undefined) delete process.env.NEWS_FROM_AI_TTS_API_KEY;
  else process.env.NEWS_FROM_AI_TTS_API_KEY = originalKey;
});

test("完整 datatoppt 输出通过检查", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-inspect-"));
  const sourceDir = await makeSourceFixture(root);
  const report = await inspectSource(sourceDir, fakeProbeRunner({ default: { width: 320, height: 180, videoCodec: "png" } }));
  assert.equal(report.passed, true);
  assert.deepEqual(report.slides.map((slide) => slide.number), [1, 2]);
});

test("缺少页面图片时返回可处理建议", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-inspect-"));
  const sourceDir = await makeSourceFixture(root, { missingSlides: [2] });
  const report = await inspectSource(sourceDir, fakeProbeRunner({ default: { width: 320, height: 180, videoCodec: "png" } }));
  assert.equal(report.passed, false);
  assert.match(report.checks.find((check) => check.id === "slides")!.detail, /slide-02\.png/);
});

test("timeline 引用不存在页码时失败", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-inspect-"));
  const sourceDir = await makeSourceFixture(root, { cueSlideNumber: 3 });
  const report = await inspectSource(sourceDir, fakeProbeRunner({ default: { width: 320, height: 180, videoCodec: "png" } }));
  assert.equal(report.passed, false);
  assert.match(report.checks.find((check) => check.id === "timeline")!.detail, /第 3 页/);
});

test("PPTX 和旧 SRT 缺失只产生警告", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-inspect-"));
  const sourceDir = await makeSourceFixture(root);
  const report = await inspectSource(sourceDir, fakeProbeRunner({ default: { width: 320, height: 180, videoCodec: "png" } }));
  assert.equal(report.passed, true);
  assert.ok(report.checks.some((check) => check.status === "warning"));
});

test("slides 目录缺失时仍检查环境依赖", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-inspect-"));
  const sourceDir = await makeSourceFixture(root);
  await rm(path.join(sourceDir, "slides"), { recursive: true, force: true });
  delete process.env.NEWS_FROM_AI_TTS_API_KEY;
  const report = await inspectSource(sourceDir, fakeProbeRunner({ default: { width: 320, height: 180, videoCodec: "png" } }));
  assert.equal(report.passed, false);
  assert.ok(report.checks.some((check) => check.id === "ffmpeg"));
  assert.ok(report.checks.some((check) => check.id === "ffprobe"));
  assert.ok(report.checks.some((check) => check.id === "api-key"));
});

test("缺少 API Key 是阻断项", async () => {
  delete process.env.NEWS_FROM_AI_TTS_API_KEY;
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-inspect-"));
  const sourceDir = await makeSourceFixture(root);
  const report = await inspectSource(sourceDir, fakeProbeRunner({ default: { width: 320, height: 180, videoCodec: "png" } }));
  assert.equal(report.passed, false);
  assert.match(report.checks.find((check) => check.id === "api-key")!.detail, /NEWS_FROM_AI_TTS_API_KEY/);
});
