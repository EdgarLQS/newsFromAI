// Production page module - v0.14.7
// ═══════════════════════════════════════════════════════════════════
// State
// ═══════════════════════════════════════════════════════════════════

// ═══════════════════════════════════════════════════════════════════
// Stage Navigation
// ═══════════════════════════════════════════════════════════════════
let currentStage = 'news';
const VALID_STAGES = new Set(['news', 'script', 'ppt', 'audio', 'ppt-project']);
const TAB_TARGETS = {
    overview: 'tabOverview',
    materials: 'tabMaterials',
    translation: 'tabTranslation',
    script: 'tabScript',
    ppt: 'tabPpt',
    'script-preview': 'tabScriptPreview',
    'script-parts': 'tabScriptParts',
};

function getStageFromHash() {
    const stage = location.hash.replace('#', '') || 'news';
    return VALID_STAGES.has(stage) ? stage : 'news';
}

function syncStageNavigation(stage) {
    document.querySelectorAll('.stage-tab').forEach(tab => {
        tab.classList.toggle('active', tab.dataset.stage === stage);
    });

    document.querySelectorAll('.stage-content').forEach(content => {
        content.classList.toggle('active', content.dataset.stage === stage);
    });
}

function renderCurrentStage() {
    if (currentStage === 'script') {
        renderScriptStage();
        renderScriptStageActions();
    } else if (currentStage === 'ppt') {
        renderPptStage();
        renderPptStageActions();
    } else {
        convergeActionButtons('news');
    }
}

function switchStage(stage, options = {}) {
    const { updateHistory = true } = options;

    // 验证 stage 参数
    if (!VALID_STAGES.has(stage)) {
        console.warn('Invalid stage:', stage);
        return;
    }

    // 更新当前阶段
    currentStage = stage;

    syncStageNavigation(stage);
    renderCurrentStage();

    // 更新 URL hash（使用 pushState 以便后退按钮工作）
    if (updateHistory && location.hash !== `#${stage}`) {
        history.pushState(null, '', `#${stage}`);
    }
}

function convergeActionButtons(stage) {
    // 根据阶段渲染右侧操作面板
    if (stage === 'news') {
        // 新闻阶段：显示当前选中新闻的操作（已在 renderActionPanel 中实现）
        // 如果当前有选中的新闻，保持显示；否则显示空状态
        if (selectedItemId) {
            const pit = getItemById(selectedItemId);
            const selItem = getSelectedItem(selectedItemId);
            if (pit && selItem) {
                renderActionPanel(selectedItemId, pit, selItem);
            }
        } else {
            document.getElementById('actionContent').innerHTML = '<div class="empty-state"><p style="font-size:13px">选择左侧新闻<br>查看可执行的操作</p></div>';
        }
    } else if (stage === 'script') {
        renderScriptStageActions();
    } else if (stage === 'ppt') {
        renderPptStageActions();
    }
}

function renderScriptStageActions() {
    const container = document.getElementById('scriptActionContent');
    const fss = state.production_state?.final_script_status || 'not_started';
    const allConfirmed = state.progress?.all_enabled_confirmed;

    let html = `<div class="action-status">
        <div class="action-status-row">
            <span class="action-status-label">总稿状态</span>
            <span class="action-status-value">${statusLabel(fss)}</span>
        </div>
    </div>`;

    if (fss === 'ready') {
        html += `<button class="action-btn" onclick="generateFinalScript(true)">🔄 重新生成总播报稿</button>`;
    } else if (allConfirmed) {
        html += `<button class="action-btn primary" onclick="generateFinalScript()">🎯 生成总播报稿</button>`;
    } else {
        html += `<button class="action-btn" disabled>请先确认所有新闻</button>`;
    }

    container.innerHTML = html;
}

function renderPptStageActions() {
    const container = document.getElementById('pptActionContent');
    const pptStatus = state.ppt_outline_status || 'not_started';
    const hasOutline = state.ppt_outline?.slides?.length > 0;
    const allConfirmed = state.progress?.all_enabled_confirmed;
    const fss = state.production_state?.final_script_status;

    let html = `<div class="action-status">
        <div class="action-status-row">
            <span class="action-status-label">大纲状态</span>
            <span class="action-status-value">${pptStatusLabel(pptStatus)}</span>
        </div>
    </div>`;

    if (hasOutline) {
        html += `
            <button class="action-btn" onclick="generatePptOutline(true)">🔄 重新生成大纲</button>
            <button class="action-btn" onclick="regenerateImagePrompts()">🖼 重新生成图片提示词</button>
            ${pptStatus === 'draft' ? `<button class="action-btn warning" onclick="confirmPptOutline()">✅ 确认大纲</button>` : ''}
        `;
    } else if (allConfirmed && fss === 'ready') {
        html += `<button class="action-btn primary" onclick="generatePptOutline()">🎬 生成 PPT 大纲</button>`;
    } else {
        html += `<button class="action-btn" disabled>请先完成总播报稿</button>`;
    }

    container.innerHTML = html;
}

// 监听浏览器后退/前进按钮
window.addEventListener('popstate', () => {
    switchStage(getStageFromHash(), { updateHistory: false });
});

// 页面加载时恢复阶段状态
(function() {
    const stage = getStageFromHash();
    if (VALID_STAGES.has(stage)) {
        if (document.readyState === 'loading') {
            document.addEventListener('DOMContentLoaded', () => switchStage(stage, { updateHistory: false }));
        } else {
            switchStage(stage, { updateHistory: false });
        }
    }
})();


let state = {
    selected_exists: false,
    selected: null,
    items: [],
    materials_by_item_id: {},
    production_state: null,
    translations_by_item_id: {},
    scripts_by_item_id: {},
    script_parts: [],
    progress: null,
};

let selectedItemId = null;
let candidateData = null;
let taskPollingId = null;

// ═══════════════════════════════════════════════════════════════════
// Init
// ═══════════════════════════════════════════════════════════════════
async function loadProductionDetail() {
    try {
        const resp = await fetch('/api/production-detail');
        if (!resp.ok) throw new Error('API 返回 ' + resp.status);
        const data = await resp.json();
        state = data;
        render();
        startTaskPolling();
    } catch (e) {
        document.getElementById('newsList').innerHTML =
            `<div class="error-state"><h2>❌ 加载失败</h2><p>${e.message}</p>
             <button class="refresh-btn" onclick="loadProductionDetail()">重试</button></div>`;
    }
}

// ═══════════════════════════════════════════════════════════════════
// Render
// ═══════════════════════════════════════════════════════════════════
function render() {
    renderTopProgress();
    renderNewsList();
    // If selected item still exists, keep it selected; otherwise pick first enabled
    if (selectedItemId && state.production_state && state.production_state.items.some(it => it.item_id === selectedItemId)) {
        renderDetail(selectedItemId);
    } else {
        const first = getSortedEnabledItems();
        if (first.length > 0) {
            selectedItemId = first[0].item_id;
            renderDetail(selectedItemId);
        } else {
            selectedItemId = null;
            clearDetail();
        }
    }

    renderCurrentStage();
}

