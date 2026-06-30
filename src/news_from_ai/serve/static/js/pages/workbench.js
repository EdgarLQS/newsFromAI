// Workbench page controller (v0.14.7)
import { apiGet, apiPost } from "../core/api.js";
import { showToast } from "../core/toast.js";

// ─── State ────────────────────────────────────────────────

const state = {
  pipeline: {
    status: "idle",
    step: null,
    error: null,
    message: null,
  },
  candidate: {
    loading: false,
    data: null,
  },
  selection: {
    items: new Set(),
  },
  // v0.14.7: track per-item decisions from the server
  decisions: null,
  // v0.14.7: category/tag filter state
  filters: {
    category: "all",
    tag: "all",
    interest: "all",
    source: "all",
    status: "all",
  },
  // Preview state
  preview: {
    itemId: null,
  },
};

let pollingTimer = null;
let pollingInFlight = false;

// ─── Initialization ──────────────────────────────────────

export default function init() {
  bindEvents();
  loadCandidate();
  loadStatus();
  startPolling();
  loadModelConfig();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init, { once: true });
} else {
  init();
}

// ─── Event Binding ────────────────────────────────────────

function bindEvents() {
  const byId = (id) => document.getElementById(id);
  if (!byId("btnStartPipeline")) return; // guard: not on workbench page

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

  // Delegate checkbox / candidate-item clicks
  const candidateList = byId("candidateList");
  const previewContent = byId("previewContent");
  bindDecisionActionDelegation(previewContent, saveDecision);
  candidateList.addEventListener("change", (e) => {
    if (e.target.classList.contains("candidate-checkbox")) {
      const itemId = e.target.dataset.id;
      if (itemId) toggleSelection(itemId);
    }
  });
  candidateList.addEventListener("click", (e) => {
    // Handle decision button clicks
    const decisionBtn = e.target.closest("[data-action]");
    if (decisionBtn && decisionBtn.dataset.action && decisionBtn.dataset.id) {
      saveDecision(decisionBtn.dataset.id, decisionBtn.dataset.action);
      return;
    }
    const item = e.target.closest(".candidate-item");
    if (!item) return;
    // Ignore clicks on links, checkboxes, and their labels
    if (e.target.tagName === "A" || e.target.tagName === "INPUT" || e.target.closest("label") || e.target.closest("[data-action]")) return;
    const itemId = item.dataset.id;
    if (itemId) {
      // Show preview in middle panel
      showPreview(itemId);
    }
  });

  const sourceFilters = byId("sourceFilters");
  if (sourceFilters) {
    sourceFilters.addEventListener("click", (event) => {
      const button = event.target.closest(".filter-btn");
      if (!button) return;
      state.filters.source = button.dataset.source || "all";
      sourceFilters.querySelectorAll(".filter-btn").forEach((btn) => {
        btn.classList.toggle("active", btn === button);
      });
      renderCandidateList();
    });
  }

  const interestFilters = byId("interestFilters");
  if (interestFilters) {
    interestFilters.addEventListener("click", (event) => {
      const button = event.target.closest(".filter-btn");
      if (!button) return;
      state.filters.interest = button.dataset.interest || "all";
      interestFilters.querySelectorAll(".filter-btn").forEach((btn) => {
        btn.classList.toggle("active", btn === button);
      });
      renderCandidateList();
    });
  }

  const statusFilters = byId("statusFilters");
  if (statusFilters) {
    statusFilters.addEventListener("click", (event) => {
      const button = event.target.closest(".filter-btn");
      if (!button) return;
      state.filters.status = button.dataset.status || "all";
      statusFilters.querySelectorAll(".filter-btn").forEach((btn) => {
        btn.classList.toggle("active", btn === button);
      });
      renderCandidateList();
    });
  }

  // Preview tab switching
  const previewTabs = document.querySelectorAll(".preview-tab");
  previewTabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      previewTabs.forEach((t) => t.classList.remove("active"));
      tab.classList.add("active");
      const tabName = tab.dataset.tab;
      if (tabName === "synthesis") {
        renderSynthesisPreview();
      } else {
        // Re-render detail if an item is selected
        if (state.preview.itemId) {
          showPreview(state.preview.itemId);
        }
      }
    });
  });
}

