// Workbench page controller
import { apiGet, apiPost } from "../core/api.js";
import { showToast } from "../core/toast.js";

const state = {
  pipeline: { status: "idle", step: null, error: null, message: null },
  candidate: { loading: false, data: null },
  trend: { loading: false, data: null, filter: "all" },
  selection: { items: new Set() },
  decisions: null,
  filters: { category: "all", tag: "all", interest: "all", source: "all", status: "all" },
};

let pollingTimer = null;
let pollingInFlight = false;
let synthesisPollingTimer = null;

export default function init() {
  bindEvents();
  loadCandidate();
  loadTrendIndex();
  loadStatus();
  startPolling();
  loadModelConfig();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init, { once: true });
} else {
  init();
}

function bindEvents() {
  const byId = (id) => document.getElementById(id);
  if (!byId("btnStartPipeline")) return;

  byId("btnStartPipeline").addEventListener("click", startPipeline);
  byId("btnRunCollect").addEventListener("click", () => runStep("collect"));
  byId("btnRunCurate").addEventListener("click", () => runStep("curate"));
  byId("btnRunLocalize").addEventListener("click", () => runStep("localize"));
  byId("btnSaveSelection").addEventListener("click", saveSelection);
  byId("btnBuildSynthesis").addEventListener("click", buildSynthesis);

  byId("advancedToggle").addEventListener("click", () => {
    byId("advancedContent").classList.toggle("show");
  });

  const healthToggle = byId("healthToggle");
  if (healthToggle) {
    healthToggle.addEventListener("click", () => {
      const content = byId("healthContent");
      const arrow = byId("healthArrow");
      content.classList.toggle("show");
      arrow.textContent = content.classList.contains("show") ? "▲" : "▼";
    });
  }

  const candidateList = byId("candidateList");
  candidateList.addEventListener("change", (event) => {
    if (event.target.classList.contains("candidate-checkbox")) {
      const itemId = event.target.dataset.id;
      if (itemId) toggleSelection(itemId);
    }
  });
  candidateList.addEventListener("click", (event) => {
    const decisionBtn = event.target.closest("[data-action]");
    if (decisionBtn && decisionBtn.dataset.action && decisionBtn.dataset.id) {
      saveDecision(decisionBtn.dataset.id, decisionBtn.dataset.action);
    }
  });

  bindFilterGroup("sourceFilters", "source", "source");
  bindFilterGroup("interestFilters", "interest", "interest");
  bindFilterGroup("statusFilters", "status", "status");

  const trendFilters = document.getElementById("trendFilters");
  if (trendFilters) {
    trendFilters.addEventListener("click", (event) => {
      const button = event.target.closest("[data-trend-filter]");
      if (!button) return;
      state.trend.filter = button.dataset.trendFilter || "all";
      trendFilters.querySelectorAll(".trend-pill").forEach((btn) => {
        btn.classList.toggle("active", btn === button);
      });
      renderTrendCard();
    });
  }
}

function bindFilterGroup(containerId, stateKey, datasetKey) {
  const container = document.getElementById(containerId);
  if (!container) return;
  container.addEventListener("click", (event) => {
    const button = event.target.closest(".filter-btn");
    if (!button) return;
    state.filters[stateKey] = button.dataset[datasetKey] || "all";
    container.querySelectorAll(".filter-btn").forEach((btn) => {
      btn.classList.toggle("active", btn === button);
    });
    renderCandidateList();
  });
}

function startPolling() {
  if (pollingTimer) return;
  async function poll() {
    if (pollingInFlight) {
      pollingTimer = setTimeout(poll, 500);
      return;
    }
    pollingInFlight = true;
    try {
      await loadStatus();
    } finally {
      pollingInFlight = false;
      if (state.pipeline.status === "running") {
        pollingTimer = setTimeout(poll, 2000);
      } else {
        pollingTimer = null;
      }
    }
  }
  pollingTimer = setTimeout(poll, 2000);
}

function stopPolling() {
  if (pollingTimer) {
    clearTimeout(pollingTimer);
    pollingTimer = null;
  }
}

