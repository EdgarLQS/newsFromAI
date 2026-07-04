import type { SlidePlan } from "../types.ts";

const EXPANSIONS = [
  "判断一项人工智能能力是否成熟，关键不是演示效果，而是能否稳定服务真实任务。",
  "对公开分享而言，需要把报道事实、社区观点和编辑判断明确区分。",
  "这些变化说明，模型能力只是起点，后续还要接受成本、组织和风险的共同检验。",
  "值得持续观察的不是单次发布，而是相关能力能否形成可复现的工作流程。",
  "当应用进入更多场景，用户知情、平台规则和安全责任也需要同步完善。",
  "开发者真正关心的是工具能否减少切换和审查负担，而不是只提高生成速度。",
  "资本继续关注优质公司，但人才保留和组织效率正在成为同样重要的竞争因素。",
  "本地部署的价值主要体现在数据、成本、时延和运行边界更可控制。",
  "因此，后续跟踪应从产品发布延伸到工程指标、用户反馈和风险事件。",
];

function countChars(slides: SlidePlan[]): number {
  return slides.flatMap((slide) => slide.narration).join("").replace(/\s/g, "").length;
}

export function fitNarrationToDuration(slides: SlidePlan[], durationSeconds: number): SlidePlan[] {
  const result = structuredClone(slides);
  const min = Math.floor(durationSeconds * 5.2 * 0.9);
  const max = Math.ceil(durationSeconds * 5.2 * 1.1);
  if (countChars(result) > max) throw new Error("讲稿超过目标时长，请缩短新闻摘要");
  let expansion = 0;
  while (countChars(result) < min && expansion < EXPANSIONS.length) {
    const target = result[2 + (expansion % Math.max(1, result.length - 3))] ?? result.at(-1)!;
    target.narration.push(EXPANSIONS[expansion]);
    expansion += 1;
  }
  let generated = 0;
  while (countChars(result) < min && generated < 20) {
    const target = result[2 + (generated % Math.max(1, result.length - 3))] ?? result.at(-1)!;
    const sentence = `对于${target.title}，后续需要继续验证${target.claim}能否在真实场景中持续成立。`;
    if (countChars(result) + sentence.replace(/\s/g, "").length > max) break;
    target.narration.push(sentence);
    generated += 1;
  }
  if (countChars(result) < min) throw new Error("新闻信息不足以支撑目标时长");
  return result;
}
