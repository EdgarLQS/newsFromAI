# PPT to Video Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新建独立的 `ppttovideo` 本地网页项目，检查 datatoppt 原始输出目录，使用 SiliconFlow 生成逐页语音，并按真实音频时长输出无内嵌字幕的 MP4 与独立 SRT。

**Architecture:** Node.js 24 内置 HTTP 服务负责素材体检、后台任务和文件下载；业务层只读取 datatoppt 的 `slides/*.png` 与 `timeline.json`，不解析 PPTX，也不复制源素材。TTS 按页生成 MP3，FFprobe 提供真实时长，时间轴据此重排，FFmpeg 生成淡入淡出的静态页视频并与 AAC 音频封装。

**Tech Stack:** TypeScript（Node.js 24 type stripping）、Node 内置 `http/fs/fetch/test`、SiliconFlow OpenAI-compatible TTS API、FFmpeg、FFprobe、原生 HTML/CSS/JavaScript。

---

## Locked decisions and public contracts

- 新项目目录为 `ppttovideo/`，默认监听 `127.0.0.1:4320`。
- 用户输入本机绝对目录；第一版只消费 datatoppt 原始 `output/`，不读取 ZIP、不解析 PPTX。
- 硬依赖是 `timeline.json` 与 `slides/slide-NN.png`；`subtitles.srt`、`report.pptx`、`qa-report.json` 只产生提示或警告。
- 检查不落盘；创建生成任务时再次检查，任务输出位于 `ppttovideo/data/jobs/<job-id>/`，只记录源路径，不复制源素材。
- MP4 为 H.264/yuv420p/30fps，分辨率沿用源 PNG；音频为 AAC。页面间使用 0.25 秒淡出到黑再淡入，不改变总时长。
- MP4 不烧录且不内嵌字幕；交付独立 `subtitles.srt`。
- 时间以 FFprobe 实测的逐页语音时长为准，原 datatoppt 目标时长仅用于输入文本，不约束最终视频。
- 必需环境变量是 `NEWS_FROM_AI_TTS_API_KEY`；可选变量及默认值：

```text
PPT_TO_VIDEO_TTS_BASE_URL=https://api.siliconflow.cn/v1
PPT_TO_VIDEO_TTS_MODEL=FunAudioLLM/CosyVoice2-0.5B
PPT_TO_VIDEO_TTS_VOICE=FunAudioLLM/CosyVoice2-0.5B:alex
FFMPEG=ffmpeg
FFPROBE=ffprobe
HOST=127.0.0.1
PORT=4320
```

- HTTP 接口固定为：

```text
GET  /api/health
POST /api/inspect                 body: { "sourceDir": "/absolute/path" }
POST /api/jobs                    body: { "sourceDir": "/absolute/path" }, returns 202
GET  /api/jobs/:id
GET  /api/jobs/:id/files/:name    allowed: video.mp4, subtitles.srt, narration.m4a, timeline.json, qa-report.json
```

## Target file structure

```text
ppttovideo/
├── README.md
├── package.json
├── tsconfig.json
├── start.sh
├── stop.sh
├── public/
│   ├── index.html
│   ├── app.js
│   └── styles.css
├── src/
│   ├── server.ts
│   ├── types.ts
│   ├── inspection/service.ts
│   ├── media/commands.ts
│   ├── media/video.ts
│   ├── timeline/retime.ts
│   ├── tts/client.ts
│   ├── jobs/service.ts
│   └── http/app.ts
├── tests/
│   ├── helpers.ts
│   ├── inspection.test.ts
│   ├── tts.test.ts
│   ├── timeline.test.ts
│   ├── video.test.ts
│   ├── job.test.ts
│   └── server.test.ts
└── data/jobs/                   # gitignored runtime output
```

### Task 1: Scaffold the independent project and shared types

**Files:**
- Create: `ppttovideo/package.json`
- Create: `ppttovideo/tsconfig.json`
- Create: `ppttovideo/src/types.ts`
- Create: `ppttovideo/tests/helpers.ts`
- Modify: `.gitignore`

- [ ] **Step 1: Create the package and test command**

