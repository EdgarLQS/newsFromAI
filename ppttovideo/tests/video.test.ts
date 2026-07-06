import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { mkdtemp, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { promisify } from "node:util";
import { probeMedia, requireCommand } from "../src/media/commands.ts";
import { composeVideo, measureAudioSegments, validateOutputs } from "../src/media/video.ts";
import { retimeTimeline } from "../src/timeline/retime.ts";
import type { AudioSegment, SlideAsset } from "../src/types.ts";
import { fakeProbeRunner, makeSourceFixture, sampleTimeline } from "./helpers.ts";

const execFileAsync = promisify(execFile);

test("测量每页 MP3 并校验时长", async () => {
  const inputs = [
    { slideNumber: 1, text: "a", path: "/tmp/slide-001.mp3" },
    { slideNumber: 2, text: "b", path: "/tmp/slide-002.mp3" },
  ];
  const calls: string[] = [];
  const runner = async (command: string, args: string[]) => {
    calls.push(`${command} ${args.at(-1)}`);
    return fakeProbeRunner({
      "/tmp/slide-001.mp3": { durationMs: 1200, audioCodec: "mp3" },
      "/tmp/slide-002.mp3": { durationMs: 1800, audioCodec: "mp3" },
    })(command, args);
  };
  const segments = await measureAudioSegments(inputs, runner);
  assert.deepEqual(segments.map((segment) => segment.durationMs), [1200, 1800]);
  assert.equal(calls.length, 2);
});

test("composeVideo 使用淡入淡出、AAC、H.264、30fps 且不引用 SRT", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-compose-"));
  const slides: SlideAsset[] = [
    { number: 1, path: path.join(root, "slide-01.png"), width: 320, height: 180 },
    { number: 2, path: path.join(root, "slide-02.png"), width: 320, height: 180 },
  ];
  const audioSegments: AudioSegment[] = [
    { slideNumber: 1, text: "a", path: path.join(root, "slide-001.mp3"), durationMs: 1000 },
    { slideNumber: 2, text: "b", path: path.join(root, "slide-002.mp3"), durationMs: 500 },
  ];
  for (const file of [...slides.map((slide) => slide.path), ...audioSegments.map((audio) => audio.path)]) {
    await writeFile(file, "fixture");
  }
  const calls: Array<{ command: string; args: string[] }> = [];
  const runner = async (command: string, args: string[]) => {
    calls.push({ command, args });
    return { stdout: "", stderr: "" };
  };

  await composeVideo({ slides, audioSegments, workDir: path.join(root, "work"), outputDir: path.join(root, "output"), runner });
  const joined = calls.map((call) => call.args.join(" ")).join("\n");
  assert.match(joined, /fade=t=in/);
  assert.match(joined, /-c:a aac/);
  assert.match(joined, /-c:v libx264/);
  assert.match(joined, /-r 30/);
  assert.match(joined, /yuv420p/);
  assert.doesNotMatch(joined, /\.srt/);
});

test("视频与音频误差超过 250ms 时 QA 失败", async () => {
  const paths = { video: "/tmp/video.mp4", audio: "/tmp/narration.m4a" };
  const timeline = retimeTimeline(sampleTimeline, [
    { slideNumber: 1, durationMs: 3000 },
    { slideNumber: 2, durationMs: 5000 },
  ]);
  const report = await validateOutputs({
    videoPath: paths.video,
    audioPath: paths.audio,
    timeline,
    expectedWidth: 320,
    expectedHeight: 180,
    runner: fakeProbeRunner({
      [paths.video]: { durationMs: 8000, width: 320, height: 180, videoCodec: "h264", audioCodec: "aac" },
      [paths.audio]: { durationMs: 7600, audioCodec: "aac" },
    }),
  });
  assert.equal(report.passed, false);
  assert.match(report.checks.find((check) => check.id === "duration")!.detail, /400ms/);
});

test("MP4 含字幕流或缺少自身 AAC 时 QA 失败", async () => {
  const paths = { video: "/tmp/video-with-subtitles.mp4", audio: "/tmp/narration.m4a" };
  const timeline = retimeTimeline(sampleTimeline, [
    { slideNumber: 1, durationMs: 3000 },
    { slideNumber: 2, durationMs: 5000 },
  ]);
  const report = await validateOutputs({
    videoPath: paths.video,
    audioPath: paths.audio,
    timeline,
    expectedWidth: 320,
    expectedHeight: 180,
    runner: fakeProbeRunner({
      [paths.video]: { durationMs: 8000, width: 320, height: 180, videoCodec: "h264", subtitleStreams: 1 },
      [paths.audio]: { durationMs: 8000, audioCodec: "aac" },
    }),
  });
  assert.equal(report.passed, false);
  assert.equal(report.checks.find((check) => check.id === "subtitle-stream")!.passed, false);
  assert.equal(report.checks.find((check) => check.id === "audio-codec")!.passed, false);
});

test("真实 FFmpeg 集成：生成 H.264/AAC 320x180 视频", async (t) => {
  try {
    await requireCommand(process.env.FFMPEG ?? "ffmpeg");
    await requireCommand(process.env.FFPROBE ?? "ffprobe");
  } catch (error) {
    t.skip(`FFmpeg/FFprobe 不可用：${(error as Error).message}`);
    return;
  }

  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-real-"));
  const sourceDir = await makeSourceFixture(root);
  const audioDir = path.join(root, "audio");
  await execFileAsync("mkdir", ["-p", audioDir]);
  const audioSegments: AudioSegment[] = [];
  for (const slideNumber of [1, 2]) {
    const audioPath = path.join(audioDir, `slide-${String(slideNumber).padStart(3, "0")}.mp3`);
    await execFileAsync(process.env.FFMPEG ?? "ffmpeg", [
      "-y",
      "-f", "lavfi",
      "-i", "anullsrc=r=44100:cl=mono",
      "-t", "1",
      "-q:a", "9",
      "-acodec", "libmp3lame",
      audioPath,
    ]);
    audioSegments.push({ slideNumber, text: `slide ${slideNumber}`, path: audioPath, durationMs: 1000 });
  }
  const slides: SlideAsset[] = [1, 2].map((number) => ({
    number,
    path: path.join(sourceDir, "slides", `slide-${String(number).padStart(2, "0")}.png`),
    width: 320,
    height: 180,
  }));
  const outputs = await composeVideo({ slides, audioSegments, workDir: path.join(root, "work"), outputDir: path.join(root, "output") });
  const media = await probeMedia(outputs.videoPath);
  assert.equal(media.videoCodec, "h264");
  assert.equal(media.audioCodec, "aac");
  assert.equal(media.subtitleStreams, 0);
  assert.equal(media.width, 320);
  assert.equal(media.height, 180);
});
