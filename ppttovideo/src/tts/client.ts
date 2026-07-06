import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import type { SourceTimeline } from "../types.ts";

export interface TtsOptions {
  apiKey: string;
  baseUrl?: string;
  model?: string;
  voice?: string;
  fetcher?: typeof fetch;
}

export function narrationBySlide(timeline: SourceTimeline): Array<{ slideNumber: number; text: string }> {
  return timeline.slides.map((slide) => ({
    slideNumber: slide.number,
    text: timeline.cues
      .filter((cue) => cue.slideNumber === slide.number)
      .sort((a, b) => a.index - b.index)
      .map((cue) => cue.text.trim())
      .filter(Boolean)
      .join("\n"),
  }));
}

export async function synthesizeSlides(timeline: SourceTimeline, audioDir: string, options: TtsOptions): Promise<string[]> {
  if (!options.apiKey) throw new Error("缺少 NEWS_FROM_AI_TTS_API_KEY，无法生成语音。");
  await mkdir(audioDir, { recursive: true });
  const fetcher = options.fetcher ?? fetch;
  const baseUrl = (options.baseUrl ?? process.env.PPT_TO_VIDEO_TTS_BASE_URL ?? "https://api.siliconflow.cn/v1").replace(/\/+$/, "");
  const model = options.model ?? process.env.PPT_TO_VIDEO_TTS_MODEL ?? "FunAudioLLM/CosyVoice2-0.5B";
  const voice = options.voice ?? process.env.PPT_TO_VIDEO_TTS_VOICE ?? "FunAudioLLM/CosyVoice2-0.5B:alex";
  const outputs: string[] = [];

  for (const item of narrationBySlide(timeline)) {
    if (!item.text) throw new Error(`第 ${item.slideNumber} 页没有可播报文本。`);
    const body = {
      model,
      input: item.text,
      voice,
      response_format: "mp3",
      speed: 1.0,
    };
    const audio = await requestSpeech(item.slideNumber, `${baseUrl}/audio/speech`, body, options.apiKey, fetcher);
    const outputPath = path.join(audioDir, `slide-${String(item.slideNumber).padStart(3, "0")}.mp3`);
    await writeFile(outputPath, Buffer.from(audio));
    outputs.push(outputPath);
  }

  return outputs;
}

async function requestSpeech(slideNumber: number, url: string, body: Record<string, unknown>, apiKey: string, fetcher: typeof fetch): Promise<ArrayBuffer> {
  const delays = [0, 500, 1000];
  let lastError: unknown;
  for (let attempt = 0; attempt < delays.length; attempt += 1) {
    if (delays[attempt] > 0) await sleep(delays[attempt]);
    try {
      const response = await fetcher(url, {
        method: "POST",
        headers: {
          "authorization": `Bearer ${apiKey}`,
          "content-type": "application/json",
        },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(60_000),
      });
      if (response.ok) return await response.arrayBuffer();
      const detail = await response.text().catch(() => "");
      if (response.status === 401 || response.status === 403) {
        throw new Error(`第 ${slideNumber} 页 TTS 请求失败：${response.status}。请检查 API Key。${detail}`);
      }
      if (response.status === 429) {
        throw new Error(`第 ${slideNumber} 页 TTS 请求失败：${response.status}。额度或限流不足，请稍后重试。${detail}`);
      }
      if (response.status >= 500 && attempt < delays.length - 1) {
        lastError = new Error(`${response.status} ${detail}`);
        continue;
      }
      throw new Error(`第 ${slideNumber} 页 TTS 请求失败：${response.status}。请检查文本、模型和服务状态后重试。${detail}`);
    } catch (error) {
      if (isNonRetryable(error)) throw error;
      lastError = error;
      if (attempt === delays.length - 1) break;
    }
  }
  throw new Error(`第 ${slideNumber} 页 TTS 网络请求失败，请检查网络后重试。${(lastError as Error)?.message ?? String(lastError)}`);
}

function isNonRetryable(error: unknown): boolean {
  const message = (error as Error)?.message ?? "";
  return /API Key|额度|限流|401|403|429/.test(message);
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
