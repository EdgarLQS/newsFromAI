import { execFile } from "node:child_process";
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { promisify } from "node:util";
import type { SourceTimeline } from "../src/types.ts";

const execFileAsync = promisify(execFile);

export interface FixtureOptions {
  missingSlides?: number[];
  cueSlideNumber?: number;
  slideCount?: number;
}

export const sampleTimeline: SourceTimeline = {
  durationMs: 7000,
  slides: [
    { number: 1, startMs: 0, endMs: 4000 },
    { number: 2, startMs: 4000, endMs: 7000 },
  ],
  cues: [
    { index: 1, text: "第一页开场。", startMs: 0, endMs: 1800, slideNumber: 1 },
    { index: 2, text: "第一页继续说明。", startMs: 1800, endMs: 4000, slideNumber: 1 },
    { index: 3, text: "第二页总结。", startMs: 4000, endMs: 7000, slideNumber: 2 },
  ],
};

export async function makeSourceFixture(root: string, options: FixtureOptions = {}): Promise<string> {
  const sourceDir = path.join(root, `source-${crypto.randomUUID()}`);
  const slidesDir = path.join(sourceDir, "slides");
  await mkdir(slidesDir, { recursive: true });

  const timeline: SourceTimeline = JSON.parse(JSON.stringify(sampleTimeline));
  if (typeof options.slideCount === "number") {
    timeline.slides = Array.from({ length: options.slideCount }, (_, index) => ({
      number: index + 1,
      startMs: index * 1000,
      endMs: (index + 1) * 1000,
    }));
    timeline.durationMs = options.slideCount * 1000;
  }
  if (options.cueSlideNumber) {
    timeline.cues[timeline.cues.length - 1].slideNumber = options.cueSlideNumber;
  }

  await writeFile(path.join(sourceDir, "timeline.json"), `${JSON.stringify(timeline, null, 2)}\n`, "utf8");

  const missing = new Set(options.missingSlides ?? []);
  for (const slide of timeline.slides) {
    if (missing.has(slide.number)) continue;
    const color = slide.number % 2 === 0 ? "blue" : "red";
    const slidePath = path.join(slidesDir, `slide-${String(slide.number).padStart(2, "0")}.png`);
    await execFileAsync(process.env.FFMPEG ?? "ffmpeg", [
      "-y",
      "-f", "lavfi",
      "-i", `color=c=${color}:s=320x180`,
      "-frames:v", "1",
      slidePath,
    ]);
  }

  return sourceDir;
}

export function fakeProbeRunner(media: Record<string, { durationMs?: number; width?: number; height?: number; videoCodec?: string; audioCodec?: string; subtitleStreams?: number }> = {}) {
  return async (_command: string, args: string[]) => {
    const filePath = args.at(-1) ?? "";
    const probe = media[filePath] ?? media.default ?? {};
    const streams: Array<Record<string, unknown>> = [];
    if (probe.width || probe.height || probe.videoCodec) {
      streams.push({
        codec_type: "video",
        codec_name: probe.videoCodec ?? "h264",
        width: probe.width ?? 320,
        height: probe.height ?? 180,
      });
    }
    if (probe.audioCodec) {
      streams.push({ codec_type: "audio", codec_name: probe.audioCodec });
    }
    for (let index = 0; index < (probe.subtitleStreams ?? 0); index += 1) {
      streams.push({ codec_type: "subtitle", codec_name: "subrip" });
    }
    return {
      stdout: JSON.stringify({
        streams,
        format: { duration: String((probe.durationMs ?? 1000) / 1000) },
      }),
      stderr: "",
    };
  };
}
