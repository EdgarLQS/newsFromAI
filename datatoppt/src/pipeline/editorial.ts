import type { JobConfig, NewsItem, SlidePlan } from "../types.ts";

const GROUPS = [
  { name: "大厂动态", words: ["Meta", "OpenAI", "Agent", "大厂"], claim: "大厂同时面对工程落差与治理压力" },
  { name: "资本与人才", words: ["Wayve", "估值", "回购", "融资", "人才"], claim: "资本竞争正在延伸到人才保留" },
  { name: "开发者工具", words: ["LLM", "编码", "GitHub", "Hacker", "开发者"], claim: "工具价值取决于控制力与工作流融合" },
  { name: "应用与安全", words: ["漏洞", "安全", "OpenClaw", "约会", "社交"], claim: "应用边界扩张要求治理同步前置" },
];

function groupFor(item: NewsItem): typeof GROUPS[number] {
  const haystack = `${item.title} ${item.summary} ${item.source} ${item.tags?.join(" ") ?? ""}`.toLowerCase();
  return GROUPS.find((group) => group.words.some((word) => haystack.includes(word.toLowerCase()))) ?? GROUPS[2];
}

function shortLabel(value: string, limit = 40): string {
  const chars = Array.from(value);
  return chars.length <= limit ? value : `${chars.slice(0, limit - 1).join("")}…`;
}

function topicSlide(group: typeof GROUPS[number], items: NewsItem[], number: number): SlidePlan {
  const facts = items.map((item) => item.contentExcerpt ?? item.summary);
  const authorsByItem: Record<string, string[]> = {};
  const tagsByItem: Record<string, string[]> = {};
  const imagesByItem: Record<string, string[]> = {};
  for (const item of items) {
    if (item.authors?.length) authorsByItem[item.id] = item.authors;
    if (item.tags?.length) tagsByItem[item.id] = item.tags;
    if (item.imageCandidates?.length) imagesByItem[item.id] = item.imageCandidates;
  }
  // Richer card text: summary + author + tags
  const visibleText = items.map((item) => {
    const summary = shortLabel(item.summary);
    const authorLine = item.authors?.length ? `\nby ${item.authors.slice(0, 2).join(", ")}${item.authors.length > 2 ? " et al." : ""}` : "";
    const tagLine = item.tags?.length ? `\n🏷 ${item.tags.slice(0, 3).join(", ")}` : "";
    return `${summary}${authorLine}${tagLine}`;
  });
  const slide: SlidePlan = {
    number, title: group.name, claim: group.claim, newsIds: items.map((item) => item.id),
    visibleText,
    narration: [`${group.name}方面，${facts.join("同时，")}`, `${group.claim}。`],
  };
  if (Object.keys(authorsByItem).length) slide.authorsByItem = authorsByItem;
  if (Object.keys(tagsByItem).length) slide.tagsByItem = tagsByItem;
  if (Object.keys(imagesByItem).length) slide.imagesByItem = imagesByItem;
  return slide;
}

export function createSlidePlan(news: NewsItem[], config: JobConfig): SlidePlan[] {
  const grouped = new Map(GROUPS.map((group) => [group.name, [] as NewsItem[]]));
  for (const item of news) grouped.get(groupFor(item).name)!.push(item);
  const slides: SlidePlan[] = [{
    number: 1, title: config.deckTitle, claim: "AI 正从能力展示进入落地检验期", newsIds: [],
    visibleText: [`${news.length} 条已筛选新闻`, `${config.durationSeconds} 秒公开分享`],
    narration: ["大家好，本次汇报关注人工智能行业的最新变化。", "这些信息共同指向一个趋势：行业关注点正在从能力展示转向真实落地。"],
  }];
  slides.push({
    number: 2, title: "本期总览", claim: "新闻集中在四类落地问题", newsIds: [],
    visibleText: GROUPS.filter((group) => grouped.get(group.name)!.length).map((group) => group.name),
    narration: ["本期信息分为大厂动态、资本与人才、开发者工具、应用与安全四个方向。", "我们不仅看发生了什么，也关注这些变化对真实落地意味着什么。"],
  });
  for (const group of GROUPS) {
    const items = grouped.get(group.name)!;
    if (items.length) slides.push(topicSlide(group, items, slides.length + 1));
  }
  slides.push({
    number: slides.length + 1, title: "结论与跟踪", claim: "落地质量将比能力演示更能拉开差距", newsIds: [],
    visibleText: ["工程稳定性", "组织能力", "场景整合", "风险控制"],
    narration: ["综合来看，未来竞争不只看模型能力。", "工程稳定性、组织能力、场景整合和风险控制，将共同决定人工智能的落地质量。"],
  });
  return slides;
}
