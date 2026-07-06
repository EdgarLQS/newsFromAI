import assert from "node:assert/strict";
import { mkdtemp, readFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { narrationBySlide, synthesizeSlides } from "../src/tts/client.ts";
import { sampleTimeline } from "./helpers.ts";

test("按页调用 SiliconFlow 并保存 MP3", async () => {
  const audioDir = await mkdtemp(path.join(os.tmpdir(), "ppt-video-tts-"));
  const calls: Array<{ url: string; body: any; auth?: string }> = [];
  const fakeFetch = async (url: string | URL, init?: RequestInit) => {
    calls.push({ url: String(url), body: JSON.parse(String(init?.body)), auth: (init?.headers as Record<string, string>)?.authorization });
    return new Response(Buffer.from("fake-mp3"), { status: 200, headers: { "content-type": "audio/mpeg" } });
  };
  const paths = await synthesizeSlides(sampleTimeline, audioDir, { apiKey: "key", fetcher: fakeFetch as typeof fetch });
  assert.equal(calls.length, 2);
  assert.equal(calls[0].url, "https://api.siliconflow.cn/v1/audio/speech");
  assert.equal(calls[0].body.voice, "FunAudioLLM/CosyVoice2-0.5B:alex");
  assert.equal(calls[0].body.response_format, "mp3");
  assert.equal(calls[0].auth, "Bearer key");
  assert.equal((await readFile(paths[0])).toString(), "fake-mp3");
});

test("TTS HTTP 错误包含页码和处理建议", async () => {
  const audioDir = await mkdtemp(path.join(os.tmpdir(), "ppt-video-tts-"));
  const fakeFetch = async () => new Response("unauthorized", { status: 401 });
  await assert.rejects(
    synthesizeSlides(sampleTimeline, audioDir, { apiKey: "bad", fetcher: fakeFetch as typeof fetch }),
    /第 1 页.*401.*API Key/,
  );
});

test("按页拼接 cue 文本", () => {
  assert.deepEqual(narrationBySlide(sampleTimeline).map((item) => item.slideNumber), [1, 2]);
  assert.match(narrationBySlide(sampleTimeline)[0].text, /第一页开场。\n第一页继续说明。/);
});
