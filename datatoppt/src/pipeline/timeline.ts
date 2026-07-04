import type { SlidePlan, SubtitleCue, Timeline } from "../types.ts";

function weight(text: string): number {
  const chars = text.replace(/\s/g, "").length;
  const pauses = (text.match(/[，、；：]/g)?.length ?? 0) * 1.2 + (text.match(/[。！？]/g)?.length ?? 0) * 2;
  return Math.max(1, chars + pauses);
}

function formatTime(ms: number): string {
  const hours = Math.floor(ms / 3_600_000);
  const minutes = Math.floor((ms % 3_600_000) / 60_000);
  const seconds = Math.floor((ms % 60_000) / 1000);
  const millis = ms % 1000;
  return `${String(hours).padStart(2, "0")}:${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")},${String(millis).padStart(3, "0")}`;
}

function splitCue(text: string, limit = 28): string[] {
  const chars = Array.from(text);
  const chunks: string[] = [];
  while (chars.length > limit) {
    const window = chars.slice(0, limit);
    let splitAt = -1;
    for (let index = window.length - 1; index >= Math.floor(limit / 2); index -= 1) {
      if (/[，、；：。！？]/.test(window[index])) { splitAt = index + 1; break; }
    }
    const count = splitAt > 0 ? splitAt : limit;
    chunks.push(chars.splice(0, count).join(""));
  }
  if (chars.length) chunks.push(chars.join(""));
  return chunks;
}

export function buildTimeline(slides: SlidePlan[], durationSeconds: number): Timeline {
  const rows = slides.flatMap((slide) => slide.narration.flatMap((text) => splitCue(text).map((part) => ({ text: part, slideNumber: slide.number }))));
  if (!rows.length) throw new Error("讲稿不能为空");
  const durationMs = Math.round(durationSeconds * 1000);
  const totalWeight = rows.reduce((sum, row) => sum + weight(row.text), 0);
  let cursor = 0;
  const cues = rows.map((row, index): SubtitleCue => {
    const endMs = index === rows.length - 1 ? durationMs : Math.round(cursor + durationMs * weight(row.text) / totalWeight);
    const cue = { index: index + 1, text: row.text, startMs: cursor, endMs, slideNumber: row.slideNumber };
    cursor = endMs;
    return cue;
  });
  const slideTimings = slides.map((slide) => {
    const own = cues.filter((cue) => cue.slideNumber === slide.number);
    return { number: slide.number, startMs: own[0].startMs, endMs: own.at(-1)!.endMs };
  });
  return { durationMs, cues, slides: slideTimings };
}

export function renderSrt(cues: SubtitleCue[]): string {
  return cues.map((cue) => `${cue.index}\n${formatTime(cue.startMs)} --> ${formatTime(cue.endMs)}\n${cue.text}\n`).join("\n");
}