function renderTopProgress() {
    const p = state.progress;
    if (!p) {
        document.getElementById('topProgress').innerHTML = '<span style="color:#999">未进入制作编排</span>';
        return;
    }
    document.getElementById('pageDate').textContent = state.selected ? state.selected.date : '—';

    const allConfirmed = p.all_enabled_confirmed;
    const btnDisabled = !allConfirmed ? 'disabled' : '';
    // final_script_status 来自 production_state（唯一状态权威源），而非 progress
    const fss = (state.production_state && state.production_state.final_script_status) || 'not_started';
    const btnLabel = fss === 'ready' ? '🔄 重新生成总播报稿' : '🎯 生成总播报稿';
    const pos = (state.production_state && state.production_state.ppt_outline_status) || 'not_started';
    const pp = state.ppt_progress;
    const pptInfo = pp ? `<span class="stat-item" style="font-size:12px;color:#888">幻灯片: ${pp.slide_count || 0}</span>` +
                          `<span class="stat-item" style="font-size:12px;color:#888">提示词: ${pp.image_prompt_count || 0}</span>` : '';

    document.getElementById('topProgress').innerHTML =
        `<span class="stat-item"><span class="stat-value">${p.total}</span><span class="stat-label">已选</span></span>` +
        `<span class="stat-item"><span class="stat-value">${p.enabled}</span><span class="stat-label">启用</span></span>` +
        `<span class="stat-item"><span class="stat-value">${p.confirmed}</span><span class="stat-label">已确认</span></span>` +
        `<span class="stat-item"><span class="stat-value">${p.script_done}</span><span class="stat-label">已生成稿件</span></span>` +
        `<span class="stat-item"><span class="stat-value">${p.translated}</span><span class="stat-label">已翻译</span></span>` +
        `<span class="stat-item" style="font-size:12px;color:#888">总稿: ${statusLabel(fss)}</span>` +
        `<span class="stat-item" style="font-size:12px;color:#888">PPT: ${pptStatusLabel(pos)}</span>` +
        pptInfo +
        `<button class="final-script-btn" ${btnDisabled} onclick="generateFinalScript()">${btnLabel}</button>`;
}

function statusLabel(s) {
    const map = { 'not_started': '未生成', 'ready': '已就绪 ✅', 'stale': '已过期 ⚠️', 'failed': '失败 ❌' };
    return map[s] || s;
}

function pptStatusLabel(s) {
    const map = { 'not_started': '未生成', 'draft': '草稿', 'ready': '已就绪 ✅', 'stale': '已过期 ⚠️', 'failed': '失败 ❌' };
    return map[s] || s;
}

// ═══════════════════════════════════════════════════════════════════
// News List (Left Panel)
// ═══════════════════════════════════════════════════════════════════
function getSortedEnabledItems() {
    const pstate = state.production_state;
    if (!pstate || !pstate.items) return [];
    const items = pstate.items.filter(it => it.enabled);
    items.sort((a, b) => a.order - b.order);
    return items;
}

function getAllSortedItems() {
    const pstate = state.production_state;
    if (!pstate || !pstate.items) return [];
    const items = [...pstate.items];
    items.sort((a, b) => a.order - b.order);
    return items;
}

function getItemById(id) {
    if (!state.production_state) return null;
    return state.production_state.items.find(it => it.item_id === id) || null;
}

function getSelectedItem(id) {
    if (!state.selected || !state.selected.items) return null;
    return state.selected.items.find(it => it.id === id) || null;
}

function renderNewsList() {
    const container = document.getElementById('newsList');
    if (!state.selected_exists || !state.production_state) {
        container.innerHTML = '<div class="empty-state"><h2>📭 暂无数据</h2><p>请先在工作台保存选择</p></div>';
        return;
    }

    const allItems = getAllSortedItems();
    if (allItems.length === 0) {
        container.innerHTML = '<div class="empty-state"><h2>📭 空队列</h2><p>从候选池加入新闻</p></div>';
        return;
    }

    let html = '';
    for (const pit of allItems) {
        const selItem = state.items.find(it => it.id === pit.item_id);
        const title = selItem ? (selItem.title || pit.item_id) : pit.item_id;
        const source = selItem ? (selItem.source_name || '') : '';
        const statusBadge = getStatusBadge(pit);
        const disabledClass = pit.enabled ? '' : ' disabled';
        const activeClass = pit.item_id === selectedItemId ? ' active' : '';

        html += `<div class="news-item${disabledClass}${activeClass}" onclick="selectItem('${pit.item_id}')">
            <input type="checkbox" class="news-checkbox" ${pit.enabled ? 'checked' : ''}
                   onclick="event.stopPropagation(); toggleEnabled('${pit.item_id}', ${!pit.enabled})">
            <div class="news-content">
                <div class="news-title">${escapeHtml(title)}</div>
                <div class="news-meta">${escapeHtml(source)} · ${pit.order}</div>
                <div class="news-badges">${statusBadge}</div>
            </div>
            <div class="news-actions">
                <button class="news-action-btn" onclick="event.stopPropagation(); moveItem('${pit.item_id}', -1)" title="上移">↑</button>
                <button class="news-action-btn" onclick="event.stopPropagation(); moveItem('${pit.item_id}', 1)" title="下移">↓</button>
                <button class="news-action-btn" onclick="event.stopPropagation(); toggleEnabled('${pit.item_id}', ${!pit.enabled})" title="${pit.enabled ? '禁用' : '恢复'}">${pit.enabled ? '⊘' : '↩'}</button>
            </div>
        </div>`;
    }
    container.innerHTML = html;
}

function getStatusBadge(pit) {
    let badges = '';
    if (pit.review_status === 'confirmed' && pit.script_status === 'confirmed') {
        badges += '<span class="badge badge-confirmed">已确认</span>';
    } else if (pit.review_status === 'pending') {
        badges += '<span class="badge badge-pending">待确认</span>';
    }
    if (pit.script_status === 'draft') {
        badges += '<span class="badge badge-draft">已生成</span>';
    } else if (pit.script_status === 'not_started') {
        badges += '<span class="badge badge-pending">待生成</span>';
    } else if (pit.script_status === 'stale') {
        badges += '<span class="badge badge-pending">已过期</span>';
    }
    if (pit.translation_status === 'not_requested') {
        badges += '<span class="badge badge-translate">待翻译</span>';
    } else if (pit.translation_status === 'not_needed') {
        badges += '<span class="badge badge-not-needed">中文</span>';
    } else if (pit.translation_status === 'done') {
        badges += '<span class="badge badge-not-needed">已翻译</span>';
    }
    return badges || '<span class="badge badge-pending">待处理</span>';
}

