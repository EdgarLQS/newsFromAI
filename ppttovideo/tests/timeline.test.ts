import assert from "node:assert/strict";
import test from "node:test";
import { renderSrt, retimeTimeline } from "../src/timeline/retime.ts";
import { sampleTimeline } from "./helpers.ts";

const retimed = retimeTimeline(sampleTimeline, [
  { slideNumber: 1, durationMs: 3000 },
  { slideNumber: 2, durationMs: 5000 }
]);

test("真实逐页时长决定页面和字幕时间", () => {
  assert.equal(retimed.durationMs, 8000);
  assert.deepEqual(retimed.slides, [
    { number: 1, startMs: 0, endMs: 3000 },
    { number: 2, startMs: 3000, endMs: 8000 }
  ]);
  assert.equal(retimed.cues.at(-1).endMs, 8000);
});

test("SRT 与重排后的 cue 严格一致", () => {
  const srt = renderSrt(retimed.cues);
  assert.match(srt, /00:00:03,000 --> 00:00:08,000/);
});

test("拒绝缺失重复未知页和无效时长", () => {
  assert.throws(() => retimeTimeline(sampleTimeline, [{ slideNumber: 1, durationMs: 1000 }]), /缺少第 2 页/);
  assert.throws(() => retimeTimeline(sampleTimeline, [
    { slideNumber: 1, durationMs: 1000 },
    { slideNumber: 1, durationMs: 1000 },
    { slideNumber: 2, durationMs: 1000 }
  ]), /重复/);
  assert.throws(() => retimeTimeline(sampleTimeline, [
    { slideNumber: 1, durationMs: 1000 },
    { slideNumber: 2, durationMs: 1000 },
    { slideNumber: 3, durationMs: 1000 }
  ]), /不在源时间轴/);
  assert.throws(() => retimeTimeline(sampleTimeline, [
    { slideNumber: 1, durationMs: 0 },
    { slideNumber: 2, durationMs: 1000 }
  ]), /无效/);
});