// ─── Polling ──────────────────────────────────────────────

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

// ─── Status ───────────────────────────────────────────────

async function loadStatus() {
  try {
    const data = await apiGet("/api/status");
    const artifacts = data.artifacts || {};

    // Update artifact status dots
    const mapping = {
      raw_json: "statusRaw",
      candidate_json: "statusCandidate",
      localized_candidate_json: "statusLocalized",
      selected_json: "statusSelected",
      synthesis_pack_json: "statusSynthesis",
    };
    for (const [key, id] of Object.entries(mapping)) {
      const el = document.getElementById(id);
      if (el) {
        el.classList.toggle("exists", !!artifacts[key]);
      }
    }

    // Handle audio player visibility
    const audioCard = document.getElementById("audioPlayerCard");
    if (audioCard && state.pipeline.status !== "running") {
      audioCard.style.display = artifacts.audio_mp3 ? "block" : "none";
    }

    // Load candidate data if available and not already loaded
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

    // Update pipeline task status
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
    text.innerHTML = `<strong>⏳ 运行中</strong> - ${data.step || ""}: ${data.message || ""}`;
    indicator.classList.remove("hidden");
    disableWriteButtons(true);
  } else if (data.status === "success" && prevStatus === "running") {
    indicator.className = "progress-indicator success";
    text.innerHTML = `<strong>✅ 完成</strong> - ${data.message || ""}`;
    indicator.classList.remove("hidden");
    disableWriteButtons(false);
    stopPolling();

    if (data.task_type === "render-audio") {
      const audioCard = document.getElementById("audioPlayerCard");
      if (audioCard) audioCard.style.display = "block";
      const player = document.getElementById("audioPlayer");
      if (player) player.load();
    } else if (data.task_type === "export-ppt-project") {
      showToast(data.message || "PPT 项目包导出完成", "success");
    } else {
      // pipeline or run-step: refresh candidate data
      state.selection.items.clear();
      loadCandidate();
      const saveBtn = document.getElementById("btnSaveSelection");
      if (saveBtn) saveBtn.disabled = true;
    }
  } else if (data.status === "success") {
    // Stale success state — hide indicator
    indicator.classList.add("hidden");
    disableWriteButtons(false);
  } else if (data.status === "failed" && prevStatus === "running") {
    indicator.className = "progress-indicator failed";
    text.innerHTML = `<strong>❌ 失败</strong> - ${data.error || ""}`;
    indicator.classList.remove("hidden");
    disableWriteButtons(false);
    stopPolling();
  } else if (data.status === "failed") {
    indicator.classList.add("hidden");
    disableWriteButtons(false);
  } else if (data.status === "partial" && prevStatus === "running") {
    indicator.className = "progress-indicator partial";
    text.innerHTML = `<strong>⚠️ 部分完成</strong> - ${data.message || ""}`;
    indicator.classList.remove("hidden");
  } else {
    indicator.classList.add("hidden");
    disableWriteButtons(false);
  }
}

export function showCandidateWorkbenchEmptyState() {
  state.candidate.loading = false;
  state.candidate.data = null;
  state.decisions = null;
  state.selection.items.clear();
  state.preview.itemId = null;

  const workbenchArea = document.getElementById("workbenchMainArea");
  if (workbenchArea) workbenchArea.style.display = "grid";
  const candidateCard = document.getElementById("candidateCard");
  if (candidateCard) candidateCard.style.display = "block";
  const previewCard = document.getElementById("previewCard");
  if (previewCard) previewCard.style.display = "block";
  const previewContent = document.getElementById("previewContent");
  if (previewContent) {
    previewContent.innerHTML = `
      <div class="empty-state" style="padding: 40px 20px; text-align: center; color: #9ca3af;">
        <p>还没有可预览的信息</p>
        <p style="font-size: 0.85rem; margin-top: 8px;">采集完成后，这里会显示单条详情</p>
      </div>`;
  }

  renderCandidateList();
  renderHealthCard();
}

// ─── Model Config Card ────────────────────────────────────