async function loadStatus() {
  try {
    const data = await apiGet("/api/status");
    const artifacts = data.artifacts || {};
    const mapping = {
      raw_json: "statusRaw",
      candidate_json: "statusCandidate",
      localized_candidate_json: "statusLocalized",
      selected_json: "statusSelected",
      synthesis_pack_json: "statusSynthesis",
      trend_index_json: "statusTrend",
    };
    for (const [key, id] of Object.entries(mapping)) {
      const element = document.getElementById(id);
      if (element) element.classList.toggle("exists", !!artifacts[key]);
    }

    if (
      (artifacts.candidate_json || artifacts.localized_candidate_json) &&
      !state.candidate.data &&
      !state.candidate.loading
    ) {
      loadCandidate();
    } else if (
      !artifacts.candidate_json &&
      !artifacts.localized_candidate_json &&
      !state.candidate.data &&
      !state.candidate.loading
    ) {
      showCandidateWorkbenchEmptyState();
    }

    setSynthesisButtonState(!!artifacts.selected_json);
    if (artifacts.trend_index_json && !state.trend.data && !state.trend.loading) {
      loadTrendIndex();
    }
    updateTaskStatus(data.task || {});
  } catch (err) {
    console.error("Failed to load status:", err);
  }
}

function updateTaskStatus(data) {
  const prevStatus = state.pipeline.status;
  state.pipeline.status = data.status || "idle";
  state.pipeline.step = data.step;
  state.pipeline.message = data.message;
  state.pipeline.error = data.error;

  const indicator = document.getElementById("progressIndicator");
  const text = document.getElementById("progressText");
  if (!indicator || !text) return;

  if (data.status === "running") {
    indicator.className = "progress-indicator running";
    text.innerHTML = `<strong>⏳ 运行中</strong> - ${escapeHtml(data.step || "")}: ${escapeHtml(data.message || "")}`;
    indicator.classList.remove("hidden");
    disableWriteButtons(true);
    return;
  }

  if (data.status === "success" && prevStatus === "running") {
    indicator.className = "progress-indicator success";
    text.innerHTML = `<strong>✅ 完成</strong> - ${escapeHtml(data.message || "")}`;
    indicator.classList.remove("hidden");
    disableWriteButtons(false);
    stopPolling();
    state.selection.items.clear();
    loadCandidate();
    const saveBtn = document.getElementById("btnSaveSelection");
    if (saveBtn) saveBtn.disabled = true;
    return;
  }

  if (data.status === "failed" && prevStatus === "running") {
    indicator.className = "progress-indicator failed";
    text.innerHTML = `<strong>❌ 失败</strong> - ${escapeHtml(data.error || "")}`;
    indicator.classList.remove("hidden");
    disableWriteButtons(false);
    stopPolling();
    return;
  }

  indicator.classList.add("hidden");
  disableWriteButtons(false);
}

export function showCandidateWorkbenchEmptyState() {
  state.candidate.loading = false;
  state.candidate.data = null;
  state.decisions = null;
  state.selection.items.clear();

  const workbenchArea = document.getElementById("workbenchMainArea");
  if (workbenchArea) workbenchArea.style.display = "grid";
  const candidateCard = document.getElementById("candidateCard");
  if (candidateCard) candidateCard.style.display = "block";

  const legacyPreview = document.getElementById("preview" + "Card");
  if (legacyPreview) legacyPreview.style.display = "block";
  const legacyPreviewContent = document.getElementById("preview" + "Content");
  if (legacyPreviewContent) {
    legacyPreviewContent.innerHTML = `
      <div class="empty-state" style="padding: 40px 20px; text-align: center; color: #9ca3af;">
        <p>还没有可预览的信息</p>
        <p style="font-size: 0.85rem; margin-top: 8px;">采集完成后，这里会显示单条详情</p>
      </div>`;
  }

  renderCandidateList();
  renderHealthCard();
}

