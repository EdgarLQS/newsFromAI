const form = document.querySelector("#job-form");
const fileInput = document.querySelector("#file");
const result = document.querySelector("#result");

fileInput.addEventListener("change", async () => {
  const file = fileInput.files[0];
  if (!file) return;
  document.querySelector("#file-name").textContent = file.name;
  document.querySelector("#format").value = file.name.endsWith(".json") ? "json" : "markdown";
  document.querySelector("#content").value = await file.text();
});

function fileLinks(job) {
  const names = job.status === "ready"
    ? ["release.zip", "report.pptx", "subtitles.srt", "timeline.json", "sources.json", "qa-report.html", "preview.pdf"]
    : ["report.pptx", "subtitles.srt", "timeline.json", "sources.json", "qa-report.html", "preview.pdf"];
  return names.map((name) => `<a href="/api/jobs/${job.id}/files/${name}">${name}</a>`).join("");
}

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
  const payload = {
    format: document.querySelector("#format").value,
    content: document.querySelector("#content").value,
    config: {
      reportDate: document.querySelector("#reportDate").value,
      durationSeconds: Number(document.querySelector("#duration").value),
      audience: document.querySelector("#audience").value,
      language: "zh-CN",
      deckTitle: document.querySelector("#deckTitle").value,
      templateVersion: "brand-v1",
    },
  };
  try {
    const job = await fetch("/api/jobs", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) }).then((response) => response.json());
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
if (existingJob) {
  fetch(`/api/jobs/${existingJob}`).then((response) => response.json()).then(renderJob).catch((error) => {
    result.classList.remove("hidden");
    result.textContent = `任务加载失败：${error.message}`;
  });
}
