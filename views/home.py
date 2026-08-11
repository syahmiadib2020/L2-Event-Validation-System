"""
Home — overview and system statistics.
Redesigned view; all database logic is unchanged.
"""

import streamlit as st
from database import get_all_events
from styles import page_header, spacer, md, panel_note


def render():
    page_header(
        "Dashboard",
        "System overview and event statistics",
    )

    records = get_all_events()
    total              = len(records)
    relevant_count     = sum(1 for r in records if r["relevant"] == "Relevant")
    not_relevant_count = total - relevant_count

    class_counts = {"SWA": 0, "eSWA": 0, "ALC": 0, "N/A": 0}
    for r in records:
        c = r["classification"]
        if c in class_counts:
            class_counts[c] += 1
        else:
            class_counts["N/A"] += 1

    most_common    = max(class_counts, key=class_counts.get) if total else "—"
    rel_pct        = round(relevant_count / total * 100) if total else 0
    not_pct        = 100 - rel_pct if total else 0

    # ── Metric strip ────────────────────────────────────────────
    panel_note("Live totals across every event saved to the local database, updated automatically as new analyses are saved.")
    md(f"""
    <div class="metric-strip">
        <div class="metric-col">
            <div class="metric-label">Total Events Analysed</div>
            <div class="metric-value">{total}</div>
            <div class="metric-sub">All-time · local database</div>
        </div>
        <div class="metric-col">
            <div class="metric-label">Reporting Relevant</div>
            <div class="metric-value green">{relevant_count}</div>
            <div class="metric-sub">{f"{rel_pct}% of total" if total else "—"}</div>
        </div>
        <div class="metric-col">
            <div class="metric-label">Not Reporting Relevant</div>
            <div class="metric-value red">{not_relevant_count}</div>
            <div class="metric-sub">{f"{not_pct}% of total" if total else "—"}</div>
        </div>
        <div class="metric-col">
            <div class="metric-label">Most Common Classification</div>
            <div class="metric-value teal">{most_common}</div>
            <div class="metric-sub">{f"{class_counts.get(most_common, 0)} occurrence(s)" if total else "—"}</div>
        </div>
    </div>""")

    spacer(16)

    col_left, col_right = st.columns([1.3, 1])

    # ── Classification breakdown ──────────────────────────────
    with col_left:
        panel_note("Proportion of saved events marked Reporting Relevant, broken down by SWA / eSWA / ALC classification.")
        if total == 0:
            st.markdown(
                '<div class="card equal-height"><div class="card-title">Classification Breakdown</div>'
                '<div style="color:var(--ink3);font-size:13px;">No data yet — run an analysis to populate this view.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            rel_bar_w  = f"{max(4, rel_pct)}%"
            swa_w  = f"{max(4, round(class_counts['SWA']  / total * 100))}%" if total else "4%"
            eswa_w = f"{max(4, round(class_counts['eSWA'] / total * 100))}%" if total else "4%"
            alc_w  = f"{max(4, round(class_counts['ALC']  / total * 100))}%" if total else "4%"
            na_w   = f"{max(4, round(class_counts['N/A']  / total * 100))}%" if total else "4%"

            md(f"""
            <div class="card equal-height">
                <div class="card-title">Classification Breakdown</div>

                <div class="prog-wrap">
                    <div class="prog-label-row">
                        <span class="prog-label">Reporting Relevance</span>
                        <span class="prog-label">{relevant_count} of {total}</span>
                    </div>
                    <div class="prog-track">
                        <div class="prog-fill" style="width:{rel_bar_w};background:#6FBA8C;"></div>
                    </div>
                    <div class="prog-foot">
                        <span class="prog-foot-rel">{rel_pct}% Relevant</span>
                        <span class="prog-foot-not">{not_pct}% Not Relevant</span>
                    </div>
                </div>

                <div style="font-family:'JetBrains Mono',monospace;font-size:9.5px;font-weight:700;color:var(--ink3);text-transform:uppercase;
                            letter-spacing:0.08em;margin-bottom:10px;">By Classification</div>

                <div class="cls-row">
                    <div class="cls-head">
                        <span class="cls-name swa">SWA</span>
                        <span class="cls-count">{class_counts['SWA']}</span>
                    </div>
                    <div class="cls-track">
                        <div class="cls-fill" style="width:{swa_w};background:#6E9BD1;"></div>
                    </div>
                </div>

                <div class="cls-row">
                    <div class="cls-head">
                        <span class="cls-name eswa">eSWA</span>
                        <span class="cls-count">{class_counts['eSWA']}</span>
                    </div>
                    <div class="cls-track">
                        <div class="cls-fill" style="width:{eswa_w};background:#E0A758;"></div>
                    </div>
                </div>

                <div class="cls-row">
                    <div class="cls-head">
                        <span class="cls-name alc">ALC</span>
                        <span class="cls-count">{class_counts['ALC']}</span>
                    </div>
                    <div class="cls-track">
                        <div class="cls-fill" style="width:{alc_w};background:#5EBCB0;"></div>
                    </div>
                </div>

                <div class="cls-row">
                    <div class="cls-head">
                        <span class="cls-name na">N/A</span>
                        <span class="cls-count">{class_counts['N/A']}</span>
                    </div>
                    <div class="cls-track">
                        <div class="cls-fill" style="width:{na_w};background:var(--ink3);"></div>
                    </div>
                </div>

            </div>
            """)

    # ── Recent activity ───────────────────────────────────────
    with col_right:
        panel_note("The 6 most recently saved events, newest first.")
        if total == 0:
            st.markdown(
                '<div class="card equal-height"><div class="card-title">Recent Activity</div>'
                '<div style="color:var(--ink3);font-size:13px;">No records saved yet.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
        else:
            recent = records[:6]
            rows_html = ""
            for r in recent:
                is_rel   = r["relevant"] == "Relevant"
                dot_cls  = "green" if is_rel else "red"
                tag_cls  = "green" if is_rel else "red"
                van_raw  = (r["van_number"] or "").strip()
                event_id = (r["event_id"] or "").strip()
                label    = event_id if event_id else (van_raw[:14] + "…" if len(van_raw) > 14 else van_raw) if van_raw else "Unlabelled"
                rows_html += (
                    f'<div class="activity-row">'
                    f'<div class="activity-dot {dot_cls}"></div>'
                    f'<div class="activity-main" title="{van_raw}">{label}'
                    f'<div class="activity-meta">{r["date_time"]} · {van_raw}</div></div>'
                    f'<div class="activity-tag {tag_cls}">[{(r["relevant"] or "").upper()}]</div>'
                    f'</div>'
                )
            st.markdown(
                f'<div class="card equal-height"><div class="card-title">Recent Activity</div>{rows_html}</div>',
                unsafe_allow_html=True,
            )

    spacer(4)

    # ── Quick start ───────────────────────────────────────────
    md("""
    <div class="card">
        <div class="card-title">Get Started</div>
        <div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px;">

            <div class="instr-row">
                <div class="instr-num">1</div>
                <div>Go to <b style="color:var(--ink1);">Analysis</b> and upload the four required files:
                Active Control, SWA/Indicator, Is Crash, Airbag Deploy.
                <span class="req-tag">REQUIRED</span></div>
            </div>

            <div class="instr-row">
                <div class="instr-num" style="background:rgba(224,167,88,0.15);color:#E0A758;">2</div>
                <div>Optionally upload the <b style="color:var(--ink1);">K2 Dashboard PDF</b> to
                auto-fill event details and embed graph screenshots in the report.
                <span class="opt-tag">OPTIONAL</span></div>
            </div>

            <div class="instr-row">
                <div class="instr-num" style="background:rgba(224,167,88,0.15);color:#E0A758;">3</div>
                <div>Review the validation summary, <b style="color:var(--ink1);">download the PDF
                report</b>, and save the result to the event database.</div>
            </div>

            <div class="instr-row">
                <div class="instr-num" style="background:rgba(224,167,88,0.15);color:#E0A758;">4</div>
                <div>Use <b style="color:var(--ink1);">Event History</b> to search past events and
                attach a OneNote link for further reference.</div>
            </div>

        </div>
    </div>
    """)
