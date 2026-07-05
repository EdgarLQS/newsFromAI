import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
import { createServer } from "../src/http/app.ts";
import { listTemplates, resolveTemplateDefinition, defaultTemplateId } from "../src/render/templates.ts";
import { renderPresentation } from "../src/render/presentation.ts";
import type { JobConfig, SlidePlan } from "../src/types.ts";

const exec = promisify(execFile);
const slides: SlidePlan[] = [{
  number: 1,
  title: "模板预览",
  claim: "先看风格再生成",
  newsIds: [],
  visibleText: ["选择模板", "查看预览"],
  narration: ["模板选择。"],
}];

const config: JobConfig = {
  reportDate: "2026-07-04",
  durationSeconds: 90,
  audience: "公开分享",
  language: "zh-CN",
  deckTitle: "模板预览",
  templateVersion: "brand-v1",
};

async function httpJson(url: string) {
  const response = await fetch(url);
  return { status: response.status, body: await response.json() };
}

test("模板目录提供三个可选模板且默认模板唯一", () => {
  const templates = listTemplates();
  assert.equal(templates.length, 3);
  assert.equal(templates[0].id, defaultTemplateId);
  assert.equal(templates.filter((template) => template.default).length, 1);
  for (const template of templates) {
    assert.match(template.preview, /^data:image\/svg\+xml;base64,/);
  }
});

test("未知模板 id 回退到默认模板", () => {
  assert.equal(resolveTemplateDefinition("nope").id, defaultTemplateId);
});

test("模板接口返回前端可直接渲染的元数据", async () => {
  const jobsRoot = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-templates-"));
  const server = createServer({ jobsRoot });
  await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
  const address = server.address();
  assert.ok(address && typeof address !== "string");
  const { status, body } = await httpJson(`http://127.0.0.1:${address.port}/api/templates`);
  assert.equal(status, 200);
  assert.equal(body.templates.length, 3);
  assert.equal(body.templates[0].default, true);
  assert.match(body.templates[0].preview, /^data:image\/svg\+xml;base64,/);
  await new Promise<void>((resolve, reject) => server.close((error) => error ? reject(error) : resolve()));
});

test("不同模板生成的 PPT 体现不同主题色", async () => {
  const dir = await fs.mkdtemp(path.join(os.tmpdir(), "ai-news-template-render-"));
  const brand = await renderPresentation(slides, { ...config, templateVersion: "brand-v1" }, path.join(dir, "brand"));
  const editorial = await renderPresentation(slides, { ...config, templateVersion: "editorial-v1" }, path.join(dir, "editorial"));
  const { stdout: brandXml } = await exec("unzip", ["-p", brand.pptxPath, "ppt/slides/slide1.xml"]);
  const { stdout: editorialXml } = await exec("unzip", ["-p", editorial.pptxPath, "ppt/slides/slide1.xml"]);
  assert.notEqual(brandXml, editorialXml);
  assert.match(editorialXml, /D6A11E|111111|F4F1E8/);
});
