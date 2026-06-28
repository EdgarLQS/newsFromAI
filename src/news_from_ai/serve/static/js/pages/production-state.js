// Production page state management (v0.14.8)
// ═══════════════════════════════════════════════════════════════════

// Global mutable state
export let state = {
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

export let selectedItemId = null;
export let candidateData = null;
export let taskPollingId = null;
export let selectedScriptPartId = null;
export let selectedPptSlideId = null;
export let scriptPreferences = {
    default_purpose: 'daily_briefing',
    default_target_length: 200,
};

export let currentStage = 'news';
export const VALID_STAGES = new Set(['news', 'script', 'ppt', 'audio', 'ppt-project']);
export const TAB_TARGETS = {
    overview: 'tabOverview',
    materials: 'tabMaterials',
    translation: 'tabTranslation',
    script: 'tabScript',
    ppt: 'tabPpt',
    'script-preview': 'tabScriptPreview',
    'script-parts': 'tabScriptParts',
};

// ── State update functions ──────────────────────────────────────

export function setState(newState) { state = newState; }
export function setSelectedItemId(id) { selectedItemId = id; }
export function setCandidateData(data) { candidateData = data; }
export function setTaskPollingId(id) { taskPollingId = id; }
export function clearTaskPollingId() { taskPollingId = null; }
export function setSelectedScriptPartId(id) { selectedScriptPartId = id; }
export function setSelectedPptSlideId(id) { selectedPptSlideId = id; }
export function setCurrentStage(stage) { currentStage = stage; }
export function setScriptPreferences(preferences) {
    scriptPreferences = {
        default_purpose: preferences?.default_purpose || 'daily_briefing',
        default_target_length: Number.parseInt(preferences?.default_target_length, 10) || 200,
    };
}

// ── Derived state helpers ───────────────────────────────────────

export function getSortedEnabledItems() {
    const pstate = state.production_state;
    if (!pstate || !pstate.items) return [];
    const items = pstate.items.filter(it => it.enabled);
    items.sort((a, b) => a.order - b.order);
    return items;
}

export function getAllSortedItems() {
    const pstate = state.production_state;
    if (!pstate || !pstate.items) return [];
    const items = [...pstate.items];
    items.sort((a, b) => a.order - b.order);
    return items;
}

export function getItemById(id) {
    if (!state.production_state) return null;
    return state.production_state.items.find(it => it.item_id === id) || null;
}

export function getSelectedItem(id) {
    if (!state.selected || !state.selected.items) return null;
    return state.selected.items.find(it => it.id === id) || null;
}