// ═══════════════════════════════════════════════════════════════════
// Select Item & Detail Tabs
// ═══════════════════════════════════════════════════════════════════
function selectItem(itemId) {
    if (itemId === selectedItemId) return;
    selectedItemId = itemId;
    renderDetail(itemId);
    renderNewsList(); // re-render for highlight
}

function clearDetail() {
    ['tabOverview','tabMaterials','tabTranslation','tabScript','tabPpt'].forEach(id => {
        document.getElementById(id).innerHTML = '<div class="empty-state"><h2>📋 选择一条新闻</h2><p>点击左侧新闻查看详情</p></div>';
    });
    document.getElementById('actionContent').innerHTML = '<div class="empty-state"><p style="font-size:13px">选择左侧新闻<br>查看可执行的操作</p></div>';
}

function renderDetail(itemId) {
    const pit = getItemById(itemId);
    const selItem = getSelectedItem(itemId);
    if (!pit || !selItem) return;

    // ── Overview Tab ──
    const trans = state.translations_by_item_id[itemId];
    const displayTitle = (trans && trans.translated_title) || selItem.title || '';
    const displaySummary = (trans && trans.translated_summary) || selItem.summary || '';
    document.getElementById('tabOverview').innerHTML = `
        <div class="detail-field"><div class="detail-label">标题</div><div class="detail-value" style="font-size:16px;font-weight:600">${escapeHtml(displayTitle)}</div></div>
        <div class="detail-field"><div class="detail-label">来源</div><div class="detail-value">${escapeHtml(selItem.source_name || '')} ${selItem.published_at ? '· '+new Date(selItem.published_at).toLocaleString('zh-CN') : ''}</div></div>
        <div class="detail-field"><div class="detail-label">分类</div><div class="detail-value">${escapeHtml(selItem.category || '')} · 分数: ${selItem.score || '-'}</div></div>
        <div class="detail-field"><div class="detail-label">摘要</div><div class="detail-value" style="font-size:13px;line-height:1.6;color:#555">${escapeHtml(displaySummary)}</div></div>
        ${selItem.url ? `<div class="detail-field"><div class="detail-label">原文链接</div><div class="detail-value"><a href="${safeUrl(selItem.url)}" target="_blank" rel="noopener">${escapeHtml(selItem.url)}</a></div></div>` : ''}
    `;

    // ── Materials Tab ──
    const mat = state.materials_by_item_id[itemId];
    let matHtml = '';
    if (mat) {
        if (mat.tags && mat.tags.length > 0) {
            matHtml += `<div class="detail-field"><div class="detail-label">🏷 标签</div><div class="detail-value">${mat.tags.map(t => `<span class="tag">${escapeHtml(t)}</span>`).join(' ')}</div></div>`;
        }
        if (mat.authors && mat.authors.length > 0) {
            matHtml += `<div class="detail-field"><div class="detail-label">✍️ 作者</div><div class="detail-value">${mat.authors.map(a => escapeHtml(a)).join(', ')}</div></div>`;
        }
        if (mat.external_links && mat.external_links.length > 0) {
            matHtml += `<div class="detail-field"><div class="detail-label">🔗 相关外链</div><div class="detail-value">${mat.external_links.slice(0, 5).map(l => `<div><a href="${safeUrl(l)}" target="_blank" rel="noopener">${escapeHtml(l)}</a></div>`).join('')}</div></div>`;
        }
        if (mat.content_excerpt) {
            matHtml += `<div class="detail-field"><div class="detail-label">📝 正文摘录</div><div class="detail-value" style="font-size:13px;line-height:1.6;color:#555">${escapeHtml(mat.content_excerpt)}</div></div>`;
        }
        if (mat.image_candidates && mat.image_candidates.length > 0) {
            matHtml += `<div class="detail-field"><div class="detail-label">🖼 图片候选 (${mat.image_candidates.length})</div><div class="detail-value" style="font-size:12px;color:#888">${mat.image_candidates.map((img, i) => `${i+1}. ${escapeHtml(img.url||img.src||'')}`).join('<br>')}</div></div>`;
        }
    }
    if (!matHtml) matHtml = '<div class="empty-state"><p>暂无详细素材</p></div>';
    document.getElementById('tabMaterials').innerHTML = matHtml;

    // ── Translation Tab ──
    renderTranslationTab(itemId, pit, selItem, trans);

    // ── Script Tab ──
    renderScriptTab(itemId, pit, selItem);

    // ── PPT Tab ──
    renderPptTab(itemId, pit, selItem);

    // ── Action Panel ──
    renderActionPanel(itemId, pit, selItem);
}

function renderTranslationTab(itemId, pit, selItem, trans) {
    const lang = (selItem.lang || '').toLowerCase();
    const container = document.getElementById('tabTranslation');

    if (lang === 'zh' || lang === 'zh-cn' || lang === 'cn') {
        container.innerHTML = `<div class="empty-state"><h2>✅ 无需翻译</h2><p>此新闻为中文内容</p></div>`;
        return;
    }

    if (pit.translation_status === 'not_requested') {
        container.innerHTML =
            `<div class="empty-state"><h2>🌐 英文内容</h2>
             <button class="action-btn primary" onclick="translateItem('${itemId}')" style="display:inline-block;width:auto;margin-top:12px">翻译标题和摘要</button></div>`;
        return;
    }

    if (pit.translation_status === 'done' && trans) {
        const showTrans = window._showTrans || false;
        // 安全地存储数据，避免在 onclick 中内嵌 JSON（防止 XSS 和属性转义问题）
        window._transTabData = { itemId, pit, selItem, trans };
        container.innerHTML = `
            <div class="lang-toggle">
                <button class="lang-btn ${!showTrans ? 'active' : ''}" onclick="window._showTrans=false;renderTranslationTabFromStore()">原文</button>
                <button class="lang-btn ${showTrans ? 'active' : ''}" onclick="window._showTrans=true;renderTranslationTabFromStore()">中文</button>
                <button class="action-btn" onclick="translateItem('${itemId}')" style="display:inline-block;width:auto;margin-left:auto;padding:4px 12px;font-size:12px">🔄 重新翻译</button>
            </div>
            <div class="detail-field">
                <div class="detail-label">标题</div>
                <div class="detail-value" style="font-size:16px;font-weight:600">${escapeHtml(showTrans ? trans.translated_title : selItem.title)}</div>
            </div>
            <div class="detail-field">
                <div class="detail-label">摘要</div>
                <div class="detail-value" style="font-size:13px;line-height:1.6;color:#555">${escapeHtml(showTrans ? trans.translated_summary : selItem.summary)}</div>
            </div>
            ${trans.translated_excerpt ? `<div class="detail-field"><div class="detail-label">正文摘录</div><div class="detail-value" style="font-size:13px;line-height:1.6;color:#555">${escapeHtml(trans.translated_excerpt)}</div></div>` : ''}
        `;
        return;
    }

    if (pit.translation_status === 'failed') {
        container.innerHTML = `<div class="empty-state"><h2>❌ 翻译失败</h2><button class="action-btn primary" onclick="translateItem('${itemId}')" style="display:inline-block;width:auto;margin-top:12px">重试</button></div>`;
        return;
    }

    if (pit.translation_status === 'unknown') {
        container.innerHTML =
            `<div class="empty-state"><h2>🌐 语言未知</h2>
             <p style="color:#888;font-size:13px;margin-bottom:8px">无法自动识别此新闻的语言，可尝试翻译</p>
             <button class="action-btn primary" onclick="translateItem('${itemId}')" style="display:inline-block;width:auto;margin-top:4px">尝试翻译</button></div>`;
        return;
    }

    if (pit.translation_status === 'stale') {
        container.innerHTML =
            `<div class="empty-state"><h2>⚠️ 译文可能过期</h2>
             <p style="color:#888;font-size:13px;margin-bottom:8px">源内容已变更，建议重新翻译</p>
             <button class="action-btn primary" onclick="translateItem('${itemId}')" style="display:inline-block;width:auto;margin-top:4px">重新翻译</button></div>`;
        return;
    }

    container.innerHTML = `<div class="loading-state"><p>⏳ 翻译状态: ${pit.translation_status}</p></div>`;
}

