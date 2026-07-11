const form = document.querySelector("#job-form");
const fileInput = document.querySelector("#file");
const result = document.querySelector("#result");
const templateCards = document.querySelector("#template-cards");
const templateDescription = document.querySelector("#template-description");
const templateActive = document.querySelector("#template-active");
const templatePreviewName = document.querySelector("#template-preview-name");
const templatePreviewTags = document.querySelector("#template-preview-tags");
const templatePreviewImage = document.querySelector("#template-preview-image");
const templatePreviewCopy = document.querySelector("#template-preview-copy");
const modeRadios = document.querySelectorAll('input[name="inputMode"]');
const contentMode = document.querySelector("#content-mode");
const projectMode = document.querySelector("#project-mode");
const projectDirInput = document.querySelector("#projectDir");

const state = { templates: [], selectedTemplateId: "brand-v1", projectDirData: null };

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function fileLinks(job) {
  const names = job.status === "ready"
    ? ["release.zip", "report.pptx", "player.html", "subtitles.srt", "timeline.json", "sources.json", "qa-report.html", "preview.pdf"]
    : ["report.pptx", "player.html", "subtitles.srt", "timeline.json", "sources.json", "qa-report.html", "preview.pdf"];
  return names.map((name) => `<a href="/api/jobs/${job.id}/files/${name}">${name}</a>`).join("");
}

function currentTemplate() {
  return state.templates.find((template) => template.id === state.selectedTemplateId) ?? state.templates[0];
}

function renderTemplatePreview() {
  const template = currentTemplate();
  if (!template) return;
  templateActive.textContent = template.default ? "默认" : template.name;
  templateDescription.textContent = template.description;
  templatePreviewName.textContent = template.name;
  templatePreviewTags.textContent = template.tags.join(" · ");
  templatePreviewImage.src = template.preview;
  templatePreviewImage.alt = `${template.name} 预览`;
  templatePreviewCopy.textContent = `适合 ${template.tags.join("、")}`;
  templateCards.querySelectorAll(".template-card").forEach((card) => {
    const active = card.dataset.templateId === template.id;
    card.classList.toggle("is-active", active);
    card.setAttribute("aria-pressed", String(active));
  });
}

function renderTemplateCards() {
  templateCards.innerHTML = state.templates.map((template) => `
    <button type="button" class="template-card" data-template-id="${template.id}" aria-pressed="false">
      <div class="template-card-figure"><img src="${template.preview}" alt="${escapeHtml(template.name)} 预览"></div>
      <div class="template-card-body">
        <strong>${escapeHtml(template.name)}</strong>
        <p>${escapeHtml(template.description)}</p>
        <div class="template-card-tags">${template.tags.map((tag) => `<span class="template-chip">${escapeHtml(tag)}</span>`).join("")}</div>
      </div>
    </button>
  `).join("");
  renderTemplatePreview();
}

function selectTemplate(templateId) {
  state.selectedTemplateId = templateId;
  renderTemplatePreview();
}

async function loadTemplates() {
  const response = await fetch("/api/templates");
  if (!response.ok) throw new Error(`模板接口请求失败：${response.status}`);
  const data = await response.json();
  state.templates = data.templates;
  const defaultTemplate = state.templates.find((template) => template.default) ?? state.templates[0];
  state.selectedTemplateId = defaultTemplate?.id ?? "brand-v1";
  renderTemplateCards();
}

fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  if (!file) return;
  document.querySelector("#file-name").textContent = file.name;
  document.querySelector("#format").value = file.name.endsWith(".json") ? "json" : "markdown";
  document.querySelector("#content").value = await file.text();
});

modeRadios.forEach((radio) => {
  radio.addEventListener("change", () => {
    const isProject = document.querySelector('input[name="inputMode"]:checked').value === "project";
    contentMode.classList.toggle("hidden", isProject);
    projectMode.classList.toggle("hidden", !isProject);
    document.querySelector("#content").required = !isProject;
  });
});

projectDirInput.addEventListener("change", async () => {
  const files = projectDirInput.files;
  if (!files || !files.length) return;
  let selectedJson = null;
  let contextJson = null;
  for (const file of files) {
    if (file.webkitRelativePath.endsWith("sources/selected.json")) selectedJson = JSON.parse(await file.text());
    if (file.webkitRelativePath.endsWith("analysis/news_context.json")) contextJson = JSON.parse(await file.text());
  }
  if (!selectedJson) { document.querySelector("#project-dir-name").textContent = "未找到 sources/selected.json"; return; }
  // selected.json 可能是 { items: [...] } 或直接数组
  const sources = Array.isArray(selectedJson) ? selectedJson : (selectedJson.items ?? []);
  if (!sources.length) { document.querySelector("#project-dir-name").textContent = "selected.json 为空"; return; }
  state.projectDirData = { sources, contexts: contextJson };
  document.querySelector("#project-dir-name").textContent = `已加载 ${sources.length} 条新闻${contextJson ? "，含 enrichment 数据" : ""}`;
});

