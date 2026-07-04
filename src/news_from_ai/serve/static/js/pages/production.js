// Production page entry module (v0.14.8)
// ═══════════════════════════════════════════════════════════════════
// Imports sub-modules, sets up event delegation, stage navigation, init.

import {
    selectedItemId, currentStage, VALID_STAGES, TAB_TARGETS,
    setCurrentStage, setSelectedItemId, setSelectedScriptPartId,
    setSelectedPptSlideId, getSortedEnabledItems, getItemById,
    getSelectedItem
} from './production-state.js';

import {
    loadProductionDetail, toggleEnabled, disableItem, restoreItem,
    moveItem, translateItem, generateScript, saveScript, confirmScript,
    generateFinalScript, generatePptOutline, confirmPptOutline,
    regenerateImagePrompts, openAddDialog, closeAddDialog, confirmAddItems
} from './production-api.js';

import {
    render, renderNewsList, renderDetail, renderTranslationTabFromStore,
    renderScriptStageActions, renderPptStageActions, renderScriptStage,
    renderPptStage, renderActionPanel, clearDetail, convergeActionButtons,
    renderCurrentStage, showToast
} from './production-render.js';

// ── Stage Navigation ────────────────────────────────────────────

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

function switchStage(stage, options = {}) {
    const { updateHistory = true } = options;

    if (!VALID_STAGES.has(stage)) {
        console.warn('Invalid stage:', stage);
        return;
    }

    setCurrentStage(stage);

    syncStageNavigation(stage);
    renderCurrentStage();

    if (updateHistory && location.hash !== `#${stage}`) {
        history.pushState(null, '', `#${stage}`);
    }
}

function selectItem(itemId) {
    if (itemId === selectedItemId) return;
    setSelectedItemId(itemId);
    renderDetail(itemId);
    renderNewsList();
}

function selectScriptPart(slideId) {
    setSelectedScriptPartId(slideId);
    renderScriptStage();
}

function selectSlide(slideId) {
    setSelectedPptSlideId(slideId);
    renderPptStage();
}

// ── Event Delegation ────────────────────────────────────────────

document.body.addEventListener('click', event => {
    const trigger = event.target.closest('[data-action]');
    if (!trigger) return;

    const action = trigger.dataset.action;
    const itemId = trigger.dataset.itemId;
    const force = trigger.dataset.force === 'true';

    switch (action) {
        // ── Navigation ──
        case 'select-item':
            if (itemId) selectItem(itemId);
            break;

        case 'switch-stage': {
            const stage = trigger.dataset.stage;
            if (stage) switchStage(stage);
            break;
        }

        // ── News Item Actions ──
        case 'toggle-enabled': {
            const toggleItemId = trigger.dataset.itemId;
            if (!toggleItemId) break;
            let newState;
            if (trigger.tagName === 'INPUT' && trigger.type === 'checkbox') {
                newState = trigger.checked;
            } else {
                newState = trigger.dataset.currentEnabled !== 'true';
            }
            toggleEnabled(toggleItemId, newState);
            break;
        }

        case 'disable-item':
            if (itemId) disableItem(itemId);
            break;

        case 'restore-item':
            if (itemId) restoreItem(itemId);
            break;

        case 'move-item': {
            const direction = parseInt(trigger.dataset.direction, 10);
            if (itemId && !isNaN(direction)) moveItem(itemId, direction);
            break;
        }

        // ── Translation ──
        case 'translate-item':
            if (itemId) translateItem(itemId);
            break;

        case 'toggle-lang': {
            const showTrans = trigger.dataset.showTrans === 'true';
            window._showTrans = showTrans;
            renderTranslationTabFromStore();
            break;
        }

        // ── Script ──
        case 'generate-script':
            if (itemId) generateScript(itemId, force);
            break;

        case 'save-script':
            if (itemId) saveScript(itemId);
            break;

        case 'confirm-script':
            if (itemId) confirmScript(itemId);
            break;

        case 'generate-final-script':
            generateFinalScript();
            break;

        // ── PPT ──
        case 'generate-ppt-outline':
            generatePptOutline(force);
            break;

        case 'confirm-ppt-outline':
            confirmPptOutline();
            break;

        case 'regenerate-image-prompts':
            regenerateImagePrompts();
            break;

        // ── Add Dialog ──
        case 'open-add-dialog':
            openAddDialog();
            break;

        case 'close-add-dialog':
            closeAddDialog();
            break;

        case 'close-add-dialog-backdrop':
            if (event.target === trigger) closeAddDialog();
            break;

        case 'confirm-add-items':
            confirmAddItems();
            break;

        // ── Retry Load ──
        case 'retry-load':
            loadProductionDetail();
            break;

        default:
            break;
    }
});

// ── Tab Switching ───────────────────────────────────────────────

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

// ── Script Parts List Click ─────────────────────────────────────

document.getElementById('scriptPartsList').addEventListener('click', event => {
    const item = event.target.closest('[data-script-part-slide]');
    if (!item) return;
    selectScriptPart(Number(item.dataset.scriptPartSlide));
});

// ── Slide List Click ────────────────────────────────────────────

document.getElementById('slideList').addEventListener('click', event => {
    const item = event.target.closest('[data-slide-id]');
    if (!item) return;
    selectSlide(decodeURIComponent(item.dataset.slideId || ''));
});

// ── Popstate Handler ────────────────────────────────────────────

window.addEventListener('popstate', () => {
    switchStage(getStageFromHash(), { updateHistory: false });
});

// ── Restore Stage from Hash on Load ─────────────────────────────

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

// ── Init ────────────────────────────────────────────────────────

loadProductionDetail();