// 从 window._transTabData 读取数据重新渲染翻译 Tab（避免 onclick 内嵌 JSON）
function renderTranslationTabFromStore() {
    const d = window._transTabData;
    if (!d) return;
    renderTranslationTab(d.itemId, d.pit, d.selItem, d.trans);
}

function renderScriptTab(itemId, pit, selItem) {
    const container = document.getElementById('tabScript');
    const script = state.scripts_by_item_id[itemId];

    if (pit.script_status === 'not_started') {
        container.innerHTML =
            `<div class="empty-state"><h2>📝 播报稿未生成</h2>
             <div style="margin:12px 0;display:flex;gap:8px;align-items:center;justify-content:center">
               <label style="font-size:13px;color:#666">稿件长度:</label>
               <select id="scriptLengthSelector" style="padding:6px 10px;border:1px solid #ccc;border-radius:4px;font-size:13px">
                 <option value="120">快讯 (120 字)</option>
                 <option value="200" selected>日报播报 (200 字)</option>
                 <option value="350">深度播报 (350 字)</option>
                 <option value="800">文章素材 (800 字)</option>
                 <option value="150">PPT 讲稿 (150 字)</option>
               </select>
             </div>
             <button class="action-btn primary" onclick="generateScript('${itemId}')" style="display:inline-block;width:auto;margin-top:12px">生成播报稿</button></div>`;
        return;
    }

    if (pit.script_status === 'failed') {
        container.innerHTML = `<div class="empty-state"><h2>❌ 生成失败</h2><button class="action-btn warning" onclick="generateScript('${itemId}', true)" style="display:inline-block;width:auto;margin-top:12px">重新生成</button></div>`;
        return;
    }

    if (script) {
        const isStale = pit.script_status === 'stale';
        const isConfirmed = pit.script_status === 'confirmed';
        // stale 时不允许直接确认，必须先保存或重新生成
        let confirmBtn;
        if (isConfirmed) {
            confirmBtn = `<button class="action-btn" disabled style="flex:1">✅ 已确认</button>`;
        } else if (isStale) {
            confirmBtn = `<button class="action-btn" disabled style="flex:1" title="稿件已过期，请先保存修改或重新生成后再确认">✅ 需先保存或重新生成</button>`;
        } else {
            confirmBtn = `<button class="action-btn warning" onclick="confirmScript('${itemId}')" style="flex:1">✅ 确认稿件</button>`;
        }
        const staleBanner = isStale
            ? `<div style="padding:6px 10px;background:#fff3e0;border:1px solid #ffe0b2;border-radius:4px;font-size:12px;color:#e65100;margin-bottom:8px">⚠️ 稿件已过期（源内容已变更），请先保存修改或重新生成后再确认</div>`
            : '';
        container.innerHTML = `
            ${staleBanner}
            <div style="margin-bottom:8px;display:flex;justify-content:space-between;align-items:center">
                <span style="font-size:12px;color:#888">字数: ${script.word_count || 0} · 状态: ${statusLabel(pit.script_status)}</span>
                <div style="display:flex;gap:6px;align-items:center">
                  <select id="scriptLengthSelector" style="padding:4px 8px;border:1px solid #ccc;border-radius:4px;font-size:12px">
                    <option value="120">快讯 (120)</option>
                    <option value="200" selected>日报 (200)</option>
                    <option value="350">深度 (350)</option>
                    <option value="800">文章 (800)</option>
                    <option value="150">讲稿 (150)</option>
                  </select>
                  <button class="action-btn" onclick="generateScript('${itemId}', true)" style="display:inline-block;width:auto;padding:4px 12px;font-size:12px">重新生成</button>
                </div>
            </div>
            <textarea class="detail-textarea" id="scriptTextarea">${escapeHtml(script.script || '')}</textarea>
            <div style="margin-top:8px;display:flex;gap:8px">
                <button class="action-btn primary" onclick="saveScript('${itemId}')" style="flex:1">💾 保存修改</button>
                ${confirmBtn}
            </div>
        `;
        return;
    }

    container.innerHTML = `<div class="loading-state"><p>⏳ 加载播报稿...</p></div>`;
}