async function loadModelConfig() {
  try {
    const data = await apiGet("/api/settings/config");
    const element = document.getElementById("modelConfigContent");
    if (!element || !data.llm) return;
    const model = data.llm.model || "未设置";
    const baseUrl = data.llm.base_url || "";
    const statusText = data.llm.configured ? "✅ API Key 已配置" : "⚠️ API Key 未配置";
    element.replaceChildren(
      makeLine("🤖 模型:", model, true),
      makeLine("🔗", baseUrl || "未设置 Base URL"),
      makeLine("", statusText),
    );
  } catch (_err) {
    // Config snapshot is best-effort.
  }
}

async function loadTrendIndex() {
  if (state.trend.loading) return;
  state.trend.loading = true;
  renderTrendCard();

  try {
    const data = await apiGet("/api/trend");
    state.trend.data = data;
  } catch (err) {
    if (!err.message?.includes("404")) {
      console.error("Failed to load trend index:", err);
    }
    state.trend.data = null;
  } finally {
    state.trend.loading = false;
    renderTrendCard();
  }
}

function makeLine(prefix, value, emphasize = false) {
  const row = document.createElement("div");
  if (prefix) row.append(document.createTextNode(`${prefix} `));
  if (emphasize) {
    const strong = document.createElement("strong");
    strong.textContent = value;
    row.appendChild(strong);
  } else {
    row.appendChild(document.createTextNode(value));
  }
  if (prefix === "🔗") {
    row.style.fontSize = "0.85em";
    row.style.marginTop = "4px";
  }
  if (!prefix) {
    row.style.marginTop = "8px";
    row.style.fontSize = "0.85em";
  }
  return row;
}

function renderTrendCard() {
  const summary = document.getElementById("trendSummary");
  const list = document.getElementById("trendList");
  const card = document.getElementById("trendCard");
  if (!summary || !list || !card) return;

  card.style.display = "block";
  const data = state.trend.data;

  if (state.trend.loading) {
    summary.textContent = "加载中...";
    list.innerHTML = "";
    return;
  }

  if (!data || !Array.isArray(data.clusters)) {
    summary.innerHTML = "<div>还没有趋势索引，先运行 `trend` 命令。</div>";
    list.innerHTML = "";
    return;
  }

  const summaryData = data.summary || {};
  summary.innerHTML = `
    <div>日期：${escapeHtml(data.date || "")}，共 ${escapeHtml(String(summaryData.total || 0))} 个集群</div>
    <div>新出现 ${escapeHtml(String(summaryData.emerging || 0))}，升温 ${escapeHtml(String(summaryData.rising || 0))}，稳定 ${escapeHtml(String(summaryData.steady || 0))}，回落 ${escapeHtml(String(summaryData.cooling || 0))}</div>
  `;

  const clusters = data.clusters.filter((cluster) => {
    if (state.trend.filter === "all") return true;
    return cluster.trend_state === state.trend.filter;
  });
  list.innerHTML = clusters.length
    ? clusters.map(renderTrendCluster).join("")
    : "<div style='color: #64748b;'>当前筛选下没有趋势条目。</div>";
}

function renderTrendCluster(cluster) {
  const counts = Array.isArray(cluster.daily_counts)
    ? cluster.daily_counts
        .map((entry) => `${escapeHtml(entry.day || "")}: ${escapeHtml(String(entry.mentions ?? 0))}`)
        .join(" · ")
    : "";
  return `
    <div class="trend-item">
      <div class="trend-item-top">
        <div>
          <div class="trend-item-title">${escapeHtml(cluster.subject || cluster.cluster_id || "")}</div>
          <div class="trend-item-meta">${escapeHtml(cluster.trend_state || "")} · 分数 ${escapeHtml(String(cluster.trend_score ?? 0))} · 来源 ${escapeHtml(String(cluster.source_count ?? 0))}</div>
        </div>
        <div class="trend-item-meta">${escapeHtml(String(cluster.interest_score ?? 0))}</div>
      </div>
      <div class="trend-item-meta" style="margin-top: 8px;">${escapeHtml(counts)}</div>
    </div>
  `;
}

function disableWriteButtons(disabled) {
  [
    "btnStartPipeline",
    "btnRunCollect",
    "btnRunCurate",
    "btnRunLocalize",
    "btnSaveSelection",
    "btnBuildSynthesis",
  ].forEach((id) => {
    const element = document.getElementById(id);
    if (element) element.disabled = disabled;
  });
}