```json
{
  "name": "ppt-to-video-studio",
  "version": "0.1.0",
  "private": true,
  "type": "module",
  "scripts": {
    "start": "node --experimental-strip-types src/server.ts",
    "test": "node --experimental-strip-types --test tests/*.test.ts"
  }
}
```

Use a no-emit TypeScript configuration compatible with Node's type stripping:

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "NodeNext",
    "moduleResolution": "NodeNext",
    "allowImportingTsExtensions": true,
    "noEmit": true,
    "strict": true
  }
}
```

- [ ] **Step 2: Define the stable data contracts in `src/types.ts`**

```ts
export interface SourceCue {
  index: number;
  text: string;
  startMs: number;
  endMs: number;
  slideNumber: number;
}

export interface SourceSlideTiming { number: number; startMs: number; endMs: number }
export interface SourceTimeline { durationMs: number; cues: SourceCue[]; slides: SourceSlideTiming[] }

export type CheckStatus = "passed" | "missing" | "invalid" | "warning";
export interface InspectionCheck { id: string; label: string; status: CheckStatus; detail: string }
export interface SlideAsset { number: number; path: string; width: number; height: number }
export interface InspectionReport {
  sourceDir: string;
  passed: boolean;
  checks: InspectionCheck[];
  timeline?: SourceTimeline;
  slides: SlideAsset[];
}

export interface AudioSegment {
  slideNumber: number;
  text: string;
  path: string;
  durationMs: number;
}

export type JobStatus = "queued" | "synthesizing" | "retiming" | "rendering" | "validating" | "ready" | "failed";
export interface JobState {
  id: string;
  sourceDir: string;
  jobDir: string;
  outputDir: string;
  status: JobStatus;
  createdAt: string;
  updatedAt: string;
  error?: string;
  artifacts: Record<string, boolean>;
}

export interface QaReport {
  passed: boolean;
  generatedAt: string;
  checks: Array<{ id: string; passed: boolean; detail: string }>;
}
```

- [ ] **Step 3: Add shared temporary-fixture helpers**

`tests/helpers.ts` must export `makeSourceFixture(root, options?)`. It creates `timeline.json` and a `slides/` directory. Generate PNGs using FFmpeg so no binary fixture is checked in:

```ts
await execFile(ffmpeg, [
  "-f", "lavfi", "-i", `color=c=${color}:s=320x180`,
  "-frames:v", "1", slidePath,
]);
```

The default timeline contains two slides and three cues, with slide numbers 1 and 2.

- [ ] **Step 4: Ignore only runtime files**

Append these entries to the root `.gitignore`:

```gitignore
ppttovideo/data/jobs/
ppttovideo/logs/
```

- [ ] **Step 5: Verify the scaffold**

Run: `cd ppttovideo && npm test`

Expected: command exits 0 with zero tests or the tests added by the next task; no dependency installation is required.

- [ ] **Step 6: Commit**

```bash
git add .gitignore ppttovideo/package.json ppttovideo/tsconfig.json ppttovideo/src/types.ts ppttovideo/tests/helpers.ts
git commit -m "chore: scaffold ppt to video project"
```

### Task 2: Implement material inspection

**Files:**
- Create: `ppttovideo/src/media/commands.ts`
- Create: `ppttovideo/src/inspection/service.ts`
- Create: `ppttovideo/tests/inspection.test.ts`

- [ ] **Step 1: Write failing inspection tests**

Cover these exact cases:

```ts
test("完整 datatoppt 输出通过检查", async () => {
  const sourceDir = await makeSourceFixture(root);
  const report = await inspectSource(sourceDir);
  assert.equal(report.passed, true);
  assert.deepEqual(report.slides.map((slide) => slide.number), [1, 2]);
});

test("缺少页面图片时返回可处理建议", async () => {
  const sourceDir = await makeSourceFixture(root, { missingSlides: [2] });
  const report = await inspectSource(sourceDir);
  assert.equal(report.passed, false);
  assert.match(report.checks.find((check) => check.id === "slides")!.detail, /slide-02\.png/);
});

