// Settings page module - v0.14.7
import { apiGet, apiPost } from '../core/api.js';
import { $, $$ } from '../core/dom.js';
import { showToast } from '../core/toast.js';

document.addEventListener('DOMContentLoaded', () => {
  initSettings();
});

function initSettings() {
  // Navigation tabs
  const navBtns = $$('.settings-nav-btn');
  navBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      navBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      $$('.settings-section').forEach(s => s.classList.remove('active'));
      const section = document.getElementById(`section-${btn.dataset.section}`);
      if (section) section.classList.add('active');
    });
  });

  // Load preferences and config snapshot
  loadPreferences();
  loadConfigSnapshot();
  // Apply preset defaults after config loads (config snapshot overrides if saved)
  onLLMPresetChange();

  // Save interests
  $('#btnSaveInterests')?.addEventListener('click', saveInterests);

  // Add tag
  $('#btnAddTag')?.addEventListener('click', addInterestTag);

  // Add blocked tag
  $('#btnAddBlockedTag')?.addEventListener('click', addBlockedTag);

  // LLM test
  $('#btnTestLLM')?.addEventListener('click', testLLM);

  // LLM save
  $('#btnSaveLLM')?.addEventListener('click', saveLLMConfig);

  // TTS test
  $('#btnTestTTS')?.addEventListener('click', testTTS);

  // TTS save
  $('#btnSaveTTS')?.addEventListener('click', saveTTSConfig);

  // Agent save
  $('#btnSaveAgent')?.addEventListener('click', saveAgentConfig);

  // ppt-master save
  $('#btnSavePptMaster')?.addEventListener('click', savePptMasterConfig);

  // Script preferences save
  $('#btnSaveScriptPrefs')?.addEventListener('click', saveScriptPrefs);

  // LLM preset change
  $('#llmPreset')?.addEventListener('change', onLLMPresetChange);

  // Synthesis save
  $('#btnSaveSynthesis')?.addEventListener('click', saveSynthesisConfig);

  // Load advanced capability status
  loadCapabilityStatus();
}

async function loadPreferences() {
  try {
    const data = await apiGet('/api/settings/preferences');
    const prefs = data.preferences || {};
    renderInterestTags(prefs.interest_weights || {});
    renderBlockedTags(prefs.blocked_tags || []);
    const scriptGen = prefs.script_generation || {};
    if (scriptGen.default_target_length) {
      $('#customTargetLength').value = scriptGen.default_target_length;
    }
    if (scriptGen.default_purpose) {
      const purposeSelect = $('#defaultPurpose');
      for (const opt of purposeSelect.options) {
        if (opt.value === scriptGen.default_purpose) {
          opt.selected = true;
          break;
        }
      }
    }
  } catch (err) {
    showToast('加载偏好失败: ' + err.message, 'error');
  }
}

function renderInterestTags(weights) {
  const container = $('#interestTags');
  if (!container) return;
  container.innerHTML = '';
  for (const [tag, weight] of Object.entries(weights)) {
    const row = document.createElement('div');
    row.className = 'tag-row';
    row.innerHTML = `
      <span class="tag-name">${escapeHtml(tag)}</span>
      <div class="tag-weight">
        <input type="number" value="${weight}" min="-10" max="10" class="tag-weight-input" data-tag="${escapeHtml(tag)}">
      </div>
      <button class="btn btn-sm btn-danger tag-remove-btn" data-tag="${escapeHtml(tag)}" style="padding: 2px 8px; font-size: 12px;">✕</button>
    `;
    container.appendChild(row);
  }
  // Remove buttons
  container.querySelectorAll('.tag-remove-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const row = btn.closest('.tag-row');
      if (row) row.remove();
    });
  });
}

function renderBlockedTags(tags) {
  const container = $('#blockedTags');
  if (!container) return;
  container.innerHTML = '';
  tags.forEach(tag => {
    const chip = document.createElement('span');
    chip.className = 'health-chip';
    chip.style.cssText = 'display: inline-flex; align-items: center; gap: 6px; padding: 4px 12px; margin: 4px; background: #fee2e2; color: #991b1b; border-radius: 16px; font-size: 0.85em;';
    chip.innerHTML = `${escapeHtml(tag)} <button class="blocked-tag-remove" style="background: none; border: none; cursor: pointer; color: #991b1b; padding: 0; font-size: 14px;">✕</button>`;
    chip.querySelector('.blocked-tag-remove').addEventListener('click', () => chip.remove());
    container.appendChild(chip);
  });
}