function renderPptTab(itemId, pit, selItem) {
    const container = document.getElementById('tabPpt');
    const outline = state.ppt_outline;
    const prompts = state.image_prompts_by_slide_id || {};
    const pptStyle = state.ppt_style;
    const pptStatus = state.ppt_outline_status || 'not_started';

    // 如果没有 PPT 大纲，显示空状态
    if (!outline || !outline.slides || outline.slides.length === 0) {
        const allConfirmed = state.progress && state.progress.all_enabled_confirmed;
        const fss = state.production_state && state.production_state.final_script_status;
        const canGenerate = allConfirmed && fss === 'ready';
        container.innerHTML = `
            <div class="empty-state">
                <h2>🖼 PPT 素材</h2>
                <p style="color:#888;font-size:13px;margin-bottom:8px">状态: ${pptStatusLabel(pptStatus)}</p>
                ${canGenerate ? `<button class="action-btn primary" onclick="generatePptOutline()" style="display:inline-block;width:auto;margin-top:12px">🎬 生成 PPT 大纲</button>`
                              : `<p style="font-size:12px;color:#999">请先确认所有新闻并生成总播报稿</p>`}
            </div>`;
        return;
    }

    // 找到当前新闻对应的 slide
    const slide = outline.slides.find(s => s.item_id === itemId) || null;
    if (!slide) {
        // 显示通用 PPT 概览
        const pp = state.ppt_progress;
        container.innerHTML = `
            <div style="margin-bottom:12px">
                <div style="display:flex;justify-content:space-between;align-items:center">
                    <span style="font-size:14px;font-weight:600">PPT 大纲概览</span>
                    <span style="font-size:12px;color:#888">状态: ${pptStatusLabel(pptStatus)}</span>
                </div>
                ${pp ? `<div style="font-size:12px;color:#888;margin-top:4px">
                    幻灯片: ${pp.slide_count || 0} · 新闻页: ${pp.news_slide_count || 0} · 图片提示词: ${pp.image_prompt_count || 0}
                    ${pp.has_cover ? '· 封面 ✅' : ''} ${pp.has_key_signals ? '· 要点 ✅' : ''} ${pp.has_outro ? '· 结尾 ✅' : ''}
                </div>` : ''}
            </div>
            <div style="margin-bottom:12px">
                <div style="font-size:13px;font-weight:600;margin-bottom:6px">📄 幻灯片列表</div>
                ${outline.slides.map(s => {
                    const typeIcon = { 'cover': '🏠', 'key_signals': '🔑', 'news_event': '📰', 'section': '📂', 'summary': '📋', 'outro': '👋' };
                    const hasPrompt = prompts[s.slide_id] ? '🖼' : '';
                    return `<div style="font-size:12px;padding:3px 0;border-bottom:1px solid #f0f0f0">
                        ${s.order}. ${typeIcon[s.type] || '📄'} ${escapeHtml(s.title || '')}
                        ${s.type === 'news_event' ? `<span style="color:#888;font-size:11px">(${s.item_id || ''})</span>` : ''}
                        ${hasPrompt ? `<span style="float:right;color:#1976D2">${hasPrompt}</span>` : ''}
                    </div>`;
                }).join('')}
            </div>`;
        return;
    }

    // 显示当前新闻的 PPT slide 详情
    const prompt = prompts[slide.slide_id] || null;

    let html = `
        <div style="margin-bottom:12px">
            <div style="display:flex;justify-content:space-between;align-items:center">
                <span style="font-size:14px;font-weight:600">📄 Slide</span>
                <span style="font-size:12px;color:#888">#${slide.order} · ${slide.type}</span>
            </div>
        </div>
        <div class="detail-field"><div class="detail-label">标题</div><div class="detail-value" style="font-size:16px;font-weight:600">${escapeHtml(slide.title || '')}</div></div>
        ${slide.message ? `<div class="detail-field"><div class="detail-label">核心信息</div><div class="detail-value" style="font-size:13px;color:#555">${escapeHtml(slide.message)}</div></div>` : ''}
        ${slide.bullets && slide.bullets.length > 0 ? `<div class="detail-field"><div class="detail-label">要点</div><div class="detail-value" style="font-size:13px">${slide.bullets.map(b => `<div>• ${escapeHtml(b)}</div>`).join('')}</div></div>` : ''}
        ${slide.speaker_note_ref ? `<div class="detail-field"><div class="detail-label">播报稿 ref</div><div class="detail-value" style="font-size:12px;color:#888">${escapeHtml(slide.speaker_note_ref)}</div></div>` : ''}
    `;

    // 图片提示词
    if (prompt) {
        html += `
            <div style="margin-top:12px;padding:10px;background:#f8f9ff;border:1px solid #e0e0f0;border-radius:4px">
                <div style="font-size:13px;font-weight:600;margin-bottom:6px">🖼 图片提示词</div>
                <div class="detail-field"><div class="detail-label">中文</div><div class="detail-value" style="font-size:12px">${escapeHtml(prompt.prompt_zh || '')}</div></div>
                <div class="detail-field"><div class="detail-label">English</div><div class="detail-value" style="font-size:12px;color:#555">${escapeHtml(prompt.prompt_en || '')}</div></div>
                ${prompt.negative_prompt ? `<div class="detail-field"><div class="detail-label">负面提示词</div><div class="detail-value" style="font-size:11px;color:#888">${escapeHtml(prompt.negative_prompt)}</div></div>` : ''}
                <div class="detail-field"><div class="detail-label">状态</div><div class="detail-value" style="font-size:11px;color:#888">${prompt.status || 'not_generated'}</div></div>
            </div>`;
    }

    container.innerHTML = html;
}

// ═══════════════════════════════════════════════════════════════════
// Stage-Specific Render Functions
// ═══════════════════════════════════════════════════════════════════

let selectedScriptPartId = null;
let selectedPptSlideId = null;

function renderScriptStage() {
    const container = document.getElementById('scriptPartsList');
    const scriptParts = state.script_parts || [];

    if (scriptParts.length === 0) {
        container.innerHTML = '<div class="empty-state"><h2>📝 暂无稿件</h2><p>请先生成总播报稿</p></div>';
        document.getElementById('tabScriptPreview').innerHTML = '<div class="empty-state"><h2>📝 总播报稿</h2><p>请先生成总播报稿</p></div>';
        document.getElementById('tabScriptParts').innerHTML = '<div class="empty-state"><h2>📋 段落详情</h2><p>暂无段落</p></div>';
        return;
    }

    // Render script parts list
    let listHtml = '';
    scriptParts.forEach((part, idx) => {
        const activeClass = part.slide === selectedScriptPartId ? ' active' : '';
        listHtml += `<div class="news-item${activeClass}" data-script-part-slide="${part.slide}">
            <div class="news-content">
                <div class="news-title">${escapeHtml(part.title)}</div>
                <div class="news-meta">Slide ${part.slide} · 约 ${part.est_s} 秒</div>
            </div>
        </div>`;
    });
    container.innerHTML = listHtml;

    // Render preview (simple markdown-like rendering)
    let previewHtml = '<div style="padding:16px">';
    previewHtml += `<h1 style="font-size:18px;margin-bottom:12px">AI 资讯速览</h1>`;
    scriptParts.forEach(part => {
        previewHtml += `<div style="margin-bottom:16px">`;
        previewHtml += `<h2 style="font-size:15px;color:#1976D2;margin-bottom:6px">${escapeHtml(part.title)}</h2>`;
        previewHtml += `<p style="font-size:13px;line-height:1.6;color:#333">${escapeHtml(part.text)}</p>`;
        previewHtml += `<p style="font-size:11px;color:#999;margin-top:4px">[约 ${part.est_s} 秒]</p>`;
        previewHtml += `</div>`;
    });
    previewHtml += '</div>';
    document.getElementById('tabScriptPreview').innerHTML = previewHtml;

    // Render selected part detail
    if (selectedScriptPartId) {
        const part = scriptParts.find(p => p.slide === selectedScriptPartId);
        if (part) {
            let detailHtml = '<div style="padding:16px">';
            detailHtml += `<div class="detail-field"><div class="detail-label">标题</div><div class="detail-value" style="font-size:16px;font-weight:600">${escapeHtml(part.title)}</div></div>`;
            detailHtml += `<div class="detail-field"><div class="detail-label">内容</div><div class="detail-value" style="font-size:13px;line-height:1.6">${escapeHtml(part.text)}</div></div>`;
            detailHtml += `<div class="detail-field"><div class="detail-label">预计时长</div><div class="detail-value">${part.est_s} 秒</div></div>`;
            detailHtml += `<div class="detail-field"><div class="detail-label">Slide 编号</div><div class="detail-value">${part.slide}</div></div>`;
            detailHtml += '</div>';
            document.getElementById('tabScriptParts').innerHTML = detailHtml;
        } else {
            document.getElementById('tabScriptParts').innerHTML = '<div class="empty-state"><h2>📋 段落详情</h2><p>请选择一个段落</p></div>';
        }
    } else {
        document.getElementById('tabScriptParts').innerHTML = '<div class="empty-state"><h2>📋 段落详情</h2><p>请选择一个段落</p></div>';
    }
}

