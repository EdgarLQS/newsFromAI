import { createReadStream } from "node:fs";
import { stat } from "node:fs/promises";
import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { JobService } from "../jobs/service.ts";
import type { InspectionReport, JobState } from "../types.ts";

const DEFAULT_PUBLIC_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../public");
const MAX_BODY_BYTES = 64 * 1024;

export interface JobServiceLike {
  inspect(sourceDir: string): Promise<InspectionReport>;
  createJob(sourceDir: string): Promise<JobState>;
  readJob(id: string): Promise<JobState>;
  resolveArtifact(id: string, name: string): Promise<string>;
}

export function createApp(options: { jobService?: JobServiceLike; publicDir?: string } = {}): Server {
  const jobService = options.jobService ?? new JobService();
  const publicDir = path.resolve(options.publicDir ?? DEFAULT_PUBLIC_DIR);

  return createServer(async (req, res) => {
    try {
      await route(req, res, jobService, publicDir);
    } catch (error) {
      const status = statusFromError(error);
      sendJson(res, status, {
        error: (error as Error).message,
        suggestion: suggestionForStatus(status),
      });
    }
  });
}

async function route(req: IncomingMessage, res: ServerResponse, jobService: JobServiceLike, publicDir: string): Promise<void> {
  const url = new URL(req.url ?? "/", "http://127.0.0.1");
  const pathname = safeDecodePathname(url.pathname);

  if (req.method === "GET" && pathname === "/api/health") {
    sendJson(res, 200, { ok: true });
    return;
  }

  if (req.method === "POST" && pathname === "/api/inspect") {
    const body = await readJsonBody(req);
    const sourceDir = validateSourceDir(body);
    try {
      sendJson(res, 200, await jobService.inspect(sourceDir));
    } catch (error) {
      sendJson(res, 400, { error: (error as Error).message, suggestion: "请检查 sourceDir 是否为 datatoppt output 的本机绝对路径。" });
    }
    return;
  }

  if (req.method === "POST" && pathname === "/api/jobs") {
    const body = await readJsonBody(req);
    const sourceDir = validateSourceDir(body);
    try {
      sendJson(res, 202, await jobService.createJob(sourceDir));
    } catch (error) {
      sendJson(res, 400, { error: (error as Error).message, suggestion: suggestionForJobCreationError(error) });
    }
    return;
  }

  const jobMatch = pathname.match(/^\/api\/jobs\/([^/]+)$/);
  if (req.method === "GET" && jobMatch) {
    try {
      sendJson(res, 200, await jobService.readJob(jobMatch[1]));
    } catch {
      sendJson(res, 404, { error: "任务不存在。", suggestion: "请确认任务 ID 是否正确。" });
    }
    return;
  }

  const fileMatch = pathname.match(/^\/api\/jobs\/([^/]+)\/files\/([^/]+)$/);
  if (req.method === "GET" && fileMatch) {
    const [, id, name] = fileMatch;
    if (name.includes("..") || name.includes("/") || name.includes("\\")) {
      sendJson(res, 400, { error: "非法文件名。", suggestion: "只能下载任务输出的允许文件。" });
      return;
    }
    try {
      const filePath = await jobService.resolveArtifact(id, name);
      await sendFile(res, filePath, contentTypeFor(name));
    } catch (error) {
      const message = (error as Error).message;
      sendJson(res, message.includes("不允许") ? 400 : 404, { error: message, suggestion: "请等待任务完成，或选择页面上提供的下载链接。" });
    }
    return;
  }

  if (req.method === "GET" || req.method === "HEAD") {
    await serveStatic(req, res, publicDir, pathname);
    return;
  }

  sendJson(res, 404, { error: "接口不存在。", suggestion: "请检查请求路径和方法。" });
}

