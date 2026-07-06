import { access, readdir, readFile, stat } from "node:fs/promises";
import path from "node:path";
import { probeMedia, requireCommand, type CommandRunner } from "../media/commands.ts";
import type { InspectionCheck, InspectionReport, SlideAsset, SourceCue, SourceSlideTiming, SourceTimeline } from "../types.ts";

function check(id: string, label: string, status: InspectionCheck["status"], detail: string): InspectionCheck {
  return { id, label, status, detail };
}

export async function inspectSource(sourceDir: string, runner?: CommandRunner): Promise<InspectionReport> {
  const checks: InspectionCheck[] = [];
  const slides: SlideAsset[] = [];
  let timeline: SourceTimeline | undefined;

  if (!path.isAbsolute(sourceDir)) {
    checks.push(check("sourceDir", "源目录", "invalid", "请输入 datatoppt output 的本机绝对路径。"));
    return finish(sourceDir, checks, slides, timeline);
  }

  try {
    const sourceStat = await stat(sourceDir);
    if (!sourceStat.isDirectory()) throw new Error("不是目录");
    checks.push(check("sourceDir", "源目录", "passed", "源目录可读取。"));
  } catch {
    checks.push(check("sourceDir", "源目录", "missing", `源目录不存在或不可读取：${sourceDir}`));
    return finish(sourceDir, checks, slides, timeline);
  }

  const timelinePath = path.join(sourceDir, "timeline.json");
  try {
    const raw = await readFile(timelinePath, "utf8");
    timeline = JSON.parse(raw) as SourceTimeline;
    const timelineErrors = validateTimeline(timeline);
    if (timelineErrors.length > 0) {
      checks.push(check("timeline", "时间轴", "invalid", timelineErrors.join("；")));
    } else {
      checks.push(check("timeline", "时间轴", "passed", "timeline.json 格式和页码引用有效。"));
    }
  } catch (error) {
    checks.push(check("timeline", "时间轴", "missing", `缺少或无法解析 timeline.json：${timelinePath}。${(error as Error).message}`));
  }

  const slidesDir = path.join(sourceDir, "slides");
  let slidesDirReady = false;
  try {
    const slidesStat = await stat(slidesDir);
    if (!slidesStat.isDirectory()) throw new Error("不是目录");
    await access(slidesDir);
    slidesDirReady = true;
  } catch {
    checks.push(check("slides", "页面图片", "missing", `缺少或无法读取 slides/ 目录：${slidesDir}`));
  }

  if (slidesDirReady && timeline && !checks.some((item) => item.id === "timeline" && item.status === "invalid")) {
    const slideCheck = await inspectSlides(slidesDir, timeline, slides, runner);
    checks.push(slideCheck);
  }

  await pushCommandCheck(checks, "ffmpeg", "FFmpeg", process.env.FFMPEG ?? "ffmpeg", runner);
  await pushCommandCheck(checks, "ffprobe", "FFprobe", process.env.FFPROBE ?? "ffprobe", runner);

  if (process.env.NEWS_FROM_AI_TTS_API_KEY) {
    checks.push(check("api-key", "TTS API Key", "passed", "NEWS_FROM_AI_TTS_API_KEY 已配置。"));
  } else {
    checks.push(check("api-key", "TTS API Key", "missing", "请设置 NEWS_FROM_AI_TTS_API_KEY 后再生成语音。"));
  }

  await pushOptionalFileWarning(checks, sourceDir, "report.pptx", "PPTX 报告");
  await pushOptionalFileWarning(checks, sourceDir, "subtitles.srt", "旧字幕");
  await pushOptionalFileWarning(checks, sourceDir, "qa-report.json", "旧 QA 报告");

  return finish(sourceDir, checks, slides, timeline);
}

function finish(sourceDir: string, checks: InspectionCheck[], slides: SlideAsset[], timeline?: SourceTimeline): InspectionReport {
  return {
    sourceDir,
    passed: checks.every((item) => item.status !== "missing" && item.status !== "invalid"),
    checks,
    timeline,
    slides,
  };
}

