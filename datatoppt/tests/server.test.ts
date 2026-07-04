import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { request } from "node:http";
import { createServer } from "../src/http/app.ts";

async function closeServer(server: ReturnType<typeof createServer>) {
  await new Promise<void>((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
}

async function httpCall(url: string, options: { method?: string; body?: unknown } = {}) {
  return new Promise<{ status: number; text: string }>((resolve, reject) => {
    const body = options.body === undefined ? undefined : JSON.stringify(options.body);
    const req = request(url, { method: options.method ?? "GET", agent: false, headers: body ? { "content-type": "application/json", "content-length": Buffer.byteLength(body) } : {} }, (res) => {
      const chunks: Buffer[] = [];
      res.on("data", (chunk) => chunks.push(Buffer.from(chunk)));
      res.on("end", () => resolve({ status: res.statusCode ?? 0, text: Buffer.concat(chunks).toString("utf8") }));
    });
    req.on("error", reject);
    if (body) req.write(body);
    req.end();
  });
}

test("本地网页与健康检查可访问", async () => {
  const jobsRoot = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-http-"));
  const server = createServer({ jobsRoot });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  assert.ok(address && typeof address !== "string");
  const base = `http://127.0.0.1:${address.port}`;
  const health = JSON.parse((await httpCall(`${base}/api/health`)).text);
  assert.equal(health.ok, true);
  const html = (await httpCall(base)).text;
  assert.match(html, /AI 新闻 PPT/);
  await closeServer(server);
});

test("无效任务返回可诊断的失败状态", async () => {
  const jobsRoot = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-http-"));
  const server = createServer({ jobsRoot });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  assert.ok(address && typeof address !== "string");
  const response = await httpCall(`http://127.0.0.1:${address.port}/api/jobs`, {
    method: "POST", body: {
      format: "json", content: JSON.stringify([{ title: "A", url: "https://example.com", source: "X", summary: "Y" }]),
      config: { reportDate: "2026-07-04", durationSeconds: 150, audience: "公开分享", language: "zh-CN", deckTitle: "AI 新闻报告", templateVersion: "brand-v1" },
    },
  });
  const state = JSON.parse(response.text);
  assert.equal(state.status, "failed");
  assert.match(state.error, /5–10/);
  await closeServer(server);
});