export function setSynthesisButtonState(hasSelection) {
  const button = document.getElementById("btnBuildSynthesis");
  if (button) button.disabled = !hasSelection;
}

export function bindDecisionActionDelegation(container, onDecision) {
  if (!container || typeof container.addEventListener !== "function") return;
  container.addEventListener("click", (event) => {
    const decisionBtn = event?.target?.closest?.("[data-action]");
    if (decisionBtn && decisionBtn.dataset.action && decisionBtn.dataset.id) {
      onDecision(decisionBtn.dataset.id, decisionBtn.dataset.action);
    }
  });
}

async function startPipeline() {
  const body = {
    force_collect: document.getElementById("forceCollect")?.checked ?? false,
    force_curate: document.getElementById("forceCurate")?.checked ?? false,
    force_localize: document.getElementById("forceLocalize")?.checked ?? false,
  };
  try {
    const data = await apiPost("/api/run-pipeline", body);
    state.pipeline.status = data.status;
    startPolling();
    loadStatus();
  } catch (err) {
    showToast(err.message?.includes("409") ? "⚠️ 已有任务正在运行，请等待完成" : `❌ 启动流程失败: ${err.message}`, err.message?.includes("409") ? "warning" : "error");
  }
}

async function runStep(step) {
  const forceMap = { collect: "forceCollect", curate: "forceCurate", localize: "forceLocalize" };
  const force = document.getElementById(forceMap[step])?.checked ?? false;
  try {
    const data = await apiPost("/api/run-step", { step, force });
    state.pipeline.status = data.status;
    startPolling();
    loadStatus();
  } catch (err) {
    showToast(err.message?.includes("409") ? "⚠️ 已有任务正在运行，请等待完成" : `❌ 执行失败: ${err.message}`, err.message?.includes("409") ? "warning" : "error");
  }
}

async function loadCandidate() {
  if (state.candidate.loading) return;
  state.candidate.loading = true;
  renderCandidateList();

  try {
    const data = await apiGet("/api/selection/candidates");
    state.candidate.data = data;
    state.decisions = {};
    for (const category of Object.values(data.categories || {})) {
      for (const item of category?.items || []) {
        if (item?.id) state.decisions[item.id] = item.decision || null;
      }
    }
    state.candidate.loading = false;
    state.selection.items.clear();
    populateSourceFilters(data);
    const workbenchArea = document.getElementById("workbenchMainArea");
    if (workbenchArea) workbenchArea.style.display = "grid";
    const candidateCard = document.getElementById("candidateCard");
    if (candidateCard) candidateCard.style.display = "block";
    renderCandidateList();
    renderHealthCard();
  } catch (err) {
    state.candidate.loading = false;
    if (err.message?.includes("404")) {
      showCandidateWorkbenchEmptyState();
    } else {
      console.error("loadCandidate error:", err);
      state.candidate.data = null;
      renderCandidateList();
    }
  }
}

function populateSourceFilters(data) {
  const container = document.getElementById("sourceFilters");
  if (!container) return;
  const sourceNames = [];
  for (const category of Object.values(data.categories || {})) {
    for (const item of category?.items || []) {
      if (item?.source_name && !sourceNames.includes(item.source_name)) sourceNames.push(item.source_name);
    }
  }
  container.innerHTML = "";
  const allButton = document.createElement("button");
  allButton.className = state.filters.source === "all" ? "filter-btn active" : "filter-btn";
  allButton.dataset.source = "all";
  allButton.textContent = "全部";
  container.appendChild(allButton);
  sourceNames.sort().forEach((name) => {
    const button = document.createElement("button");
    button.className = "filter-btn";
    button.dataset.source = name;
    button.textContent = name;
    container.appendChild(button);
  });
}

function renderInterestBadge(item) {
  if (!item.interest_level) return "";
  const level = item.interest_level;
  const score = item.interest_score ?? 0;
  const tags = item.interest_tags?.join(", ") || "";
  const reason = item.interest_reason || "";
  const cls = level === "high" ? "interest-score-high" : level === "medium" ? "interest-score-medium" : "interest-score-low";
  return `<span title="${escapeAttr(reason)}" class="interest-badge ${cls}" data-tags="${escapeAttr(tags)}">⭐ ${score}</span>`;
}

