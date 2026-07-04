/** presentation.js — Live news report page (v0.30)
 *
 * ES Module that loads live data from /api/synthesis/live,
 * polls /api/synthesis/version every 5s, and downloads a validated
 * structured JSON array from /api/synthesis/export.
 */

const POLL_INTERVAL_MS = 5000;
let pollTimer = null;
let lastVersion = 0;
let lastSynthesisStatus = "";

export async function loadReport() {
  const root = document.getElementById("presentationRoot");
  if (!root) return;
  bindActions(root);
  setLoading(root);
  try {
    const data = await apiGet(`/api/synthesis/live${buildDateQuery()}`);
    renderReport(root, data);
    startPolling();
  } catch (err) {
    setError(root, err.message || "加载报告失败");
  }
}

function startPolling() {
  stopPolling();
  pollTimer = setInterval(async () => {
    try {
      const versionData = await apiGet(`/api/synthesis/version${buildDateQuery()}`);
      const nextVersion = versionData.version || 0;
      const nextSynthesisStatus = versionData.synthesis_status || "not_started";
      if (nextVersion !== lastVersion || nextSynthesisStatus !== lastSynthesisStatus) {
        lastVersion = nextVersion;
        lastSynthesisStatus = nextSynthesisStatus;
        loadReport();
      }
    } catch {
      // Silently ignore poll errors
    }
  }, POLL_INTERVAL_MS);
}

export function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

async function apiGet(path) {
  const resp = await fetch(path);
  if (!resp.ok) {
    const err = await resp.json().catch(() => ({ error: resp.statusText }));
    const details = Array.isArray(err.issues)
      ? `：${err.issues.map((issue) => issue.message || issue.field).join("；")}`
      : "";
    throw new Error(`${err.error || `HTTP ${resp.status}`}${details}`);
  }
  return resp.json();
}

function buildDateQuery() {
  if (typeof window === "undefined") return "";
  const params = new URLSearchParams(window.location.search);
  const date = params.get("date");
  return date ? `?date=${encodeURIComponent(date)}` : "";
}

function currentDateLabel() {
  const params = new URLSearchParams(window.location.search);
  const queryDate = params.get("date");
  if (queryDate) return queryDate;
  const dateStr = document.querySelector("#presentationRoot .presentation-header small");
  return dateStr && dateStr.textContent ? dateStr.textContent : "unknown";
}

function setLoading(root) {
  root.innerHTML =
    '<div class="presentation-loading"><div class="spinner"></div><p>正在加载报告…</p></div>';
}

function setError(root, message) {
  root.innerHTML =
    `<div class="presentation-error"><p>⚠️ ${escapeHtml(message)}</p>` +
    '<button data-action="refresh" class="btn btn-primary">重试</button></div>';
}

function showExportStatus(root, message, isError = false) {
  const existing = root.querySelector(".presentation-export-status");
  if (existing) existing.remove();
  const status = document.createElement("div");
  status.className = `presentation-export-status ${isError ? "error" : "success"}`;
  status.textContent = message;
  const actions = root.querySelector(".presentation-actions");
  if (actions) actions.insertAdjacentElement("afterend", status);
}

function bindActions(root) {
  if (root.dataset.actionsBound === "true") return;
  root.dataset.actionsBound = "true";
  root.addEventListener("click", (event) => {
    const button = event.target.closest("[data-action]");
    if (!button || !root.contains(button)) return;
    if (button.dataset.action === "refresh") loadReport();
    if (button.dataset.action === "download") downloadJson();
  });
}

export function renderReport(root, data) {
  if (data.status === "not_found") {
    root.innerHTML =
      '<div class="presentation-empty"><p>📭 暂无报告数据</p></div>';
    lastVersion = data.version || 0;
    lastSynthesisStatus = data.synthesis_status || "not_started";
    return;
  }

  lastVersion = data.version || 0;

  const synStatus = data.synthesis_status || "not_started";
  lastSynthesisStatus = synStatus;
  const synBadge = getSynthesisBadge(synStatus);
  const isClosed = data.status === "closed";
  const dateLabel = data.business_date || "";

  let html = "";

  // Header
  html += `<div class="presentation-header">
    <h1>📋 AI 新闻报告 <small>${escapeHtml(dateLabel)}</small></h1>
    <div class="presentation-meta">
      <span class="meta-version">版本 ${data.version || 0}</span>
      <span class="meta-status ${isClosed ? 'closed' : 'open'}">${isClosed ? '已关闭' : '开放中'}</span>
      <span class="meta-synthesis">摘要: ${synBadge}</span>
    </div>
  </div>`;

  // Actions bar
  html += `<div class="presentation-actions">
    <button data-action="refresh" class="btn btn-primary">🔄 刷新新闻事实</button>
    <button data-action="download" class="btn btn-secondary">📥 下载 JSON</button>
  </div>`;

  // Summary stats
  const confirmed = data.confirmed || 0;
  const totalItems = data.items || 0;
  const topicCount = data.topics ? data.topics.length : 0;
  html += `<div class="presentation-summary">
    <div class="stat-card"><span class="stat-number">${confirmed}</span><span class="stat-label">已确认</span></div>
    <div class="stat-card"><span class="stat-number">${totalItems}</span><span class="stat-label">总条目</span></div>
    <div class="stat-card"><span class="stat-number">${topicCount}</span><span class="stat-label">主题</span></div>
  </div>`;

  // Topics
  if (data.topics && data.topics.length > 0) {
    html += '<div class="presentation-topics">';
    for (const topic of data.topics) {
      html += renderTopic(topic);
    }
    html += '</div>';
  } else {
    html += '<div class="presentation-empty"><p>暂无已确认信息</p></div>';
  }

  root.innerHTML = html;
}

