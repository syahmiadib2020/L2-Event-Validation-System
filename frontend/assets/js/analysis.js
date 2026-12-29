const form = document.getElementById('analysis-form');
const analyst = document.getElementById('analyst');
const runButton = document.getElementById('run-validation');
const updateMetaButton = document.getElementById('update-metadata');
const saveButton = document.getElementById('save-event');
const downloadLink = document.getElementById('download-report');
const resultPanel = document.getElementById('analysis-result');
const statusLabel = document.getElementById('analysis-status');
const dropzone = document.getElementById('signal-dropzone');
const signalsInput = document.getElementById('signals');
const dashboardInput = document.getElementById('dashboard');
const clearDashboardBtn = document.getElementById('clear-dashboard');
const slotSummary = document.getElementById('slot-summary');

const REQUIRED_SLOTS = ['active_control', 'swa', 'is_crash', 'airbag'];
const SLOT_HINTS = {
  active_control: 'trelms, is_hoo_active',
  swa: 'trelms, qualifierfunctionswa',
  is_crash: 'trelms, is_crash',
  airbag: 'trelms, is_airbag_deployed',
};
const ANALYST_STORAGE_KEY = 'l2_selected_analyst_id';

const slotFiles = { active_control: null, swa: null, is_crash: null, airbag: null };
let sampleModePrefix = null;
let analysisToken = null;
let metadataDirty = false;
let inputVersion = 0;
let running = false;

// Restore last-selected analyst
const rememberedAnalyst = localStorage.getItem(ANALYST_STORAGE_KEY);
if (rememberedAnalyst && [...analyst.options].some(opt => opt.value === rememberedAnalyst)) {
  analyst.value = rememberedAnalyst;
}

function getMetadataPayload() {
  const picker = document.getElementById('time-mode').value === 'picker';
  return {
    event_id: document.getElementById('event-id').value.trim(),
    vehicle_van: document.getElementById('van').value.trim(),
    safer_email_time: document.getElementById(picker ? 'ecall-picker' : 'ecall-manual').value.trim(),
    cdc_utc_time: document.getElementById(picker ? 'cdc-picker' : 'cdc-manual').value.trim(),
  };
}

function updateSlotUI() {
  let loadedCount = 0;
  for (const key of REQUIRED_SLOTS) {
    const card = document.querySelector(`.signal-slot[data-slot="${key}"]`);
    if (!card) continue;
    const stateEl = card.querySelector('[data-slot-state]');
    const fileEl = card.querySelector('[data-slot-file]');
    const pickBtn = card.querySelector('[data-slot-pick]');
    const clearBtn = card.querySelector('[data-slot-clear]');
    const entry = slotFiles[key];
    if (entry) {
      loadedCount += 1;
      card.classList.add('loaded');
      stateEl.textContent = entry.sample ? 'Sample' : 'Loaded';
      fileEl.textContent = entry.rows ? `${entry.name} (${entry.rows} rows)` : entry.name;
      fileEl.title = entry.name;
      pickBtn.textContent = 'Replace';
      clearBtn.hidden = false;
    } else {
      card.classList.remove('loaded');
      stateEl.textContent = 'Required';
      fileEl.textContent = SLOT_HINTS[key];
      fileEl.removeAttribute('title');
      pickBtn.textContent = 'Choose file';
      clearBtn.hidden = true;
    }
  }
  slotSummary.textContent = `${loadedCount} / 4 signals loaded`;
}

function clearResult() {
  inputVersion += 1;
  analysisToken = null;
  metadataDirty = false;
  updateMetaButton.hidden = true;
  resultPanel.hidden = true;
  document.getElementById('result-content').replaceChildren();
  downloadLink.removeAttribute('href');
  saveButton.disabled = false;
  saveButton.textContent = 'Save event';
}

function markMetadataDirty() {
  updateUtcPreview();
  if (!analysisToken) return;
  metadataDirty = true;
  updateMetaButton.hidden = false;
}

// Germany EU DST helpers (mirrors backend/time_utils.py)
function lastSunday(year, monthIndex) {
  const lastDay = new Date(Date.UTC(year, monthIndex + 1, 0));
  lastDay.setUTCDate(lastDay.getUTCDate() - lastDay.getUTCDay());
  return lastDay;
}

function isGermanDst(dateUtc) {
  const year = dateUtc.getUTCFullYear();
  const start = lastSunday(year, 2);
  start.setUTCHours(2, 0, 0, 0);
  const end = lastSunday(year, 9);
  end.setUTCHours(3, 0, 0, 0);
  return dateUtc >= start && dateUtc < end;
}