function selectScriptPart(slideId) {
    selectedScriptPartId = slideId;
    renderScriptStage();
}

function renderPptStage() {
    const slideListContainer = document.getElementById('slideList');
    const slideDetailContainer = document.getElementById('pptSlideDetail');
    const outline = state.ppt_outline;
    const prompts = state.image_prompts_by_slide_id || {};

    if (!outline || !outline.slides || outline.slides.length === 0) {
        slideListContainer.innerHTML = '<div class="empty-state"><h2>📊 暂无幻灯片</h2><p>请先生成 PPT 大纲</p></div>';
        slideDetailContainer.innerHTML = '<div class="empty-state"><h2>📄 PPT 大纲</h2><p>请先生成 PPT 大纲</p></div>';
        return;
    }

    // Render slide list
    let listHtml = '';
    outline.slides.forEach(slide => {
        const typeIcon = { 'cover': '🏠', 'key_signals': '🔑', 'news_event': '📰', 'section': '📂', 'summary': '📋', 'outro': '👋' };
        const hasPrompt = prompts[slide.slide_id] ? '🖼' : '';
        const activeClass = slide.slide_id === selectedPptSlideId ? ' active' : '';
        listHtml += `<div class="news-item${activeClass}" data-slide-id="${encodeURIComponent(slide.slide_id)}">
            <div class="news-content">
                <div class="news-title">${typeIcon[slide.type] || '📄'} ${escapeHtml(slide.title || '')}</div>
                <div class="news-meta">${slide.order} · ${slide.type}${hasPrompt ? ' · ' + hasPrompt : ''}</div>
            </div>
        </div>`;
    });
    slideListContainer.innerHTML = listHtml;

    // Render selected slide detail
    if (selectedPptSlideId) {
        const slide = outline.slides.find(s => s.slide_id === selectedPptSlideId);
        if (slide) {
            const prompt = prompts[slide.slide_id] || null;
            let html = '<div style="padding:16px">';
            html += `<div style="margin-bottom:12px"><div style="display:flex;justify-content:space-between;align-items:center"><span style="font-size:14px;font-weight:600">📄 Slide</span><span style="font-size:12px;color:#888">#${slide.order} · ${slide.type}</span></div></div>`;
            html += `<div class="detail-field"><div class="detail-label">标题</div><div class="detail-value" style="font-size:16px;font-weight:600">${escapeHtml(slide.title || '')}</div></div>`;
            if (slide.message) {
                html += `<div class="detail-field"><div class="detail-label">核心信息</div><div class="detail-value" style="font-size:13px;color:#555">${escapeHtml(slide.message)}</div></div>`;
            }
            if (slide.bullets && slide.bullets.length > 0) {
                html += `<div class="detail-field"><div class="detail-label">要点</div><div class="detail-value" style="font-size:13px">${slide.bullets.map(b => `<div>• ${escapeHtml(b)}</div>`).join('')}</div></div>`;
            }
            if (slide.speaker_note_ref) {
                html += `<div class="detail-field"><div class="detail-label">播报稿 ref</div><div class="detail-value" style="font-size:12px;color:#888">${escapeHtml(slide.speaker_note_ref)}</div></div>`;
            }

            // Image prompt
            if (prompt) {
                html += `<div style="margin-top:12px;padding:10px;background:#f8f9ff;border:1px solid #e0e0f0;border-radius:4px">`;
                html += `<div style="font-size:13px;font-weight:600;margin-bottom:6px">🖼 图片提示词</div>`;
                html += `<div class="detail-field"><div class="detail-label">中文</div><div class="detail-value" style="font-size:12px">${escapeHtml(prompt.prompt_zh || '')}</div></div>`;
                html += `<div class="detail-field"><div class="detail-label">English</div><div class="detail-value" style="font-size:12px;color:#555">${escapeHtml(prompt.prompt_en || '')}</div></div>`;
                if (prompt.negative_prompt) {
                    html += `<div class="detail-field"><div class="detail-label">负面提示词</div><div class="detail-value" style="font-size:11px;color:#888">${escapeHtml(prompt.negative_prompt)}</div></div>`;
                }
                html += `<div class="detail-field"><div class="detail-label">状态</div><div class="detail-value" style="font-size:11px;color:#888">${prompt.status || 'not_generated'}</div></div>`;
                html += `</div>`;
            }

            html += '</div>';
            slideDetailContainer.innerHTML = html;
        } else {
            slideDetailContainer.innerHTML = '<div class="empty-state"><h2>📄 选择幻灯片</h2><p>点击左侧幻灯片查看详情</p></div>';
        }
    } else {
        slideDetailContainer.innerHTML = '<div class="empty-state"><h2>📄 选择幻灯片</h2><p>点击左侧幻灯片查看详情</p></div>';
    }
}

function selectSlide(slideId) {
    selectedPptSlideId = slideId;
    renderPptStage();
}

