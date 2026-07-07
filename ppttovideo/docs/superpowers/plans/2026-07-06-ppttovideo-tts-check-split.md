# PPT to Video 语音检查拆分计划

**状态：** 已完成。实现分支：`plan/ppttovideo-tts-check-split`。

**目标：** 让 `ppttovideo` 的“检查素材”只负责验证 datatoppt 原始输出是否可用，不再把 `NEWS_FROM_AI_TTS_API_KEY` 当成输入材料的一部分；语音相关校验保留在任务创建或执行阶段。

**背景：** 当前实现里，`src/inspection/service.ts` 会在素材检查阶段检查 TTS Key，导致用户把“语音是否存在”误认为是输入素材要求。实际上语音是 `ppttovideo` 自己生成的产物，应由任务层负责判断是否可生成。

## 计划

- [x] 素材检查仅保留源目录、`timeline.json`、`slides/`、FFmpeg、FFprobe 等输入依赖。
- [x] 从检查报告和前端展示中移除 `TTS API Key` 检查项。
- [x] 在任务创建入口增加独立的 TTS Key 校验，缺失时返回明确错误和修复建议。
- [x] 文档同步更新，明确“素材检查”和“生成视频所需环境”是两件事。

## 验证

- [x] `NEWS_FROM_AI_TTS_API_KEY` 缺失时，素材检查仍应通过。
- [x] 缺少 Key 时，创建任务应失败，并给出清晰提示。
- [x] 有 Key 时，生成流程保持不变，仍输出 `video.mp4`、`subtitles.srt`、`narration.m4a`、`timeline.json`、`qa-report.json`。

## 假设

- 采用“创建任务时拦截缺 Key”的方案，避免创建一个注定失败的后台任务。
- 不引入新的语音输入文件类型，`ppttovideo` 继续负责生成语音，而不是读取外部音频。

## 完成记录

- `src/inspection/service.ts` 不再读取 `NEWS_FROM_AI_TTS_API_KEY`，检查报告不会输出 `api-key` / `TTS API Key` 项。
- `src/jobs/service.ts` 在素材复检通过后、创建 job 目录前校验 `NEWS_FROM_AI_TTS_API_KEY`，并把创建时读取到的 Key 传入后台任务。
- `src/http/app.ts` 对缺失 TTS Key 的任务创建错误返回专门修复建议。
- `public/index.html`、`public/app.js` 和 `README.md` 已同步区分“素材检查”和“生成视频环境”。
- `tests/inspection.test.ts`、`tests/job.test.ts`、`tests/server.test.ts` 已增加对应覆盖。
