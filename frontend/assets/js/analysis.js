const form = document.getElementById('analysis-form');
const analyst = document.getElementById('analyst');
const runButton = document.getElementById('run-validation');
const saveButton = document.getElementById('save-event');
const resultPanel = document.getElementById('analysis-result');
const statusLabel = document.getElementById('analysis-status');
let analysisToken = null;
let inputVersion = 0;
let running = false;

function clearResult() {
  inputVersion += 1;
  analysisToken = null;
  resultPanel.hidden = true;
  document.getElementById('result-content').replaceChildren();
  document.getElementById('download-report').removeAttribute('href');
  saveButton.disabled = false;
  saveButton.textContent = 'Save event';
}

form.addEventListener('input', clearResult);
analyst.addEventListener('change', clearResult);
document.getElementById('signals').addEventListener('change', event => {
  clearResult();
  const list = document.getElementById('file-list');
  list.replaceChildren();
  for (const file of event.target.files) {
    const item = document.createElement('li');
    item.textContent = file.name;
    list.append(item);
  }
});
document.getElementById('dashboard').addEventListener('change', clearResult);
document.getElementById('time-mode').addEventListener('change', event => {
  document.getElementById('picker-times').hidden = event.target.value !== 'picker';
  document.getElementById('manual-times').hidden = event.target.value !== 'manual';
  clearResult();
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (running) return;
  clearResult();
  if (!analyst.value) return showMessage('Select an analyst first.', true);
  if (document.getElementById('signals').files.length !== 4) {
    return showMessage('Upload exactly four signal files, one for each required type.', true);
  }
  const version = inputVersion;
  const data = new FormData(form);
  const picker = document.getElementById('time-mode').value === 'picker';
  data.set('safer_email_time', document.getElementById(picker ? 'ecall-picker' : 'ecall-manual').value);
  data.set('cdc_utc_time', document.getElementById(picker ? 'cdc-picker' : 'cdc-manual').value);
  running = true;
  runButton.disabled = true;
  runButton.textContent = 'Validating…';
  statusLabel.textContent = 'Reading files and checking the crash window…';
  try {
    const response = await api('/api/analyses', { method: 'POST', body: data });
    if (version !== inputVersion) {
      showMessage('Inputs changed during validation. Run validation again.');
      return;
    }
    const report = await api(`/api/analyses/${response.token}/report`);
    if (version !== inputVersion) return;
    analysisToken = response.token;
    document.getElementById('result-content').innerHTML = report;
    document.getElementById('download-report').href = `/api/analyses/${analysisToken}/pdf`;
    resultPanel.hidden = false;
    resultPanel.scrollIntoView({ behavior: 'smooth', block: 'start' });
    statusLabel.textContent = 'Validation complete. Review the result below.';
  } catch (error) {
    showMessage(error.message, true);
    statusLabel.textContent = 'Validation did not complete.';
  } finally {
    running = false;
    runButton.disabled = false;
    runButton.textContent = 'Run validation';
  }
});

saveButton.addEventListener('click', async () => {
  if (!analysisToken) return;
  const token = analysisToken;
  saveButton.disabled = true;
  try {
    const response = await api(`/api/analyses/${token}/save`, { method: 'POST' });
    if (analysisToken === token) saveButton.textContent = `Saved as #${response.id}`;
    showMessage(`Event saved as record #${response.id}.`);
  } catch (error) {
    if (analysisToken === token) saveButton.disabled = false;
    showMessage(error.message, true);
  }
});

form.addEventListener('reset', () => {
  const token = analysisToken;
  clearResult();
  if (token) api(`/api/analyses/${token}`, { method: 'DELETE' }).catch(() => {});
  statusLabel.textContent = '';
  document.getElementById('file-list').replaceChildren();
  setTimeout(() => {
    document.getElementById('picker-times').hidden = false;
    document.getElementById('manual-times').hidden = true;
  }, 0);
});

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
    clearResult();
    event.target.reset();
    analystDialog.close();
    showMessage('Analyst added.');
  } catch (error) { showMessage(error.message, true); }
  finally { button.disabled = false; }
});