function renderDecisionButtons(item) {
  const itemId = item.id;
  const decision = state.decisions?.[itemId] || "none";
  const cls = (name, base) => (decision === name ? `${base} active` : base);
  return `
    <div class="decision-actions">
      <button class="${cls("added", "decision-btn added")}" data-action="added" data-id="${escapeAttr(itemId)}" title="加入信息整合包">✅ 加入整合</button>
      <button class="${cls("not_interested", "decision-btn not-interested")}" data-action="not_interested" data-id="${escapeAttr(itemId)}" title="不感兴趣，不加入整合">🚫 不相关</button>
      <button class="${cls("later", "decision-btn later")}" data-action="later" data-id="${escapeAttr(itemId)}" title="稍后考虑">⏰ 稍后看</button>
    </div>`;
}

function renderCandidateList() {
  const container = document.getElementById("candidateList");
  const countElement = document.getElementById("candidateCount");
  if (!container) return;

  if (state.candidate.loading) {
    container.innerHTML = `<div class="loading"><div class="spinner"></div><div>加载中...</div></div>`;
    if (countElement) countElement.textContent = "";
    return;
  }

  if (!state.candidate.data) {
    container.innerHTML = `
      <div class="empty-state" style="padding: 32px 20px; text-align: center; color: #9ca3af;">
        <p>暂无候选数据</p>
        <p style="font-size: 0.85rem; margin-top: 8px;">请先点击“开始信息采集”或“重新采集”</p>
      </div>`;
    if (countElement) countElement.textContent = "";
    return;
  }

  const items = [];
  for (const category of Object.values(state.candidate.data.categories || {})) {
    for (const item of category?.items || []) items.push(item);
  }

  const filteredItems = items.filter((item) => {
    if (!item) return false;
    const interest = item.interest_level || "not_interested";
    if (state.filters.interest !== "all" && interest !== state.filters.interest) return false;
    if (state.filters.source !== "all" && item.source_name !== state.filters.source) return false;
    const itemDecision = state.decisions?.[item.id] || "";
    if (state.filters.status === "added" && itemDecision !== "added") return false;
    if (state.filters.status === "pending" && itemDecision) return false;
    return true;
  });

  if (countElement) countElement.textContent = `${filteredItems.length}/${items.length}`;
  container.innerHTML = filteredItems.map(renderCandidateItem).join("");
  updateSaveButton();
}

function renderCandidateItem(item) {
  const isSelected = state.selection.items.has(item.id);
  const displayTitle = item.display_title || item.title || "未命名信息";
  const displaySummary = item.display_summary || item.summary || "";
  const interestBadge = renderInterestBadge(item);
  const decisionButtons = renderDecisionButtons(item);
  const existingDecision = item.decision || state.decisions?.[item.id];
  const translationBadge = item.lang === "en" ? renderTranslationBadge(item.translation_status) : "";
  const originalText = item.lang === "en" && item.display_title ? `
    <div class="original-text"><strong>原文:</strong>${escapeHtml(item.title || "")}<br>${escapeHtml(item.summary || "")}</div>` : "";
  const eventStatusText = {
    new_event: "🆕 新事件",
    ongoing_update: "🔄 持续关注",
    repeated: "🔁 重复",
    stale: "⏰ 过期",
  }[item.event_status] || item.event_status || "";
  const decisionLabels = { added: "✅ 已加入整合", not_interested: "🚫 不相关", later: "⏰ 稍后看" };
  const decisionBadge = existingDecision
    ? `<span class="decision-badge" data-decision="${escapeAttr(existingDecision)}">${decisionLabels[existingDecision] || escapeHtml(existingDecision)}</span>`
    : "";
  const link = item.url
    ? `<a href="${escapeAttr(item.url)}" target="_blank" rel="noopener noreferrer" class="candidate-link">🔗 原文链接</a>`
    : "";

  return `
    <div class="candidate-item${isSelected ? " selected" : ""}" data-id="${escapeAttr(item.id)}">
      <div class="candidate-header">
        <input type="checkbox" class="candidate-checkbox" data-id="${escapeAttr(item.id)}" ${isSelected ? "checked" : ""} aria-label="选择 ${escapeAttr(displayTitle)}">
        <div class="candidate-content">
          <div class="candidate-title">${escapeHtml(displayTitle)} ${translationBadge} ${interestBadge}</div>
          <div class="candidate-meta">
            <span>📰 ${escapeHtml(item.source_name || "未知来源")}</span>
            ${item.priority_label ? `<span class="badge badge-${escapeAttr(item.priority_label)}">${escapeHtml(item.priority_label)}</span>` : ""}
            ${eventStatusText ? `<span class="badge badge-${escapeAttr((item.event_status || "new").replace(/_update$/, ""))}">${escapeHtml(eventStatusText)}</span>` : ""}
            ${item.multi_sources?.length > 0 ? `<span>📊 ${item.multi_sources.length} 源</span>` : ""}
            ${decisionBadge}
          </div>
          <div class="candidate-summary">${escapeHtml(displaySummary)}</div>
          ${decisionButtons}
          ${link}
          ${originalText}
        </div>
      </div>
    </div>`;
}

