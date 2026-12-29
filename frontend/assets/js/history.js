const filters = document.getElementById('filters');
const searchInput = document.getElementById('search');
const relevanceSelect = document.getElementById('relevance');
const classSelect = document.getElementById('classification');
const exportCsvLink = document.getElementById('export-csv');
const rows = document.getElementById('event-rows');
const deleteButton = document.getElementById('delete-selected');
const selectAll = document.getElementById('select-all');
const quickButtons = [...document.querySelectorAll('[data-quick]')];

let records = [];
let loadVersion = 0;
let searchTimer;

function updateSelection() {
  const boxes = [...rows.querySelectorAll('input[type="checkbox"]')];
  const checked = boxes.filter(box => box.checked).length;
  deleteButton.disabled = checked === 0;
  deleteButton.textContent = checked ? `Delete selected (${checked})` : 'Delete selected';
  selectAll.checked = boxes.length > 0 && checked === boxes.length;
  selectAll.indeterminate = checked > 0 && checked < boxes.length;
}

function syncQuickChips() {
  const rel = relevanceSelect.value;
  const cls = classSelect.value;
  quickButtons.forEach(btn => {
    const key = btn.dataset.quick;
    let active = false;
    if (key === 'all') active = rel === 'All' && cls === 'All';
    else if (key.startsWith('rel:')) active = rel === key.slice(4) && cls === 'All';
    else if (key.startsWith('cls:')) active = cls === key.slice(4) && rel === 'All';
    btn.classList.toggle('active', active);
  });
}

async function loadRecords() {
  const version = ++loadVersion;
  const query = new URLSearchParams(new FormData(filters));
  if (exportCsvLink) exportCsvLink.href = `/api/events/export.csv?${query}`;
  syncQuickChips();

  try {
    const response = await api(`/api/events?${query}`);
    if (version !== loadVersion) return;
    records = response;
    rows.innerHTML = records.map(record => {
      const relevant = record.relevant === 'Relevant';
      const link = record.onenote_link && /^https?:\/\//i.test(record.onenote_link)
        ? `<a href="${escapeHtml(record.onenote_link)}" target="_blank" rel="noopener noreferrer">OneNote</a>`
        : '';
      return `<tr>
        <td><input type="checkbox" value="${record.id}" aria-label="Select record ${record.id}"></td>
        <td>
          <strong class="mono">${escapeHtml(record.event_id || `#${record.id}`)}</strong>
          <small class="mono">${escapeHtml(record.van_number || '—')}</small>
          ${record.safer_email_time && record.safer_email_time !== 'N/A' ? `<small class="mono">${escapeHtml(record.safer_email_time)}</small>` : ''}
        </td>
        <td class="mono muted">${escapeHtml(record.date_time || '—')}</td>
        <td>${escapeHtml(record.user_name || '—')}</td>
        <td><span class="badge ${relevant ? 'relevant' : 'not-relevant'}">${escapeHtml(record.relevant)}</span></td>
        <td><span class="${classTagClass(record.classification)}">${escapeHtml(record.classification)}</span></td>
        <td>${escapeHtml(record.notes || '—')}<small>${link}</small></td>
        <td class="col-actions">
          <div class="row-actions">
            <a class="button" href="/reports?event=${record.id}">Report</a>
            <a class="button" href="/api/events/${record.id}/pdf">PDF</a>
            <button type="button" data-edit="${record.id}">Edit</button>
          </div>
        </td>
      </tr>`;
    }).join('');
    if (!records.length) {
      rows.innerHTML = '<tr><td colspan="8" class="empty-state">No records match your filters.</td></tr>';
    }
    document.getElementById('record-count').textContent = `${records.length} record${records.length === 1 ? '' : 's'} shown`;
    updateSelection();
  } catch (error) {
    document.getElementById('record-count').textContent = 'Could not load records.';
    showMessage(error.message, true);
  }
}

filters.addEventListener('submit', event => {
  event.preventDefault();
  loadRecords();
});
filters.querySelectorAll('select').forEach(select => select.addEventListener('change', loadRecords));
searchInput.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(loadRecords, 220);
});

quickButtons.forEach(btn => {
  btn.addEventListener('click', () => {
    const key = btn.dataset.quick;
    if (key === 'all') {
      relevanceSelect.value = 'All';
      classSelect.value = 'All';
    } else if (key.startsWith('rel:')) {
      relevanceSelect.value = key.slice(4);
      classSelect.value = 'All';
    } else if (key.startsWith('cls:')) {
      classSelect.value = key.slice(4);
      relevanceSelect.value = 'All';
    }
    loadRecords();
  });
});

rows.addEventListener('change', updateSelection);
selectAll.addEventListener('change', () => {
  rows.querySelectorAll('input[type="checkbox"]').forEach(box => { box.checked = selectAll.checked; });
  updateSelection();
});

deleteButton.addEventListener('click', async () => {
  const ids = [...rows.querySelectorAll('input:checked')].map(box => Number(box.value));
  if (!ids.length || !confirm(`Delete ${ids.length} selected record(s)? This cannot be undone.`)) return;
  deleteButton.disabled = true;
  try {
    const response = await api('/api/events/delete', { method: 'POST', body: JSON.stringify({ ids }) });
    showMessage(`Deleted ${response.deleted} record(s).`);
    await loadRecords();
  } catch (error) {
    showMessage(error.message, true);
    updateSelection();
  }
});

const editDialog = document.getElementById('edit-dialog');
const editForm = document.getElementById('edit-form');
rows.addEventListener('click', async event => {
  const button = event.target.closest('[data-edit]');
  if (!button) return;
  const id = Number(button.dataset.edit);
  try {
    const record = await api(`/api/events/${id}`);
    for (const key of ['id', 'event_id', 'van_number', 'safer_email_time', 'cdc_utc_time', 'onenote_link', 'notes']) {
      if (editForm.elements[key]) {
        const value = record[key] || '';
        editForm.elements[key].value = value === 'N/A' ? '' : value;
      }
    }
    document.getElementById('edit-record-number').textContent = `#${record.id}`;
    editDialog.showModal();
  } catch (error) {
    showMessage(error.message, true);
  }
});

editForm.addEventListener('submit', async event => {
  event.preventDefault();
  const button = editForm.querySelector('button[type="submit"]');
  button.disabled = true;
  try {
    const data = Object.fromEntries(new FormData(editForm));
    await api(`/api/events/${data.id}`, { method: 'PATCH', body: JSON.stringify(data) });
    editDialog.close();
    showMessage('Record updated.');
    await loadRecords();
  } catch (error) {
    showMessage(error.message, true);
  } finally {
    button.disabled = false;
  }
});

loadRecords();
