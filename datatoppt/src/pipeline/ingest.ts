import { readFile } from "node:fs/promises";
import { join } from "node:path";
import type { NewsItem } from "../types.ts";

type InputFormat = "markdown" | "json";
type RawNews = Omit<NewsItem, "id"> & { id?: string };

interface SelectedItem {
  id: string;
  display_title?: string;
  title: string;
  display_summary?: string;
  summary: string;
  source_name: string;
  source_id?: string;
  url: string;
  category?: string;
  tags?: string[];
  authors?: string[];
  content_excerpt?: string;
  external_links?: string[];
  image_candidates?: Array<{ url: string }>;
}

interface NewsContext {
  item_id: string;
  deck_title?: string;
  deck_summary?: string;
  key_points?: string[];
  authors?: string[];
  tags?: string[];
  content_excerpt?: string;
  external_links?: string[];
  image_candidates?: Array<{ url: string }>;
  source_facts?: string[];
  why_it_matters?: string;
  entities?: string[];
  visual_hint?: string;
}

function parseJson(input: string): RawNews[] {
  const value: unknown = JSON.parse(input);
  if (!Array.isArray(value)) throw new Error("JSON 顶层必须是数组");
  return value as RawNews[];
}

function parseMarkdown(input: string): RawNews[] {
  return input.split(/^##\s+/m).slice(1).map((block) => {
    const [titleLine = "", ...lines] = block.trim().split("\n");
    const field = (name: string) => lines.find((line) => line.startsWith(`- ${name}:`))?.split(":").slice(1).join(":").trim();
    const linked = lines.join("\n").match(/^- \[[^\]]+\]\((https?:\/\/[^)]+)\)\s*\(([^)]+)\)/m);
    const summary = lines.find((line) => line.trim().startsWith(">"))?.replace(/^\s*>\s?/, "").trim();
    return {
      title: titleLine.replace(/^📌\s*/, "").trim(),
      url: field("URL") ?? linked?.[1] ?? "",
      source: field("来源") ?? linked?.[2] ?? "",
      summary: summary ?? "",
    };
  });
}

function validateItem(item: RawNews, index: number): void {
  for (const field of ["title", "url", "source", "summary"] as const) {
    if (typeof item[field] !== "string" || !item[field].trim()) throw new Error(`第 ${index + 1} 条缺少 ${field}`);
  }
  const url = new URL(item.url);
  if (!["http:", "https:"].includes(url.protocol)) throw new Error(`第 ${index + 1} 条 url 仅支持 HTTP/HTTPS`);
}

export function parseNewsInput(input: string, format: InputFormat): NewsItem[] {
  const raw = format === "json" ? parseJson(input) : parseMarkdown(input);
  raw.forEach(validateItem);
  const urls = raw.map((item) => item.url);
  if (new Set(urls).size !== urls.length) throw new Error("存在重复 URL");
  return raw.map((item, index) => ({ ...item, id: `news-${index + 1}` }));
}

export async function parseProjectDir(projectPath: string): Promise<NewsItem[]> {
  const selectedRaw = await readFile(join(projectPath, "sources", "selected.json"), "utf-8");
  const selected: SelectedItem[] = JSON.parse(selectedRaw);

  let contexts: NewsContext[] = [];
  try {
    const contextRaw = await readFile(join(projectPath, "analysis", "news_context.json"), "utf-8");
    contexts = JSON.parse(contextRaw);
  } catch {
    // news_context.json is optional — proceed without enrichment
  }

  return mergeProjectData(selected, contexts);
}

export function parseProjectData(sources: SelectedItem[], contexts: NewsContext[] | null): NewsItem[] {
  return mergeProjectData(sources, contexts ?? []);
}

function mergeProjectData(selected: SelectedItem[], contexts: NewsContext[]): NewsItem[] {
  const contextByItemId = new Map(contexts.map((ctx) => [ctx.item_id, ctx]));

  return selected.map((item, index) => {
    const ctx = contextByItemId.get(item.id);
    const enrichment = ctx ?? {};

    return {
      id: `news-${index + 1}`,
      title: item.display_title ?? item.title,
      summary: item.display_summary ?? item.summary,
      source: item.source_name,
      url: item.url,
      // enrichment: prefer news_context.json, fall back to selected.json's own fields
      contentExcerpt: enrichment.content_excerpt ?? item.content_excerpt ?? undefined,
      imageCandidates: (enrichment.image_candidates ?? item.image_candidates ?? []).map((img: any) => typeof img === "string" ? img : img.url),
      authors: enrichment.authors ?? item.authors ?? undefined,
      tags: enrichment.tags ?? item.tags ?? undefined,
    };
  });
}
