import fs from "node:fs/promises";
import path from "node:path";
import type { QAReport } from "../types.ts";

function escapeHtml(value: string): string {
  return value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

export async function writeQaReports(outputDir: string, report: QAReport): Promise<void> {
  await fs.writeFile(path.join(outputDir, "qa-report.json"), `${JSON.stringify(report, null, 2)}\n`);
  const rows = report.checks.map((check) => `<tr><td>${check.passed ? "通过" : "失败"}</td><td>${escapeHtml(check.label)}</td><td>${escapeHtml(check.detail)}</td></tr>`).join("");
  const overrides = report.overrides.length
    ? `<h2>人工放行</h2><ul>${report.overrides.map((item) => `<li>${escapeHtml(item.operator)}：${escapeHtml(item.reason)}（${escapeHtml(item.at)}）</li>`).join("")}</ul>`
    : "";
  const html = `<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>AI 新闻报告 QA</title><style>body{font:16px system-ui;margin:40px;color:#15213a}table{border-collapse:collapse;width:100%}td,th{border:1px solid #d9e3f0;padding:12px;text-align:left}.ok{color:#0798ad}.bad{color:#d83b32}</style><h1>QA 报告</h1><p class="${report.passed ? "ok" : "bad"}">${report.passed ? "全部检查通过" : "存在阻止发布的问题"}</p><table><thead><tr><th>状态</th><th>检查</th><th>说明</th></tr></thead><tbody>${rows}</tbody></table>${overrides}</html>`;
  await fs.writeFile(path.join(outputDir, "qa-report.html"), html);
}
