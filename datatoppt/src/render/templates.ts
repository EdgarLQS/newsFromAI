const TEMPLATE_IDS = ["brand-v1", "editorial-v1", "signal-v1"] as const;

export type TemplateId = typeof TEMPLATE_IDS[number];

export interface TemplateDefinition {
  id: TemplateId;
  name: string;
  description: string;
  tags: string[];
  default: boolean;
  preview: string;
  theme: TemplateTheme;
}

interface TemplateTheme {
  palette: [string, string, string, string];
  pageBackground: string;
  chromeColor: string;
  chromeMuted: string;
  footerColor: string;
  titleColor: string;
  claimColor: string;
  cardFill: string;
  cardLine: string;
  cardAccent: string;
  coverVariant: "classic" | "split" | "banner";
  coverBand: string;
  coverPanel: string;
  coverOrbit: string;
  coverLabel: string;
  coverSecondary: string;
  previewBackground: string;
}

function encodePreview(svg: string): string {
  return `data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}`;
}

function escapeXml(value: string): string {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

function previewSvg(template: Pick<TemplateDefinition, "name" | "description" | "tags" | "theme">): string {
  const [a, b] = template.theme.palette;
  const tag = template.tags[0] ?? "模板";
  const svgClassic = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">
      <rect width="960" height="540" rx="36" fill="${template.theme.previewBackground}"/>
      <rect x="0" y="0" width="24" height="540" fill="${a}"/>
      <circle cx="780" cy="132" r="118" fill="${b}" opacity=".16"/>
      <rect x="64" y="72" width="226" height="28" rx="14" fill="${b}"/>
      <rect x="64" y="136" width="450" height="18" rx="9" fill="${template.theme.chromeMuted}" opacity=".4"/>
      <rect x="64" y="178" width="372" height="18" rx="9" fill="${template.theme.chromeMuted}" opacity=".25"/>
      <rect x="64" y="248" width="240" height="152" rx="24" fill="#ffffff" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <rect x="332" y="248" width="240" height="152" rx="24" fill="#ffffff" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <rect x="600" y="248" width="296" height="152" rx="24" fill="#ffffff" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <rect x="64" y="428" width="520" height="18" rx="9" fill="${template.theme.chromeMuted}" opacity=".35"/>
      <text x="64" y="500" font-family="PingFang SC, sans-serif" font-size="26" font-weight="700" fill="${template.theme.titleColor}">${escapeXml(template.name)}</text>
      <text x="64" y="466" font-family="PingFang SC, sans-serif" font-size="18" fill="${template.theme.chromeMuted}">${escapeXml(template.description)}</text>
      <text x="808" y="122" text-anchor="middle" font-family="PingFang SC, sans-serif" font-size="48" font-weight="700" fill="${a}">AI</text>
      <text x="808" y="184" text-anchor="middle" font-family="PingFang SC, sans-serif" font-size="18" fill="${template.theme.chromeMuted}">${escapeXml(tag)}</text>
    </svg>`;
  const svgSplit = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">
      <rect width="960" height="540" rx="36" fill="${template.theme.previewBackground}"/>
      <rect x="0" y="0" width="344" height="540" fill="${template.theme.coverBand}"/>
      <rect x="344" y="0" width="616" height="540" fill="${template.theme.coverPanel}"/>
      <rect x="56" y="70" width="206" height="30" rx="15" fill="${template.theme.coverSecondary}"/>
      <text x="64" y="143" font-family="PingFang SC, sans-serif" font-size="28" font-weight="700" fill="#ffffff">${escapeXml(template.name)}</text>
      <text x="64" y="189" font-family="PingFang SC, sans-serif" font-size="18" fill="#f1f1f1">${escapeXml(template.description)}</text>
      <text x="64" y="266" font-family="PingFang SC, sans-serif" font-size="58" font-weight="700" fill="#ffffff">AI</text>
      <circle cx="736" cy="128" r="100" fill="${template.theme.coverOrbit}" opacity=".2"/>
      <rect x="414" y="86" width="446" height="24" rx="12" fill="${template.theme.coverLabel}"/>
      <rect x="414" y="126" width="378" height="24" rx="12" fill="${template.theme.chromeMuted}" opacity=".28"/>
      <rect x="414" y="228" width="162" height="168" rx="24" fill="${template.theme.cardFill}" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <rect x="596" y="228" width="162" height="168" rx="24" fill="${template.theme.cardFill}" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <rect x="778" y="228" width="132" height="168" rx="24" fill="${template.theme.cardFill}" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <text x="486" y="332" text-anchor="middle" font-family="PingFang SC, sans-serif" font-size="30" font-weight="700" fill="${template.theme.cardAccent}">03</text>
      <text x="668" y="332" text-anchor="middle" font-family="PingFang SC, sans-serif" font-size="30" font-weight="700" fill="${template.theme.cardAccent}">04</text>
      <text x="844" y="332" text-anchor="middle" font-family="PingFang SC, sans-serif" font-size="30" font-weight="700" fill="${template.theme.cardAccent}">05</text>
      <rect x="414" y="428" width="440" height="18" rx="9" fill="${template.theme.chromeMuted}" opacity=".32"/>
      <text x="414" y="490" font-family="PingFang SC, sans-serif" font-size="18" fill="${template.theme.chromeMuted}">${escapeXml(tag)}</text>
    </svg>`;
  const svgBanner = `
    <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 540">
      <rect width="960" height="540" rx="36" fill="${template.theme.previewBackground}"/>
      <rect x="0" y="0" width="960" height="128" fill="${a}"/>
      <rect x="56" y="44" width="202" height="28" rx="14" fill="${template.theme.coverSecondary}" opacity=".95"/>
      <text x="64" y="212" font-family="PingFang SC, sans-serif" font-size="58" font-weight="700" fill="${template.theme.titleColor}">${escapeXml(template.name)}</text>
      <text x="64" y="258" font-family="PingFang SC, sans-serif" font-size="18" fill="${template.theme.chromeMuted}">${escapeXml(template.description)}</text>
      <rect x="64" y="302" width="194" height="132" rx="22" fill="${template.theme.cardFill}" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <rect x="284" y="302" width="194" height="132" rx="22" fill="${template.theme.cardFill}" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <rect x="504" y="302" width="194" height="132" rx="22" fill="${template.theme.cardFill}" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <rect x="724" y="302" width="172" height="132" rx="22" fill="${template.theme.cardFill}" stroke="${template.theme.cardLine}" stroke-width="4"/>
      <circle cx="808" cy="188" r="92" fill="${b}" opacity=".15"/>
      <rect x="64" y="468" width="480" height="16" rx="8" fill="${template.theme.chromeMuted}" opacity=".3"/>
      <text x="64" y="510" font-family="PingFang SC, sans-serif" font-size="18" fill="${template.theme.chromeMuted}">${escapeXml(tag)}</text>
    </svg>`;
  return template.theme.coverVariant === "split" ? svgSplit : template.theme.coverVariant === "banner" ? svgBanner : svgClassic;
}

function makeTemplate(definition: Omit<TemplateDefinition, "preview">): TemplateDefinition {
  const preview = encodePreview(previewSvg(definition));
  return { ...definition, preview };
}

const TEMPLATES: TemplateDefinition[] = [
  makeTemplate({
    id: "brand-v1",
    name: "品牌基线",
    description: "与现有输出一致，稳重、清晰，适合通用报告。",
    tags: ["通用", "稳重"],
    default: true,
    theme: {
      palette: ["#1467C9", "#0798AD", "#F47A0B", "#6546A6"],
      pageBackground: "#F5F8FC",
      chromeColor: "#0B2559",
      chromeMuted: "#536078",
      footerColor: "#536078",
      titleColor: "#0B2559",
      claimColor: "#1467C9",
      cardFill: "#FFFFFF",
      cardLine: "#D9E3F0",
      cardAccent: "#1467C9",
      coverVariant: "classic",
      coverBand: "#1467C9",
      coverPanel: "#EAF3FF",
      coverOrbit: "#C7DCF6",
      coverLabel: "#1467C9",
      coverSecondary: "#EAF3FF",
      previewBackground: "#F5F8FC",
    },
  }),
  makeTemplate({
    id: "editorial-v1",
    name: "编辑锐化",
    description: "更适合深色场景和高对比标题，风格更凌厉。",
    tags: ["高对比", "深色"],
    default: false,
    theme: {
      palette: ["#111111", "#D6A11E", "#2E2E2E", "#F4F1E8"],
      pageBackground: "#F4F1E8",
      chromeColor: "#111111",
      chromeMuted: "#6C6555",
      footerColor: "#6C6555",
      titleColor: "#111111",
      claimColor: "#D6A11E",
      cardFill: "#1D1D1D",
      cardLine: "#3D3523",
      cardAccent: "#D6A11E",
      coverVariant: "split",
      coverBand: "#111111",
      coverPanel: "#1D1D1D",
      coverOrbit: "#D6A11E",
      coverLabel: "#D6A11E",
      coverSecondary: "#3D3523",
      previewBackground: "#F4F1E8",
    },
  }),
  makeTemplate({
    id: "signal-v1",
    name: "信号清亮",
    description: "更明亮、轻盈，适合强调结构和摘要感。",
    tags: ["清爽", "结构化"],
    default: false,
    theme: {
      palette: ["#0B3B2E", "#1EC0A4", "#2E9F8F", "#E9FFF8"],
      pageBackground: "#E9FFF8",
      chromeColor: "#0B3B2E",
      chromeMuted: "#4D766E",
      footerColor: "#4D766E",
      titleColor: "#0B3B2E",
      claimColor: "#1EC0A4",
      cardFill: "#FFFFFF",
      cardLine: "#BFE9DF",
      cardAccent: "#1EC0A4",
      coverVariant: "banner",
      coverBand: "#0B3B2E",
      coverPanel: "#FFFFFF",
      coverOrbit: "#1EC0A4",
      coverLabel: "#0B3B2E",
      coverSecondary: "#E9FFF8",
      previewBackground: "#E9FFF8",
    },
  }),
];

export const defaultTemplateId: TemplateId = TEMPLATES.find((template) => template.default)?.id ?? "brand-v1";

export function listTemplates(): TemplateDefinition[] {
  return TEMPLATES.map((template) => ({ ...template, tags: [...template.tags] }));
}

export function resolveTemplateDefinition(templateVersion?: string): TemplateDefinition {
  return TEMPLATES.find((template) => template.id === templateVersion) ?? TEMPLATES.find((template) => template.default) ?? TEMPLATES[0];
}
