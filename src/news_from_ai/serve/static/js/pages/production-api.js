// Production page API layer (v0.14.8)
// ═══════════════════════════════════════════════════════════════════
// All functions that make HTTP requests. No render/state logic beyond API calls.

import {
    state, selectedItemId, candidateData, taskPollingId, scriptPreferences,
    setState, setCandidateData, setTaskPollingId, clearTaskPollingId, setScriptPreferences,
    getItemById, getAllSortedItems
} from './production-state.js';
import {
    render, showToast, escapeHtml
} from './production-render.js';

export async function startTaskPolling() {
    if (taskPollingId) return;

    async function poll() {
        try {
            const resp = await fetch('/api/status');
            const data = await resp.json();
            const task = data.task || {};
            const indicator = document.getElementById('taskIndicator');

            if (task.status === 'running') {
                const pct = task.progress_percent || 0;
                const label = task.step_label || task.step || task.message || '执行中...';
                indicator.innerHTML = `
                    <span class="task-msg">⏳ ${escapeHtml(label)}</span>
                    <div class="progress-bar"><div class="progress-fill" style="width:${pct}%"></div></div>`;
                setTaskPollingId(setTimeout(poll, 2000));
            } else if (task.status === 'success') {
                indicator.innerHTML = `<span style="font-size:12px;color:#4CAF50">✅ ${escapeHtml(task.message || '完成')}</span>`;
                if (taskPollingId) { clearTimeout(taskPollingId); setTaskPollingId(null); }
                setTimeout(() => { loadProductionDetail(); }, 2000);
            } else if (task.status === 'failed') {
                indicator.innerHTML = `<span style="font-size:12px;color:#f44336">❌ ${escapeHtml(task.error || '失败')}</span>`;
                if (taskPollingId) { clearTimeout(taskPollingId); clearTaskPollingId(); }
            } else {
                indicator.innerHTML = '';
                setTaskPollingId(setTimeout(poll, 5000));
            }
        } catch (e) {
            setTaskPollingId(setTimeout(poll, 5000));
        }
    }
    poll();
}

// ── Load Production Detail ──────────────────────────────────────

export async function loadProductionDetail() {
    try {
        const [detailResp, prefsResp] = await Promise.all([
            fetch('/api/production-detail'),
            fetch('/api/settings/preferences'),
        ]);
        if (!detailResp.ok) throw new Error('API 返回 ' + detailResp.status);
        const data = await detailResp.json();
        setState(data);

        if (prefsResp.ok) {
            const prefsData = await prefsResp.json();
            const scriptGen = prefsData?.preferences?.script_generation || {};
            setScriptPreferences(scriptGen);
        } else {
            setScriptPreferences(scriptPreferences);
        }

        render();
        startTaskPolling();
    } catch (e) {
        document.getElementById('newsList').innerHTML =
            `<div class="error-state"><h2>❌ 加载失败</h2><p>${e.message}</p>
             <button class="refresh-btn" data-action="retry-load">重试</button></div>`;
    }
}

// ── Toggle Enabled ──────────────────────────────────────────────

export async function toggleEnabled(itemId, newState) {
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

export async function disableItem(itemId) {
    return toggleEnabled(itemId, false);
}

export async function restoreItem(itemId) {
    return toggleEnabled(itemId, true);
}

// ── Move Item (Reorder) ─────────────────────────────────────────

export async function moveItem(itemId, direction) {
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

// ── Translate ───────────────────────────────────────────────────

export async function translateItem(itemId) {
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
            // selectItem(itemId) — this is called from event delegation
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Generate Script ─────────────────────────────────────────────

export async function generateScript(itemId, force) {
    const label = force ? '重新生成' : '生成';
    showToast(`⏳ 正在${label}播报稿...`, 'info');
    // Read request values from selectors when present; otherwise fall back to saved defaults.
    const selector = document.getElementById('scriptLengthSelector');
    const purposeSelector = document.getElementById('scriptPurposeSelector');
    let targetLength = scriptPreferences.default_target_length || 200;
    let outputPurpose = scriptPreferences.default_purpose || 'daily_briefing';
    if (selector) {
        targetLength = parseInt(selector.value, 10);
    }
    if (purposeSelector) {
        outputPurpose = purposeSelector.value || outputPurpose;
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
            // selectItem(itemId);
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Save Script ─────────────────────────────────────────────────

export async function saveScript(itemId) {
    const script = document.getElementById('scriptTextarea').value;
    if (!script.trim()) {
        showToast('播报稿不能为空', 'error');
        return;
    }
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
            // selectItem(itemId);
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Confirm Script ──────────────────────────────────────────────

export async function confirmScript(itemId) {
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
            // selectItem(itemId);
        }
    } catch (e) {
        showToast('网络错误: ' + e.message, 'error');
    }
}

// ── Generate Final Script ───────────────────────────────────────

export async function generateFinalScript() {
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

// ── Generate PPT Outline ────────────────────────────────────────

export async function generatePptOutline(force) {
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

export async function confirmPptOutline() {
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

export async function regenerateImagePrompts() {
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

// ── Add Items Dialog ────────────────────────────────────────────

export async function openAddDialog() {
    document.getElementById('addDialog').style.display = 'flex';
    const listContainer = document.getElementById('addDialogList');

    try {
        const resp = await fetch('/api/candidate');
        if (!resp.ok) {
            listContainer.innerHTML = '<p style="color:#f44336">加载候选数据失败</p>';
            return;
        }
        const data = await resp.json();
        setCandidateData(data);
        if (!data.categories) {
            listContainer.innerHTML = '<p style="color:#888">暂无候选数据</p>';
            return;
        }

        const currentIds = new Set((state.production_state?.items || []).map(it => it.item_id));

        let html = '';
        for (const [catKey, catVal] of Object.entries(data.categories)) {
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

export function closeAddDialog() {
    document.getElementById('addDialog').style.display = 'none';
}

export async function confirmAddItems() {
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