test("timeline 引用不存在页码时失败", async () => {
  const sourceDir = await makeSourceFixture(root, { cueSlideNumber: 3 });
  const report = await inspectSource(sourceDir);
  assert.equal(report.passed, false);
  assert.match(report.checks.find((check) => check.id === "timeline")!.detail, /第 3 页/);
});

test("PPTX 和旧 SRT 缺失只产生警告", async () => {
  const sourceDir = await makeSourceFixture(root);
  const report = await inspectSource(sourceDir);
  assert.equal(report.passed, true);
  assert.ok(report.checks.some((check) => check.status === "warning"));
});
```

- [ ] **Step 2: Run tests and confirm the expected failure**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/inspection.test.ts`

Expected: FAIL because `inspectSource` and command helpers do not exist.

- [ ] **Step 3: Implement an injectable command runner and media probe**

`src/media/commands.ts` must expose:

```ts
export type CommandRunner = (command: string, args: string[]) => Promise<{ stdout: string; stderr: string }>;
export const runCommand: CommandRunner;
export async function requireCommand(command: string, runner: CommandRunner = runCommand): Promise<void>;
export async function probeMedia(filePath: string, runner: CommandRunner = runCommand): Promise<{
  durationMs: number;
  width?: number;
  height?: number;
  videoCodec?: string;
  audioCodec?: string;
}>;
```

`probeMedia` runs `FFPROBE ?? "ffprobe"` with JSON output and parses `streams` plus `format.duration`. Throw messages in Chinese and include the failing path.

- [ ] **Step 4: Implement `inspectSource(sourceDir, runner?)`**

The function must:

1. Reject non-absolute paths.
2. Check that the directory, `timeline.json`, and `slides/` exist and are readable.
3. Parse the timeline and validate finite non-negative times, non-empty cue text, strictly increasing cue indices, contiguous slide numbers beginning at 1, and every cue's page reference.
4. Require exactly one `slide-NN.png` for every timeline slide; probe each image and require equal positive dimensions.
5. Check FFmpeg and FFprobe availability.
6. Mark missing API key as `missing` with `请设置 NEWS_FROM_AI_TTS_API_KEY`.
7. Record absent `report.pptx`, `subtitles.srt`, and `qa-report.json` as warnings only.
8. Set `passed` only when no check has `missing` or `invalid` status.

Do not write any file during inspection.

- [ ] **Step 5: Run the inspection tests**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/inspection.test.ts`

Expected: all inspection tests PASS. Tests set a fake API key and inject command behavior where they are not testing the real tools.

- [ ] **Step 6: Commit**

```bash
git add ppttovideo/src/media ppttovideo/src/inspection ppttovideo/tests/inspection.test.ts
git commit -m "feat: inspect datatoppt video materials"
```

### Task 3: Generate one TTS segment per slide

**Files:**
- Create: `ppttovideo/src/tts/client.ts`
- Create: `ppttovideo/tests/tts.test.ts`

- [ ] **Step 1: Write failing TTS tests**

Use an injected `fetch` and assert the exact SiliconFlow request:

```ts
test("按页调用 SiliconFlow 并保存 MP3", async () => {
  const calls: Array<{ url: string; body: any }> = [];
  const fakeFetch = async (url: string | URL, init?: RequestInit) => {
    calls.push({ url: String(url), body: JSON.parse(String(init?.body)) });
    return new Response(Buffer.from("fake-mp3"), { status: 200, headers: { "content-type": "audio/mpeg" } });
  };
  const paths = await synthesizeSlides(timeline, audioDir, { apiKey: "key", fetcher: fakeFetch as typeof fetch });
  assert.equal(calls.length, 2);
  assert.equal(calls[0].body.voice, "FunAudioLLM/CosyVoice2-0.5B:alex");
  assert.equal((await fs.readFile(paths[0])).toString(), "fake-mp3");
});

test("TTS HTTP 错误包含页码和处理建议", async () => {
  const fakeFetch = async () => new Response("unauthorized", { status: 401 });
  await assert.rejects(
    synthesizeSlides(timeline, audioDir, { apiKey: "bad", fetcher: fakeFetch as typeof fetch }),
    /第 1 页.*401.*API Key/,
  );
});
```

- [ ] **Step 2: Run tests and confirm failure**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/tts.test.ts`