function validateTimeline(timeline: SourceTimeline): string[] {
  const errors: string[] = [];
  if (!timeline || typeof timeline !== "object") return ["timeline.json 必须是对象"];
  if (!finiteNonNegative(timeline.durationMs)) errors.push("durationMs 必须是非负有限数值");
  if (!Array.isArray(timeline.cues) || timeline.cues.length === 0) errors.push("cues 不能为空");
  if (!Array.isArray(timeline.slides) || timeline.slides.length === 0) errors.push("slides 不能为空");

  if (Array.isArray(timeline.slides)) {
    const seen = new Set<number>();
    let previousEnd = -1;
    timeline.slides.forEach((slide: SourceSlideTiming, index) => {
      if (slide.number !== index + 1) errors.push(`slides 必须从第 1 页开始连续，发现第 ${slide.number} 页`);
      if (seen.has(slide.number)) errors.push(`第 ${slide.number} 页重复`);
      seen.add(slide.number);
      if (!finiteNonNegative(slide.startMs) || !finiteNonNegative(slide.endMs) || slide.endMs <= slide.startMs) {
        errors.push(`第 ${slide.number} 页时间无效`);
      }
      if (slide.startMs < previousEnd) errors.push(`第 ${slide.number} 页时间不能倒退`);
      previousEnd = slide.endMs;
    });
  }

  if (Array.isArray(timeline.cues)) {
    let previousIndex = 0;
    const slideNumbers = new Set((timeline.slides ?? []).map((slide) => slide.number));
    for (const cue of timeline.cues as SourceCue[]) {
      if (!Number.isInteger(cue.index) || cue.index <= previousIndex) errors.push("cue index 必须严格递增");
      previousIndex = cue.index;
      if (typeof cue.text !== "string" || cue.text.trim() === "") errors.push(`第 ${cue.index} 条字幕文本不能为空`);
      if (!finiteNonNegative(cue.startMs) || !finiteNonNegative(cue.endMs) || cue.endMs <= cue.startMs) errors.push(`第 ${cue.index} 条字幕时间无效`);
      if (!slideNumbers.has(cue.slideNumber)) errors.push(`timeline 引用了不存在的第 ${cue.slideNumber} 页`);
    }
  }

  return [...new Set(errors)];
}

async function inspectSlides(slidesDir: string, timeline: SourceTimeline, slides: SlideAsset[], runner?: CommandRunner): Promise<InspectionCheck> {
  const files = await readdir(slidesDir);
  const expectedNames = new Set(timeline.slides.map((slide) => `slide-${String(slide.number).padStart(2, "0")}.png`));
  const details: string[] = [];
  let width: number | undefined;
  let height: number | undefined;

  for (const expected of expectedNames) {
    if (!files.includes(expected)) details.push(`缺少 ${expected}`);
  }

  const matched = files.filter((file) => /^slide-\d+\.png$/i.test(file));
  const extra = matched.filter((file) => !expectedNames.has(file));
  if (extra.length > 0) details.push(`发现 timeline 未声明的页面图片：${extra.join(", ")}`);

  for (const slide of timeline.slides) {
    const slidePath = path.join(slidesDir, `slide-${String(slide.number).padStart(2, "0")}.png`);
    if (!files.includes(path.basename(slidePath))) continue;
    try {
      const media = await probeMedia(slidePath, runner);
      if (!media.width || !media.height || media.width <= 0 || media.height <= 0) {
        details.push(`第 ${slide.number} 页图片尺寸无效`);
        continue;
      }
      if (width === undefined || height === undefined) {
        width = media.width;
        height = media.height;
      } else if (width !== media.width || height !== media.height) {
        details.push(`第 ${slide.number} 页尺寸 ${media.width}x${media.height} 与首图 ${width}x${height} 不一致`);
      }
      slides.push({ number: slide.number, path: slidePath, width: media.width, height: media.height });
    } catch (error) {
      details.push(`第 ${slide.number} 页无法探测：${(error as Error).message}`);
    }
  }

  if (details.length > 0) return check("slides", "页面图片", "invalid", details.join("；"));
  return check("slides", "页面图片", "passed", `已找到 ${slides.length} 张页面图片，尺寸 ${width}x${height}。`);
}

async function pushCommandCheck(checks: InspectionCheck[], id: string, label: string, command: string, runner?: CommandRunner): Promise<void> {
  try {
    await requireCommand(command, runner);
    checks.push(check(id, label, "passed", `${command} 可用。`));
  } catch (error) {
    checks.push(check(id, label, "missing", `${(error as Error).message}`));
  }
}

async function pushOptionalFileWarning(checks: InspectionCheck[], sourceDir: string, fileName: string, label: string): Promise<void> {
  try {
    await access(path.join(sourceDir, fileName));
    checks.push(check(fileName, label, "passed", `${fileName} 存在。`));
  } catch {
    checks.push(check(fileName, label, "warning", `${fileName} 不存在；这是可选历史产物，不影响生成。`));
  }
}

function finiteNonNegative(value: unknown): boolean {
  return typeof value === "number" && Number.isFinite(value) && value >= 0;
}
