import { lookup } from "node:dns/promises";
import { isIP } from "node:net";
import type { NewsItem, SourceRecord } from "../types.ts";

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;
type ResolveLike = (host: string) => Promise<Array<{ address: string; family: number }>>;

function isPrivateIp(address: string): boolean {
  if (address === "::1" || address.startsWith("fc") || address.startsWith("fd") || address.startsWith("fe80:")) return true;
  const parts = address.split(".").map(Number);
  if (parts.length !== 4) return false;
  return parts[0] === 10 || parts[0] === 127 || (parts[0] === 169 && parts[1] === 254)
    || (parts[0] === 172 && parts[1] >= 16 && parts[1] <= 31) || (parts[0] === 192 && parts[1] === 168);
}

export function assertPublicHttpUrl(value: string): URL {
  const url = new URL(value);
  if (!["http:", "https:"].includes(url.protocol)) throw new Error("仅允许外部 HTTP/HTTPS URL");
  if (url.hostname === "localhost" || (isIP(url.hostname) && isPrivateIp(url.hostname))) throw new Error("禁止访问本地或私网地址");
  return url;
}

async function defaultResolve(host: string): Promise<Array<{ address: string; family: number }>> {
  return lookup(host, { all: true });
}

export async function verifySources(news: NewsItem[], fetcher: FetchLike = fetch, resolver: ResolveLike = defaultResolve): Promise<SourceRecord[]> {
  const records: SourceRecord[] = [];
  for (const item of news) {
    const url = assertPublicHttpUrl(item.url);
    let status: SourceRecord["status"] = "unverified";
    let httpStatus: number | undefined;
    try {
      const addresses = await resolver(url.hostname);
      if (addresses.some((entry) => isPrivateIp(entry.address))) throw new Error("域名解析到私网地址");
      const response = await fetcher(url.href, { method: "HEAD", redirect: "follow", signal: AbortSignal.timeout(8000) });
      httpStatus = response.status;
      status = response.ok ? "verified" : "unverified";
    } catch { status = "unverified"; }
    records.push({
      newsId: item.id, title: item.title, url: item.url, source: item.source, status, httpStatus,
      checkedAt: new Date().toISOString(), publishedAt: item.publishedAt, score: item.score, comments: item.comments,
    });
  }
  return records;
}