async function loadModelConfig() {
  try {
    const data = await apiGet("/api/settings/config");
    const el = document.getElementById("modelConfigContent");
    if (!el || !data.llm) return;
    const model = data.llm.model || "未设置";
    const baseUrl = data.llm.base_url || "";
    const configured = data.llm.configured;
    const statusIcon = configured ? "✅" : "⚠️";
    const statusText = configured ? "API Key 已配置" : "API Key 未配置";
    el.replaceChildren(
      makeLine("🤖 模型:", model, true),
      makeLine("🔗", baseUrl || "未设置 Base URL"),
      makeLine("", `${statusIcon} ${statusText}`),
    );
  } catch (e) {
    // Config snapshot is best-effort
  }
}

function makeLine(prefix, value, emphasize = false) {
  const row = document.createElement("div");
  if (prefix) {
    row.append(document.createTextNode(`${prefix} `));
  }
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

// ─── Write Button Control ────────────────────────────────

function disableWriteButtons(disabled) {
  const ids = [
    "btnStartPipeline",
    "btnRunCollect",
    "btnRunCurate",
    "btnRunLocalize",
    "btnSaveSelection",
    "btnBuildSynthesis",
  ];
  ids.forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.disabled = disabled;
  });
}

export function setSynthesisButtonState(hasSelection) {
  const synBtn = document.getElementById("btnBuildSynthesis");
  if (synBtn) synBtn.disabled = !hasSelection;
}

export function bindDecisionActionDelegation(container, onDecision) {
  if (!container || typeof container.addEventListener !== "function") return;
  container.addEventListener("click", (e) => {
    const decisionBtn = e?.target?.closest?.("[data-action]");
    if (decisionBtn && decisionBtn.dataset.action && decisionBtn.dataset.id) {
      onDecision(decisionBtn.dataset.id, decisionBtn.dataset.action);
    }
  });
}

// ─── Pipeline ─────────────────────────────────────────────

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
    if (err.message?.includes("409")) {
      showToast("⚠️ 已有任务正在运行，请等待完成", "warning");
    } else {
      showToast(`❌ 启动流程失败: ${err.message}`, "error");
    }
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
    if (err.message?.includes("409")) {
      showToast("⚠️ 已有任务正在运行，请等待完成", "warning");
    } else if (err.message?.includes("400")) {
      showToast(`❌ ${err.message}`, "error");
    } else {
      showToast(`❌ 执行失败: ${err.message}`, "error");
    }
  }
}

// ─── Candidate ────────────────────────────────────────────

