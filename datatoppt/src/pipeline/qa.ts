import type { QAReport, SourceRecord, SourceOverride, Timeline } from "../types.ts";

interface QaInput {
  sources: SourceRecord[];
  timeline: Timeline;
  expectedNewsIds: string[];
  coveredNewsIds: string[];
  notes: string[];
}

function normalized(text: string): string { return text.replace(/\s/g, ""); }

export function evaluateQa(input: QaInput): QAReport {
  const overrides = input.sources.flatMap((source) => source.override ? [source.override] : []);
  const sourceOk = input.sources.every((source) => source.status === "verified" || source.override);
  const coverageOk = input.expectedNewsIds.every((id) => input.coveredNewsIds.includes(id));
  const cueText = input.timeline.cues.map((cue) => cue.text).join("");
  const notesOk = normalized(input.notes.join("")) === normalized(cueText);
  const timingOk = input.timeline.cues.every((cue, index, all) => cue.endMs > cue.startMs && (!index || cue.startMs >= all[index - 1].endMs))
    && input.timeline.cues.at(-1)?.endMs === input.timeline.durationMs;
  const checks = [
    { id: "sources", label: "来源核验", passed: Boolean(sourceOk), detail: sourceOk ? "全部已核验或人工放行" : "存在未核验来源" },
    { id: "coverage", label: "新闻覆盖", passed: coverageOk, detail: coverageOk ? "全部新闻已映射" : "存在未覆盖新闻" },
    { id: "notes", label: "备注与字幕一致", passed: notesOk, detail: notesOk ? "逐字一致" : "备注与字幕不一致" },
    { id: "timing", label: "字幕时间轴", passed: timingOk, detail: timingOk ? "时间单调且严格闭合" : "时间轴无效" },
  ];
  return { generatedAt: new Date().toISOString(), passed: checks.every((check) => check.passed), checks, overrides };
}

export function canPublish(report: QAReport): boolean { return report.passed; }
