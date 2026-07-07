# PPT to Video Studio

`ppttovideo` 是 News From AI 的本地网页项目，用于把 `datatoppt` 的原始输出目录转成带逐页旁白的 MP4，并同时生成独立 SRT 字幕文件。

## 输入与输出契约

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

第一版只读取 datatoppt 原始 `output/` 目录，不接受 `release.zip`，也不解析 PPTX。原因是视频生成需要逐页 PNG 与 `timeline.json` 的可校验对应关系；ZIP 包可能缺少原始素材路径、被重新打包或包含发布层产物，无法保证检查和重排时间轴的确定性。

生成结果中，`video.mp4` 不烧录、不内嵌字幕。发布或上传时需要把 `video.mp4` 与 `subtitles.srt` 作为两个独立文件分别上传。

## 环境要求

素材检查只验证 datatoppt 原始输出是否可用，包括源目录、`timeline.json`、`slides/`、FFmpeg 与 FFprobe。它不会检查 TTS Key，也不会要求提前存在语音文件。

- Node.js 24，使用内置 TypeScript type stripping。
- FFmpeg 与 FFprobe 可在 PATH 中执行。
- 生成视频时必需环境变量：`NEWS_FROM_AI_TTS_API_KEY`。

可选环境变量及默认值：

```text
PPT_TO_VIDEO_TTS_BASE_URL=https://api.siliconflow.cn/v1
PPT_TO_VIDEO_TTS_MODEL=FunAudioLLM/CosyVoice2-0.5B
PPT_TO_VIDEO_TTS_VOICE=FunAudioLLM/CosyVoice2-0.5B:alex
FFMPEG=ffmpeg
FFPROBE=ffprobe
HOST=127.0.0.1
PORT=4312
```

## 启动与停止

```bash
cd ppttovideo
./start.sh
# 打开 http://127.0.0.1:4312
./stop.sh
```

也可以直接前台运行：

```bash
cd ppttovideo
npm start
```

## 本地工作流

1. 在页面输入 datatoppt job 的 `output` 绝对路径。
2. 点击“检查素材”，确认 `timeline.json`、`slides/slide-NN.png`、FFmpeg 与 FFprobe 均通过。
3. 点击“生成视频”。任务创建时会单独校验 `NEWS_FROM_AI_TTS_API_KEY`；缺失时不会创建后台任务，并会返回设置环境变量的提示。
4. 任务会写入 `data/jobs/<id>/`，只记录源路径，不复制或修改源素材。
5. 任务完成后下载五个公开产物：`video.mp4`、`subtitles.srt`、`narration.m4a`、`timeline.json`、`qa-report.json`。

## HTTP API

```text
GET  /api/health
POST /api/inspect                 body: { "sourceDir": "/absolute/path" }
POST /api/jobs                    body: { "sourceDir": "/absolute/path" }
GET  /api/jobs/:id
GET  /api/jobs/:id/files/:name    allowed: video.mp4, subtitles.srt, narration.m4a, timeline.json, qa-report.json
```

默认只监听 `127.0.0.1:4312`。

## 测试

```bash
cd ppttovideo
npm test
```

自动化测试不会访问真实 TTS 网络接口；TTS 请求使用 fake fetch。真实付费/联网生成只在手动配置 `NEWS_FROM_AI_TTS_API_KEY` 后通过 API 触发。