Expected: FAIL because `synthesizeSlides` does not exist.

- [ ] **Step 3: Implement the minimal TTS client**

Export:

```ts
export interface TtsOptions {
  apiKey: string;
  baseUrl?: string;
  model?: string;
  voice?: string;
  fetcher?: typeof fetch;
}

export function narrationBySlide(timeline: SourceTimeline): Array<{ slideNumber: number; text: string }>;
export async function synthesizeSlides(timeline: SourceTimeline, audioDir: string, options: TtsOptions): Promise<string[]>;
```

Join cue text in cue order for each page. POST `${baseUrl}/audio/speech` with authorization and this body:

```json
{
  "model": "FunAudioLLM/CosyVoice2-0.5B",
  "input": "该页完整播报文本",
  "voice": "FunAudioLLM/CosyVoice2-0.5B:alex",
  "response_format": "mp3",
  "speed": 1.0
}
```

Write results as `audio/slide-001.mp3`. Use a 60-second `AbortSignal.timeout` per request. Do not retry authentication or quota errors; retry network errors and HTTP 5xx at most twice with 500ms then 1000ms delays.

- [ ] **Step 4: Run TTS tests**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/tts.test.ts`

Expected: all TTS tests PASS without network access.

- [ ] **Step 5: Commit**

```bash
git add ppttovideo/src/tts ppttovideo/tests/tts.test.ts
git commit -m "feat: generate per-slide narration"
```

### Task 4: Rebuild timeline and SRT from measured audio

**Files:**
- Create: `ppttovideo/src/timeline/retime.ts`
- Create: `ppttovideo/tests/timeline.test.ts`

- [ ] **Step 1: Write failing deterministic retiming tests**

```ts
test("真实逐页时长决定页面和字幕时间", () => {
  const result = retimeTimeline(source, [
    { slideNumber: 1, durationMs: 3000 },
    { slideNumber: 2, durationMs: 5000 },
  ]);
  assert.equal(result.durationMs, 8000);
  assert.deepEqual(result.slides, [
    { number: 1, startMs: 0, endMs: 3000 },
    { number: 2, startMs: 3000, endMs: 8000 },
  ]);
  assert.equal(result.cues.at(-1)!.endMs, 8000);
});

test("SRT 与重排后的 cue 严格一致", () => {
  const srt = renderSrt(retimed.cues);
  assert.match(srt, /00:00:03,000 --> 00:00:08,000/);
});
```

- [ ] **Step 2: Run tests and confirm failure**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/timeline.test.ts`

Expected: FAIL because retiming functions do not exist.

- [ ] **Step 3: Implement retiming**

Export:

```ts
export function retimeTimeline(
  source: SourceTimeline,
  durations: Array<{ slideNumber: number; durationMs: number }>,
): SourceTimeline;
export function renderSrt(cues: SourceCue[]): string;
```

Within each page, allocate its measured duration proportionally using this stable weight:

```ts
const chars = Array.from(text.replace(/\s/g, "")).length;
const pauses = (text.match(/[，、；：]/g)?.length ?? 0) * 1.2
  + (text.match(/[。！？]/g)?.length ?? 0) * 2;
const weight = Math.max(1, chars + pauses);
```

Round intermediate cue boundaries to milliseconds; force the final cue of each page to equal the page end and the final cue to equal total duration. Reject missing, duplicate, zero, negative, or non-finite durations.

