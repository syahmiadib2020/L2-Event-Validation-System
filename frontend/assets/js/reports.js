const selector = document.getElementById('report-event');
const reportPanel = document.getElementById('saved-report');
const pdfLink = document.getElementById('saved-pdf');
let reportVersion = 0;

async function loadReport() {
  const version = ++reportVersion;
  reportPanel.hidden = true;
  pdfLink.hidden = true;
  if (!selector.value) return;
  try {
    const html = await api(`/api/events/${selector.value}/report`);
    if (version !== reportVersion) return;
    reportPanel.innerHTML = html;
    reportPanel.hidden = false;
    pdfLink.href = `/api/events/${selector.value}/pdf`;
    pdfLink.hidden = false;
    history.replaceState(null, '', `/reports?event=${selector.value}`);
  } catch (error) { showMessage(error.message, true); }
}

if (selector) {
  const requested = new URLSearchParams(location.search).get('event');
  if (requested && [...selector.options].some(option => option.value === requested)) selector.value = requested;
  else if (selector.options.length > 1) selector.selectedIndex = 1;
  selector.addEventListener('change', loadReport);
  loadReport();
}
