// Production page render functions (v0.14.8)
// ═══════════════════════════════════════════════════════════════════
// No API calls, no direct state mutation — pure rendering + small helpers

import {
    state, selectedItemId, selectedScriptPartId, selectedPptSlideId, currentStage, scriptPreferences,
    setSelectedItemId, getSortedEnabledItems, getAllSortedItems, getItemById, getSelectedItem
} from './production-state.js';

// ── Utility Functions ───────────────────────────────────────────

export function escapeHtml(str) {
    if (typeof str !== 'string') return String(str || '');
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

export function safeUrl(url) {
    if (typeof url !== 'string' || !url) return '';
    try {
        const parsed = new URL(url, window.location.origin);
        if (parsed.protocol === 'http:' || parsed.protocol === 'https:') {
            return escapeHtml(url);
        }
    } catch (_) {}
    return '';
}

export function showToast(msg, type) {
    const t = document.getElementById('toast');
    if (!t) return;
    t.textContent = msg;
    t.className = 'toast ' + type + ' show';
    setTimeout(() => { t.classList.remove('show'); }, 3000);
}

export function statusLabel(s) {
    const map = { 'not_started': '未生成', 'ready': '已就绪 ✅', 'stale': '已过期 ⚠️', 'failed': '失败 ❌' };
    return map[s] || s;
}

export function pptStatusLabel(s) {
    const map = { 'not_started': '未生成', 'draft': '草稿', 'ready': '已就绪 ✅', 'stale': '已过期 ⚠️', 'failed': '失败 ❌' };
    return map[s] || s;
}

// ── Main Render Dispatcher ──────────────────────────────────────

export function render() {
    renderTopProgress();
    renderNewsList();
    // If selected item still exists, keep it selected; otherwise pick first enabled
    if (selectedItemId && state.production_state && state.production_state.items.some(it => it.item_id === selectedItemId)) {
        renderDetail(selectedItemId);
    } else {
        const first = getSortedEnabledItems();
        if (first.length > 0) {
            setSelectedItemId(first[0].item_id);
            renderDetail(first[0].item_id);
        } else {
            setSelectedItemId(null);
            clearDetail();
        }
    }

    renderCurrentStage();
}

// ── Top Progress ────────────────────────────────────────────────

export function renderTopProgress() {
    const p = state.progress;
    if (!p) {
        document.getElementById('topProgress').innerHTML = '<span style="color:#999">未进入制作编排</span>';
        return;
    }
    document.getElementById('pageDate').textContent = state.selected ? state.selected.date : '—';

    const allConfirmed = p.all_enabled_confirmed;
    const btnDisabled = !allConfirmed ? 'disabled' : '';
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
        `<button class="final-script-btn" ${btnDisabled} data-action="generate-final-script">${btnLabel}</button>`;
}

export function getStatusBadge(pit) {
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

// ── News List ───────────────────────────────────────────────────

export function renderNewsList() {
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

        html += `<div class="news-item${disabledClass}${activeClass}" data-action="select-item" data-item-id="${escapeHtml(pit.item_id)}">
            <input type="checkbox" class="news-checkbox" ${pit.enabled ? 'checked' : ''}
                   data-action="toggle-enabled" data-item-id="${escapeHtml(pit.item_id)}">
            <div class="news-content">
                <div class="news-title">${escapeHtml(title)}</div>
                <div class="news-meta">${escapeHtml(source)} · ${pit.order}</div>
                <div class="news-badges">${statusBadge}</div>
            </div>
            <div class="news-actions">
                <button class="news-action-btn" data-action="move-item" data-item-id="${escapeHtml(pit.item_id)}" data-direction="-1" title="上移">↑</button>
                <button class="news-action-btn" data-action="move-item" data-item-id="${escapeHtml(pit.item_id)}" data-direction="1" title="下移">↓</button>
                <button class="news-action-btn" data-action="toggle-enabled" data-item-id="${escapeHtml(pit.item_id)}" data-current-enabled="${pit.enabled}" title="${pit.enabled ? '禁用' : '恢复'}">${pit.enabled ? '⊘' : '↩'}</button>
            </div>
        </div>`;
    }
    container.innerHTML = html;
}

// ── Detail Tabs ─────────────────────────────────────────────────

export function clearDetail() {
    ['tabOverview','tabMaterials','tabTranslation','tabScript','tabPpt'].forEach(id => {
        document.getElementById(id).innerHTML = '<div class="empty-state"><h2>📋 选择一条新闻</h2><p>点击左侧新闻查看详情</p></div>';
    });
    document.getElementById('actionContent').innerHTML = '<div class="empty-state"><p style="font-size:13px">选择左侧新闻<br>查看可执行的操作</p></div>';
}

export function renderDetail(itemId) {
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

export function renderTranslationTab(itemId, pit, selItem, trans) {
    const lang = (selItem.lang || '').toLowerCase();
    const container = document.getElementById('tabTranslation');

    if (lang === 'zh' || lang === 'zh-cn' || lang === 'cn') {
        container.innerHTML = `<div class="empty-state"><h2>✅ 无需翻译</h2><p>此新闻为中文内容</p></div>`;
        return;
    }

    if (pit.translation_status === 'not_requested') {
        container.innerHTML =
            `<div class="empty-state"><h2>🌐 英文内容</h2>
             <button class="action-btn primary" data-action="translate-item" data-item-id="${escapeHtml(itemId)}" style="display:inline-block;width:auto;margin-top:12px">翻译标题和摘要</button></div>`;
        return;
    }

    if (pit.translation_status === 'done' && trans) {
        const showTrans = window._showTrans || false;
        // 安全地存储数据，避免在 onclick 中内嵌 JSON（防止 XSS 和属性转义问题）
        window._transTabData = { itemId, pit, selItem, trans };
        container.innerHTML = `
            <div class="lang-toggle">
                <button class="lang-btn ${!showTrans ? 'active' : ''}" data-action="toggle-lang" data-show-trans="false">原文</button>
                <button class="lang-btn ${showTrans ? 'active' : ''}" data-action="toggle-lang" data-show-trans="true">中文</button>
                <button class="action-btn" data-action="translate-item" data-item-id="${escapeHtml(itemId)}" style="display:inline-block;width:auto;margin-left:auto;padding:4px 12px;font-size:12px">🔄 重新翻译</button>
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
        container.innerHTML = `<div class="empty-state"><h2>❌ 翻译失败</h2><button class="action-btn primary" data-action="translate-item" data-item-id="${escapeHtml(itemId)}" style="display:inline-block;width:auto;margin-top:12px">重试</button></div>`;
        return;
    }

    if (pit.translation_status === 'unknown') {
        container.innerHTML =
            `<div class="empty-state"><h2>🌐 语言未知</h2>
             <p style="color:#888;font-size:13px;margin-bottom:8px">无法自动识别此新闻的语言，可尝试翻译</p>
             <button class="action-btn primary" data-action="translate-item" data-item-id="${escapeHtml(itemId)}" style="display:inline-block;width:auto;margin-top:4px">尝试翻译</button></div>`;
        return;
    }

    if (pit.translation_status === 'stale') {
        container.innerHTML =
            `<div class="empty-state"><h2>⚠️ 译文可能过期</h2>
             <p style="color:#888;font-size:13px;margin-bottom:8px">源内容已变更，建议重新翻译</p>
             <button class="action-btn primary" data-action="translate-item" data-item-id="${escapeHtml(itemId)}" style="display:inline-block;width:auto;margin-top:4px">重新翻译</button></div>`;
        return;
    }

    container.innerHTML = `<div class="loading-state"><p>⏳ 翻译状态: ${pit.translation_status}</p></div>`;
}

export function renderTranslationTabFromStore() {
    const d = window._transTabData;
    if (!d) return;
    renderTranslationTab(d.itemId, d.pit, d.selItem, d.trans);
}

export function renderScriptTab(itemId, pit, selItem) {
    const container = document.getElementById('tabScript');
    const script = state.scripts_by_item_id[itemId];
    const safeId = escapeHtml(itemId);
    const preferredLength = script?.target_length || scriptPreferences.default_target_length || 200;
    const preferredPurpose = script?.output_purpose || scriptPreferences.default_purpose || 'daily_briefing';

    if (pit.script_status === 'not_started') {
        container.innerHTML =
            `<div class="empty-state"><h2>📝 播报稿未生成</h2>
             <div style="margin:12px 0;display:flex;gap:8px;align-items:center;justify-content:center;flex-wrap:wrap">
               <label style="font-size:13px;color:#666">稿件长度:</label>
               <select id="scriptLengthSelector" style="padding:6px 10px;border:1px solid #ccc;border-radius:4px;font-size:13px">
                 ${renderScriptLengthOptions(preferredLength)}
               </select>
               <label style="font-size:13px;color:#666">输出用途:</label>
               <select id="scriptPurposeSelector" style="padding:6px 10px;border:1px solid #ccc;border-radius:4px;font-size:13px">
                 ${renderScriptPurposeOptions(preferredPurpose)}
               </select>
             </div>
             <button class="action-btn primary" data-action="generate-script" data-item-id="${safeId}" style="display:inline-block;width:auto;margin-top:12px">生成播报稿</button></div>`;
        return;
    }

    if (pit.script_status === 'failed') {
        container.innerHTML = `<div class="empty-state"><h2>❌ 生成失败</h2><button class="action-btn warning" data-action="generate-script" data-item-id="${safeId}" data-force="true" style="display:inline-block;width:auto;margin-top:12px">重新生成</button></div>`;
        return;
    }

    if (script) {
        const isStale = pit.script_status === 'stale';
        const isConfirmed = pit.script_status === 'confirmed';
        let confirmBtn;
        if (isConfirmed) {
            confirmBtn = `<button class="action-btn" disabled style="flex:1">✅ 已确认</button>`;
        } else if (isStale) {
            confirmBtn = `<button class="action-btn" disabled style="flex:1" title="稿件已过期，请先保存修改或重新生成后再确认">✅ 需先保存或重新生成</button>`;
        } else {
            confirmBtn = `<button class="action-btn warning" data-action="confirm-script" data-item-id="${safeId}" style="flex:1">✅ 确认稿件</button>`;
        }
        const staleBanner = isStale
            ? `<div style="padding:6px 10px;background:#fff3e0;border:1px solid #ffe0b2;border-radius:4px;font-size:12px;color:#e65100;margin-bottom:8px">⚠️ 稿件已过期（源内容已变更），请先保存修改或重新生成后再确认</div>`
            : '';
        container.innerHTML = `
            ${staleBanner}
            <div style="margin-bottom:8px;display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
                <span style="font-size:12px;color:#888">字数: ${script.word_count || 0} · 状态: ${statusLabel(pit.script_status)}</span>
                <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
                  <select id="scriptLengthSelector" style="padding:4px 8px;border:1px solid #ccc;border-radius:4px;font-size:12px">
                    ${renderScriptLengthOptions(preferredLength)}
                  </select>
                  <select id="scriptPurposeSelector" style="padding:4px 8px;border:1px solid #ccc;border-radius:4px;font-size:12px">
                    ${renderScriptPurposeOptions(preferredPurpose)}
                  </select>
                  <button class="action-btn" data-action="generate-script" data-item-id="${safeId}" data-force="true" style="display:inline-block;width:auto;padding:4px 12px;font-size:12px">重新生成</button>
                </div>
            </div>
            <textarea class="detail-textarea" id="scriptTextarea">${escapeHtml(script.script || '')}</textarea>
            <div style="margin-top:8px;display:flex;gap:8px">
                <button class="action-btn primary" data-action="save-script" data-item-id="${safeId}" style="flex:1">💾 保存修改</button>
                ${confirmBtn}
            </div>
        `;
        return;
    }

    container.innerHTML = `<div class="loading-state"><p>⏳ 加载播报稿...</p></div>`;
}

function renderScriptLengthOptions(selectedLength) {
    const options = [
        [120, '快讯 (120 字)'],
        [200, '日报播报 (200 字)'],
        [350, '深度播报 (350 字)'],
        [800, '文章素材 (800 字)'],
        [150, 'PPT 讲稿 (150 字)'],
    ];
    return options.map(([value, label]) => {
        const selected = Number(selectedLength) === value ? ' selected' : '';
        return `<option value="${value}"${selected}>${label}</option>`;
    }).join('');
}

function renderScriptPurposeOptions(selectedPurpose) {
    const options = [
        ['brief', '快讯'],
        ['daily_briefing', '日报播报'],
        ['detailed', '深度播报'],
        ['article_material', '文章素材'],
        ['ppt_speaker_note', 'PPT 讲稿'],
    ];
    return options.map(([value, label]) => {
        const selected = selectedPurpose === value ? ' selected' : '';
        return `<option value="${value}"${selected}>${label}</option>`;
    }).join('');
}

export function renderPptTab(itemId, pit, selItem) {
    const container = document.getElementById('tabPpt');
    const outline = state.ppt_outline;
    const prompts = state.image_prompts_by_slide_id || {};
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
                ${canGenerate ? `<button class="action-btn primary" data-action="generate-ppt-outline" style="display:inline-block;width:auto;margin-top:12px">🎬 生成 PPT 大纲</button>`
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

// ── Action Panel ───────────────────────────────────────────────

export function renderActionPanel(itemId, pit, selItem) {
    const container = document.getElementById('actionContent');
    const trans = state.translations_by_item_id[itemId];
    const script = state.scripts_by_item_id[itemId];
    const safeId = escapeHtml(itemId);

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
        ${canTranslate ? `<button class="action-btn primary" data-action="translate-item" data-item-id="${safeId}">🌐 翻译此条</button>` : ''}
        ${canGenerateScript ? `<button class="action-btn primary" data-action="generate-script" data-item-id="${safeId}">📝 生成播报稿</button>` : `<button class="action-btn" data-action="generate-script" data-item-id="${safeId}" data-force="true">🔄 重新生成播报稿</button>`}
        ${canConfirm ? `<button class="action-btn warning" data-action="confirm-script" data-item-id="${safeId}">✅ 确认该新闻</button>` : ''}
        ${pit.enabled ? `<button class="action-btn danger" data-action="disable-item" data-item-id="${safeId}">⊘ 禁用该新闻</button>`
                      : `<button class="action-btn" data-action="restore-item" data-item-id="${safeId}">↩ 恢复该新闻</button>`}
    `;
}

// ── Stage-Specific Render Functions ────────────────────────────

export function renderScriptStage() {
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

export function renderScriptStageActions() {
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
        html += `<button class="action-btn" data-action="generate-final-script" data-force="true">🔄 重新生成总播报稿</button>`;
    } else if (allConfirmed) {
        html += `<button class="action-btn primary" data-action="generate-final-script">🎯 生成总播报稿</button>`;
    } else {
        html += `<button class="action-btn" disabled>请先确认所有新闻</button>`;
    }

    container.innerHTML = html;
}

export function renderPptStageActions() {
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
            <button class="action-btn" data-action="generate-ppt-outline" data-force="true">🔄 重新生成大纲</button>
            <button class="action-btn" data-action="regenerate-image-prompts">🖼 重新生成图片提示词</button>
            ${pptStatus === 'draft' ? `<button class="action-btn warning" data-action="confirm-ppt-outline">✅ 确认大纲</button>` : ''}
        `;
    } else if (allConfirmed && fss === 'ready') {
        html += `<button class="action-btn primary" data-action="generate-ppt-outline">🎬 生成 PPT 大纲</button>`;
    } else {
        html += `<button class="action-btn" disabled>请先完成总播报稿</button>`;
    }

    container.innerHTML = html;
}

export function renderPptStage() {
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

// ── Stage Navigation Rendering ─────────────────────────────────

export function renderCurrentStage() {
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

export function convergeActionButtons(stage) {
    if (stage === 'news') {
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