- [ ] **Step 4: Run timeline tests**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/timeline.test.ts`

Expected: all timeline tests PASS.

- [ ] **Step 5: Commit**

```bash
git add ppttovideo/src/timeline ppttovideo/tests/timeline.test.ts
git commit -m "feat: retime subtitles from narration audio"
```

### Task 5: Compose and validate media with FFmpeg

**Files:**
- Create: `ppttovideo/src/media/video.ts`
- Create: `ppttovideo/tests/video.test.ts`

- [ ] **Step 1: Write failing media tests with an injected runner**

Assert that `composeVideo`:

- probes every MP3;
- creates one clip per slide with its measured duration;
- applies 0.25-second fade-in and fade-out when duration is at least 0.6 seconds;
- concatenates audio into `narration.m4a` using AAC;
- concatenates clips and muxes `video.mp4` without a subtitle input;
- uses `libx264`, `yuv420p`, and 30fps.

Also write a QA test:

```ts
test("视频与音频误差超过 250ms 时 QA 失败", async () => {
  const report = await validateOutputs({
    videoPath: paths.video,
    audioPath: paths.audio,
    timeline,
    expectedWidth: 320,
    expectedHeight: 180,
    runner: fakeProbeRunner({ videoMs: 8000, audioMs: 7600 }),
  });
  assert.equal(report.passed, false);
  assert.match(report.checks.find((check) => check.id === "duration")!.detail, /400ms/);
});
```

- [ ] **Step 2: Run tests and confirm failure**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/video.test.ts`

Expected: FAIL because media composition functions do not exist.

- [ ] **Step 3: Implement media composition**

Export:

```ts
export async function measureAudioSegments(
  inputs: Array<{ slideNumber: number; text: string; path: string }>,
  runner?: CommandRunner,
): Promise<AudioSegment[]>;
export async function composeVideo(args: {
  slides: SlideAsset[];
  audioSegments: AudioSegment[];
  workDir: string;
  outputDir: string;
  runner?: CommandRunner;
}): Promise<{ videoPath: string; audioPath: string }>;
export async function validateOutputs(args: {
  videoPath: string;
  audioPath: string;
  timeline: SourceTimeline;
  expectedWidth: number;
  expectedHeight: number;
  runner?: CommandRunner;
}): Promise<QaReport>;
```

For each slide, run FFmpeg with `-loop 1`, exact `-t`, 30fps, `libx264`, and `yuv420p`. Use a fade filter only when the clip is at least 600ms; otherwise use a plain still clip. Create concat-list files inside the job work directory using properly escaped absolute paths. Concatenate MP3 files and transcode once to AAC `narration.m4a`; concatenate video clips; mux with `-shortest` into `video.mp4`. No FFmpeg command may reference the SRT.

`validateOutputs` must verify H.264 video, AAC audio, expected dimensions, total duration difference no more than 250ms, timeline end no more than 250ms from audio end, and at least one cue per slide. Write all results into `qa-report.json` in the job layer, not in this function.

- [ ] **Step 4: Add one real FFmpeg integration test**

Use `makeSourceFixture`, create two one-second silent MP3 files with FFmpeg, compose a two-slide video, and probe it. Skip only when FFmpeg or FFprobe is genuinely absent; on the target machine the test must run and assert H.264 + AAC and 320x180.

- [ ] **Step 5: Run media tests**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/video.test.ts`

Expected: unit and real local FFmpeg tests PASS.

- [ ] **Step 6: Commit**

```bash
git add ppttovideo/src/media/video.ts ppttovideo/tests/video.test.ts
git commit -m "feat: compose and validate narrated video"
```

### Task 6: Orchestrate background jobs and durable status

**Files:**
- Create: `ppttovideo/src/jobs/service.ts`
- Create: `ppttovideo/tests/job.test.ts`

- [ ] **Step 1: Write failing job lifecycle tests**

Inject inspection, TTS, probe, composition, and validation dependencies. Cover:

```ts
test("创建任务后按阶段生成全部产物", async () => {
  const state = await service.createJob(sourceDir);
  assert.equal(state.status, "queued");
  await service.waitForJob(state.id);
  const ready = await service.readJob(state.id);
  assert.equal(ready.status, "ready");
  for (const name of ["video.mp4", "subtitles.srt", "narration.m4a", "timeline.json", "qa-report.json"]) {
    await fs.access(path.join(ready.outputDir, name));
  }
});

test("创建前重新检查且不为不完整素材建任务", async () => {
  await assert.rejects(service.createJob(sourceDir), /素材检查未通过/);
  assert.deepEqual(await fs.readdir(jobsRoot), []);
});