function parseLocalInput(raw) {
  const value = String(raw || '').trim();
  if (!value) return null;
  const iso = /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2}))?$/.exec(value);
  if (iso) {
    return new Date(Date.UTC(+iso[1], +iso[2] - 1, +iso[3], +iso[4], +iso[5], +(iso[6] || 0)));
  }
  const cleaned = value.replace(/\s*\b(CEST|CET|UTC|GMT)\b\s*$/i, '').trim();
  const parsed = Date.parse(cleaned + ' UTC');
  return Number.isNaN(parsed) ? null : new Date(parsed);
}

function formatUtcStamp(dateUtc) {
  const pad = n => String(n).padStart(2, '0');
  return `${dateUtc.getUTCFullYear()}-${pad(dateUtc.getUTCMonth() + 1)}-${pad(dateUtc.getUTCDate())} ` +
    `${pad(dateUtc.getUTCHours())}:${pad(dateUtc.getUTCMinutes())}:${pad(dateUtc.getUTCSeconds())} UTC`;
}

function updateUtcPreview() {
  const preview = document.getElementById('utc-preview');
  const { safer_email_time: ecallRaw, cdc_utc_time: cdcRaw } = getMetadataPayload();
  if (!ecallRaw && !cdcRaw) {
    preview.hidden = true;
    return;
  }
  const ecallLocal = parseLocalInput(ecallRaw);
  const cdcUtc = parseLocalInput(cdcRaw);
  preview.hidden = false;

  const tzEl = document.getElementById('utc-tz');
  const ecallEl = document.getElementById('utc-ecall');
  const gapEl = document.getElementById('utc-gap');

  let ecallUtc = null;
  if (ecallLocal) {
    const dst = isGermanDst(ecallLocal);
    tzEl.textContent = dst ? 'CEST (UTC+2)' : 'CET (UTC+1)';
    ecallUtc = new Date(ecallLocal.getTime() - (dst ? 2 : 1) * 3600000);
    ecallEl.textContent = formatUtcStamp(ecallUtc);
  } else {
    tzEl.textContent = ecallRaw ? 'Unrecognized format' : '—';
    ecallEl.textContent = '—';
  }

  gapEl.className = 'mono';
  if (ecallUtc && cdcUtc) {
    const gapSec = Math.round(Math.abs(ecallUtc.getTime() - cdcUtc.getTime()) / 1000);
    if (gapSec >= 600) {
      gapEl.textContent = `${Math.round(gapSec / 60)} min — check timezone`;
      gapEl.classList.add('warn');
    } else if (gapSec >= 60) {
      gapEl.textContent = `${Math.floor(gapSec / 60)}m ${gapSec % 60}s`;
      gapEl.classList.add('ok');
    } else {
      gapEl.textContent = `${gapSec}s`;
      gapEl.classList.add('ok');
    }
  } else {
    gapEl.textContent = '—';
  }
}

async function ingestFiles(fileList, expectedSlot = null) {
  const files = [...fileList].filter(Boolean);
  if (!files.length) return;
  statusLabel.textContent = 'Inspecting signal headers…';
  const body = new FormData();
  for (const file of files) body.append('signals', file);
  try {
    const response = await api('/api/inspect-files', { method: 'POST', body });
    const errors = [];
    let matched = 0;
    response.files.forEach((info, index) => {
      const file = files[index];
      if (!info.ok || !info.slot) {
        errors.push(`${info.name}: ${info.error || 'Unrecognized signal file.'}`);
        return;
      }
      if (expectedSlot && info.slot !== expectedSlot) {
        errors.push(`${info.name} matched ${info.label}, not the selected slot.`);
        return;
      }
      sampleModePrefix = null;
      slotFiles[info.slot] = { file, name: info.name, rows: info.rows, sample: false };
      matched += 1;
    });
    if (matched) {
      clearResult();
      updateSlotUI();
    }
    if (errors.length) {
      showMessage(errors.join(' '), true);
      statusLabel.textContent = errors[0];
    } else {
      statusLabel.textContent = `Loaded ${matched} signal file${matched === 1 ? '' : 's'}.`;
    }
  } catch (error) {
    showMessage(error.message, true);
    statusLabel.textContent = 'Could not inspect uploaded files.';
  }
}

async function syncMetadataIfNeeded() {
  if (!analysisToken || !metadataDirty) return true;
  const payload = getMetadataPayload();
  await api(`/api/analyses/${analysisToken}`, { method: 'PATCH', body: JSON.stringify(payload) });
  const reportHtml = await api(`/api/analyses/${analysisToken}/report`);
  document.getElementById('result-content').innerHTML = reportHtml;
  renderTimelines(resultPanel);
  metadataDirty = false;
  updateMetaButton.hidden = true;
  return true;
}

