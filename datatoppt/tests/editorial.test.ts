import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { createSlidePlan } from "../src/pipeline/editorial.ts";
import { fitNarrationToDuration } from "../src/pipeline/script.ts";
import type { JobConfig, NewsItem } from "../src/types.ts";

const news: NewsItem[] = [
  ["Meta Agent 进展未达预期", "Agent 开发速度没有按预期加快。", "TechCrunch"],
  ["OpenAI 股权提议", "提议向美国主权财富基金捐赠百分之五股权。", "TechCrunch"],
  ["Wayve 员工股权回购", "以八十五亿美元估值进行员工股权回购。", "TechCrunch"],
  ["本地运行 SOTA LLM", "开发者关注数据、成本、时延和私有化部署。", "GitHub"],
  ["Ask HN LLM 编码", "开发者仍然难以进入手写代码时的心流。", "Hacker News"],
  ["OpenClaw 用于约会", "自动化进入私人社交场景。", "TechCrunch"],
  ["严重漏洞披露量上升", "同期变化不等于因果关系。", "Epoch AI"],
].map(([title, summary, source], index) => ({ id: `news-${index + 1}`, title, summary, source, url: `https://example.com/${index + 1}` }));

const config: JobConfig = {
  reportDate: "2026-07-04", durationSeconds: 150, audience: "公开分享",
  language: "zh-CN", deckTitle: "AI 新闻报告", templateVersion: "brand-v1",
};

test("编辑规划覆盖所有新闻并形成开场与结论", () => {
  const slides = createSlidePlan(news, config);
  const covered = new Set(slides.flatMap((slide) => slide.newsIds));
  assert.ok(news.every((item) => covered.has(item.id)));
  assert.equal(slides[0].number, 1);
  assert.match(slides[0].title, /AI 新闻/);
  assert.match(slides.at(-1)!.title, /结论|跟踪/);
});

test("讲稿调整到目标语速允许范围", () => {
  const slides = fitNarrationToDuration(createSlidePlan(news, config), config.durationSeconds);
  const chars = slides.flatMap((slide) => slide.narration).join("").replace(/\s/g, "").length;
  const expected = config.durationSeconds * 5.2;
  assert.ok(chars >= expected * 0.9 && chars <= expected * 1.1, `讲稿字数 ${chars}`);
});

test("真实新闻长标题不会挤占播报时长", () => {
  const raw = JSON.parse(fs.readFileSync("examples/ai-news-2026-07-04.json", "utf8"));
  const items = raw.map((item: Omit<NewsItem, "id">, index: number) => ({ ...item, id: `news-${index + 1}` }));
  const slides = fitNarrationToDuration(createSlidePlan(items, config), config.durationSeconds);
  const chars = slides.flatMap((slide) => slide.narration).join("").replace(/\s/g, "").length;
  assert.ok(chars <= config.durationSeconds * 5.2 * 1.1, `讲稿字数 ${chars}`);
  assert.ok(items.every((item) => slides.some((slide) => slide.newsIds.includes(item.id))));
  assert.ok(slides.flatMap((slide) => slide.visibleText).every((text) => Array.from(text).length <= 40));
  assert.ok(slides.filter((slide) => slide.newsIds.length).flatMap((slide) => slide.visibleText).every((text) => /[\u4e00-\u9fff]/.test(text)));
});