test("失败状态包含阶段、原因和建议", async () => {
  const state = await service.createJob(sourceDir);
  await service.waitForJob(state.id);
  const failed = await service.readJob(state.id);
  assert.equal(failed.status, "failed");
  assert.match(failed.error!, /synthesizing.*第 2 页.*重试/);
});
```

- [ ] **Step 2: Run tests and confirm failure**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/job.test.ts`

Expected: FAIL because `JobService` does not exist.

- [ ] **Step 3: Implement `JobService`**

Constructor and methods:

```ts
export class JobService {
  constructor(options: { jobsRoot?: string; dependencies?: Partial<JobDependencies> });
  inspect(sourceDir: string): Promise<InspectionReport>;
  createJob(sourceDir: string): Promise<JobState>;
  readJob(id: string): Promise<JobState>;
  waitForJob(id: string): Promise<void>; // test/support method
  resolveArtifact(id: string, name: string): Promise<string>;
}
```

`createJob` awaits inspection, rejects failures before creating a directory, writes initial `job.json`, starts execution without blocking the caller, and returns the queued state. The execution sequence is fixed:

```text
synthesizing -> measure MP3 -> retiming -> rendering -> validating -> ready
```

Write the retimed timeline and SRT before rendering. Write state atomically through `<path>.tmp` + rename. Catch all execution failures, persist `failed`, and prefix the error with the current stage. Never mutate or copy files from `sourceDir`.

Artifact names are an allowlist; reject unknown names and path separators.

- [ ] **Step 4: Run job tests**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/job.test.ts`

Expected: all job tests PASS with injected offline dependencies.

- [ ] **Step 5: Commit**

```bash
git add ppttovideo/src/jobs ppttovideo/tests/job.test.ts
git commit -m "feat: orchestrate video generation jobs"
```

### Task 7: Expose the local HTTP API and web workflow

**Files:**
- Create: `ppttovideo/src/http/app.ts`
- Create: `ppttovideo/src/server.ts`
- Create: `ppttovideo/public/index.html`
- Create: `ppttovideo/public/app.js`
- Create: `ppttovideo/public/styles.css`
- Create: `ppttovideo/tests/server.test.ts`

- [ ] **Step 1: Write failing HTTP tests**

Start the server on an ephemeral localhost port with an injected `JobService`. Test:

- `GET /api/health` returns `{ "ok": true }`;
- `POST /api/inspect` returns the full report;
- invalid/missing `sourceDir` returns 400 with a diagnostic message;
- `POST /api/jobs` returns 202 and queued state;
- `GET /api/jobs/:id` returns current state;
- allowed artifact downloads return the correct content type;
- traversal and non-allowlisted file requests return 400/404;
- `/` serves a page containing `PPT 转视频`.

- [ ] **Step 2: Run tests and confirm failure**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/server.test.ts`

Expected: FAIL because the HTTP adapter does not exist.

- [ ] **Step 3: Implement the HTTP adapter**

Use Node's built-in `createServer`, cap JSON bodies at 64KB, always bind through `src/server.ts` defaults to `127.0.0.1`, and return JSON errors as:

```json
{ "error": "具体原因", "suggestion": "可执行的处理建议" }
```

Map inspect validation errors to 400, missing jobs/files to 404, and accepted job creation to 202. Serve static files only from `public/` using a resolved-path containment check.

- [ ] **Step 4: Implement the two-step page**

The page must contain:

1. Absolute path input and “检查素材” button.
2. A checklist showing status, detail, and repair suggestion.
3. “生成视频” disabled until the latest inspection passes.
4. Job status polling every second while active.
5. Ready-state links for `video.mp4`, `subtitles.srt`, `narration.m4a`, `timeline.json`, and `qa-report.json`.
6. Failed-state stage, reason, and suggestion.

Do not add directory upload, template settings, subtitle-burning options, or arbitrary TTS provider controls in v1.

- [ ] **Step 5: Run HTTP tests**

Run: `cd ppttovideo && node --experimental-strip-types --test tests/server.test.ts`

Expected: all HTTP tests PASS.

- [ ] **Step 6: Commit**

