export interface SourceCue {
  index: number;
  text: string;
  startMs: number;
  endMs: number;
  slideNumber: number;
}

export interface SourceSlideTiming { number: number; startMs: number; endMs: number }
export interface SourceTimeline { durationMs: number; cues: SourceCue[]; slides: SourceSlideTiming[] }

export type CheckStatus = "passed" | "missing" | "invalid" | "warning";
export interface InspectionCheck { id: string; label: string; status: CheckStatus; detail: string }
export interface SlideAsset { number: number; path: string; width: number; height: number }
export interface InspectionReport {
  sourceDir: string;
  passed: boolean;
  checks: InspectionCheck[];
  timeline?: SourceTimeline;
  slides: SlideAsset[];
}

export interface AudioSegment {
  slideNumber: number;
  text: string;
  path: string;
  durationMs: number;
}

export type JobStatus = "queued" | "synthesizing" | "retiming" | "rendering" | "validating" | "ready" | "failed";
export interface JobState {
  id: string;
  sourceDir: string;
  jobDir: string;
  outputDir: string;
  status: JobStatus;
  createdAt: string;
  updatedAt: string;
  error?: string;
  artifacts: Record<string, boolean>;
}

export interface QaReport {
  passed: boolean;
  generatedAt: string;
  checks: Array<{ id: string; passed: boolean; detail: string }>;
}