// ═══════════════════════════════════════════════════════════════════
// Action Panel (Right)
// ═══════════════════════════════════════════════════════════════════
function renderActionPanel(itemId, pit, selItem) {
    const container = document.getElementById('actionContent');
    const trans = state.translations_by_item_id[itemId];
    const script = state.scripts_by_item_id[itemId];

    const transLabel = { 'not_needed': '无需翻译 ✅', 'not_requested': '未翻译', 'done': '已翻译 ✅', 'failed': '失败 ❌', 'stale': '已过期 ⚠️', 'unknown': '未知' };
    const scriptLabel = { 'not_started': '未生成', 'draft': '草稿', 'confirmed': '已确认 ✅', 'stale': '已过期 ⚠️', 'failed': '失败 ❌' };
    const reviewLabel = { 'pending': '待确认', 'confirmed': '已确认 ✅', 'rejected': '已拒绝' };

    const canConfirm = pit.enabled && script && script.script && script.script.trim()
        && (pit.script_status === 'draft');
    const canTranslate = pit.translation_status === 'not_requested' || pit.translation_status === 'unknown' || pit.translation_status === 'stale';
    const canGenerateScript = pit.script_status === 'not_started' || pit.script_status === 'failed' || pit.script_status === 'stale';

    container.innerHTML = `
        <div class="action-status">
            <div class="action-status-row"><span class="action-status-label">翻译</span><span class="action-status-value">${transLabel[pit.translation_status] || pit.translation_status}</span></div>
            <div class="action-status-row"><span class="action-status-label">播报稿</span><span class="action-status-value">${scriptLabel[pit.script_status] || pit.script_status}</span></div>
            <div class="action-status-row"><span class="action-status-label">确认</span><span class="action-status-value">${reviewLabel[pit.review_status] || pit.review_status}</span></div>
            <div class="action-status-row"><span class="action-status-label">启用</span><span class="action-status-value">${pit.enabled ? '✅ 是' : '❌ 否'}</span></div>
        </div>
        ${canTranslate ? `<button class="action-btn primary" onclick="translateItem('${itemId}')">🌐 翻译此条</button>` : ''}
        ${canGenerateScript ? `<button class="action-btn primary" onclick="generateScript('${itemId}')">📝 生成播报稿</button>` : `<button class="action-btn" onclick="generateScript('${itemId}', true)">🔄 重新生成播报稿</button>`}
        ${canConfirm ? `<button class="action-btn warning" onclick="confirmScript('${itemId}')">✅ 确认该新闻</button>` : ''}
        ${pit.enabled ? `<button class="action-btn danger" onclick="disableItem('${itemId}')">⊘ 禁用该新闻</button>`
                      : `<button class="action-btn" onclick="restoreItem('${itemId}')">↩ 恢复该新闻</button>`}
    `;
}

// ═══════════════════════════════════════════════════════════════════
// Tab Switching
// ═══════════════════════════════════════════════════════════════════
document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', function() {
        const centerPanel = this.closest('.center-panel');
        if (!centerPanel) return;
        const tabContent = centerPanel.querySelector('.tab-content');
        const targetId = TAB_TARGETS[this.dataset.tab];
        if (!tabContent || !targetId) {
            console.warn('Unknown tab target:', this.dataset.tab);
            return;
        }
        centerPanel.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        tabContent.querySelectorAll('.tab-pane').forEach(p => p.classList.remove('active'));
        this.classList.add('active');
        const targetPane = document.getElementById(targetId);
        if (targetPane) {
            targetPane.classList.add('active');
        }
    });
});

document.getElementById('scriptPartsList').addEventListener('click', event => {
    const item = event.target.closest('[data-script-part-slide]');
    if (!item) return;
    selectScriptPart(Number(item.dataset.scriptPartSlide));
});

document.getElementById('slideList').addEventListener('click', event => {
    const item = event.target.closest('[data-slide-id]');
    if (!item) return;
    selectSlide(decodeURIComponent(item.dataset.slideId || ''));
});

// ═══════════════════════════════════════════════════════════════════
// API Actions
// ═══════════════════════════════════════════════════════════════════