function renderTranslationBadge(status) {
  const mapping = {
    success: { cls: "success", text: "已翻译" },
    partial: { cls: "partial", text: "部分翻译" },
    failed: { cls: "failed", text: "翻译失败" },
    pending: { cls: "pending", text: "待翻译" },
  };
  const data = mapping[status] || mapping.pending;
  return `<span class="translation-status ${data.cls}">${data.text}</span>`;
}

function renderHealthCard() {
  const healthCard = document.getElementById("healthCard");
  const healthGrid = document.getElementById("healthGrid");
  if (!healthCard || !healthGrid) return;
  const health = state.candidate.data?.health || state.candidate.data?.metadata?.health;
  if (!health) {
    healthCard.style.display = "none";
    healthGrid.innerHTML = "";
    return;
  }
  healthCard.style.display = "block";
  const stats = health.stats || health;
  const renderChips = (obj, labelFn) => {
    if (!obj || Object.keys(obj).length === 0) return '<span class="health-empty">暂无数据</span>';
    return Object.entries(obj).sort((a, b) => b[1] - a[1]).map(([key, value]) => {
      const label = labelFn ? labelFn(key) : key;
      return `<span class="health-chip">${escapeHtml(label)} (${value})</span>`;
    }).join("");
  };
  const eventLabels = { new_event: "新事件", ongoing_update: "持续关注", repeated: "重复", stale: "过期" };
  healthGrid.innerHTML = `
    <div class="health-stat"><div class="health-stat-label">候选总数</div><div class="health-stat-value">${stats.selected_pool ?? "—"}</div></div>
    <div class="health-stat"><div class="health-stat-label">无关键词拒绝</div><div class="health-stat-value">${stats.rejected_no_keyword ?? "—"}</div></div>
    <div class="health-stat"><div class="health-stat-label">推广拒绝</div><div class="health-stat-value">${stats.rejected_promotional ?? "—"}</div></div>
    <div class="health-stat"><div class="health-stat-label">总采集</div><div class="health-stat-value">${stats.total_crawled ?? "—"}</div></div>
    <div class="health-distribution" style="grid-column: 1 / -1;"><div class="health-distribution-title">来源分布</div><div class="health-distribution-items">${renderChips(stats.source_name_distribution)}</div></div>
    <div class="health-distribution" style="grid-column: 1 / -1;"><div class="health-distribution-title">事件状态分布</div><div class="health-distribution-items">${renderChips(stats.event_status_distribution, (key) => eventLabels[key] || key)}</div></div>
    <div class="health-distribution" style="grid-column: 1 / -1;"><div class="health-distribution-title">分类分布</div><div class="health-distribution-items">${renderChips(stats.category_distribution)}</div></div>`;
}

