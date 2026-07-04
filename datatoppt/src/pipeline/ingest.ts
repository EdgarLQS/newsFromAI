import type { NewsItem } from "../types.ts";

type InputFormat = "markdown" | "json";
type RawNews = Omit<NewsItem, "id"> & { id?: string };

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
