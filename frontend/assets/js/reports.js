const listEl = document.getElementById('report-list');
const filterInput = document.getElementById('report-filter');
const reportPanel = document.getElementById('saved-report');
const pdfLink = document.getElementById('saved-pdf');
const printButton = document.getElementById('print-report');

let reportVersion = 0;

function setActiveItem(eventId) {
  listEl?.querySelectorAll('.report-item').forEach(btn => {
    const active = btn.dataset.eventId === String(eventId);
    btn.classList.toggle('active', active);
    btn.setAttribute('aria-selected', active ? 'true' : 'false');
  });
}

async function loadReport(eventId) {
  if (!eventId) return;
  const version = ++reportVersion;
  setActiveItem(eventId);
  try {
    const html = await api(`/api/events/${eventId}/report`);
    if (version !== reportVersion) return;
    reportPanel.innerHTML = html;
    reportPanel.hidden = false;
    renderTimelines(reportPanel);
    if (pdfLink) {
      pdfLink.href = `/api/events/${eventId}/pdf`;
      pdfLink.hidden = false;
    }
    if (printButton) printButton.hidden = false;
    history.replaceState(null, '', `/reports?event=${eventId}`);
  } catch (error) {
    showMessage(error.message, true);
  }
}

if (listEl) {
  const items = [...listEl.querySelectorAll('.report-item')];
  listEl.addEventListener('click', event => {
    const btn = event.target.closest('.report-item');
    if (btn) loadReport(btn.dataset.eventId);
  });

  if (filterInput) {
    filterInput.addEventListener('input', () => {
      const term = filterInput.value.trim().toLowerCase();
      items.forEach(item => {
        item.hidden = Boolean(term && !item.dataset.search.includes(term));
      });
    });
  }

  if (printButton) {
    printButton.addEventListener('click', () => window.print());
  }

  const requested = new URLSearchParams(location.search).get('event');
  const match = items.find(item => item.dataset.eventId === requested) || items[0];
  if (match) loadReport(match.dataset.eventId);
}