// ── Toggle Enabled ──
async function toggleEnabled(itemId, newState) {
    try {
        const endpoint = newState ? '/api/production/items/restore' : '/api/production/items/disable';
        const resp = await fetch(endpoint, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({item_id: itemId}),
        });
        if (!resp.ok) {
            const err = await resp.json();
            showToast(err.error || '操作失败', 'error');
            return;
        }
        showToast(newState ? '已恢复' : '已禁用', 'success');
        await loadProductionDetail();
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Disable ──
async function disableItem(itemId) {
    return toggleEnabled(itemId, false);
}

// ── Restore ──
async function restoreItem(itemId) {
    return toggleEnabled(itemId, true);
}

// ── Move Item (Reorder) ──
async function moveItem(itemId, direction) {
    const all = getAllSortedItems();
    const idx = all.findIndex(it => it.item_id === itemId);
    if (idx === -1) return;
    const swapIdx = idx + direction;
    if (swapIdx < 0 || swapIdx >= all.length) return;

    const ids = all.map(it => it.item_id);
    [ids[idx], ids[swapIdx]] = [ids[swapIdx], ids[idx]];

    try {
        const resp = await fetch('/api/production/items/reorder', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({ordered_item_ids: ids}),
        });
        if (!resp.ok) {
            const err = await resp.json();
            showToast(err.error || '排序失败', 'error');
            return;
        }
        await loadProductionDetail();
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Translate ──
async function translateItem(itemId) {
    showToast('⏳ 正在翻译...', 'info');
    try {
        const resp = await fetch('/api/production/items/translate', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({item_id: itemId, fields: ['title', 'summary', 'content_excerpt']}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showToast(data.error || '翻译失败', 'error');
        } else {
            showToast('✅ 翻译完成', 'success');
            await loadProductionDetail();
            selectItem(itemId);
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Generate Script ──
async function generateScript(itemId, force) {
    const label = force ? '重新生成' : '生成';
    showToast(`⏳ 正在${label}播报稿...`, 'info');
    // Read target_length from selector element if present, else fall back to 200
    const selector = document.getElementById('scriptLengthSelector');
    let targetLength = 200;
    let outputPurpose = 'daily_briefing';
    if (selector) {
        targetLength = parseInt(selector.value, 10);
        // Determine output_purpose from selected length
        const purposeMap = { 120: 'brief', 200: 'daily_briefing', 350: 'detailed', 800: 'article_material', 150: 'ppt_speaker_note' };
        outputPurpose = purposeMap[targetLength] || 'daily_briefing';
    }
    try {
        const resp = await fetch('/api/production/items/generate-script', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({item_id: itemId, force: !!force, target_length: targetLength, output_purpose: outputPurpose}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            if (resp.status === 409) {
                showToast('已有播报稿，使用"重新生成"覆盖', 'info');
            } else {
                showToast(data.error || `${label}失败`, 'error');
            }
        } else {
            showToast(`✅ 播报稿已${label}`, 'success');
            await loadProductionDetail();
            selectItem(itemId);
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Save Script ──
async function saveScript(itemId) {
    const script = document.getElementById('scriptTextarea').value;
    if (!script.trim()) {
        showToast('播报稿不能为空', 'error');
        return;
    }
    // 若稿件已确认，警告用户保存会撤销确认状态
    const pit = getItemById(itemId);
    if (pit && pit.script_status === 'confirmed') {
        if (!confirm('此稿件已确认。保存修改会将状态重置为"草稿"，需要重新确认后才能生成总播报稿。是否继续？')) {
            return;
        }
    }
    try {
        const resp = await fetch('/api/production/items/save-script', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({item_id: itemId, script: script}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showToast(data.error || '保存失败', 'error');
        } else {
            showToast('✅ 播报稿已保存', 'success');
            await loadProductionDetail();
            selectItem(itemId);
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Confirm Script ──
async function confirmScript(itemId) {
    try {
        const resp = await fetch('/api/production/items/confirm', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({item_id: itemId}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showToast(data.error || '确认失败', 'error');
        } else {
            showToast('✅ 已确认', 'success');
            await loadProductionDetail();
            selectItem(itemId);
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Generate Final Script ──
async function generateFinalScript() {
    showToast('⏳ 正在生成总播报稿...', 'info');
    try {
        const resp = await fetch('/api/production/generate-final-script', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showToast(data.error || '生成失败', 'error');
        } else {
            showToast('✅ 总播报稿已开始生成', 'success');
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ═══════════════════════════════════════════════════════════════════
// v0.14 PPT Outline Actions
// ═══════════════════════════════════════════════════════════════════

async function generatePptOutline(force) {
    showToast('⏳ 正在生成 PPT 大纲...', 'info');
    try {
        const resp = await fetch('/api/production/generate-ppt-outline', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({force: !!force, slide_mode: 'standard', style_name: 'ai_news_editorial'}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showToast(data.error || '生成失败', 'error');
        } else {
            showToast(`✅ ${data.message} (${data.slide_count || 0} 页, ${data.image_prompt_count || 0} 提示词)`, 'success');
            await loadProductionDetail();
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

async function confirmPptOutline() {
    showToast('⏳ 正在确认 PPT 大纲...', 'info');
    try {
        const resp = await fetch('/api/production/confirm-ppt-outline', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showToast(data.error || '确认失败', 'error');
        } else {
            showToast('✅ PPT 大纲已确认', 'success');
            await loadProductionDetail();
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

async function regenerateImagePrompts() {
    showToast('⏳ 正在重新生成图片提示词...', 'info');
    try {
        const resp = await fetch('/api/production/regenerate-image-prompts', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({force: true}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showToast(data.error || '重新生成失败', 'error');
        } else {
            showToast(`✅ ${data.message} (${data.image_prompt_count || 0} 条)`, 'success');
            await loadProductionDetail();
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ═══════════════════════════════════════════════════════════════════
// Add Items Dialog
// ═══════════════════════════════════════════════════════════════════
async function openAddDialog() {
    document.getElementById('addDialog').style.display = 'flex';
    const listContainer = document.getElementById('addDialogList');

    try {
        const resp = await fetch('/api/candidate');
        if (!resp.ok) {
            listContainer.innerHTML = '<p style="color:#f44336">加载候选数据失败</p>';
            return;
        }
        candidateData = await resp.json();
        if (!candidateData.categories) {
            listContainer.innerHTML = '<p style="color:#888">暂无候选数据</p>';
            return;
        }

        // Get current item ids from production state
        const currentIds = new Set((state.production_state?.items || []).map(it => it.item_id));

        let html = '';
        for (const [catKey, catVal] of Object.entries(candidateData.categories)) {
            if (!catVal.items || catVal.items.length === 0) continue;
            const items = catVal.items.filter(it => !currentIds.has(it.id));
            if (items.length === 0) continue;
            html += `<div style="margin-bottom:12px"><strong>${escapeHtml(catVal.name || catKey)}</strong></div>`;
            for (const item of items) {
                html += `<label style="display:flex;align-items:flex-start;gap:8px;padding:6px 8px;border-bottom:1px solid #f0f0f0;cursor:pointer">
                    <input type="checkbox" class="add-checkbox" value="${item.id}" style="margin-top:2px">
                    <div style="font-size:13px">${escapeHtml(item.title || item.id)}<br><span style="font-size:11px;color:#888">${escapeHtml(item.source_name || '')}</span></div>
                </label>`;
            }
        }
        if (!html) {
            html = '<p style="color:#888">所有候选新闻已在制作项目中</p>';
        }
        listContainer.innerHTML = html;
    } catch (e) {
        listContainer.innerHTML = '<p style="color:#f44336">加载失败: ' + e.message + '</p>';
    }
}

function closeAddDialog() {
    document.getElementById('addDialog').style.display = 'none';
}

async function confirmAddItems() {
    const checked = document.querySelectorAll('.add-checkbox:checked');
    const itemIds = Array.from(checked).map(cb => cb.value);
    if (itemIds.length === 0) {
        showToast('请选择至少一条新闻', 'error');
        return;
    }

    try {
        const resp = await fetch('/api/production/items/add', {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({item_ids: itemIds}),
        });
        const data = await resp.json();
        if (!resp.ok) {
            showToast(data.error || '加入失败', 'error');
            return;
        }
        showToast(`✅ 已加入 ${data.added_count || itemIds.length} 条新闻`, 'success');
        closeAddDialog();
        await loadProductionDetail();
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ═══════════════════════════════════════════════════════════════════
// Task Polling
// ═══════════════════════════════════════════════════════════════════
async function startTaskPolling() {
    if (taskPollingId) return;

    async function poll() {
        try {
            const resp = await fetch('/api/status');
            const data = await resp.json();
            const indicator = document.getElementById('taskIndicator');

            if (data.status === 'running') {
                const pct = data.progress_percent || 0;
                const label = data.step_label || data.step || data.message || '执行中...';
                indicator.innerHTML = `
                    <span class="task-msg">⏳ ${escapeHtml(label)}</span>
                    <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>`;
                taskPollingId = setTimeout(poll, 2000);
            } else if (data.status === 'success') {
                indicator.innerHTML = `<span style="font-size:12px;color:#4CAF50">✅ ${escapeHtml(data.message || '完成')}</span>`;
                if (taskPollingId) { clearTimeout(taskPollingId); taskPollingId = null; }
                setTimeout(() => { loadProductionDetail(); }, 2000);
            } else if (data.status === 'failed') {
                indicator.innerHTML = `<span style="font-size:12px;color:#f44336">❌ ${escapeHtml(data.error || '失败')}</span>`;
                if (taskPollingId) { clearTimeout(taskPollingId); taskPollingId = null; }
            } else {
                indicator.innerHTML = '';
                taskPollingId = setTimeout(poll, 5000);
            }
        } catch (e) {
            taskPollingId = setTimeout(poll, 5000);
        }
    }
    poll();
}

// ═══════════════════════════════════════════════════════════════════
// Utility Functions
// ═══════════════════════════════════════════════════════════════════
function escapeHtml(str) {
    if (typeof str !== 'string') return String(str || '');
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

function safeUrl(url) {
    if (typeof url !== 'string' || !url) return '';
    try {
        const parsed = new URL(url, window.location.origin);
        if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
            return escapeHtml(url);
        }
    } catch (_) {}
    return '';
}

function showToast(msg, type) {
    const t = document.getElementById('toast');
    t.textContent = msg;
    t.className = 'toast ' + type + ' show';
    setTimeout(() => { t.classList.remove('show'); }, 3000);
}

// ═══════════════════════════════════════════════════════════════════
// Init
// ═══════════════════════════════════════════════════════════════════
loadProductionDetail();