```bash
git add ppttovideo/src/http ppttovideo/src/server.ts ppttovideo/public ppttovideo/tests/server.test.ts
git commit -m "feat: add ppt to video web workflow"
```

### Task 8: Add launch scripts, documentation, and end-to-end verification

**Files:**
- Create: `ppttovideo/start.sh`
- Create: `ppttovideo/stop.sh`
- Create: `ppttovideo/README.md`
- Modify: `README.md`
- Modify: `CLAUDE.md`

- [ ] **Step 1: Add start and stop scripts**

`start.sh` must create `logs/`, reject an already-running PID, launch Node with type stripping, and default to port 4320. `stop.sh` must stop only the PID recorded in `logs/server.pid`, remove a stale PID file, and remain idempotent. Both scripts must be executable.

- [ ] **Step 2: Document the exact input and output contracts**

`ppttovideo/README.md` must include:

```text
Input:
  <datatoppt-output>/timeline.json
  <datatoppt-output>/slides/slide-*.png

Output:
  data/jobs/<id>/output/video.mp4
  data/jobs/<id>/output/subtitles.srt
  data/jobs/<id>/output/narration.m4a
  data/jobs/<id>/output/timeline.json
  data/jobs/<id>/output/qa-report.json
```

Also document environment variables, port 4320, why `release.zip` is not accepted, and that MP4 and SRT must be uploaded separately.

- [ ] **Step 3: Update parent project indexes**

Change the parent README/CLAUDE project count from two to three and add `ppttovideo` with its start command, port, input, and documentation link. Do not change datatoppt behavior or packaging in this plan.

- [ ] **Step 4: Run the complete automated suite**

Run: `cd ppttovideo && npm test`

Expected: all unit, HTTP, job, and local FFmpeg tests PASS; TTS tests use fake HTTP and make no network calls.

- [ ] **Step 5: Run the existing datatoppt regression suite**

Run: `cd datatoppt && npm test`

Expected: all existing datatoppt tests PASS, proving the new project does not change its behavior.

- [ ] **Step 6: Perform a local inspection smoke test**

Start with `cd ppttovideo && ./start.sh`, then run:

```bash
curl -s http://127.0.0.1:4320/api/health
curl -s -X POST http://127.0.0.1:4320/api/inspect \
  -H 'content-type: application/json' \
  -d '{"sourceDir":"/Users/edgarlqs/Downloads/newsFromAI/datatoppt/data/jobs/a513b5b3-0121-4daf-a479-795bd86d5136/output"}'
```

Expected: health is `{ "ok": true }`; inspection has `passed: true` when the API key is configured, seven slides, 1280x720 dimensions, and no missing required material.

- [ ] **Step 7: Perform one real opt-in TTS/video smoke test**

Only when `NEWS_FROM_AI_TTS_API_KEY` is available, create a job through `POST /api/jobs`, poll until ready, then use FFprobe to verify:

```bash
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height \
  -show_entries format=duration -of json ppttovideo/data/jobs/<job-id>/output/video.mp4
```

Expected: H.264 video, AAC audio, 1280x720, positive duration, and generated standalone SRT. This is an explicit paid/network smoke test and is not part of `npm test`.

- [ ] **Step 8: Stop the service and commit**

```bash
cd ppttovideo && ./stop.sh
git add ppttovideo/start.sh ppttovideo/stop.sh ppttovideo/README.md README.md CLAUDE.md
git commit -m "docs: document ppt to video workflow"
```

## Acceptance criteria

- Entering a valid datatoppt raw output path produces a passing inspection without writing files.
- Missing timeline, missing slide, page mismatch, invalid dimensions, missing tools, and missing API key each produce a specific failure and repair suggestion.
- Clicking generate returns immediately with a durable queued job and does not copy or mutate source files.
- A successful job emits exactly the five public artifacts listed above.
- Final MP4 has H.264 video and AAC audio, preserves source dimensions, has no subtitle stream, and differs from narration duration by no more than 250ms.
- Standalone SRT uses the real audio-derived timeline and ends within 250ms of narration audio.
- Existing datatoppt tests remain green and its release package remains unchanged.
