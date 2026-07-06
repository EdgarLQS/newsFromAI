import type { SourceCue, SourceTimeline } from "../types.ts";

export function retimeTimeline(
  source: SourceTimeline,
  durations: Array<{ slideNumber: number; durationMs: number }>,
): SourceTimeline {
  const durationBySlide = validateDurations(source, durations);
  const slides = [];
  const cues: SourceCue[] = [];
  let currentMs = 0;

  for (const slide of source.slides) {
    const durationMs = durationBySlide.get(slide.number)!;
    const startMs = currentMs;
    const endMs = startMs + durationMs;
    slides.push({ number: slide.number, startMs, endMs });

    const pageCues = source.cues
      .filter((cue) => cue.slideNumber === slide.number)
      .sort((a, b) => a.index - b.index);
    if (pageCues.length > 0) {
      const weights = pageCues.map((cue) => cueWeight(cue.text));
      const totalWeight = weights.reduce((sum, weight) => sum + weight, 0);
      let cueStart = startMs;
      let accumulatedWeight = 0;
      for (let index = 0; index < pageCues.length; index += 1) {
        const cue = pageCues[index];
        accumulatedWeight += weights[index];
        const cueEnd = index === pageCues.length - 1
          ? endMs
          : startMs + Math.round((accumulatedWeight / totalWeight) * durationMs);
        cues.push({ ...cue, startMs: cueStart, endMs: cueEnd });
        cueStart = cueEnd;
      }
    }
    currentMs = endMs;
  }

  if (cues.length > 0) cues[cues.length - 1].endMs = currentMs;
  return { durationMs: currentMs, slides, cues };
}

export function renderSrt(cues: SourceCue[]): string {
  return cues
    .map((cue, index) => [
      String(index + 1),
      `${formatSrtTime(cue.startMs)} --> ${formatSrtTime(cue.endMs)}`,
      cue.text,
      "",
    ].join("\n"))
    .join("\n");
}

function validateDurations(source: SourceTimeline, durations: Array<{ slideNumber: number; durationMs: number }>): Map<number, number> {
  const result = new Map<number, number>();
  const sourceSlides = new Set(source.slides.map((slide) => slide.number));
  for (const duration of durations) {
    if (!sourceSlides.has(duration.slideNumber)) throw new Error(`第 ${duration.slideNumber} 页不在源时间轴中。`);
    if (result.has(duration.slideNumber)) throw new Error(`第 ${duration.slideNumber} 页语音时长重复。`);
    if (!Number.isFinite(duration.durationMs) || duration.durationMs <= 0) {
      throw new Error(`第 ${duration.slideNumber} 页语音时长无效，必须是正数。`);
    }
    result.set(duration.slideNumber, Math.round(duration.durationMs));
  }
  for (const slide of source.slides) {
    if (!result.has(slide.number)) throw new Error(`缺少第 ${slide.number} 页语音时长。`);
  }
  return result;
}

function cueWeight(text: string): number {
  const chars = Array.from(text.replace(/\s/g, "")).length;
  const pauses = (text.match(/[，、；：]/g)?.length ?? 0) * 1.2
    + (text.match(/[。！？]/g)?.length ?? 0) * 2;
  return Math.max(1, chars + pauses);
}

function formatSrtTime(ms: number): string {
  const safe = Math.max(0, Math.round(ms));
  const hours = Math.floor(safe / 3_600_000);
  const minutes = Math.floor((safe % 3_600_000) / 60_000);
  const seconds = Math.floor((safe % 60_000) / 1000);
  const millis = safe % 1000;
  return `${pad(hours)}:${pad(minutes)}:${pad(seconds)},${String(millis).padStart(3, "0")}`;
}

function pad(value: number): string {
  return String(value).padStart(2, "0");
}
