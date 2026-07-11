import fs from "node:fs/promises";
import path from "node:path";
import { Presentation, PresentationFile } from "@oai/artifact-tool";
import type { JobConfig, SlidePlan, SourceRecord } from "../types.ts";
import { resolveTemplateDefinition } from "./templates.ts";

const FONT = "PingFang SC";
const C = { navy: "#0B2559", blue: "#1467C9", cyan: "#0798AD", orange: "#F47A0B", purple: "#6546A6", ink: "#15213A", muted: "#536078", pale: "#F5F8FC", line: "#D9E3F0", white: "#FFFFFF" };

function shape(slide: any, name: string, geometry: string, x: number, y: number, w: number, h: number, fill: string, line = "none") {
  return slide.shapes.add({ name, geometry, position: { left: x, top: y, width: w, height: h }, fill, line: { style: "solid", fill: line, width: line === "none" ? 0 : 1 } });
}

function text(slide: any, name: string, value: string, x: number, y: number, w: number, h: number, size: number, color = C.ink, bold = false, align = "left") {
  const item = shape(slide, name, "textbox", x, y, w, h, "none");
  item.text = value;
  item.text.style = { typeface: FONT, fontSize: size, color, bold, alignment: align, verticalAlignment: "middle", autoFit: "shrinkText", insets: { left: 0, right: 0, top: 0, bottom: 0 } };
  return item;
}

function addChrome(slide: any, plan: SlidePlan, config: JobConfig, templateName: string, footerColor: string, accent: string, muted: string) {
  text(slide, `section-${plan.number}`, plan.number === 1 ? config.reportDate : "AI 新闻报告", 64, 34, 500, 26, 16, accent, true);
  text(slide, `page-${plan.number}`, String(plan.number).padStart(2, "0"), 1174, 34, 42, 26, 14, muted, true, "right");
  shape(slide, `rule-${plan.number}`, "rect", 64, 143, 72, 5, accent);
  text(slide, `footer-${plan.number}`, `${config.audience}｜模板 ${templateName}`, 64, 682, 850, 20, 13, footerColor);
  text(slide, `date-${plan.number}`, config.reportDate, 1100, 682, 116, 20, 13, footerColor, false, "right");
}

function addCoverClassic(slide: any, plan: SlidePlan, config: JobConfig, template: ReturnType<typeof resolveTemplateDefinition>) {
  const { theme } = template;
  shape(slide, "cover-band", "rect", 0, 0, 22, 720, theme.coverBand);
  shape(slide, "cover-orbit", "ellipse", 890, 90, 300, 300, theme.coverPanel, theme.cardLine);
  text(slide, "cover-ai", "AI", 920, 126, 240, 190, 128, theme.coverBand, true, "center");
  text(slide, "cover-title", plan.title, 72, 160, 760, 92, 64, theme.titleColor, true);
  text(slide, "cover-claim", plan.claim, 76, 282, 790, 92, 38, theme.claimColor, true);
  text(slide, "cover-meta", plan.visibleText.join(" · "), 76, 405, 760, 40, 24, theme.chromeMuted);
  text(slide, "cover-summary", "固定品牌模板 · 可编辑 PPT · 字幕与页面时间轴同步", 76, 500, 850, 42, 22, theme.chromeColor);
}

function addCoverSplit(slide: any, plan: SlidePlan, config: JobConfig, template: ReturnType<typeof resolveTemplateDefinition>) {
  const { theme } = template;
  shape(slide, "cover-split-left", "rect", 0, 0, 362, 720, theme.coverBand);
  shape(slide, "cover-split-right", "rect", 362, 0, 918, 720, theme.coverPanel);
  shape(slide, "cover-split-orbit", "ellipse", 844, 76, 240, 240, theme.coverOrbit, "none");
  text(slide, "cover-split-kicker", config.reportDate, 64, 66, 260, 28, 16, theme.coverSecondary, true);
  text(slide, "cover-split-title", plan.title, 64, 138, 262, 180, 58, C.white, true);
  text(slide, "cover-split-claim", plan.claim, 64, 318, 248, 118, 28, theme.coverSecondary, true);
  text(slide, "cover-split-note", plan.visibleText.join(" · "), 64, 476, 248, 54, 18, theme.coverSecondary);
  shape(slide, "cover-split-card-a", "roundRect", 434, 118, 338, 180, theme.cardFill, theme.cardLine);
  shape(slide, "cover-split-card-b", "roundRect", 796, 118, 338, 180, theme.cardFill, theme.cardLine);
  shape(slide, "cover-split-card-c", "roundRect", 434, 332, 700, 164, theme.cardFill, theme.cardLine);
  text(slide, "cover-split-num-a", "01", 464, 150, 122, 52, 40, theme.cardAccent, true);
  text(slide, "cover-split-num-b", "02", 826, 150, 122, 52, 40, theme.cardAccent, true);
  text(slide, "cover-split-num-c", "03", 464, 360, 122, 52, 40, theme.cardAccent, true);
  text(slide, "cover-split-meta", `${config.audience} · ${template.name}`, 464, 404, 560, 52, 22, theme.chromeColor);
  text(slide, "cover-split-summary", "高对比版式更适合强调结论与风险提示。", 464, 458, 560, 34, 18, theme.chromeMuted);
}

