# PPT to Video 语音检查拆分计划

**目标：** 让 `ppttovideo` 的“检查素材”只负责验证 datatoppt 原始输出是否可用，不再把 `NEWS_FROM_AI_TTS_API_KEY` 当成输入材料的一部分；语音相关校验保留在任务创建或执行阶段。

**背景：** 当前实现里，`src/inspection/service.ts` 会在素材检查阶段检查 TTS Key，导致用户把“语音是否存在”误认为是输入素材要求。实际上语音是 `ppttovideo` 自己生成的产物，应由任务层负责判断是否可生成。

## 计划

- 素材检查仅保留源目录、`timeline.json`、`slides/`、FFmpeg、FFprobe 等输入依赖。
- 从检查报告和前端展示中移除 `TTS API Key` 检查项。
- 在任务创建入口增加独立的 TTS Key 校验，缺失时返回明确错误和修复建议。
- 文档同步更新，明确“素材检查”和“生成视频所需环境”是两件事。

## 验证

- `NEWS_FROM_AI_TTS_API_KEY` 缺失时，素材检查仍应通过。
- 缺少 Key 时，创建任务应失败，并给出清晰提示。
- 有 Key 时，生成流程保持不变，仍输出 `video.mp4`、`subtitles.srt`、`narration.m4a`、`timeline.json`、`qa-report.json`。

## 假设

- 采用“创建任务时拦截缺 Key”的方案，避免创建一个注定失败的后台任务。
- 不引入新的语音输入文件类型，`ppttovideo` 继续负责生成语音，而不是读取外部音频。