function toggleSelection(itemId) {
  if (state.selection.items.has(itemId)) {
    state.selection.items.delete(itemId);
  } else {
    state.selection.items.add(itemId);
  }
  renderCandidateList();
}

async function saveDecision(itemId, action) {
  try {
    await apiPost("/api/selection/decision", {
      item_id: itemId,
      decision: action,
      reason: action === "added" ? "适合整合" : action === "not_interested" ? "不感兴趣" : "稍后看",
    });
    state.candidate.data = null;
    await loadCandidate();
    showToast(`✅ 已标记: ${action === "added" ? "加入" : action === "not_interested" ? "跳过" : "稍后看"}`, "success");
  } catch (err) {
    showToast(err.message?.includes("409") ? "⚠️ 候选数据已变更，请刷新后重试" : `❌ 操作失败: ${err.message}`, err.message?.includes("409") ? "warning" : "error");
  }
}

function updateSaveButton() {
  const count = state.selection.items.size;
  const button = document.getElementById("btnSaveSelection");
  const hint = document.getElementById("selectionHint");
  if (!button || !hint) return;
  button.disabled = count === 0;
  if (count === 0) hint.textContent = "请选择 3-8 条信息进行整合";
  else if (count < 3 || count > 8) hint.textContent = `已选择 ${count} 条（建议 3-8 条）`;
  else hint.textContent = `已选择 ${count} 条 ✓`;
}

async function saveSelection() {
  if (state.selection.items.size === 0) return;
  try {
    const itemIds = Array.from(state.selection.items);
    const data = await apiPost("/api/selected", { items: itemIds });
    showToast(`✅ 已保存 ${data.count || itemIds.length} 条新闻`, "success");
    document.getElementById("statusSelected")?.classList.add("exists");
    state.selection.items.clear();
    renderCandidateList();
    setSynthesisButtonState(true);
  } catch (err) {
    showToast(err.message?.includes("409") ? "⚠️ 已有任务正在运行，请等待完成" : `❌ 发布失败: ${err.message}`, err.message?.includes("409") ? "warning" : "error");
  }
}

async function buildSynthesis() {
  try {
    disableWriteButtons(true);
    const data = await apiPost("/api/synthesis/build", {});
    if (data.status === "building") {
      showToast("⏳ 信息整合包生成中...", "info");
      pollSynthesisState();
    } else {
      showToast("✅ 信息整合包已生成", "success");
      window.location.assign("/presentation");
    }
  } catch (err) {
    disableWriteButtons(false);
    showToast(err.message?.includes("409") ? "⚠️ 已有任务正在运行，请等待完成" : `❌ 整合包生成失败: ${err.message}`, err.message?.includes("409") ? "warning" : "error");
  }
}

async function pollSynthesisState() {
  const maxRetries = 20;
  const backoff = [2000, 2000, 3000, 3000, 5000];
  let attempt = 0;
  const poll = async () => {
    try {
      attempt += 1;
      const response = await apiGet("/api/synthesis/state");
      if (response.status === "ready" || response.status === "partial") {
        showToast("✅ 信息整合包已生成", "success");
        window.location.assign("/presentation");
        return;
      }
      if (response.status === "failed") {
        disableWriteButtons(false);
        showToast("❌ 信息整合包生成失败", "error");
        loadStatus();
        return;
      }
      if (attempt >= maxRetries) {
        disableWriteButtons(false);
        showToast("⚠️ 整合包生成超时，请检查状态", "warning");
        return;
      }
      const delay = backoff[Math.min(attempt, backoff.length - 1)];
      synthesisPollingTimer = setTimeout(poll, delay);
    } catch (err) {
      if (attempt < maxRetries) {
        const delay = backoff[Math.min(attempt, backoff.length - 1)];
        synthesisPollingTimer = setTimeout(poll, delay);
      } else {
        disableWriteButtons(false);
        showToast("❌ 整合包状态检查失败: " + err.message, "error");
      }
    }
  };
  if (synthesisPollingTimer) clearTimeout(synthesisPollingTimer);
  poll();
}

function escapeHtml(text) {
  if (typeof text !== "string") return "";
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function escapeAttr(text) {
  if (typeof text !== "string") return "";
  return text
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