function addCoverBanner(slide: any, plan: SlidePlan, config: JobConfig, template: ReturnType<typeof resolveTemplateDefinition>) {
  const { theme } = template;
  shape(slide, "cover-banner-top", "rect", 0, 0, 1280, 126, theme.coverBand);
  shape(slide, "cover-banner-chip", "roundRect", 64, 42, 214, 32, theme.coverSecondary, "none");
  shape(slide, "cover-banner-orbit", "ellipse", 898, 78, 196, 196, theme.coverOrbit, "none");
  text(slide, "cover-banner-title", plan.title, 64, 180, 760, 94, 62, theme.titleColor, true);
  text(slide, "cover-banner-claim", plan.claim, 64, 274, 760, 54, 28, theme.claimColor, true);
  text(slide, "cover-banner-meta", `${config.audience} · ${config.reportDate}`, 64, 336, 560, 28, 18, theme.chromeMuted);
  shape(slide, "cover-banner-card-a", "roundRect", 64, 394, 230, 134, theme.cardFill, theme.cardLine);
  shape(slide, "cover-banner-card-b", "roundRect", 316, 394, 230, 134, theme.cardFill, theme.cardLine);
  shape(slide, "cover-banner-card-c", "roundRect", 568, 394, 230, 134, theme.cardFill, theme.cardLine);
  shape(slide, "cover-banner-card-d", "roundRect", 820, 394, 230, 134, theme.cardFill, theme.cardLine);
  text(slide, "cover-banner-chip-text", template.name, 78, 44, 188, 28, 17, theme.coverBand, true, "center");
  text(slide, "cover-banner-summary", plan.visibleText.join(" · "), 64, 474, 1000, 40, 20, theme.chromeColor);
}

function addCover(slide: any, plan: SlidePlan, config: JobConfig, template: ReturnType<typeof resolveTemplateDefinition>) {
  if (template.theme.coverVariant === "split") {
    addCoverSplit(slide, plan, config, template);
    return;
  }
  if (template.theme.coverVariant === "banner") {
    addCoverBanner(slide, plan, config, template);
    return;
  }
  addCoverClassic(slide, plan, config, template);
}

function addBody(slide: any, plan: SlidePlan, template: ReturnType<typeof resolveTemplateDefinition>) {
  const { theme } = template;
  text(slide, `title-${plan.number}`, plan.title, 64, 68, 1110, 64, 48, theme.titleColor, true);
  text(slide, `claim-${plan.number}`, plan.claim, 64, 176, 1100, 54, 30, theme.claimColor, true);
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
    shape(slide, `card-${plan.number}-${index}`, "roundRect", x, y, width, cardHeight, theme.cardFill, theme.cardLine);
    shape(slide, `dot-${plan.number}-${index}`, "ellipse", x + 26, y + 28, 18, 18, theme.cardAccent);
    const size = count <= 2 ? 30 : rows === 1 ? 25 : 22;
    text(slide, `item-${plan.number}-${index}`, item, x + 62, y + 22, width - 92, cardHeight - 44, size, theme.chromeColor, true);
  });
}

function addSources(slide: any, plan: SlidePlan, sources: SourceRecord[], muted: string) {
  const own = sources.filter((source) => plan.newsIds.includes(source.newsId));
  if (!own.length) return;
  const item = shape(slide, `sources-${plan.number}`, "textbox", 64, 646, 1080, 22, "none");
  const runs: any[] = [{ run: "来源｜", textStyle: { color: muted } }];
  own.forEach((source, index) => runs.push({
    run: `${index ? "；" : ""}${source.source}`,
    textStyle: { color: muted, underline: "sng" },
    link: { uri: source.url, isExternal: true },
  }));
  item.text.set([runs]);
  item.text.style = { typeface: FONT, fontSize: 13, color: muted, verticalAlignment: "middle", autoFit: "shrinkText", insets: { left: 0, right: 0, top: 0, bottom: 0 } };
}

function addSlide(presentation: any, plan: SlidePlan, config: JobConfig, sources: SourceRecord[]) {
  const template = resolveTemplateDefinition(config.templateVersion);
  const { theme } = template;
  const slide = presentation.slides.add();
  slide.background.fill = theme.pageBackground;
  addChrome(slide, plan, config, template.name, theme.footerColor, theme.cardAccent, theme.chromeMuted);
  if (plan.number === 1) addCover(slide, plan, config, template); else addBody(slide, plan, template);
  addSources(slide, plan, sources, theme.chromeMuted);
  // Enrich SpeakerNotes: narration + enrichment data for manual reference
  let notes = plan.narration.join("\n");
  if (plan.imagesByItem) {
    const imgLines = Object.entries(plan.imagesByItem)
      .map(([newsId, urls]) => `[${newsId}] 配图: ${urls.join(", ")}`)
      .join("\n");
    if (imgLines) notes += `\n\n--- 配图候选 ---\n${imgLines}`;
  }
  if (plan.authorsByItem) {
    const authorLines = Object.entries(plan.authorsByItem)
      .map(([newsId, names]) => `[${newsId}] 作者: ${names.join(", ")}`)
      .join("\n");
    if (authorLines) notes += `\n\n--- 作者 ---\n${authorLines}`;
  }
  slide.speakerNotes.textFrame.setText(notes);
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
