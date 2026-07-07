const sourceInput = document.querySelector("#sourceDir");
const recentPaths = document.querySelector("#recentPaths");
const inspectButton = document.querySelector("#inspectButton");
const createButton = document.querySelector("#createButton");
const message = document.querySelector("#message");
const checks = document.querySelector("#checks");
const jobStatus = document.querySelector("#jobStatus");
const downloads = document.querySelector("#downloads");
const RECENT_PATHS_KEY = "ppttovideo.recentPaths";
const MAX_RECENT_PATHS = 8;

let latestInspection = null;
let activeJobId = null;
let pollTimer = null;

const storedRecentPaths = loadRecentPaths();
renderRecentPaths(storedRecentPaths);
if (storedRecentPaths[0]) {
  sourceInput.value = storedRecentPaths[0];
}
inspectButton.addEventListener("click", inspect);
createButton.addEventListener("click", createJob);

async function inspect() {
  setMessage("正在检查素材...");
  createButton.disabled = true;
  downloads.innerHTML = "";
  try {
    const report = await postJson("/api/inspect", { sourceDir: sourceInput.value.trim() });
    latestInspection = report;
    renderChecks(report.checks);
    createButton.disabled = !report.passed;
    setMessage(report.passed ? "素材检查通过；生成视频时会单独校验 TTS Key。" : "素材检查未通过，请按提示修复。" );
    if (report.passed) saveRecentPath(sourceInput.value.trim());
  } catch (error) {
    setMessage(error.message);
  }
}

async function createJob() {
  if (!latestInspection?.passed) return;
  setMessage("任务已提交，正在后台生成...");
  createButton.disabled = true;
  try {
    const state = await postJson("/api/jobs", { sourceDir: sourceInput.value.trim() });
    activeJobId = state.id;
    renderJob(state);
    startPolling();
  } catch (error) {
    setMessage(error.message);
    createButton.disabled = false;
  }
}

function startPolling() {
  clearInterval(pollTimer);
  pollTimer = setInterval(async () => {
    if (!activeJobId) return;
    try {
      const state = await getJson(`/api/jobs/${activeJobId}`);
      renderJob(state);
      if (state.status === "ready" || state.status === "failed") {
        clearInterval(pollTimer);
        createButton.disabled = latestInspection?.passed ? false : true;
      }
    } catch (error) {
      setMessage(error.message);
      clearInterval(pollTimer);
    }
  }, 1000);
}

function renderChecks(items) {
  checks.innerHTML = "";
  for (const item of items) {
    const li = document.createElement("li");
    li.className = item.status;
    li.innerHTML = `<strong>${escapeHtml(item.label)}</strong> · ${escapeHtml(item.status)}<br>${escapeHtml(item.detail)}`;
    checks.append(li);
  }
}

function renderJob(state) {
  jobStatus.textContent = state.status === "failed"
    ? `失败：${state.error || "未知错误"}`
    : `任务 ${state.id}：${state.status}`;
  downloads.innerHTML = "";
  if (state.status !== "ready") return;
  for (const name of ["video.mp4", "subtitles.srt", "narration.m4a", "timeline.json", "qa-report.json"]) {
    if (!state.artifacts?.[name]) continue;
    const link = document.createElement("a");
    link.href = `/api/jobs/${state.id}/files/${name}`;
    link.textContent = name;
    link.download = name;
    downloads.append(link);
  }
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  return parseJsonResponse(response);
}

async function getJson(url) {
  return parseJsonResponse(await fetch(url));
}

async function parseJsonResponse(response) {
  const payload = await response.json();
  if (!response.ok) throw new Error(`${payload.error || response.statusText}${payload.suggestion ? `：${payload.suggestion}` : ""}`);
  return payload;
}

function setMessage(text) { message.textContent = text; }
function loadRecentPaths() {
  try {
    const parsed = JSON.parse(localStorage.getItem(RECENT_PATHS_KEY) || "[]");
    return Array.isArray(parsed) ? parsed.filter((item) => typeof item === "string" && item.trim()) : [];
  } catch {
    return [];
  }
}

function saveRecentPath(value) {
  const current = loadRecentPaths();
  const next = [value, ...current.filter((item) => item !== value)].slice(0, MAX_RECENT_PATHS);
  localStorage.setItem(RECENT_PATHS_KEY, JSON.stringify(next));
  renderRecentPaths(next);
}

function renderRecentPaths(items) {
  recentPaths.innerHTML = "";
  for (const item of items) {
    const option = document.createElement("option");
    option.value = item;
    recentPaths.append(option);
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[char]));
}