async function readJsonBody(req: IncomingMessage): Promise<unknown> {
  const chunks: Buffer[] = [];
  let total = 0;
  for await (const chunk of req) {
    const buffer = Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk);
    total += buffer.length;
    if (total > MAX_BODY_BYTES) throw Object.assign(new Error("请求体超过 64KB。"), { statusCode: 400 });
    chunks.push(buffer);
  }
  if (chunks.length === 0) return {};
  try {
    return JSON.parse(Buffer.concat(chunks).toString("utf8"));
  } catch {
    throw Object.assign(new Error("请求体必须是 JSON。"), { statusCode: 400 });
  }
}

function validateSourceDir(body: unknown): string {
  const sourceDir = (body as { sourceDir?: unknown })?.sourceDir;
  if (typeof sourceDir !== "string" || sourceDir.trim() === "") {
    throw Object.assign(new Error("缺少 sourceDir。"), { statusCode: 400 });
  }
  return sourceDir;
}

function safeDecodePathname(pathname: string): string {
  try {
    return decodeURIComponent(pathname);
  } catch {
    throw Object.assign(new Error("URL 路径编码无效。"), { statusCode: 400 });
  }
}

async function serveStatic(req: IncomingMessage, res: ServerResponse, publicDir: string, pathname: string): Promise<void> {
  const relative = pathname === "/" ? "index.html" : pathname.replace(/^\/+/, "");
  const resolved = path.resolve(publicDir, relative);
  if (resolved !== publicDir && !resolved.startsWith(`${publicDir}${path.sep}`)) {
    sendJson(res, 400, { error: "非法静态文件路径。", suggestion: "请从页面入口访问静态资源。" });
    return;
  }
  try {
    const fileStat = await stat(resolved);
    if (!fileStat.isFile()) throw new Error("not file");
    if (req.method === "HEAD") {
      res.writeHead(200, { "content-type": contentTypeFor(resolved), "content-length": fileStat.size });
      res.end();
      return;
    }
    await sendFile(res, resolved, contentTypeFor(resolved));
  } catch {
    sendJson(res, 404, { error: "页面或资源不存在。", suggestion: "请从根路径 / 访问应用。" });
  }
}

async function sendFile(res: ServerResponse, filePath: string, contentType: string): Promise<void> {
  const fileStat = await stat(filePath);
  res.writeHead(200, { "content-type": contentType, "content-length": fileStat.size });
  await new Promise<void>((resolve, reject) => {
    const stream = createReadStream(filePath);
    stream.on("error", reject);
    stream.on("end", resolve);
    stream.pipe(res);
  });
}

function sendJson(res: ServerResponse, status: number, payload: unknown): void {
  const body = `${JSON.stringify(payload)}\n`;
  res.writeHead(status, { "content-type": "application/json; charset=utf-8", "content-length": Buffer.byteLength(body) });
  res.end(body);
}

function contentTypeFor(filePath: string): string {
  const ext = path.extname(filePath).toLowerCase();
  if (ext === ".html") return "text/html; charset=utf-8";
  if (ext === ".js") return "text/javascript; charset=utf-8";
  if (ext === ".css") return "text/css; charset=utf-8";
  if (ext === ".json") return "application/json; charset=utf-8";
  if (ext === ".srt") return "application/x-subrip; charset=utf-8";
  if (ext === ".mp4") return "video/mp4";
  if (ext === ".m4a") return "audio/mp4";
  return "application/octet-stream";
}

function statusFromError(error: unknown): number {
  return Number((error as { statusCode?: number })?.statusCode ?? 500);
}

function suggestionForStatus(status: number): string {
  if (status === 400) return "请检查请求参数。";
  if (status === 404) return "请确认资源是否存在。";
  return "请查看服务日志并重试。";
}

function suggestionForJobCreationError(error: unknown): string {
  const message = (error as Error).message ?? "";
  if (message.includes("NEWS_FROM_AI_TTS_API_KEY")) {
    return "请先设置 NEWS_FROM_AI_TTS_API_KEY 并重启服务；素材检查通过后再点击生成视频。";
  }
  return "请先通过素材检查，再重新创建任务。";
}
