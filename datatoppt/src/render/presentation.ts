import fs from "node:fs/promises";
import path from "node:path";
import { Presentation, PresentationFile } from "@oai/artifact-tool";
import type { JobConfig, SlidePlan, SourceRecord } from "../types.ts";

const FONT = "PingFang SC";
const C = { navy: "#0B2559", blue: "#1467C9", cyan: "#0798AD", orange: "#F47A0B", purple: "#6546A6", ink: "#15213A", muted: "#536078", pale: "#F5F8FC", line: "#D9E3F0", white: "#FFFFFF" };
const ACCENTS = [C.blue, C.cyan, C.orange, C.purple];

function shape(slide: any, name: string, geometry: string, x: number, y: number, w: number, h: number, fill: string, line = "none") {
  return slide.shapes.add({ name, geometry, position: { left: x, top: y, width: w, height: h }, fill, line: { style: "solid", fill: line, width: line === "none" ? 0 : 1 } });
}

function text(slide: any, name: string, value: string, x: number, y: number, w: number, h: number, size: number, color = C.ink, bold = false, align = "left") {
  const item = shape(slide, name, "textbox", x, y, w, h, "none");
  item.text = value;
  item.text.style = { typeface: FONT, fontSize: size, color, bold, alignment: align, verticalAlignment: "middle", autoFit: "shrinkText", insets: { left: 0, right: 0, top: 0, bottom: 0 } };
  return item;
}

function addChrome(slide: any, plan: SlidePlan, config: JobConfig) {
  const accent = ACCENTS[(plan.number - 1) % ACCENTS.length];
  text(slide, `section-${plan.number}`, plan.number === 1 ? config.reportDate : "AI 新闻报告", 64, 34, 500, 26, 16, accent, true);
  text(slide, `page-${plan.number}`, String(plan.number).padStart(2, "0"), 1174, 34, 42, 26, 14, C.muted, true, "right");
  shape(slide, `rule-${plan.number}`, "rect", 64, 143, 72, 5, accent);
  text(slide, `footer-${plan.number}`, `${config.audience}｜模板 ${config.templateVersion}`, 64, 682, 850, 20, 13, C.muted);
  text(slide, `date-${plan.number}`, config.reportDate, 1100, 682, 116, 20, 13, C.muted, false, "right");
}

function addCover(slide: any, plan: SlidePlan, config: JobConfig) {
  shape(slide, "cover-band", "rect", 0, 0, 22, 720, C.blue);
  shape(slide, "cover-orbit", "ellipse", 890, 90, 300, 300, "#EAF3FF", "#C7DCF6");
  text(slide, "cover-ai", "AI", 920, 126, 240, 190, 128, C.blue, true, "center");
  text(slide, "cover-title", plan.title, 72, 160, 760, 92, 64, C.navy, true);
  text(slide, "cover-claim", plan.claim, 76, 282, 790, 92, 38, C.navy, true);
  text(slide, "cover-meta", plan.visibleText.join(" · "), 76, 405, 760, 40, 24, C.muted);
  text(slide, "cover-summary", "固定品牌模板 · 可编辑 PPT · 字幕与页面时间轴同步", 76, 500, 850, 42, 22, C.ink);
}

function addBody(slide: any, plan: SlidePlan) {
  const accent = ACCENTS[(plan.number - 1) % ACCENTS.length];
  text(slide, `title-${plan.number}`, plan.title, 64, 68, 1110, 64, 48, C.navy, true);
  text(slide, `claim-${plan.number}`, plan.claim, 64, 176, 1100, 54, 30, accent, true);
  const items = plan.visibleText.length ? plan.visibleText : [plan.claim];
  const count = Math.min(6, items.length);
  const columns = count <= 2 ? count : count === 4 ? 2 : 3;
  const rows = Math.ceil(count / columns);
  const gapX = 26;
  const gapY = 22;
  const width = (1152 - (columns - 1) * gapX) / columns;
  const cardHeight = (350 - (rows - 1) * gapY) / rows;
  items.slice(0, 6).forEach((item, index) => {
    const col = index % columns;
    const row = Math.floor(index / columns);
    const x = 64 + col * (width + gapX);
    const y = 262 + row * (cardHeight + gapY);
    shape(slide, `card-${plan.number}-${index}`, "roundRect", x, y, width, cardHeight, C.white, C.line);
    shape(slide, `dot-${plan.number}-${index}`, "ellipse", x + 26, y + 28, 18, 18, accent);
    const size = count <= 2 ? 30 : rows === 1 ? 25 : 22;
    text(slide, `item-${plan.number}-${index}`, item, x + 62, y + 22, width - 92, cardHeight - 44, size, C.ink, true);
  });
}

function addSources(slide: any, plan: SlidePlan, sources: SourceRecord[]) {
  const own = sources.filter((source) => plan.newsIds.includes(source.newsId));
  if (!own.length) return;
  const item = shape(slide, `sources-${plan.number}`, "textbox", 64, 646, 1080, 22, "none");
  const runs: any[] = [{ run: "来源｜", textStyle: { color: C.muted } }];
  own.forEach((source, index) => runs.push({
    run: `${index ? "；" : ""}${source.source}`,
    textStyle: { color: C.muted, underline: "sng" },
    link: { uri: source.url, isExternal: true },
  }));
  item.text.set([runs]);
  item.text.style = { typeface: FONT, fontSize: 13, color: C.muted, verticalAlignment: "middle", autoFit: "shrinkText", insets: { left: 0, right: 0, top: 0, bottom: 0 } };
}

function addSlide(presentation: any, plan: SlidePlan, config: JobConfig, sources: SourceRecord[]) {
  const slide = presentation.slides.add();
  slide.background.fill = C.pale;
  addChrome(slide, plan, config);
  if (plan.number === 1) addCover(slide, plan, config); else addBody(slide, plan);
  addSources(slide, plan, sources);
  slide.speakerNotes.textFrame.setText(plan.narration.join("\n"));
  slide.speakerNotes.setVisible(true);
  return slide;
}

async function writeBlob(filePath: string, blob: Blob) {
  await fs.writeFile(filePath, new Uint8Array(await blob.arrayBuffer()));
}

export async function renderPresentation(slides: SlidePlan[], config: JobConfig, outputDir: string, sources: SourceRecord[] = []) {
  await fs.mkdir(outputDir, { recursive: true });
  const previewDir = path.join(outputDir, "slides");
  await fs.mkdir(previewDir, { recursive: true });
  const presentation = Presentation.create({ slideSize: { width: 1280, height: 720 } });
  for (const plan of slides) addSlide(presentation, plan, config, sources);
  const previewPaths: string[] = [];
  for (const [index, slide] of presentation.slides.items.entries()) {
    const previewPath = path.join(previewDir, `slide-${String(index + 1).padStart(2, "0")}.png`);
    await writeBlob(previewPath, await presentation.export({ slide, format: "png", scale: 1 }));
    previewPaths.push(previewPath);
  }
  const pptxPath = path.join(outputDir, "report.pptx");
  const pptx = await PresentationFile.exportPptx(presentation);
  await pptx.save(pptxPath);
  return { pptxPath, previewPaths };
}