async function loadCandidate() {
  if (state.candidate.loading) return;

  state.candidate.loading = true;
  renderCandidateList();

  try {
    // v0.14.7: use new selection candidates API with interest matching
    const data = await apiGet("/api/selection/candidates");
    state.candidate.data = data;
    state.decisions = {};
    const categories = data.categories || {};
    for (const category of Object.values(categories)) {
      if (!category?.items) continue;
      for (const item of category.items) {
        if (item?.id) {
          state.decisions[item.id] = item.decision || null;
        }
      }
    }
    state.candidate.loading = false;
    state.selection.items.clear();

    // Populate source filters dynamically
    populateSourceFilters(data);

    const workbenchArea = document.getElementById("workbenchMainArea");
    if (workbenchArea) workbenchArea.style.display = "grid";
    const candidateCard = document.getElementById("candidateCard");
    if (candidateCard) candidateCard.style.display = "block";
    const previewCard = document.getElementById("previewCard");
    if (previewCard) previewCard.style.display = "block";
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

// ─── Populate Source Filters from candidate data ──────────

function populateSourceFilters(data) {
  const sourceFilterContainer = document.getElementById("sourceFilters");
  if (!sourceFilterContainer) return;
  const items = [];
  for (const category of Object.values(data.categories)) {
    if (category.items) {
      for (const item of category.items) {
        if (item?.source_name && !items.includes(item.source_name)) {
          items.push(item.source_name);
        }
      }
    }
  }
  // Keep the "全部" button, add dynamic ones
  const allBtn = sourceFilterContainer.querySelector('[data-source="all"]');
  sourceFilterContainer.innerHTML = "";
  const allClone = allBtn || document.createElement("button");
  if (!allBtn) {
    allClone.className = "filter-btn active";
    allClone.dataset.source = "all";
    allClone.textContent = "全部";
  }
  sourceFilterContainer.appendChild(allClone);
  items.sort().forEach((name) => {
    const btn = document.createElement("button");
    btn.className = "filter-btn";
    btn.dataset.source = name;
    btn.textContent = name;
    sourceFilterContainer.appendChild(btn);
  });
}

// ─── Render Interest Badge ─────────────────────────────────

function renderInterestBadge(item) {
  if (!item.interest_level) return "";
  const level = item.interest_level;
  const score = item.interest_score ?? 0;
  const tags = item.interest_tags?.join(", ") || "";
  const reason = item.interest_reason || "";
  let cls;
  if (level === "high") cls = "interest-score-high";
  else if (level === "medium") cls = "interest-score-medium";
  else cls = "interest-score-low";

  return `<span title="${escapeAttr(reason)}" class="interest-badge ${cls}" data-tags="${escapeAttr(tags)}">⭐ ${score}</span>`;
}

// ─── Render Decision Buttons ───────────────────────────────

function renderDecisionButtons(item) {
  const itemId = item.id;
  const decision = state.decisions?.[itemId] || "none";
  const addedCls = decision === "added" ? "decision-btn added active" : "decision-btn added";
  const notIntCls = decision === "not_interested" ? "decision-btn not-interested active" : "decision-btn not-interested";
  const laterCls = decision === "later" ? "decision-btn later active" : "decision-btn later";

  return `
    <div class="decision-actions">
      <button class="${addedCls}" data-action="added" data-id="${escapeAttr(itemId)}" title="加入信息整合包">✅ 加入整合</button>
      <button class="${notIntCls}" data-action="not_interested" data-id="${escapeAttr(itemId)}" title="不感兴趣，不加入整合">🚫 不相关</button>
      <button class="${laterCls}" data-action="later" data-id="${escapeAttr(itemId)}" title="稍后考虑">⏰ 稍后看</button>
    </div>`;
}

// ─── Render Candidate List ────────────────────────────────

function renderCandidateList() {
  const container = document.getElementById("candidateList");
  const countEl = document.getElementById("candidateCount");
  if (!container) return;

  if (state.candidate.loading) {
    container.innerHTML = `
      <div class="loading">
        <div class="spinner"></div>
        <div>加载中...</div>
      </div>`;
    if (countEl) countEl.textContent = "";
    return;
  }

  if (!state.candidate.data) {
    container.innerHTML = `
      <div class="empty-state" style="padding: 32px 20px; text-align: center; color: #9ca3af;">
        <p>暂无候选数据</p>
        <p style="font-size: 0.85rem; margin-top: 8px;">请先点击“开始信息采集”或“重新采集”</p>
      </div>`;
    if (countEl) countEl.textContent = "";
    return;
  }

  // Flatten items from all categories
  const items = [];
  for (const category of Object.values(state.candidate.data.categories)) {
    if (category.items) {
      for (const item of category.items) {
        items.push(item);
      }
    }
  }

  const filteredItems = items.filter((item) => {
    if (!item) return false;
    if (!item) return false;
    const interest = item.interest_level || "not_interested";
    if (state.filters.interest !== "all" && interest !== state.filters.interest) {
      return false;
    }
    // Source filter
    if (state.filters.source !== "all" && item.source_name !== state.filters.source) {
      return false;
    }
    // Status filter: "added" = decision is added, "pending" = no decision yet
    const itemDec = state.decisions?.[item.id] || "";
    if (state.filters.status === "added" && itemDec !== "added") {
      return false;
    }
    if (state.filters.status === "pending" && itemDec) {
      return false;
    }
    return true;
  });

  if (countEl) {
    countEl.textContent = `${filteredItems.length}/${items.length}`;
  }

  container.innerHTML = filteredItems
    .map((item) => {
      const isSelected = state.selection.items.has(item.id);
      const displayTitle = item.display_title || item.title;
      const displaySummary = item.display_summary || item.summary;
      const interestBadge = renderInterestBadge(item);
      const decisionBtns = renderDecisionButtons(item);
      const existingDec = item.decision || state.decisions?.[item.id];

      let translationBadge = "";
      if (item.lang === "en") {
        const tMap = {
          success: { cls: "success", text: "已翻译" },
          partial: { cls: "partial", text: "部分翻译" },
          failed: { cls: "failed", text: "翻译失败" },
          pending: { cls: "pending", text: "待翻译" },
        };
        const t = tMap[item.translation_status] || tMap.pending;
        translationBadge = `<span class="translation-status ${t.cls}">${t.text}</span>`;
      }

      let originalText = "";
      if (item.lang === "en" && item.display_title) {
        originalText = `
          <div class="original-text">
            <strong>原文:</strong>${escapeHtml(item.title)}<br>
            ${escapeHtml(item.summary || "")}
          </div>`;
      }

      const eventStatusText = {
        new_event: "🆕 新事件",
        ongoing_update: "🔄 持续关注",
        repeated: "🔁 重复",
        stale: "⏰ 过期",
      }[item.event_status] || item.event_status;

      // Show decision status if exists
      let decisionBadge = "";
      if (existingDec) {
        const decLabels = { added: "✅ 已加入整合", not_interested: "🚫 不相关", later: "⏰ 稍后看" };
        decisionBadge = `<span class="decision-badge" data-decision="${escapeAttr(existingDec)}">${decLabels[existingDec] || escapeHtml(existingDec)}</span>`;
      }

      return `
        <div class="candidate-item${isSelected ? " selected" : ""}" data-id="${escapeAttr(item.id)}">
          <div class="candidate-header">
            <input
              type="checkbox"
              class="candidate-checkbox"
              data-id="${escapeAttr(item.id)}"
              ${isSelected ? "checked" : ""}
              aria-label="选择 ${escapeAttr(displayTitle)}"
            >
            <div class="candidate-content">
              <div class="candidate-title">
                ${escapeHtml(displayTitle)}
                ${translationBadge}
                ${interestBadge}
              </div>
              <div class="candidate-meta">
                <span>📰 ${escapeHtml(item.source_name)}</span>
                <span class="badge badge-${item.priority_label}">${escapeHtml(item.priority_label)}</span>
                <span class="badge badge-${(item.event_status || "new").replace(/_update$/, "")}">${eventStatusText}</span>
                ${item.multi_sources?.length > 0 ? `<span>📊 ${item.multi_sources.length} 源</span>` : ""}
                ${decisionBadge}
              </div>
              <div class="candidate-summary">${escapeHtml(displaySummary)}</div>
              ${decisionBtns}
              <a href="${escapeAttr(item.url)}" target="_blank" class="candidate-link">🔗 原文链接</a>
              ${originalText}
            </div>
          </div>
        </div>`;
    })
    .join("");

  updateSaveButton();
}

// ─── Health Card ──────────────────────────────────────────

function renderHealthCard() {
  const healthCard = document.getElementById("healthCard");
  const healthGrid = document.getElementById("healthGrid");
  if (!healthCard || !healthGrid) return;

  const stats = state.candidate.data?.stats;
  if (!stats) {
    healthCard.style.display = "none";
    return;
  }

  const hasData =
    stats.selected_pool !== undefined ||
    stats.rejected_no_keyword !== undefined ||
    stats.rejected_promotional !== undefined ||
    stats.source_distribution ||
    stats.source_name_distribution ||
    stats.event_status_distribution ||
    stats.category_distribution;

  if (!hasData) {
    healthCard.style.display = "none";
    return;
  }

  healthCard.style.display = "block";

  const eventLabels = {
    new_event: "🆕 新事件",
    ongoing_update: "🔄 关注",
    repeated: "🔁 重复",
    stale: "⏰ 过期",
  };

  const renderChips = (dist, labelFn) => {
    if (!dist || Object.keys(dist).length === 0) {
      return '<span class="health-empty">暂无数据</span>';
    }
    return Object.entries(dist)
      .sort((a, b) => b[1] - a[1])
      .map(([k, v]) => {
        const label = labelFn ? labelFn(k) : k;
        return `<span class="health-chip">${escapeHtml(label)} (${v})</span>`;
      })
      .join("");
  };

  healthGrid.innerHTML = `
    <div class="health-stat">
      <div class="health-stat-label">候选总数</div>
      <div class="health-stat-value">${stats.selected_pool ?? "—"}</div>
    </div>
    <div class="health-stat">
      <div class="health-stat-label">无关键词拒绝</div>
      <div class="health-stat-value">${stats.rejected_no_keyword ?? "—"}</div>
    </div>
    <div class="health-stat">
      <div class="health-stat-label">推广拒绝</div>
      <div class="health-stat-value">${stats.rejected_promotional ?? "—"}</div>
    </div>
    <div class="health-stat">
      <div class="health-stat-label">总采集</div>
      <div class="health-stat-value">${stats.total_crawled ?? "—"}</div>
    </div>
    <div class="health-distribution" style="grid-column: 1 / -1;">
      <div class="health-distribution-title">来源分布</div>
      <div class="health-distribution-items">${renderChips(stats.source_name_distribution)}</div>
    </div>
    <div class="health-distribution" style="grid-column: 1 / -1;">
      <div class="health-distribution-title">事件状态分布</div>
      <div class="health-distribution-items">${renderChips(stats.event_status_distribution, (k) => eventLabels[k] || k)}</div>
    </div>
    <div class="health-distribution" style="grid-column: 1 / -1;">
      <div class="health-distribution-title">分类分布</div>
      <div class="health-distribution-items">${renderChips(stats.category_distribution)}</div>
    </div>`;
}

// ─── Selection ────────────────────────────────────────────

function toggleSelection(itemId) {
  if (state.selection.items.has(itemId)) {
    state.selection.items.delete(itemId);
  } else {
    state.selection.items.add(itemId);
  }
  renderCandidateList();
}

// v0.14.7: Save individual decision via new API
async function saveDecision(itemId, action) {
  try {
    const data = await apiPost("/api/selection/decision", {
      item_id: itemId,
      decision: action,
      reason: action === "added" ? "适合整合" : action === "not_interested" ? "不感兴趣" : "稍后看",
    });
    // Reload candidates to reflect updated decisions
    await loadCandidate();
    showToast(`✅ 已标记: ${action === "added" ? "加入" : action === "not_interested" ? "跳过" : "稍后看"}`, "success");
  } catch (err) {
    if (err.message?.includes("409")) {
      showToast("⚠️ 候选数据已变更，请刷新后重试", "warning");
    } else {
      showToast(`❌ 操作失败: ${err.message}`, "error");
    }
  }
}

// v0.14.7: Show item preview in middle panel
function showPreview(itemId) {
  state.preview.itemId = itemId;
  const container = document.getElementById("previewContent");
  if (!container || !state.candidate.data) return;

  // Find item from data
  const items = [];
  for (const category of Object.values(state.candidate.data.categories)) {
    if (category.items) items.push(...category.items);
  }
  const item = items.find((i) => i.id === itemId);
  if (!item) {
    container.innerHTML = '<div class="empty-state"><p>未找到新闻详情</p></div>';
    return;
  }

  const displayTitle = item.display_title || item.title;
  const displaySummary = item.display_summary || item.summary;
  const tags = [...(item.tags || []), ...(item.classifiers || [])];
  const authors = item.authors || [];
  const interestBadge = renderInterestBadge(item);
  const decisionBtns = renderDecisionButtons(item);
  const extLinks = item.external_links || [];
  const imgCandidates = item.image_candidates || [];

  container.innerHTML = `
    <div class="preview-detail">
      <h3>${escapeHtml(displayTitle)} ${interestBadge}</h3>
      <div class="preview-meta">
        <span>📰 ${escapeHtml(item.source_name)}</span>
        ${item.published_at ? `<span>📅 ${escapeHtml(item.published_at)}</span>` : ""}
        ${tags.length ? `<span>🏷️ ${escapeHtml(tags.join(", "))}</span>` : ""}
        ${authors.length ? `<span>✍️ ${escapeHtml(authors.join(", "))}</span>` : ""}
      </div>
      <div class="preview-summary">${escapeHtml(displaySummary)}</div>
      ${item.content_excerpt ? `<div class="preview-excerpt"><strong>内容摘要:</strong><br>${escapeHtml(item.content_excerpt)}</div>` : ""}
      ${item.interest_reason ? `<div class="preview-reason"><strong>推荐理由:</strong> ${escapeHtml(item.interest_reason)}</div>` : ""}
      ${extLinks.length ? `<div class="preview-links"><strong>🔗 外部链接:</strong> ${extLinks.map(l => escapeHtml(l)).join(", ")}</div>` : ""}
      ${imgCandidates.length ? `<div class="preview-images"><strong>🖼️ 图片候选:</strong> ${imgCandidates.length} 张</div>` : ""}
      <div class="preview-actions">
        ${decisionBtns}
      </div>
      <div class="preview-links">
        ${item.url ? `<a href="${escapeAttr(item.url)}" target="_blank" class="candidate-link">🔗 阅读原文</a>` : ""}
      </div>
    </div>`;
}

function updateSaveButton() {
  const count = state.selection.items.size;
  const btn = document.getElementById("btnSaveSelection");
  const hint = document.getElementById("selectionHint");
  if (!btn || !hint) return;

  btn.disabled = count === 0;
  if (count === 0) {
    hint.textContent = "请选择 3-8 条信息进行整合";
  } else if (count < 3) {
    hint.textContent = `已选择 ${count} 条（建议 3-8 条）`;
  } else if (count > 8) {
    hint.textContent = `已选择 ${count} 条（建议 3-8 条）`;
  } else {
    hint.textContent = `已选择 ${count} 条 ✓`;
  }
}

async function saveSelection() {
  if (state.selection.items.size === 0) return;

  try {
    const itemIds = Array.from(state.selection.items);
    const data = await apiPost("/api/selected", {
      items: itemIds,
    });
    showToast(`✅ 已保存 ${data.count || itemIds.length} 条新闻`, "success");

    // Update status dot
    const dot = document.getElementById("statusSelected");
    if (dot) dot.classList.add("exists");

    state.selection.items.clear();
    renderCandidateList();

    // Enable synthesis build button
    setSynthesisButtonState(true);
  } catch (err) {
    if (err.message?.includes("409")) {
      showToast("⚠️ 已有任务正在运行，请等待完成", "warning");
    } else if (err.message?.includes("400")) {
      showToast(`❌ ${err.message}`, "warning");
    } else {
      showToast(`❌ 发布失败: ${err.message}`, "error");
    }
  }
}

// ─── Synthesis Preview ─────────────────────────────────────

async function renderSynthesisPreview() {
  const container = document.getElementById("previewContent");
  if (!container) return;

  const renderEmptySynthesisState = () => {
    container.innerHTML = `
      <div class="empty-state" style="padding: 40px 20px; text-align: center; color: #9ca3af;">
        <p>暂无信息整合包</p>
        <p style="font-size: 0.85rem; margin-top: 8px;">请先保存选择并生成信息整合包</p>
      </div>`;
  };

  try {
    const pack = await apiGet("/api/synthesis/pack");
    if (!pack || !pack.topics || pack.topics.length === 0) {
      renderEmptySynthesisState();
      return;
    }
    renderSynthesisContent(container, pack);
  } catch (err) {
    const message = err.message || "";
    if (err.status === 404 || message.includes("404") || message.includes("无信息整合包")) {
      renderEmptySynthesisState();
    } else {
      container.innerHTML = `
        <div class="empty-state" style="padding: 40px 20px; text-align: center; color: #ef4444;">
          <p>加载整合包失败</p>
          <p style="font-size: 0.85rem; margin-top: 8px;">${escapeHtml(err.message)}</p>
        </div>`;
    }
  }
}

function renderSynthesisContent(container, pack) {
  const summary = pack.summary || {};
  const topicCount = summary.topic_count || pack.topics.length;
  const itemCount = summary.item_count || 0;
  const factCount = summary.fact_count || 0;

  let html = `
    <div class="synthesis-preview">
      <div style="margin-bottom: 12px; padding: 10px; background: #f0f4ff; border-radius: 6px;">
        <strong>📊 整合摘要</strong>
        <div style="display: flex; gap: 16px; margin-top: 8px; font-size: 0.85rem; color: #6b7280;">
          <span>📂 ${topicCount} 个主题</span>
          <span>📄 ${itemCount} 条信息</span>
          <span>🔍 ${factCount} 个关键事实</span>
        </div>
      </div>`;

  for (const topic of pack.topics) {
    html += `
      <div class="synthesis-preview-topic">
        <h4>📂 ${escapeHtml(topic.title)}</h4>
        ${topic.summary ? `<p style="font-size: 0.85rem; color: #6b7280; margin-bottom: 8px;">${escapeHtml(topic.summary)}</p>` : ""}
        <div style="font-size: 0.8rem; color: #9ca3af; margin-bottom: 8px;">📄 ${topic.items.length} 条信息来源</div>`;

    if (topic.key_facts && topic.key_facts.length > 0) {
      html += `<div style="margin-bottom: 8px;"><strong style="font-size: 0.85rem; color: #374151;">🔑 关键事实</strong></div>`;
      for (const fact of topic.key_facts) {
        html += `
          <div class="synthesis-preview-fact">
            <div>${escapeHtml(fact.fact)}</div>
            <div class="synthesis-preview-meta">
              🔗 <a href="${escapeAttr(fact.source_url)}" target="_blank" style="color: #667eea;">来源</a>
              <span style="margin-left: 8px;">🎯 ${escapeHtml(fact.confidence)}</span>
            </div>
          </div>`;
      }
    }

    if (topic.open_questions && topic.open_questions.length > 0) {
      html += `<div style="margin-top: 8px;"><strong style="font-size: 0.85rem; color: #d97706;">❓ 未解问题</strong></div>`;
      for (const q of topic.open_questions) {
        html += `<div style="font-size: 0.85rem; color: #92400e; padding: 4px 0;">❓ ${escapeHtml(q)}</div>`;
      }
    }

    if (topic.recommended_use && topic.recommended_use.length > 0) {
      html += `<div style="margin-top: 8px; display: flex; gap: 4px; flex-wrap: wrap;">`;
      for (const use of topic.recommended_use) {
        html += `<span class="health-chip">${escapeHtml(use)}</span>`;
      }
      html += `</div>`;
    }

    html += `</div>`;
  }

  html += `
    <div style="margin-top: 16px; padding: 10px; background: #f9fafb; border-radius: 6px;">
      <strong style="font-size: 0.85rem;">🔗 证据链</strong>
      <p style="font-size: 0.8rem; color: #9ca3af; margin-top: 4px;">
        每个关键事实均可追溯回原始来源。访问 topic_index.json 和 evidence_index.json 获取完整证据链。
      </p>
    </div>`;

  html += `</div>`;
  container.innerHTML = html;
}

// ─── Synthesis ─────────────────────────────────────────────

async function buildSynthesis() {
  try {
    const data = await apiPost("/api/synthesis/build", {});
    if (data.status === "building") {
      showToast("⏳ 信息整合包生成中...", "info");
      pollSynthesisState();
    } else {
      showToast(`✅ 信息整合包已生成`, "success");
      loadStatus();
    }
  } catch (err) {
    if (err.message?.includes("409")) {
      showToast("⚠️ 已有任务正在运行，请等待完成", "warning");
    } else {
      showToast(`❌ 整合包生成失败: ${err.message}`, "error");
    }
  }
}

async function pollSynthesisState() {
  const maxRetries = 20;
  const backoff = [2000, 2000, 3000, 3000, 5000];
  let attempt = 0;
  const poll = async () => {
    try {
      attempt++;
      const response = await apiGet("/api/synthesis/state");
      if (response.status === "ready" || response.status === "partial") {
        showToast("✅ 信息整合包已生成", "success");
        loadStatus();
      } else if (response.status === "failed") {
        showToast("❌ 信息整合包生成失败", "error");
        loadStatus();
      } else if (response.status === "building" && attempt < maxRetries) {
        const delay = backoff[Math.min(attempt, backoff.length - 1)];
        setTimeout(poll, delay);
      } else if (attempt >= maxRetries) {
        console.error("pollSynthesisState: max retries reached");
        showToast("⚠️ 整合包生成超时，请检查状态", "warning");
      }
    } catch (err) {
      console.error("pollSynthesisState error:", err);
      if (attempt < maxRetries) {
        const delay = backoff[Math.min(attempt, backoff.length - 1)];
        setTimeout(poll, delay);
      } else {
        showToast("❌ 整合包状态检查失败: " + err.message, "error");
      }
    }
  };
  poll();
}

// ─── Helpers ──────────────────────────────────────────────

function escapeHtml(text) {
  if (typeof text !== "string") return "";
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

function escapeAttr(text) {
  if (typeof text !== "string") return "";
  return text.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/'/g, "&#39;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