function addInterestTag() {
  const nameInput = $('#newTagName');
  const weightInput = $('#newTagWeight');
  if (!nameInput || !weightInput) return;
  const name = nameInput.value.trim();
  if (!name) { showToast('请输入标签名称', 'warning'); return; }
  const weight = parseInt(weightInput.value) || 5;
  const container = $('#interestTags');
  if (!container) return;

  // Check for duplicate
  const existing = container.querySelector(`.tag-weight-input[data-tag="${escapeHtml(name)}"]`);
  if (existing) {
    existing.value = weight;
    nameInput.value = '';
    showToast('已更新标签权重', 'info');
    return;
  }

  const row = document.createElement('div');
  row.className = 'tag-row';
  row.innerHTML = `
    <span class="tag-name">${escapeHtml(name)}</span>
    <div class="tag-weight">
      <input type="number" value="${weight}" min="-10" max="10" class="tag-weight-input" data-tag="${escapeHtml(name)}">
    </div>
    <button class="btn btn-sm btn-danger tag-remove-btn" data-tag="${escapeHtml(name)}" style="padding: 2px 8px; font-size: 12px;">✕</button>
  `;
  row.querySelector('.tag-remove-btn').addEventListener('click', () => row.remove());
  container.appendChild(row);
  nameInput.value = '';
}

function addBlockedTag() {
  const input = $('#newBlockedTag');
  if (!input) return;
  const tag = input.value.trim();
  if (!tag) { showToast('请输入标签名称', 'warning'); return; }
  const container = $('#blockedTags');
  if (!container) return;

  // Check duplicate
  const existing = container.querySelectorAll('.blocked-tag-remove');
  for (const btn of existing) {
    if (btn.parentElement && btn.parentElement.textContent.trim().includes(tag)) {
      showToast('标签已存在', 'warning');
      return;
    }
  }

  const chip = document.createElement('span');
  chip.className = 'health-chip';
  chip.style.cssText = 'display: inline-flex; align-items: center; gap: 6px; padding: 4px 12px; margin: 4px; background: #fee2e2; color: #991b1b; border-radius: 16px; font-size: 0.85em;';
  chip.innerHTML = `${escapeHtml(tag)} <button class="blocked-tag-remove" style="background: none; border: none; cursor: pointer; color: #991b1b; padding: 0; font-size: 14px;">✕</button>`;
  chip.querySelector('.blocked-tag-remove').addEventListener('click', () => chip.remove());
  container.appendChild(chip);
  input.value = '';
}

async function saveInterests() {
  const weights = {};
  document.querySelectorAll('.tag-weight-input').forEach(input => {
    const tag = input.dataset.tag;
    weights[tag] = parseInt(input.value) || 0;
  });
  const blockedTags = [];
  document.querySelectorAll('#blockedTags .health-chip').forEach(chip => {
    const text = chip.textContent.replace('✕', '').trim();
    if (text) blockedTags.push(text);
  });

  try {
    // v0.14.8: Only send interest/blocked fields, don't touch script_generation
    const preferences = {
      interest_weights: weights,
      blocked_tags: blockedTags,
    };
    await apiPost('/api/settings/preferences', { preferences });
    showToast('兴趣偏好已保存', 'success');
  } catch (err) {
    showToast('保存失败: ' + err.message, 'error');
  }
}

async function testLLM() {
  const apiKey = $('#llmApiKey')?.value || '';
  const baseUrl = $('#llmBaseUrl')?.value || '';
  const model = $('#llmModel')?.value || '';
  const resultDiv = $('#llmTestResult');

  if (resultDiv) {
    resultDiv.className = 'message message-info';
    resultDiv.classList.remove('hidden');
    resultDiv.textContent = '正在测试连接...';
  }

  try {
    const data = await apiPost('/api/settings/capabilities/test', {
      type: 'llm',
      api_key: apiKey || undefined,
      base_url: baseUrl || undefined,
      model: model || undefined,
    });

    if (resultDiv) {
      resultDiv.className = `message message-${data.status === 'ok' ? 'success' : 'error'}`;
      resultDiv.textContent = data.message;
      resultDiv.classList.remove('hidden');
    }
  } catch (err) {
    if (resultDiv) {
      resultDiv.className = 'message message-error';
      resultDiv.textContent = '连接失败: ' + err.message;
      resultDiv.classList.remove('hidden');
    }
  }
}

