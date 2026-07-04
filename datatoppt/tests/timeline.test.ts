import test from "node:test";
import assert from "node:assert/strict";
import { buildTimeline, renderSrt } from "../src/pipeline/timeline.ts";
import type { SlidePlan } from "../src/types.ts";

const slides: SlidePlan[] = [
  { number: 1, title: "开场", claim: "行业进入落地检验期", newsIds: [], visibleText: ["核心判断"], narration: ["大家好，本次汇报关注人工智能的真实落地。"] },
  { number: 2, title: "结论", claim: "工程能力决定差距", newsIds: ["news-1"], visibleText: ["工程稳定性"], narration: ["未来竞争不只看模型能力。", "还要看工程、组织、场景和风险控制。"] },
];

test("时间轴严格结束在目标时长且字幕不重叠", () => {
  const timeline = buildTimeline(slides, 150);
  assert.equal(timeline.durationMs, 150_000);
  assert.equal(timeline.cues.at(-1)?.endMs, 150_000);
  for (let index = 1; index < timeline.cues.length; index += 1) {
    assert.ok(timeline.cues[index].startMs >= timeline.cues[index - 1].endMs);
  }
  assert.deepEqual(timeline.slides.map((slide) => slide.number), [1, 2]);
});

test("SRT 文本与时间轴字幕逐字一致", () => {
  const timeline = buildTimeline(slides, 150);
  const srt = renderSrt(timeline.cues);
  for (const cue of timeline.cues) assert.ok(srt.includes(cue.text));
});

test("长句被拆成不超过 28 个字符的字幕", () => {
  const longSlides: SlidePlan[] = [{
    number: 1, title: "测试", claim: "测试", newsIds: [], visibleText: [],
    narration: ["这是一条用于验证字幕切分规则的超长中文句子，需要拆成两行以内并保持原文顺序完全一致。"],
  }];
  const timeline = buildTimeline(longSlides, 30);
  assert.ok(timeline.cues.every((cue) => cue.text.replace(/\s/g, "").length <= 28));
  assert.equal(timeline.cues.map((cue) => cue.text).join(""), longSlides[0].narration.join(""));
});
