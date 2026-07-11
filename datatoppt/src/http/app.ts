import fs from "node:fs/promises";
import path from "node:path";
import { createServer as createHttpServer, type IncomingMessage, type ServerResponse } from "node:http";
import { fileURLToPath } from "node:url";
import { approveJob, readJob, retryJob, runJob, runJobFromProject, runJobFromProjectData } from "../jobs/service.ts";
import { listTemplates } from "../render/templates.ts";

interface AppOptions { jobsRoot?: string; publicDir?: string }
const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");

function sendJson(response: ServerResponse, status: number, value: unknown) {
  response.writeHead(status, { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" });
  response.end(JSON.stringify(value));
}

async function readJson(request: IncomingMessage): Promise<any> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of request) {
    const buffer = Buffer.from(chunk);
    size += buffer.length;
    if (size > 2_000_000) throw new Error("请求内容超过 2MB");
    chunks.push(buffer);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

function contentType(filePath: string): string {
  const ext = path.extname(filePath).toLowerCase();
  return ({ ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json", ".srt": "text/plain; charset=utf-8", ".png": "image/png", ".pdf": "application/pdf", ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", ".zip": "application/zip" } as Record<string, string>)[ext] ?? "application/octet-stream";
}

async function sendFile(response: ServerResponse, filePath: string, download = false) {
  const data = await fs.readFile(filePath);
  const headers: Record<string, string> = { "content-type": contentType(filePath) };
  if (download) headers["content-disposition"] = `attachment; filename="${path.basename(filePath)}"`;
  response.writeHead(200, headers);
  response.end(data);
}

function safeOutputPath(outputDir: string, relativePath: string): string {
  const resolved = path.resolve(outputDir, relativePath);
  if (!resolved.startsWith(`${path.resolve(outputDir)}${path.sep}`)) throw new Error("非法文件路径");
  return resolved;
}

async function apiRoute(request: IncomingMessage, response: ServerResponse, url: URL, jobsRoot: string): Promise<boolean> {
  if (url.pathname === "/api/health") { sendJson(response, 200, { ok: true }); return true; }
  if (url.pathname === "/api/templates" && request.method === "GET") {
    sendJson(response, 200, { templates: listTemplates() });
    return true;
  }
  if (url.pathname === "/api/jobs" && request.method === "POST") {
    const state = await runJob(await readJson(request), { jobsRoot });
    sendJson(response, 200, state);
    return true;
  }
  if (url.pathname === "/api/jobs/project" && request.method === "POST") {
    const body = await readJson(request);
    const state = await runJobFromProject(body.projectPath, body.config, { jobsRoot });
    sendJson(response, 200, state);
    return true;
  }
  if (url.pathname === "/api/jobs/project-upload" && request.method === "POST") {
    const body = await readJson(request);
    const state = await runJobFromProjectData(body.sources, body.contexts ?? null, body.config, { jobsRoot });
    sendJson(response, 200, state);
    return true;
  }
  const match = url.pathname.match(/^\/api\/jobs\/([^/]+)(?:\/(.*))?$/);
  if (!match) return false;
  const [, id, tail = ""] = match;
  if (!tail && request.method === "GET") { sendJson(response, 200, await readJob(jobsRoot, id)); return true; }
  if (tail === "approve" && request.method === "POST") {
    const body = await readJson(request);
    sendJson(response, 200, await approveJob(jobsRoot, id, body.operator ?? "", body.reason ?? ""));
    return true;
  }
  if (tail === "retry" && request.method === "POST") {
    sendJson(response, 200, await retryJob(jobsRoot, id));
    return true;
  }
  const state = await readJob(jobsRoot, id);
  if (tail === "previews") {
    const names = (await fs.readdir(path.join(state.outputDir, "slides"))).filter((name) => name.endsWith(".png")).sort();
    sendJson(response, 200, names);
    return true;
  }
  if (tail.startsWith("files/")) {
    const relativePath = decodeURIComponent(tail.slice(6));
    await sendFile(response, safeOutputPath(state.outputDir, relativePath), relativePath !== "player.html");
    return true;
  }
  return false;
}

async function staticRoute(response: ServerResponse, url: URL, publicDir: string) {
  const name = url.pathname === "/" ? "index.html" : url.pathname.slice(1);
  const target = path.resolve(publicDir, name);
  if (!target.startsWith(`${path.resolve(publicDir)}${path.sep}`)) throw new Error("非法静态文件路径");
  await sendFile(response, target);
}

export function createServer(options: AppOptions = {}) {
  const jobsRoot = options.jobsRoot ?? path.join(ROOT, "data/jobs");
  const publicDir = options.publicDir ?? path.join(ROOT, "public");
  return createHttpServer(async (request, response) => {
    try {
      const url = new URL(request.url ?? "/", "http://127.0.0.1");
      if (await apiRoute(request, response, url, jobsRoot)) return;
      await staticRoute(response, url, publicDir);
    } catch (error: any) {
      const status = error?.code === "ENOENT" ? 404 : 400;
      sendJson(response, status, { error: error instanceof Error ? error.message : String(error) });
    }
  });
}
