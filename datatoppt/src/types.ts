import type { TemplateId } from "./render/templates.ts";

export interface NewsItem {
  id: string;
  title: string;
  url: string;
  source: string;
  summary: string;
  publishedAt?: string;
  author?: string;
  score?: number;
  comments?: number;
  // v0.31: enrichment fields from datacollection
  contentExcerpt?: string;
  imageCandidates?: string[];
  authors?: string[];
  tags?: string[];
}

export interface JobConfig {
  reportDate: string;
  durationSeconds: number;
  audience: string;
  language: "zh-CN";
  deckTitle: string;
  templateVersion: TemplateId;
}

export interface SlidePlan {
  number: number;
  title: string;
  claim: string;
  newsIds: string[];
  visibleText: string[];
  narration: string[];
  // v0.31: enrichment fields from datacollection
  authorsByItem?: Record<string, string[]>;
  tagsByItem?: Record<string, string[]>;
  imagesByItem?: Record<string, string[]>;
}

export interface SubtitleCue {
  index: number;
  text: string;
  startMs: number;
  endMs: number;
  slideNumber: number;
}

export interface SlideTiming { number: number; startMs: number; endMs: number }
export interface Timeline { durationMs: number; cues: SubtitleCue[]; slides: SlideTiming[] }

export interface SourceOverride { operator: string; reason: string; at: string }
export interface SourceRecord {
  newsId: string;
  title: string;
  url: string;
  source: string;
  status: "verified" | "unverified";
  checkedAt: string;
  httpStatus?: number;
  publishedAt?: string;
  score?: number;
  comments?: number;
  override?: SourceOverride;
}

export interface QaCheck { id: string; label: string; passed: boolean; detail: string }
export interface QAReport {
  generatedAt: string;
  passed: boolean;
  checks: QaCheck[];
  overrides: SourceOverride[];
}

export interface JobState {
  id: string;
  status: "running" | "review_required" | "ready" | "failed";
  createdAt: string;
  updatedAt: string;
  jobDir: string;
  outputDir: string;
  stages: Array<{ id: string; status: "pending" | "running" | "completed" | "failed"; detail?: string }>;
  qa: QAReport;
  error?: string;
  // v0.31: project directory for project-based jobs
  projectPath?: string;
}
