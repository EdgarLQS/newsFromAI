import assert from "node:assert/strict";
import { mkdir, mkdtemp, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { createApp } from "../src/http/app.ts";

async function startServer(service: any) {
  const app = createApp({ jobService: service });
  await new Promise<void>((resolve) => app.listen(0, "127.0.0.1", resolve));
  const address = app.address();
  if (!address || typeof address === "string") throw new Error("server address missing");
  return {
    baseUrl: `http://127.0.0.1:${address.port}`,
    close: () => new Promise<void>((resolve, reject) => app.close((error) => error ? reject(error) : resolve())),
  };
}

function service(outputDir: string) {
  const state = {
    id: "job-1",
    sourceDir: "/tmp/source",
    jobDir: path.dirname(outputDir),
    outputDir,
    status: "queued",
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
    artifacts: { "video.mp4": true, "subtitles.srt": true, "narration.m4a": true, "timeline.json": true, "qa-report.json": true },
  };
  return {
    inspect: async (sourceDir: string) => ({ sourceDir, passed: true, checks: [], slides: [] }),
    createJob: async () => state,
    readJob: async (id: string) => ({ ...state, id }),
    resolveArtifact: async (_id: string, name: string) => path.join(outputDir, name),
  };
}

test("HTTP API 和静态页面工作流", async () => {
  const root = await mkdtemp(path.join(os.tmpdir(), "ppt-video-http-"));
  const outputDir = path.join(root, "output");
  await mkdir(outputDir, { recursive: true });
  await writeFile(path.join(outputDir, "video.mp4"), "mp4");
  await writeFile(path.join(outputDir, "subtitles.srt"), "srt");
  await writeFile(path.join(outputDir, "narration.m4a"), "m4a");
  await writeFile(path.join(outputDir, "timeline.json"), "{}");
  await writeFile(path.join(outputDir, "qa-report.json"), "{}");

  const server = await startServer(service(outputDir));
  try {
    const health = await fetch(`${server.baseUrl}/api/health`);
    assert.equal(health.status, 200);
    assert.deepEqual(await health.json(), { ok: true });

    const inspect = await fetch(`${server.baseUrl}/api/inspect`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ sourceDir: "/tmp/source" }),
    });
    assert.equal(inspect.status, 200);
    assert.equal((await inspect.json()).passed, true);

    const invalid = await fetch(`${server.baseUrl}/api/inspect`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({}),
    });
    assert.equal(invalid.status, 400);
    assert.match((await invalid.json()).error, /sourceDir/);

    const create = await fetch(`${server.baseUrl}/api/jobs`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ sourceDir: "/tmp/source" }),
    });
    assert.equal(create.status, 202);
    assert.equal((await create.json()).status, "queued");

    const job = await fetch(`${server.baseUrl}/api/jobs/job-1`);
    assert.equal(job.status, 200);
    assert.equal((await job.json()).id, "job-1");

    const video = await fetch(`${server.baseUrl}/api/jobs/job-1/files/video.mp4`);
    assert.equal(video.status, 200);
    assert.equal(video.headers.get("content-type"), "video/mp4");
    assert.equal(await video.text(), "mp4");

    const blocked = await fetch(`${server.baseUrl}/api/jobs/job-1/files/unknown.exe`);
    assert.equal(blocked.status, 404);

    const traversal = await fetch(`${server.baseUrl}/api/jobs/job-1/files/..%2Fsecret`);
    assert.equal(traversal.status, 404);

    const malformed = await fetch(`${server.baseUrl}/api/%E0%A4%A`);
    assert.equal(malformed.status, 400);

    const page = await fetch(`${server.baseUrl}/`);
    assert.equal(page.status, 200);
    assert.match(await page.text(), /PPT 转视频/);
  } finally {
    await server.close();
  }
});

test("创建任务缺少 TTS Key 时返回明确修复建议", async () => {
  const server = await startServer({
    inspect: async (sourceDir: string) => ({ sourceDir, passed: true, checks: [], slides: [] }),
    createJob: async () => { throw new Error("缺少 NEWS_FROM_AI_TTS_API_KEY。"); },
    readJob: async () => { throw new Error("not found"); },
    resolveArtifact: async () => { throw new Error("not found"); },
  });
  try {
    const create = await fetch(`${server.baseUrl}/api/jobs`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ sourceDir: "/tmp/source" }),
    });
    assert.equal(create.status, 400);
    const body = await create.json();
    assert.match(body.error, /NEWS_FROM_AI_TTS_API_KEY/);
    assert.match(body.suggestion, /NEWS_FROM_AI_TTS_API_KEY/);
  } finally {
    await server.close();
  }
});
