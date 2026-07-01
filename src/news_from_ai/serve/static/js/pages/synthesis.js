import { apiGet } from "../core/api.js";

const root = document.getElementById("synthesisRoot");
const packMeta = document.getElementById("packMeta");

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", loadSynthesisPack, { once: true });
} else {
  loadSynthesisPack();
}

async function loadSynthesisPack() {
  setLoadingState();
  try {
    const pack = await apiGet("/api/synthesis/pack");
    if (!pack || pack.status === "not_found" || !Array.isArray(pack.topics) || pack.topics.length === 0) {
      setEmptyState(pack?.message || "暂无信息整合包，请先返回工作台完成选择与生成。");
      return;
    }
    renderPack(pack);
  } catch (error) {
    const message = error?.message || "未知错误";
    if (error?.status === 404 || message.includes("404") || message.includes("无信息整合包")) {
      setEmptyState("暂无信息整合包，请先返回工作台完成选择与生成。");
    } else {
      setErrorState(message);
    }
  }
}

function setLoadingState() {
  if (packMeta) packMeta.textContent = "正在读取整合包...";
  root.innerHTML = `
    <section class="state-card loading-state">
      <div class="spinner"></div>
      <h2>正在加载信息整合包</h2>
      <p>读取主题、关键事实、未解问题和证据链。</p>
    </section>`;
}

function setEmptyState(message) {
  if (packMeta) packMeta.textContent = "未找到可预览的整合包";
  root.innerHTML = `
    <section class="state-card empty-state">
      <h2>暂无信息整合包</h2>
      <p>${escapeHtml(message)}</p>
      <div class="action-row">
        <a class="button-link" href="/">返回工作台</a>
      </div>
    </section>`;
}

function setErrorState(message) {
  if (packMeta) packMeta.textContent = "加载失败";
  root.innerHTML = `
    <section class="state-card error-state">
      <h2>加载整合包失败</h2>
      <p>${escapeHtml(message)}</p>
      <div class="action-row">
        <button class="button-link" id="retryLoadSynthesis">重试</button>
        <a class="button-link secondary" href="/">返回工作台</a>
      </div>
    </section>`;
  document.getElementById("retryLoadSynthesis")?.addEventListener("click", loadSynthesisPack);
}

function renderPack(pack) {
  const summary = pack.summary || {};
  const topics = Array.isArray(pack.topics) ? pack.topics : [];
  const topicCount = summary.topic_count ?? topics.length;
  const itemCount = summary.item_count ?? countTopicItems(topics);
  const factCount = summary.fact_count ?? countTopicFacts(topics);
  const dateLabel = pack.date || pack.generated_at || "当前整合包";
  if (packMeta) packMeta.textContent = `${dateLabel} · ${topicCount} 个主题 · ${itemCount} 条信息 · ${factCount} 个事实`;

  const summaryHtml = `
    <section class="summary-card">
      <h2>整合摘要</h2>
      ${summary.overview ? `<p class="topic-summary">${escapeHtml(summary.overview)}</p>` : ""}
      <div class="summary-grid">
        <div class="summary-stat"><strong>${topicCount}</strong><span>主题</span></div>
        <div class="summary-stat"><strong>${itemCount}</strong><span>信息来源</span></div>
        <div class="summary-stat"><strong>${factCount}</strong><span>关键事实</span></div>
      </div>
    </section>`;

  const topicsHtml = topics.map(renderTopic).join("");
  const evidenceHtml = `
    <section class="evidence-card">
      <h2>证据链说明</h2>
      <p>每个关键事实都保留来源链接和置信度。完整结构化证据可继续读取 <code>topic_index.json</code> 和 <code>evidence_index.json</code>。</p>
    </section>`;

  root.innerHTML = summaryHtml + topicsHtml + evidenceHtml;
}

function renderTopic(topic, index) {
  const title = topic.title || `主题 ${index + 1}`;
  const items = Array.isArray(topic.items) ? topic.items : [];
  const facts = Array.isArray(topic.key_facts) ? topic.key_facts : [];
  const questions = Array.isArray(topic.open_questions) ? topic.open_questions : [];
  const uses = Array.isArray(topic.recommended_use) ? topic.recommended_use : [];

  return `
    <section class="topic-card">
      <h2>📂 ${escapeHtml(title)}</h2>
      ${topic.summary ? `<p class="topic-summary">${escapeHtml(topic.summary)}</p>` : ""}
      <div class="topic-meta">
        <span>📄 ${items.length} 条信息来源</span>
        <span>🔑 ${facts.length} 个关键事实</span>
      </div>
      ${facts.length ? `<h3 class="section-title">关键事实</h3><div class="fact-list">${facts.map(renderFact).join("")}</div>` : ""}
      ${items.length ? `<h3 class="section-title">来源链接</h3><div class="item-list">${items.map(renderSourceItem).join("")}</div>` : ""}
      ${questions.length ? `<h3 class="section-title">未解问题</h3><div class="question-list">${questions.map((question) => `<div class="question-item">❓ ${escapeHtml(question)}</div>`).join("")}</div>` : ""}
      ${uses.length ? `<h3 class="section-title">推荐用途</h3><div class="use-list">${uses.map((use) => `<span class="use-chip">${escapeHtml(use)}</span>`).join("")}</div>` : ""}
    </section>`;
}

function renderFact(fact) {
  const text = fact.fact || fact.text || "";
  const url = fact.source_url || fact.url || "";
  const confidence = fact.confidence || "未标注";
  return `
    <article class="fact-card">
      <div class="fact-text">${escapeHtml(text)}</div>
      <div class="fact-meta">
        ${url ? `<a href="${escapeAttr(url)}" target="_blank" rel="noopener noreferrer">来源</a>` : "<span>无来源链接</span>"}
        <span>置信度：${escapeHtml(String(confidence))}</span>
      </div>
    </article>`;
}

function renderSourceItem(item) {
  const title = item.title || item.display_title || item.id || "未命名来源";
  const url = item.url || item.source_url || "";
  return `
    <div class="source-item">
      ${url ? `<a href="${escapeAttr(url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(title)}</a>` : escapeHtml(title)}
    </div>`;
}

function countTopicItems(topics) {
  return topics.reduce((total, topic) => total + (Array.isArray(topic.items) ? topic.items.length : 0), 0);
}

function countTopicFacts(topics) {
  return topics.reduce((total, topic) => total + (Array.isArray(topic.key_facts) ? topic.key_facts.length : 0), 0);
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