templateCards.addEventListener("click", (event) => {
  const target = event.target;
  if (!(target instanceof Element)) return;
  const card = target.closest(".template-card");
  if (!card) return;
  selectTemplate(card.dataset.templateId);
});

async function renderJob(job) {
  result.classList.remove("hidden");
  const warning = job.status !== "ready";
  const retryable = job.status === "failed" && job.stages.some((stage) => stage.id === "render" && stage.status === "completed");
  result.innerHTML = `<div class="status"><div><p class="eyebrow">JOB ${job.id}</p><h2>${job.status === "ready" ? "发布包已就绪" : job.status === "review_required" ? "需要人工审核" : "任务未完成"}</h2></div><span class="badge ${warning ? "warn" : ""}">${job.status}</span></div><div class="stages">${job.stages.map((stage) => `<div class="stage ${stage.status}"><strong>${stage.id}</strong><br>${stage.status}${stage.detail ? `<br><small>${stage.detail}</small>` : ""}</div>`).join("")}</div>${job.error ? `<p class="badge warn">${job.error}</p>` : ""}${retryable ? `<button id="retry">重试 QA 与打包</button>` : ""}<div class="downloads">${job.status === "failed" ? "" : fileLinks(job)}</div><div id="preview" class="previews"></div>${job.status === "review_required" ? `<div class="approval"><h3>人工放行未核验来源</h3><div class="grid"><label>操作者<input id="operator" value="editor"></label><label>放行原因<input id="reason" placeholder="说明人工核验方式" required></label></div><button id="approve">确认放行并生成发布包</button></div>` : ""}`;
  if (job.status !== "failed") {
    const names = await fetch(`/api/jobs/${job.id}/previews`).then((response) => response.json());
    document.querySelector("#preview").innerHTML = names.map((name) => `<img src="/api/jobs/${job.id}/files/slides/${name}" alt="${name}">`).join("");
  }
  document.querySelector("#approve")?.addEventListener("click", async () => {
    const body = { operator: document.querySelector("#operator").value, reason: document.querySelector("#reason").value };
    const next = await fetch(`/api/jobs/${job.id}/approve`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }).then((response) => response.json());
    await renderJob(next);
  });
  document.querySelector("#retry")?.addEventListener("click", async () => {
    const next = await fetch(`/api/jobs/${job.id}/retry`, { method: "POST" }).then((response) => response.json());
    await renderJob(next);
  });
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = document.querySelector("#submit");
  button.disabled = true;
  button.textContent = "生成中…";
  const config = {
    reportDate: document.querySelector("#reportDate").value,
    durationSeconds: Number(document.querySelector("#duration").value),
    audience: document.querySelector("#audience").value,
    language: "zh-CN",
    deckTitle: document.querySelector("#deckTitle").value,
    templateVersion: state.selectedTemplateId,
  };
  const isProject = document.querySelector('input[name="inputMode"]:checked').value === "project";
  try {
    let job;
    if (isProject) {
      if (!state.projectDirData) throw new Error("请先选择项目目录");
      job = await fetch("/api/jobs/project-upload", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ ...state.projectDirData, config }) }).then((response) => response.json());
    } else {
      const payload = {
        format: document.querySelector("#format").value,
        content: document.querySelector("#content").value,
        config,
      };
      job = await fetch("/api/jobs", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) }).then((response) => response.json());
    }
    history.replaceState(null, "", `?job=${job.id}`);
    await renderJob(job);
  } catch (error) {
    result.classList.remove("hidden");
    result.textContent = `生成失败：${error.message}`;
  } finally {
    button.disabled = false;
    button.textContent = "生成 PPT 与字幕";
  }
});

const existingJob = new URLSearchParams(location.search).get("job");
loadTemplates().then(() => {
  if (existingJob) {
    fetch(`/api/jobs/${existingJob}`).then((response) => response.json()).then(renderJob).catch((error) => {
      result.classList.remove("hidden");
      result.textContent = `任务加载失败：${error.message}`;
    });
  }
}).catch((error) => {
  templateCards.innerHTML = `<p class="badge warn">模板加载失败：${escapeHtml(error.message)}</p>`;
  templateDescription.textContent = "模板列表暂不可用";
  templatePreviewName.textContent = "模板加载失败";
  templatePreviewTags.textContent = "";
  templatePreviewCopy.textContent = "";
});