async function saveTTSConfig() {
  const provider = $('#ttsProvider')?.value || 'siliconflow';
  const model = $('#ttsModel')?.value || 'FunAudioLLM/CosyVoice2-0.5B';
  const voice = $('#ttsVoice')?.value || 'alex';
  try {
    await apiPost('/api/settings/config', {
      tts: { provider: provider, model: model, voice: voice },
    });
    showToast('语音配置已保存到 config.local.yaml', 'success');
  } catch (err) {
    showToast('保存失败: ' + err.message, 'error');
  }
}

async function testTTS() {
  const apiKey = $('#ttsApiKey')?.value || '';
  const resultDiv = $('#ttsTestResult') || (() => {
    const div = document.createElement('div');
    div.id = 'ttsTestResult';
    div.className = 'message hidden';
    document.querySelector('#section-tts .settings-group')?.appendChild(div);
    return div;
  })();

  resultDiv.className = 'message message-info';
  resultDiv.classList.remove('hidden');
  resultDiv.textContent = '正在测试连接...';

  try {
    const data = await apiPost('/api/settings/capabilities/test', {
      type: 'tts',
      api_key: apiKey || undefined,
    });
    resultDiv.className = `message message-${data.status === 'ok' ? 'success' : 'error'}`;
    resultDiv.textContent = data.message;
    resultDiv.classList.remove('hidden');
  } catch (err) {
    resultDiv.className = 'message message-error';
    resultDiv.textContent = '连接失败: ' + err.message;
    resultDiv.classList.remove('hidden');
  }
}

function onLLMPresetChange() {
  const preset = $('#llmPreset')?.value;
  const baseUrl = $('#llmBaseUrl');
  const model = $('#llmModel');
  if (!baseUrl || !model) return;

  const presets = {
    siliconflow: { base_url: 'https://api.siliconflow.cn/v1', model: 'deepseek-ai/DeepSeek-V3.2' },
    deepseek: { base_url: 'https://api.deepseek.com/v1', model: 'deepseek-v4-flash' },
    custom: { base_url: '', model: '' },
  };

  const p = presets[preset] || presets.siliconflow;
  baseUrl.value = p.base_url;
  model.value = p.model;
}

async function saveLLMConfig() {
  const baseUrl = $('#llmBaseUrl')?.value || '';
  const model = $('#llmModel')?.value || '';
  try {
    await apiPost('/api/settings/config', {
      llm: { base_url: baseUrl, model: model },
    });
    showToast('LLM 配置已保存到 config.local.yaml', 'success');
  } catch (err) {
    showToast('保存失败: ' + err.message, 'error');
  }
}

async function saveAgentConfig() {
  const enabled = $('#agentEnabled')?.value === 'true';
  const command = $('#agentCommand')?.value || 'claude';
  try {
    await apiPost('/api/settings/config', {
      agent_runner: { enabled: enabled, command: command },
    });
    showToast('Agent 配置已保存到 config.local.yaml', 'success');
  } catch (err) {
    showToast('保存失败: ' + err.message, 'error');
  }
}

async function savePptMasterConfig() {
  const root = $('#pptMasterRoot')?.value || '';
  try {
    await apiPost('/api/settings/config', {
      ppt_master: { root: root },
    });
    showToast('ppt-master 配置已保存到 config.local.yaml', 'success');
  } catch (err) {
    showToast('保存失败: ' + err.message, 'error');
  }
}

async function saveScriptPrefs() {
  try {
    // v0.14.8: Only send script_generation, don't touch interest/blocked fields
    const preferences = {
      script_generation: {
        default_purpose: $('#defaultPurpose')?.value || 'daily_briefing',
        default_target_length: parseInt($('#customTargetLength')?.value) || 200,
      },
    };
    await apiPost('/api/settings/preferences', { preferences });
    showToast('播报稿默认值已保存', 'success');
  } catch (err) {
    showToast('保存失败: ' + err.message, 'error');
  }
}