// Dropzone interactions
dropzone.addEventListener('click', () => signalsInput.click());
dropzone.addEventListener('keydown', event => {
  if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault();
    signalsInput.click();
  }
});
dropzone.addEventListener('dragover', event => {
  event.preventDefault();
  dropzone.classList.add('drag-over');
});
dropzone.addEventListener('dragleave', () => dropzone.classList.remove('drag-over'));
dropzone.addEventListener('drop', event => {
  event.preventDefault();
  dropzone.classList.remove('drag-over');
  if (event.dataTransfer?.files?.length) ingestFiles(event.dataTransfer.files);
});
signalsInput.addEventListener('change', event => {
  if (event.target.files.length) ingestFiles(event.target.files);
  event.target.value = '';
});

// Individual slot pick & clear buttons
document.querySelectorAll('[data-slot-pick]').forEach(btn => {
  btn.addEventListener('click', () => {
    const input = document.querySelector(`[data-slot-input="${btn.dataset.slotPick}"]`);
    if (input) input.click();
  });
});
document.querySelectorAll('[data-slot-input]').forEach(input => {
  input.addEventListener('change', event => {
    if (event.target.files.length) ingestFiles(event.target.files, input.dataset.slotInput);
    event.target.value = '';
  });
});
document.querySelectorAll('[data-slot-clear]').forEach(btn => {
  btn.addEventListener('click', () => {
    slotFiles[btn.dataset.slotClear] = null;
    sampleModePrefix = null;
    clearResult();
    updateSlotUI();
  });
});

// Dashboard PDF
dashboardInput.addEventListener('change', () => {
  clearDashboardBtn.hidden = !dashboardInput.files.length;
  clearResult();
});
clearDashboardBtn.addEventListener('click', () => {
  dashboardInput.value = '';
  clearDashboardBtn.hidden = true;
  clearResult();
});

// Analyst change
analyst.addEventListener('change', () => {
  if (analyst.value) localStorage.setItem(ANALYST_STORAGE_KEY, analyst.value);
  clearResult();
});

// Metadata inputs: non-destructive!
for (const id of ['event-id', 'van', 'ecall-picker', 'cdc-picker', 'ecall-manual', 'cdc-manual']) {
  document.getElementById(id)?.addEventListener('input', markMetadataDirty);
}
document.getElementById('time-mode').addEventListener('change', event => {
  document.getElementById('picker-times').hidden = event.target.value !== 'picker';
  document.getElementById('manual-times').hidden = event.target.value !== 'manual';
  markMetadataDirty();
});

updateMetaButton.addEventListener('click', async () => {
  updateMetaButton.disabled = true;
  try {
    await syncMetadataIfNeeded();
    showMessage('Report details updated.');
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    updateMetaButton.disabled = false;
  }
});

