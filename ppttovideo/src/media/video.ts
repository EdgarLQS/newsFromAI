import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { probeMedia, runCommand, type CommandRunner } from "./commands.ts";
import type { AudioSegment, QaReport, SlideAsset, SourceTimeline } from "../types.ts";

const ALLOWED_DRIFT_MS = 250;

export async function measureAudioSegments(
  inputs: Array<{ slideNumber: number; text: string; path: string }>,
  runner?: CommandRunner,
): Promise<AudioSegment[]> {
  const segments: AudioSegment[] = [];
  for (const input of inputs) {
    const media = await probeMedia(input.path, runner);
    if (!Number.isFinite(media.durationMs) || media.durationMs <= 0) {
      throw new Error(`第 ${input.slideNumber} 页音频时长无效：${input.path}`);
    }
    segments.push({ ...input, durationMs: media.durationMs });
  }
  return segments;
}

export async function composeVideo(args: {
  slides: SlideAsset[];
  audioSegments: AudioSegment[];
  workDir: string;
  outputDir: string;
  runner?: CommandRunner;
}): Promise<{ videoPath: string; audioPath: string }> {
  const runner = args.runner ?? runCommand;
  const ffmpeg = process.env.FFMPEG ?? "ffmpeg";
  await mkdir(args.workDir, { recursive: true });
  await mkdir(args.outputDir, { recursive: true });
  const clipsDir = path.join(args.workDir, "clips");
  await mkdir(clipsDir, { recursive: true });

  const audioBySlide = new Map(args.audioSegments.map((segment) => [segment.slideNumber, segment]));
  const clips: string[] = [];
  for (const slide of [...args.slides].sort((a, b) => a.number - b.number)) {
    const audio = audioBySlide.get(slide.number);
    if (!audio) throw new Error(`缺少第 ${slide.number} 页音频。`);
    const clipPath = path.join(clipsDir, `slide-${String(slide.number).padStart(3, "0")}.mp4`);
    const durationSeconds = (audio.durationMs / 1000).toFixed(3);
    const filter = audio.durationMs >= 600
      ? `fps=30,format=yuv420p,fade=t=in:st=0:d=0.25,fade=t=out:st=${Math.max(0, audio.durationMs / 1000 - 0.25).toFixed(3)}:d=0.25`
      : "fps=30,format=yuv420p";
    await runner(ffmpeg, [
      "-y",
      "-loop", "1",
      "-i", slide.path,
      "-t", durationSeconds,
      "-vf", filter,
      "-r", "30",
      "-an",
      "-c:v", "libx264",
      "-pix_fmt", "yuv420p",
      clipPath,
    ]);
    clips.push(clipPath);
  }

  const videoList = path.join(args.workDir, "video-list.txt");
  await writeFile(videoList, clips.map((clip) => `file '${escapeConcatPath(clip)}'`).join("\n") + "\n", "utf8");
  const slidesVideoPath = path.join(args.workDir, "slides.mp4");
  await runner(ffmpeg, ["-y", "-f", "concat", "-safe", "0", "-i", videoList, "-c", "copy", slidesVideoPath]);

  const audioList = path.join(args.workDir, "audio-list.txt");
  const audioPaths = [...args.audioSegments].sort((a, b) => a.slideNumber - b.slideNumber).map((segment) => segment.path);
  await writeFile(audioList, audioPaths.map((audio) => `file '${escapeConcatPath(audio)}'`).join("\n") + "\n", "utf8");
  const audioPath = path.join(args.outputDir, "narration.m4a");
  await runner(ffmpeg, ["-y", "-f", "concat", "-safe", "0", "-i", audioList, "-c:a", "aac", audioPath]);

  const videoPath = path.join(args.outputDir, "video.mp4");
  await runner(ffmpeg, [
    "-y",
    "-i", slidesVideoPath,
    "-i", audioPath,
    "-map", "0:v:0",
    "-map", "1:a:0",
    "-c:v", "copy",
    "-c:a", "aac",
    "-shortest",
    videoPath,
  ]);

  return { videoPath, audioPath };
}

export async function validateOutputs(args: {
  videoPath: string;
  audioPath: string;
  timeline: SourceTimeline;
  expectedWidth: number;
  expectedHeight: number;
  runner?: CommandRunner;
}): Promise<QaReport> {
  const video = await probeMedia(args.videoPath, args.runner);
  const audio = await probeMedia(args.audioPath, args.runner);
  const checks: QaReport["checks"] = [];
  checks.push({ id: "video-codec", passed: video.videoCodec === "h264", detail: `视频编码：${video.videoCodec ?? "未知"}` });
  checks.push({ id: "audio-codec", passed: video.audioCodec === "aac", detail: `MP4 音频编码：${video.audioCodec ?? "未知"}` });
  checks.push({ id: "narration-codec", passed: audio.audioCodec === "aac", detail: `旁白音频编码：${audio.audioCodec ?? "未知"}` });
  checks.push({ id: "subtitle-stream", passed: video.subtitleStreams === 0, detail: `MP4 字幕流数量：${video.subtitleStreams}` });
  checks.push({ id: "dimensions", passed: video.width === args.expectedWidth && video.height === args.expectedHeight, detail: `视频尺寸：${video.width}x${video.height}，期望 ${args.expectedWidth}x${args.expectedHeight}` });
  const durationDiff = Math.abs(video.durationMs - audio.durationMs);
  checks.push({ id: "duration", passed: durationDiff <= ALLOWED_DRIFT_MS, detail: `视频与音频时长误差 ${durationDiff}ms。` });
  const timelineDiff = Math.abs(args.timeline.durationMs - audio.durationMs);
  checks.push({ id: "timeline", passed: timelineDiff <= ALLOWED_DRIFT_MS, detail: `时间轴与音频结尾误差 ${timelineDiff}ms。` });
  const cueSlides = new Set(args.timeline.cues.map((cue) => cue.slideNumber));
  const missingCueSlides = args.timeline.slides.map((slide) => slide.number).filter((number) => !cueSlides.has(number));
  checks.push({ id: "cues", passed: missingCueSlides.length === 0, detail: missingCueSlides.length === 0 ? "每页至少有一条字幕。" : `缺少字幕页：${missingCueSlides.join(", ")}` });
  return { passed: checks.every((check) => check.passed), generatedAt: new Date().toISOString(), checks };
}

function escapeConcatPath(filePath: string): string {
  return path.resolve(filePath).replace(/'/g, "'\\''");
}