async function loadConfigSnapshot() {
  try {
    const data = await apiGet('/api/settings/config');
    // LLM
    if (data.llm?.base_url) {
      $('#llmBaseUrl').value = data.llm.base_url;
    }
    if (data.llm?.model) {
      $('#llmModel').value = data.llm.model;
    }

    // Sync preset dropdown after config load
    const preset = $('#llmPreset');
    if (preset) {
      // If config has saved base_url, try to match it to a preset.
      // Unknown providers should fall back to custom.
      let matchedPreset = 'custom';
      if (data.llm?.base_url) {
        const presets = {
          siliconflow: 'https://api.siliconflow.cn/v1',
          deepseek: 'https://api.deepseek.com/v1',
        };
        for (const [key, url] of Object.entries(presets)) {
          if (data.llm.base_url.startsWith(url)) {
            matchedPreset = key;
            break;
          }
        }
      }
      preset.value = matchedPreset;
    }

    // TTS
    if (data.tts?.provider) {
      const ttsProvider = $('#ttsProvider');
      for (const opt of ttsProvider.options) {
        if (opt.value === data.tts.provider) { opt.selected = true; break; }
      }
    }
    if (data.tts?.model) {
      $('#ttsModel').value = data.tts.model;
    }
    if (data.tts?.voice) {
      const ttsVoice = $('#ttsVoice');
      for (const opt of ttsVoice.options) {
        if (opt.value === data.tts.voice) { opt.selected = true; break; }
      }
    }

    // Agent
    if (data.agent?.enabled !== undefined) {
      $('#agentEnabled').value = data.agent.enabled ? 'true' : 'false';
    }

    // News sources
    if (data.sources && Array.isArray(data.sources)) {
      renderNewsSources(data.sources);
    }
  } catch (err) {
    // Silently fail - config snapshot is best-effort
    console.warn('加载配置快照失败:', err.message);
  }
}

function renderNewsSources(sources) {
  const container = $('#newsSourcesList');
  if (!container) return;
  container.innerHTML = '';
  if (sources.length === 0) {
    container.innerHTML = '<p style="color: #6b7280;">未配置新闻来源</p>';
    return;
  }
  const table = document.createElement('table');
  table.className = 'sources-table';
  table.style.width = '100%';
  table.style.borderCollapse = 'collapse';
  let html = '<thead><tr><th>名称</th><th>类型</th><th>状态</th></tr></thead><tbody>';
  sources.forEach(src => {
    html += `<tr>
      <td>${escapeHtml(src.name || '')}</td>
      <td>${escapeHtml(src.type || 'rss')}</td>
      <td>${src.enabled ? '✅ 启用' : '❌ 禁用'}</td>
    </tr>`;
  });
  html += '</tbody>';
  table.innerHTML = html;
  container.appendChild(table);
}

async function saveSynthesisConfig() {
  try {
    // Load existing preferences
    const prefsData = await apiGet('/api/settings/preferences');
    const prefs = prefsData.preferences || {};

    // Merge synthesis settings
    prefs.synthesis = {
      max_topics: parseInt($('#synthesisMaxTopics')?.value) || 10,
      facts_per_topic: parseInt($('#synthesisFactsPerTopic')?.value) || 5,
      summary_length: parseInt($('#synthesisSummaryLength')?.value) || 200,
      keep_open_questions: $('#synthesisKeepQuestions')?.checked ?? true,
      evidence_strictness: $('#synthesisEvidenceStrictness')?.value || 'moderate',
      allow_llm_merge: $('#synthesisAllowLLMMerge')?.checked ?? true,
      enable_fallback: $('#synthesisEnableFallback')?.checked ?? true,
    };

    await apiPost('/api/settings/preferences', { preferences: prefs });
    showToast('信息整合配置已保存', 'success');
  } catch (err) {
    showToast('保存失败: ' + err.message, 'error');
  }
}

async function loadCapabilityStatus() {
  try {
    const data = await apiGet('/api/capabilities');
    const container = $('#capabilityStatus');
    if (!container) return;

    const statusList = [];
    for (const [key, cap] of Object.entries(data)) {
      if (key === 'readiness') continue;
      const icon = cap.status === 'configured' || cap.status === 'ok' ? '✅' : '⚠️';
      const name = cap.name || key;
      statusList.push(`<div style="margin-bottom: 8px;">${icon} <strong>${escapeHtml(name)}</strong>: ${escapeHtml(cap.message || cap.status)}</div>`);
    }

    if (statusList.length === 0) {
      container.innerHTML = '<p style="color: #9ca3af;">未检测到配置的能力</p>';
    } else {
      container.innerHTML = statusList.join('');
    }
  } catch (err) {
    const container = $('#capabilityStatus');
    if (container) {
      container.innerHTML = `<p style="color: #ef4444;">加载能力状态失败: ${escapeHtml(err.message)}</p>`;
    }
  }
}

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}