async function displayAnalysis(token) {
  const report = await api(`/api/analyses/${token}/report`);
  analysisToken = token;
  metadataDirty = false;
  updateMetaButton.hidden = true;
  document.getElementById('result-content').innerHTML = report;
  renderTimelines(resultPanel);
  downloadLink.href = `/api/analyses/${analysisToken}/pdf`;
  resultPanel.hidden = false;
  resultPanel.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

// Submit form
form.addEventListener('submit', async event => {
  event.preventDefault();
  if (running) return;
  if (!analyst.value) return showMessage('Select an analyst first.', true);

  const missing = REQUIRED_SLOTS.filter(k => !slotFiles[k]);
  if (missing.length) {
    return showMessage('Load all four signal files before running validation.', true);
  }

  clearResult();
  const version = inputVersion;
  const meta = getMetadataPayload();

  running = true;
  runButton.disabled = true;
  runButton.textContent = 'Validating…';
  statusLabel.textContent = 'Reading signal files and checking the 30-second window…';

  try {
    let response;
    if (sampleModePrefix) {
      response = await api('/api/analyses/sample', {
        method: 'POST',
        body: JSON.stringify({ prefix: sampleModePrefix, analyst_id: analyst.value, ...meta }),
      });
    } else {
      const data = new FormData();
      data.set('analyst_id', analyst.value);
      data.set('event_id', meta.event_id);
      data.set('vehicle_van', meta.vehicle_van);
      data.set('safer_email_time', meta.safer_email_time);
      data.set('cdc_utc_time', meta.cdc_utc_time);
      for (const key of REQUIRED_SLOTS) data.append('signals', slotFiles[key].file);
      if (dashboardInput.files.length) data.set('dashboard', dashboardInput.files[0]);
      response = await api('/api/analyses', { method: 'POST', body: data });
    }
    if (version !== inputVersion) {
      showMessage('Inputs changed during validation. Run validation again.');
      return;
    }
    await displayAnalysis(response.token);
    statusLabel.textContent = 'Validation complete.';
  } catch (error) {
    showMessage(error.message, true);
    statusLabel.textContent = 'Validation failed.';
  } finally {
    running = false;
    runButton.disabled = false;
    runButton.textContent = 'Run validation';
  }
});

// Sample loader
const loadSampleBtn = document.getElementById('load-sample');
const sampleSelect = document.getElementById('sample-select');
if (loadSampleBtn && sampleSelect) {
  loadSampleBtn.addEventListener('click', async () => {
    const prefix = sampleSelect.value;
    if (!prefix) return showMessage('Choose a sample event first.', true);
    if (!analyst.value) return showMessage('Select an analyst first.', true);
    if (running) return;

    running = true;
    loadSampleBtn.disabled = true;
    statusLabel.textContent = `Running sample ${prefix}…`;
    try {
      const meta = getMetadataPayload();
      const response = await api('/api/analyses/sample', {
        method: 'POST',
        body: JSON.stringify({
          prefix,
          analyst_id: analyst.value,
          event_id: meta.event_id || prefix,
          vehicle_van: meta.vehicle_van || 'SAMPLE-VAN',
          safer_email_time: meta.safer_email_time,
          cdc_utc_time: meta.cdc_utc_time,
        }),
      });
      sampleModePrefix = prefix;
      for (const item of response.files) {
        if (item.slot) slotFiles[item.slot] = { file: null, name: item.name, rows: 0, sample: true };
      }
      if (!document.getElementById('event-id').value.trim()) {
        document.getElementById('event-id').value = prefix;
      }
      if (!document.getElementById('van').value.trim()) {
        document.getElementById('van').value = 'SAMPLE-VAN';
      }
      updateSlotUI();
      await displayAnalysis(response.token);
      statusLabel.textContent = `Loaded sample ${prefix}.`;
    } catch (error) {
      showMessage(error.message, true);
      statusLabel.textContent = 'Sample load failed.';
    } finally {
      running = false;
      loadSampleBtn.disabled = false;
    }
  });
}

// Ensure PDF reflects unapplied metadata edits
downloadLink.addEventListener('click', async event => {
  if (!analysisToken || !metadataDirty) return;
  event.preventDefault();
  try {
    await syncMetadataIfNeeded();
    window.location.href = downloadLink.href;
  } catch (error) {
    showMessage(error.message, true);
  }
});

// Save event with optional OneNote link and notes
saveButton.addEventListener('click', async () => {
  if (!analysisToken) return;
  const token = analysisToken;
  saveButton.disabled = true;
  try {
    const body = {
      ...getMetadataPayload(),
      onenote_link: document.getElementById('save-onenote').value.trim(),
      notes: document.getElementById('save-notes').value.trim(),
    };
    const response = await api(`/api/analyses/${token}/save`, {
      method: 'POST',
      body: JSON.stringify(body),
    });
    if (analysisToken === token) {
      metadataDirty = false;
      updateMetaButton.hidden = true;
      saveButton.textContent = `Saved as #${response.id}`;
    }
    showMessage(`Event saved as record #${response.id}.`);
  } catch (error) {
    if (analysisToken === token) saveButton.disabled = false;
    showMessage(error.message, true);
  }
});

// Reset form
form.addEventListener('reset', () => {
  const token = analysisToken;
  clearResult();
  if (token) api(`/api/analyses/${token}`, { method: 'DELETE' }).catch(() => {});
  for (const key of REQUIRED_SLOTS) slotFiles[key] = null;
  sampleModePrefix = null;
  clearDashboardBtn.hidden = true;
  document.getElementById('save-onenote').value = '';
  document.getElementById('save-notes').value = '';
  statusLabel.textContent = '';
  updateSlotUI();
  setTimeout(() => {
    document.getElementById('picker-times').hidden = false;
    document.getElementById('manual-times').hidden = true;
    document.getElementById('utc-preview').hidden = true;
  }, 0);
});

// Add analyst dialog
const analystDialog = document.getElementById('analyst-dialog');
document.getElementById('add-analyst').addEventListener('click', () => analystDialog.showModal());
document.getElementById('analyst-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.target.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    const data = Object.fromEntries(new FormData(event.target));
    const response = await api('/api/analysts', { method: 'POST', body: JSON.stringify(data) });
    analyst.add(new Option(`${response.name} (${response.employee_id})`, response.id, true, true));
    localStorage.setItem(ANALYST_STORAGE_KEY, String(response.id));
    clearResult();
    event.target.reset();
    analystDialog.close();
    showMessage('Analyst added.');
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    button.disabled = false;
  }
});

updateSlotUI();