function renderTopic(topic) {
  const title = topic.title || "未命名主题";
  const items = topic.items || [];
  let html = `<div class="topic-card">
    <h3 class="topic-title">📌 ${escapeHtml(title)}</h3>
    <div class="topic-items">`;
  for (const item of items) {
    html += renderNewsItem(item);
  }
  html += `</div></div>`;
  return html;
}

function renderNewsItem(item) {
  const title = item.display_title || item.title || "无标题";
  const url = item.url || "";
  const source = item.source_name || "";
  const summary = item.display_summary || item.summary || "";
  const tags = item.tags || [];
  const safeUrl = isValidUrl(url) ? url : null;

  let html = `<div class="news-item">
    <div class="news-item-header">`;
  if (safeUrl) {
    html += `<a href="${escapeAttr(safeUrl)}" target="_blank" rel="noopener noreferrer" class="news-item-title">${escapeHtml(title)}</a>`;
  } else {
    html += `<span class="news-item-title">${escapeHtml(title)}</span>`;
  }
  html += `<span class="news-item-source">${escapeHtml(source)}</span>`;
  if (safeUrl) {
    html += `<a href="${escapeAttr(safeUrl)}" target="_blank" rel="noopener noreferrer" class="news-item-original-link">原文链接 ↗</a>`;
  }
  html += `</div>
    <div class="news-item-summary">${escapeHtml(summary)}</div>`;

  if (item.translation_status && item.translation_status !== "success") {
    html += `<div class="news-item-note">翻译状态：${escapeHtml(item.translation_status)}</div>`;
  }

  if (tags.length > 0) {
    html += '<div class="news-item-tags">';
    for (const tag of tags) {
      html += `<span class="tag">${escapeHtml(tag)}</span>`;
    }
    html += '</div>';
  }

  html += '</div>';
  return html;
}

function getSynthesisBadge(status) {
  const map = {
    ready: '<span class="badge badge-success">已就绪</span>',
    running: '<span class="badge badge-info">生成中…</span>',
    pending: '<span class="badge badge-warning">等待生成</span>',
    failed: '<span class="badge badge-error">生成失败</span>',
    not_started: '<span class="badge badge-muted">未开始</span>',
  };
  return map[status] || `<span class="badge badge-muted">${escapeHtml(status)}</span>`;
}

// ─── JSON Export ────────────────────────────────────────

export async function downloadJson() {
  const root = document.getElementById("presentationRoot");
  if (!root) return;

  try {
    const data = await apiGet(`/api/synthesis/export${buildDateQuery()}`);
    const json = JSON.stringify(data, null, 2);
    const blob = new Blob([json], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ai-news-report-${currentDateLabel()}.json`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
    showExportStatus(root, "JSON 导出成功");
  } catch (err) {
    showExportStatus(root, err.message || "JSON 导出失败", true);
  }
}

// ─── Helpers ─────────────────────────────────────────────

function escapeHtml(text) {
  if (typeof text !== "string") return "";
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function escapeAttr(text) {
  if (typeof text !== "string") return "";
  return text.replace(/&/g, "&amp;").replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function isValidUrl(url) {
  if (typeof url !== "string") return false;
  try {
    const u = new URL(url);
    return u.protocol === "http:" || u.protocol === "https:";
  } catch {
    return false;
  }
}

// ─── Auto-init ──────────────────────────────────────────

if (typeof document !== "undefined") {
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", loadReport);
  } else {
    loadReport();
  }
  // Stop polling on page unload
  window.addEventListener("beforeunload", stopPolling);
  window.addEventListener("pagehide", stopPolling);
}
