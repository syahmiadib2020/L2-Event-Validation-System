// Shared HTTP, escaping, and notification helpers.
let messageTimer;

function showMessage(text, isError = false) {
  const box = document.getElementById('message');
  box.textContent = text;
  box.className = isError ? 'message error' : 'message';
  box.hidden = false;
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => { box.hidden = true; }, isError ? 12000 : 5000);
}

async function api(url, options = {}) {
  const headers = new Headers(options.headers);
  const csrf = document.querySelector('meta[name="csrf-token"]');
  if (csrf) headers.set('X-CSRF-Token', csrf.content);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json');
  }
  const response = await fetch(url, { ...options, headers });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(data.error || `Request failed (${response.status}).`);
  }
  if (response.headers.get('content-type')?.includes('application/json')) return response.json();
  return response.text();
}

function escapeHtml(value) {
  const replacements = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  return String(value ?? '').replace(/[&<>"']/g, character => replacements[character]);
}

function classTagClass(classification) {
  const slug = String(classification || 'na').toLowerCase().replace(/[^a-z0-9]+/g, '-');
  return `class-tag class-${slug}`;
}

document.querySelectorAll('[data-close-dialog]').forEach(button => {
  button.addEventListener('click', () => button.closest('dialog').close());
});
