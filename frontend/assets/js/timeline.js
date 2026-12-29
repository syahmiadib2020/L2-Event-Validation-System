// Renders the 30-second pre-crash signal timeline SVG inside report panels.

function _clusterSpans(timestamps, maxGapMs = 2000) {
  const sorted = [...timestamps].map(Number).filter(Number.isFinite).sort((a, b) => a - b);
  if (!sorted.length) return [];
  const spans = [];
  let start = sorted[0];
  let end = sorted[0];
  for (let i = 1; i < sorted.length; i += 1) {
    if (sorted[i] - end <= maxGapMs) {
      end = sorted[i];
    } else {
      spans.push([start, end]);
      start = sorted[i];
      end = sorted[i];
    }
  }
  spans.push([start, end]);
  return spans;
}

function _formatOffset(trelms, anchorMs) {
  const sec = (trelms - anchorMs) / 1000;
  return `${sec >= 0 ? '+' : ''}${sec.toFixed(2)}s`;
}

function renderTimelineBox(box) {
  const script = box.querySelector('.timeline-data');
  const mount = box.querySelector('[data-timeline]');
  const tip = box.querySelector('[data-timeline-tip]');
  if (!script || !mount) return;

  let data;
  try {
    data = JSON.parse(script.textContent);
  } catch {
    return;
  }

  const winStart = Number(data.window_start_ms);
  const winEnd = Number(data.window_end_ms ?? data.crash_anchor_trelms);
  const anchor = Number(data.crash_anchor_trelms ?? winEnd);
  if (!Number.isFinite(winStart) || !Number.isFinite(winEnd) || winEnd <= winStart) {
    mount.innerHTML = '<p class="muted small">Timeline timestamps are unavailable for this record.</p>';
    return;
  }

  const W = 760;
  const H = 208;
  const x0 = 112;
  const x1 = 724;
  const spanMs = winEnd - winStart;
  const plotW = x1 - x0;
  const toX = ts => {
    const clamped = Math.max(winStart, Math.min(winEnd, Number(ts)));
    return x0 + ((clamped - winStart) / spanMs) * plotW;
  };

  const rows = [
    { y: 38, label: 'HOO Active' },
    { y: 80, label: 'SWA States' },
    { y: 122, label: 'Indicator' },
    { y: 164, label: 'Crash / Airbag' },
  ];

  const parts = [];
  parts.push(`<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="30-second pre-crash signal timeline">`);
  parts.push(`<rect x="${x0}" y="16" width="${plotW}" height="164" rx="4" fill="#141a22" stroke="#26303d" stroke-width="1"/>`);

  // Vertical time grid ticks every 5 seconds
  for (let sec = -30; sec <= 0; sec += 5) {
    const ts = anchor + sec * 1000;
    const x = toX(ts);
    const isAnchor = sec === 0;
    parts.push(
      `<line x1="${x.toFixed(1)}" y1="16" x2="${x.toFixed(1)}" y2="180" ` +
      `stroke="${isAnchor ? '#e05d5d' : '#26303d'}" stroke-width="${isAnchor ? 1.5 : 1}" ` +
      `${isAnchor ? '' : 'stroke-dasharray="3 3"'}/>`
    );
    parts.push(
      `<text x="${x.toFixed(1)}" y="198" text-anchor="middle" font-size="11" ` +
      `fill="${isAnchor ? '#e05d5d' : '#7d8998'}">` +
      `${isAnchor ? '0s' : `${sec}s`}</text>`
    );
  }

  // Row labels & guide lines
  for (const row of rows) {
    parts.push(
      `<text x="${x0 - 12}" y="${row.y + 4}" text-anchor="end" font-size="12" font-weight="600" fill="#b1bac4">${row.label}</text>`
    );
    parts.push(`<line x1="${x0}" y1="${row.y}" x2="${x1}" y2="${row.y}" stroke="#222b36" stroke-width="1"/>`);
  }

  // 1. HOO active segments
  const hooSpans = _clusterSpans(data.hoo_active_timestamps || [], 2500);
  if (hooSpans.length) {
    for (const [s, e] of hooSpans) {
      const rx = toX(s);
      const rw = Math.max(6, toX(e) - rx);
      const tipText = `HOO active: ${Math.round(s)} to ${Math.round(e)} trelms (${_formatOffset(s, anchor)} to ${_formatOffset(e, anchor)})`;
      parts.push(
        `<rect x="${rx.toFixed(1)}" y="27" width="${rw.toFixed(1)}" height="22" rx="3" fill="#3fb978" fill-opacity="0.82" ` +
        `data-tip="${escapeHtml(tipText)}" style="cursor:pointer"/>`
      );
      if (rw >= 95) {
        parts.push(
          `<text x="${(rx + rw / 2).toFixed(1)}" y="42" text-anchor="middle" font-size="11" font-weight="600" fill="#071a10" pointer-events="none">is_hoo_active = 1</text>`
        );
      }
    }
  } else {
    parts.push(`<text x="${(x0 + plotW / 2).toFixed(1)}" y="42" text-anchor="middle" font-size="11" fill="#7d8998">Inactive in 30s window</text>`);
  }

  // 2. SWA states + 145->146 transition bar
  const swaMap = data.swa_all_state_timestamps || {};
  const alcKeys = ['145', '146', '147', '148'].filter(k => Array.isArray(swaMap[k]) && swaMap[k].length);
  const t145 = data.state_145_trelms !== null && data.state_145_trelms !== undefined ? Number(data.state_145_trelms) : null;
  const t146 = data.state_146_trelms !== null && data.state_146_trelms !== undefined ? Number(data.state_146_trelms) : null;

  if (alcKeys.length) {
    // Base markers for observed ALC states
    const stateColors = { '145': '#1f9d95', '146': '#2ec4b6', '147': '#3fb978', '148': '#d99a2b' };
    const stateLabels = { '145': 'Initiated', '146': 'Executed', '147': 'Completed', '148': 'Aborted' };
    for (const key of alcKeys) {
      for (const [s, e] of _clusterSpans(swaMap[key], 1500)) {
        const rx = toX(s);
        const rw = Math.max(5, toX(e) - rx);
        const tipText = `SWA State ${key} (${stateLabels[key]}): ${Math.round(s)} trelms (${_formatOffset(s, anchor)})`;
        parts.push(
          `<rect x="${rx.toFixed(1)}" y="71" width="${rw.toFixed(1)}" height="18" rx="2" fill="${stateColors[key]}" fill-opacity="0.45" ` +
          `data-tip="${escapeHtml(tipText)}" style="cursor:pointer"/>`
        );
      }
    }

    // Highlight exact 145 -> 146 transition span
    if (Number.isFinite(t145) && Number.isFinite(t146) && t146 >= t145) {
      const rx = toX(t145);
      const rw = Math.max(8, toX(t146) - rx);
      const durLabel = data.duration_s !== null && data.duration_s !== undefined ? `${data.duration_s}s` : '';
      const tipText = `145 → 146: ${Math.round(t145)} to ${Math.round(t146)} trelms (${durLabel} · ${data.classification})`;
      parts.push(
        `<rect x="${rx.toFixed(1)}" y="68" width="${rw.toFixed(1)}" height="24" rx="3" fill="#1f9d95" stroke="#5cd4cc" stroke-width="1" ` +
        `data-tip="${escapeHtml(tipText)}" style="cursor:pointer"/>`
      );
      const labelX = Math.max(x0 + 54, Math.min(x1 - 54, rx + rw / 2));
      parts.push(
        `<text x="${labelX.toFixed(1)}" y="63" text-anchor="middle" font-size="11" font-weight="600" fill="#5cd4cc">` +
        `145→146 (${escapeHtml(durLabel)})</text>`
      );
    }
  } else {
    parts.push(`<text x="${(x0 + plotW / 2).toFixed(1)}" y="84" text-anchor="middle" font-size="11" fill="#7d8998">No lane change states (145–148) in window</text>`);
  }

  // 3. Indicator context
  const indRows = Array.isArray(data.indicator_context) ? data.indicator_context : [];
  const activeInd = indRows.filter(r => Number(r.indicator) !== 0 && Number.isFinite(Number(r.trelms)));
  if (activeInd.length) {
    const indSpans = _clusterSpans(activeInd.map(r => Number(r.trelms)), 1500);
    for (const [s, e] of indSpans) {
      const rx = toX(s);
      const rw = Math.max(8, toX(e) - rx);
      const val = activeInd[0].indicator;
      const tipText = `Indicator active (value=${val}): ${Math.round(s)} to ${Math.round(e)} trelms`;
      parts.push(
        `<rect x="${rx.toFixed(1)}" y="112" width="${rw.toFixed(1)}" height="20" rx="3" fill="#5b8def" fill-opacity="0.85" ` +
        `data-tip="${escapeHtml(tipText)}" style="cursor:pointer"/>`
      );
    }
  } else if (data.indicator_active === false) {
    parts.push(`<text x="${(x0 + plotW / 2).toFixed(1)}" y="126" text-anchor="middle" font-size="11" fill="#7d8998">Indicator = 0 at state 145</text>`);
  } else {
    parts.push(`<text x="${(x0 + plotW / 2).toFixed(1)}" y="126" text-anchor="middle" font-size="11" fill="#7d8998">No indicator activity captured</text>`);
  }

  // 4. Crash & Airbag markers
  const markers = [];
  if (data.crash_first_trelms !== null && data.crash_first_trelms !== undefined) {
    markers.push({ ts: Number(data.crash_first_trelms), label: 'is_crash', color: '#e05d5d' });
  }
  if (data.airbag_first_trelms !== null && data.airbag_first_trelms !== undefined) {
    markers.push({ ts: Number(data.airbag_first_trelms), label: 'airbag', color: '#d99a2b' });
  }
  if (!markers.length) {
    markers.push({ ts: anchor, label: 'session_end', color: '#7d8998' });
  }
  markers.forEach((m, index) => {
    const cx = toX(m.ts);
    const cy = 164 + (markers.length > 1 && index === 1 && Math.abs(toX(markers[0].ts) - cx) < 10 ? 0 : 0);
    const r = index === 0 ? 6 : 4;
    const tipText = `${m.label}: ${Math.round(m.ts)} trelms (${_formatOffset(m.ts, anchor)})`;
    parts.push(
      `<circle cx="${cx.toFixed(1)}" cy="${cy}" r="${r}" fill="${m.color}" stroke="#0d1117" stroke-width="1.5" ` +
      `data-tip="${escapeHtml(tipText)}" style="cursor:pointer"/>`
    );
  });

  const anchorLabel = `${String(data.crash_anchor_source || 'session_end').replace('_', ' ')} @ ${data.crash_minute} min`;
  parts.push(
    `<text x="${(x1 - 12).toFixed(1)}" y="168" text-anchor="end" font-size="11" font-weight="600" fill="#e05d5d">${escapeHtml(anchorLabel)}</text>`
  );

  parts.push('</svg>');
  mount.innerHTML = parts.join('');

  if (tip) {
    mount.querySelectorAll('[data-tip]').forEach(node => {
      node.addEventListener('mouseenter', () => {
        tip.textContent = node.getAttribute('data-tip');
        tip.hidden = false;
      });
      node.addEventListener('mouseleave', () => {
        tip.hidden = true;
      });
    });
  }
}

function renderTimelines(root = document) {
  root.querySelectorAll('.timeline-box').forEach(renderTimelineBox);
}
