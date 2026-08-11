"""
Analysis — upload, validate, and generate the L2 event report.
Redesigned view; all engine/database logic is unchanged.
"""

import base64
import json
import streamlit as st
import pandas as pd
from engine import (run_validation, detect_file_type, validate_file,
                    result_to_json, FILE_REGISTRY, REQUIRED_FILE_TYPES)
from time_utils import parse_datetime_string
from report_generator import generate_pdf_report_with_dashboard
from pdf_parser import parse_dashboard_pdf
from database import save_event, save_analyst, get_all_analysts
from styles import page_header, srow, spacer, md, class_badge, panel_note


def read_file(uf):
    name = uf.name.lower()
    if name.endswith(".csv"):
        try:    return pd.read_csv(uf, encoding="utf-8")
        except: uf.seek(0); return pd.read_csv(uf, encoding="latin1")
    return pd.read_excel(uf)


def _split_stored_dt(stored):
    if not stored or stored == "N/A":
        return None, ""
    dt = parse_datetime_string(stored)
    if dt is None:
        return None, ""
    return dt.date(), dt.strftime("%H:%M:%S")


def _result_json_with_images(r, dd, user_name):
    payload = json.loads(result_to_json(r))
    payload["user_name"] = user_name
    if dd and dd.images:
        payload["dashboard_images"] = {
            k: base64.b64encode(v).decode("ascii") for k, v in dd.images.items()
        }
    return json.dumps(payload)


def _combine_dt(d, time_str):
    if d is None:
        return "N/A"
    t = (time_str or "").strip() or "00:00:00"
    return f"{d.day} {d.strftime('%B %Y')}, {t}"


_CSV_DROPZONE_HEADER = (
    '<div class="upload-dropzone-tag" style="display:none"></div>'
    '<div style="text-align:center;padding:6px 4px 2px;">'
    '<div style="width:34px;height:34px;background:var(--bg);border:1px solid var(--line);'
    'display:flex;align-items:center;justify-content:center;margin:0 auto 10px;">'
    '<svg width="17" height="17" viewBox="0 0 17 17" fill="none">'
    '<path d="M8.5 10.5V3M8.5 3L6 5.5M8.5 3L11 5.5" stroke="#E0A758" stroke-width="1.8" '
    'stroke-linecap="round" stroke-linejoin="round"/>'
    '<path d="M3 12.5v1a1 1 0 001 1h9a1 1 0 001-1v-1" stroke="#E0A758" stroke-width="1.8" stroke-linecap="round"/>'
    '</svg></div>'
    '<div style="font-family:\'IBM Plex Sans\',sans-serif;font-size:12px;font-weight:600;color:var(--ink1);margin-bottom:4px;">Excel / CSV Files</div>'
    '<div style="font-family:\'IBM Plex Sans\',sans-serif;font-size:10.5px;color:var(--ink3);line-height:1.6;">Active Control &middot; SWA/Indicator<br/>'
    'Is Crash &middot; Airbag Deploy</div>'
    '<div style="display:inline-block;margin-top:8px;padding:2px 8px;border:1px solid #E0A758;color:#E0A758;'
    'font-family:\'JetBrains Mono\',monospace;font-size:9.5px;font-weight:700;letter-spacing:0.05em;">REQUIRED &times; 4</div>'
    '</div>'
)

_PDF_DROPZONE_HEADER = (
    '<div class="upload-dropzone-tag" style="display:none"></div>'
    '<div style="text-align:center;padding:6px 4px 2px;">'
    '<div style="width:34px;height:34px;background:var(--bg);border:1px solid var(--line);'
    'display:flex;align-items:center;justify-content:center;margin:0 auto 10px;">'
    '<svg width="17" height="17" viewBox="0 0 17 17" fill="none">'
    '<rect x="3" y="1.5" width="11" height="14" rx="1.5" stroke="#6E9BD1" stroke-width="1.8"/>'
    '<path d="M5.5 6h6M5.5 9h6M5.5 12h4" stroke="#6E9BD1" stroke-width="1.5" stroke-linecap="round"/>'
    '</svg></div>'
    '<div style="font-family:\'IBM Plex Sans\',sans-serif;font-size:12px;font-weight:600;color:var(--ink1);margin-bottom:4px;">K2 Dashboard PDF</div>'
    '<div style="font-family:\'IBM Plex Sans\',sans-serif;font-size:10.5px;color:var(--ink3);line-height:1.6;">Auto-fills event details<br/>'
    'Embeds graph screenshots</div>'
    '<div style="display:inline-block;margin-top:8px;padding:2px 8px;border:1px solid #6E9BD1;color:#6E9BD1;'
    'font-family:\'JetBrains Mono\',monospace;font-size:9.5px;font-weight:700;letter-spacing:0.05em;">OPTIONAL</div>'
    '</div>'
)


def render():
    # ── Analyst picker ────────────────────────────────────────
    _ADD_NEW = "+ Add new analyst"
    analysts = get_all_analysts()
    by_id = {a["id"]: a for a in analysts}
    def _label(a):
        return f"{a['name']} ({a['employee_id']})"
    by_label = {_label(a): a for a in analysts}

    # Repair a stale stored selection (deleted analyst / different DB state).
    sel_id = st.session_state.get("_analyst_id")
    if sel_id is not None and sel_id not in by_id:
        for k in ("_analyst_id", "_user_name", "_analyst_pick"):
            st.session_state.pop(k, None)
        sel_id = None

    # No analysts at all → add mode is the only option.
    if not analysts:
        st.session_state["_analyst_mode"] = "add"
    mode = st.session_state.get("_analyst_mode", "select")

    # In select mode, ensure the dropdown's stored value is a REAL analyst,
    # never the sentinel. Mirror it into _analyst_id/_user_name so the header,
    # workflow, and save flow all see the current selection on this same run.
    if mode == "select":
        if st.session_state.get("_analyst_pick") not in by_label:
            default = by_id[sel_id] if sel_id in by_id else analysts[0]
            st.session_state["_analyst_pick"] = _label(default)
        picked = by_label[st.session_state["_analyst_pick"]]
        st.session_state["_analyst_id"] = picked["id"]
        st.session_state["_user_name"] = picked["name"]

    page_header(
        "Analysis",
        "Upload, validate, and generate L2 event reports",
        marker="analysis",
        analyst=st.session_state.get("_user_name", "") if mode == "select" else "",
    )

    if mode == "add":
        with st.container(border=True):
            st.markdown(
                '<div style="font-size:12.5px;font-weight:600;color:var(--ink1);">Add new analyst</div>',
                unsafe_allow_html=True,
            )
            name_col, id_col = st.columns(2)
            with name_col:
                new_name = st.text_input(
                    "Name", placeholder="Full name", key="_new_analyst_name"
                ).strip()
            with id_col:
                new_emp_id = st.text_input(
                    "Employee ID", placeholder="e.g. EMP1234", key="_new_analyst_emp_id"
                ).strip()
            save_col, cancel_col, _ = st.columns([0.2, 0.2, 0.6])
            with save_col:
                if st.button("Save", type="primary", width="stretch"):
                    if not new_name or not new_emp_id:
                        st.warning("Both name and employee ID are required.")
                    else:
                        new_id = save_analyst(new_name, new_emp_id)
                        st.session_state["_analyst_id"] = new_id
                        st.session_state["_user_name"] = new_name
                        st.session_state["_analyst_pick"] = f"{new_name} ({new_emp_id})"
                        st.session_state["_analyst_mode"] = "select"
                        st.session_state.pop("_new_analyst_name", None)
                        st.session_state.pop("_new_analyst_emp_id", None)
                        st.rerun()
            with cancel_col:
                if analysts and st.button("Cancel", width="stretch"):
                    # Restore previous real selection, else first real analyst.
                    prev = by_id[sel_id] if sel_id in by_id else analysts[0]
                    st.session_state["_analyst_pick"] = _label(prev)
                    st.session_state["_analyst_mode"] = "select"
                    st.rerun()
        st.warning("Add and save an analyst above to start an analysis.")
        return

    # Mode "select": dropdown of existing analysts.
    def _on_pick():
        if st.session_state["_analyst_pick"] == _ADD_NEW:
            st.session_state["_analyst_mode"] = "add"
        else:
            a = by_label[st.session_state["_analyst_pick"]]
            st.session_state["_analyst_id"] = a["id"]
            st.session_state["_user_name"] = a["name"]

    options = [_ADD_NEW] + [_label(a) for a in analysts]
    panel_note("Select the analyst running this session, or add a new one — every saved event is attributed to this name.")
    with st.container(border=True):
        lbl_col, input_col, help_col = st.columns([0.16, 0.32, 0.52], vertical_alignment="center")
        with lbl_col:
            st.markdown(
                '<div style="font-size:12.5px;font-weight:600;color:var(--ink1);white-space:nowrap;">Analyst</div>',
                unsafe_allow_html=True,
            )
        with input_col:
            st.selectbox(
                "Analyst",
                options,
                key="_analyst_pick",
                on_change=_on_pick,
                label_visibility="collapsed",
            )
        with help_col:
            st.markdown(
                '<div style="font-size:11.5px;color:var(--ink3);">'
                'Required — recorded against every event saved to the database.</div>',
                unsafe_allow_html=True,
            )

    # A sentinel pick flips to add mode via the callback — honor it immediately.
    if st.session_state.get("_analyst_mode") == "add":
        st.rerun()

    user_name = st.session_state["_user_name"]

    uploader_gen = st.session_state.get("_uploader_gen", 0)
    col_main, col_action = st.columns([1.4, 1])

    with col_main:

        # ── File uploaders ────────────────────────────────────
        panel_note("Upload the four required signal files (CSV/XLSX) and, optionally, the K2 Dashboard PDF to begin validation.")
        up_left, up_right = st.columns(2)
        with up_left:
            with st.container(border=True):
                st.markdown(_CSV_DROPZONE_HEADER, unsafe_allow_html=True)
                uploaded_files = st.file_uploader(
                    "Excel / CSV Files",
                    type=["csv", "xlsx", "xls"],
                    accept_multiple_files=True,
                    label_visibility="collapsed",
                    key=f"_data_uploader_{uploader_gen}",
                )
        with up_right:
            with st.container(border=True):
                st.markdown(_PDF_DROPZONE_HEADER, unsafe_allow_html=True)
                dashboard_pdf_file = st.file_uploader(
                    "K2 Dashboard PDF",
                    type=["pdf"],
                    label_visibility="collapsed",
                    key=f"_pdf_uploader_{uploader_gen}",
                )

        # ── Parse PDF ─────────────────────────────────────────
        dashboard_data = None
        if dashboard_pdf_file is not None:
            pdf_key = f"_pdf_{dashboard_pdf_file.name}_{dashboard_pdf_file.size}"
            if st.session_state.get("_last_pdf_key") != pdf_key:
                dd = parse_dashboard_pdf(dashboard_pdf_file.read())
                if not dd.errors:
                    st.session_state["_last_pdf_key"]     = pdf_key
                    st.session_state["_dashboard_data"]    = dd
                    st.session_state["_auto_session_id"]   = dd.session_id
                    st.session_state["_auto_dashboard_ts"] = dd.date_range
                    st.rerun()
                else:
                    for e in dd.errors:
                        st.warning(f"PDF: {e}")
                dashboard_data = dd
            else:
                dashboard_data = st.session_state.get("_dashboard_data")
        elif st.session_state.get("_dashboard_data"):
            dashboard_data = st.session_state["_dashboard_data"]

        # ── Empty / idle state ────────────────────────────────
        if not uploaded_files and not dashboard_data:
            md("""
            <div class="card">
                <div class="card-title">Workflow</div>
                <div class="instr-row">
                    <div class="instr-num">1</div>
                    <div>Upload all four required files: <b>Active Control, SWA/Indicator,
                    Is Crash, Airbag Deploy.</b> <span class="req-tag">REQUIRED</span></div>
                </div>
                <div class="instr-row">
                    <div class="instr-num">2</div>
                    <div>Upload the <b>K2 Dashboard PDF</b> to auto-fill session info and embed
                    graph screenshots in the report. <span class="opt-tag">OPTIONAL</span></div>
                </div>
                <div class="instr-row">
                    <div class="instr-num">3</div>
                    <div>The system anchors the 30-second crash window and validates all
                    signals automatically.</div>
                </div>
                <div class="instr-row">
                    <div class="instr-num">4</div>
                    <div>Review the summary, <b>download the PDF report</b>, and save the
                    result to the event database.</div>
                </div>
            </div>
            """)
            return

        # ── Detect & validate uploaded files ─────────────────
        detected    = {}
        status_rows = ""

        if dashboard_data and not dashboard_data.errors:
            dur = (f"{dashboard_data.session_duration_min:.2f} min"
                   if dashboard_data.session_duration_min else "")
            win = dashboard_data.time_window or ""
            status_rows += (
                f'<div class="fstatus">'
                f'<div class="fdot ok"></div>'
                f'<span class="fname">Dashboard PDF</span>'
                f'<span class="ftype">{dur} · Window: {win}</span>'
                f'</div>'
            )

        if uploaded_files:
            for uf in uploaded_files:
                try:
                    df    = read_file(uf)
                    ftype = detect_file_type(df)
                    if ftype:
                        errs = validate_file(df, ftype)
                        detected[ftype] = {"df": df, "name": uf.name,
                                           "size": uf.size, "errors": errs}
                        desc  = FILE_REGISTRY[ftype]["description"]
                        dot   = "err" if errs else "ok"
                        extra = f" — {'; '.join(errs)}" if errs else ""
                        status_rows += (
                            f'<div class="fstatus">'
                            f'<div class="fdot {dot}"></div>'
                            f'<span class="fname">{uf.name}</span>'
                            f'<span class="ftype">{desc}{extra}</span>'
                            f'</div>'
                        )
                    else:
                        status_rows += (
                            f'<div class="fstatus">'
                            f'<div class="fdot unk"></div>'
                            f'<span class="fname">{uf.name}</span>'
                            f'<span class="ftype" style="color:#D9756B;">Type not recognised</span>'
                            f'</div>'
                        )
                except Exception as e:
                    status_rows += (
                        f'<div class="fstatus">'
                        f'<div class="fdot err"></div>'
                        f'<span class="fname">{uf.name}</span>'
                        f'<span class="ftype" style="color:#D9756B;">Error: {e}</span>'
                        f'</div>'
                    )

        panel_note("Each uploaded file is auto-detected and checked against its expected format below.")
        st.markdown(
            f'<div class="card"><div class="card-title">Files Loaded</div>{status_rows}</div>',
            unsafe_allow_html=True,
        )

        # Check required
        missing = [k for k in REQUIRED_FILE_TYPES if k not in detected]
        if missing:
            names = [FILE_REGISTRY[k]["description"] for k in missing]
            st.warning(f"Still required: **{', '.join(names)}**")
            return

        # ── Run validation (cached) ───────────────────────────
        pdf_key_val = st.session_state.get("_last_pdf_key", "")
        cache_key   = "_".join(
            f"{k}:{detected[k]['name']}:{detected[k]['size']}"
            for k in sorted(detected.keys())
        ) + pdf_key_val

        if st.session_state.get("_cache_key") != cache_key:
            r = run_validation(
                active_control_df   = detected["active_control"]["df"],
                swa_df              = detected["swa"]["df"],
                crash_df            = detected["is_crash"]["df"],
                airbag_df           = detected["airbag"]["df"],
                event_id            = st.session_state.get("_auto_event_id",      "N/A"),
                vehicle_van         = st.session_state.get("_auto_van",           "N/A"),
                session_id          = st.session_state.get("_auto_session_id",    "N/A"),
                safer_email_time    = st.session_state.get("_auto_safer_time",    "N/A"),
                dashboard_timestamp = st.session_state.get("_auto_dashboard_ts",  "N/A"),
                cdc_utc_time        = st.session_state.get("_auto_cdc_utc_time",  "N/A"),
            )
            st.session_state["result"]    = r
            st.session_state["_cache_key"] = cache_key

        result = st.session_state.get("result")

        # ── Analysis summary ──────────────────────────────────
        if result:
            hoo_cls   = "green" if result.hoo_active else "red"
            alc_cls   = "green" if result.alc_active else "red"
            dur_val   = f"{result.duration_s:.3f}s" if result.duration_s else "—"
            states_str = (
                " → ".join(str(s) for s in sorted(result.alc_states_found))
                if result.alc_states_found else "None"
            )
            hoo_time = (
                f"{result.hoo_start_min:.2f} → {result.hoo_end_min:.2f} min"
                if result.hoo_start_min is not None else "—"
            )
            anchor_label = {
                "is_crash":    "Is Crash signal",
                "airbag":      "Airbag signal",
                "session_end": "Session end",
            }.get(result.crash_anchor_source, result.crash_anchor_source)
            ind_label = (
                "0 — Inactive (no turn signal) → ALC"
                if result.indicator_at_145 == 0.0
                else f"{int(result.indicator_at_145)} — Active (turn signal on) → SWA/eSWA"
                if result.indicator_at_145 is not None else "—"
            )

            if result.is_relevant:
                verdict_html = (
                    '<div class="verdict-rel">'
                    '<div><div class="verdict-label-rel">[REPORTING RELEVANT]</div>'
                    '<div class="verdict-reason">HOO or ALC active in the 30-second crash window</div></div>'
                    f'<div style="margin-left:auto;">{class_badge(result.classification)}</div>'
                    '</div>'
                )
            else:
                verdict_html = (
                    '<div class="verdict-not">'
                    '<div class="verdict-label-not">[NOT REPORTING RELEVANT]</div>'
                    f'<div class="verdict-reason">{result.not_relevant_reason}</div>'
                    '</div>'
                )

            rows_html = (
                srow("HOO Status",          "Active" if result.hoo_active else "Idle",       hoo_cls) +
                srow("HOO Active Period",    hoo_time) +
                srow("ACNS",                f"({result.acns_value}) {result.acns_name}"
                                            if result.acns_value is not None else "—") +
                srow("Warning State",        f"({result.warning_state_value}) {result.warning_state_name}"
                                            if result.warning_state_value is not None else "—") +
                srow("ALC Status",           "Active" if result.alc_active else "Inactive",  alc_cls) +
                srow("States Detected",      states_str,  "blue" if result.alc_active else "grey") +
                srow("Duration 145→146",     dur_val,     "blue" if result.duration_s else "grey") +
                srow("Indicator at 145",     ind_label,   "blue" if result.indicator_at_145 is not None else "grey") +
                srow("Classification",       result.classification, "blue") +
                srow("Session Duration",     f"{result.session_duration_min:.2f} min"
                                            if result.session_duration_min else "—") +
                srow("30s Window Anchor",    anchor_label,
                                            "blue" if result.crash_anchor_source != "session_end" else "grey") +
                srow("Airbag",              "Deployed"    if result.airbag_deployed else
                                            "Not visible" if result.airbag_deployed is False else "—",
                                            "red" if result.airbag_deployed else "") +
                srow("Is Crash",            "Visible"     if result.is_crash_visible else
                                            "Not visible" if result.is_crash_visible is False else "—",
                                            "red" if result.is_crash_visible else "")
            )

            panel_note("Automated result of the 30-second crash-window validation, computed from the uploaded signal files.")
            st.markdown(
                f'<div class="card"><div class="card-title">Analysis Summary</div>'
                f'{verdict_html}{rows_html}</div>',
                unsafe_allow_html=True,
            )

            for w in result.warnings:
                st.warning(w)
            for e in result.errors:
                st.error(e)

    # ── Right column: event details + actions ─────────────────
    with col_action:
        spacer(4)

        # Event details — a permanent card (not a collapsible expander)
        panel_note("Fill in or correct the event ID, VAN, and timestamps used in the generated report — auto-filled from the K2 PDF where available.")
        with st.container(border=True):
            st.markdown('<div class="card-title">Event Details</div>', unsafe_allow_html=True)
            ei = st.text_input(
                "Event ID",
                value=st.session_state.get("_auto_event_id", ""),
                placeholder="EVT-2026-0001",
            )
            vi = st.text_input(
                "VAN Number",
                value=st.session_state.get("_auto_van", ""),
                placeholder="e.g. AAK, AAM",
            )

            spacer(4)
            mode = st.radio(
                "Time entry",
                ["Pick date + time", "Type manually"],
                horizontal=True,
            )

            ec_date_pf,  ec_time_pf  = _split_stored_dt(st.session_state.get("_auto_safer_time",   ""))
            cdc_date_pf, cdc_time_pf = _split_stored_dt(st.session_state.get("_auto_cdc_utc_time", ""))

            if mode == "Pick date + time":
                st.caption("E-Call — Germany local time (CET/CEST auto-detected)")
                ec_date  = st.date_input("E-Call Date",  value=ec_date_pf,  format="DD/MM/YYYY", key="_ec_date")
                ec_time  = st.text_input("E-Call Time or IsCrash / Airbag Signal Time (24 Hours Format)",  value=ec_time_pf,  placeholder="20:35:55", key="_ec_time")
                st.caption("CDC Time (UTC — typically 1–2 hours earlier than E-Call)")
                cdc_date = st.date_input("CDC Date",    value=cdc_date_pf, format="DD/MM/YYYY", key="_cdc_date")
                cdc_time = st.text_input("CDC Time (24 Hours Format)", value=cdc_time_pf, placeholder="18:35:46", key="_cdc_time")
                safer_val = _combine_dt(ec_date, ec_time)
                cdc_val   = _combine_dt(cdc_date, cdc_time)
            else:
                safer_val = st.text_input(
                    "Safer Email Time (E-Call)",
                    value=st.session_state.get("_auto_safer_time", ""),
                    placeholder="10 June 2026, 20:35:55 CEST",
                )
                cdc_val = st.text_input(
                    "CDC Time (UTC)",
                    value=st.session_state.get("_auto_cdc_utc_time", ""),
                    placeholder="10 June 2026, 18:35:46",
                )

            if st.button("Apply Details", type="primary"):
                st.session_state["_auto_event_id"]    = ei
                st.session_state["_auto_van"]          = vi
                st.session_state["_auto_safer_time"]   = safer_val
                st.session_state["_auto_cdc_utc_time"] = cdc_val
                st.session_state.pop("_cache_key", None)
                st.session_state.pop("result", None)
                st.rerun()

        spacer(8)

        # PDF status
        if st.session_state.get("_dashboard_data"):
            dd  = st.session_state["_dashboard_data"]
            dur = f"{dd.session_duration_min:.2f} min" if dd.session_duration_min else ""
            st.success(f"PDF loaded — {dur} · {len(dd.images)} graphs ready")

        spacer(4)

        # Actions panel — a real card (st.container), so the buttons actually
        # nest inside it instead of rendering below a raw, never-closed <div>.
        result_ready = st.session_state.get("result") is not None
        panel_note(
            "Download the PDF report or save this result to the event database."
            if result_ready else
            "Actions appear here once all required files are uploaded and validated."
        )
        with st.container(border=True):
            st.markdown(
                f'<div class="card-title">{"Export &amp; Save" if result_ready else "Next Steps"}</div>',
                unsafe_allow_html=True,
            )

            if result_ready:
                r = st.session_state["result"]
                try:
                    dd  = st.session_state.get("_dashboard_data")
                    buf = generate_pdf_report_with_dashboard(r, dd)
                    lbl = "Generate PDF Report (with Graphs)" if dd else "Generate PDF Report"
                    st.download_button(
                        lbl, data=buf,
                        file_name=f"L2_Report_{r.event_id}_{r.analysis_date[:10]}.pdf",
                        mime="application/pdf",
                        icon=":material/download:",
                        type="primary",
                        width="stretch",
                    )
                except Exception as e:
                    st.error(f"Report error: {e}")

                spacer(4)

                if st.button("Save to Database", icon=":material/check_box:", type="tertiary", width="stretch"):
                    van_val = st.session_state.get("_auto_van", "") or r.vehicle_van or ""
                    dd_save = st.session_state.get("_dashboard_data")
                    rid = save_event(
                        date_time=r.analysis_date,
                        van_number=van_val,
                        event_id=r.event_id if r.event_id != "N/A" else "",
                        relevant="Relevant" if r.is_relevant else "Not Relevant",
                        classification=r.classification,
                        user_name=user_name,
                        analyst_id=st.session_state.get("_analyst_id"),
                        session_id=r.session_id if r.session_id != "N/A" else "",
                        result_json=_result_json_with_images(r, dd_save, user_name),
                        safer_email_time=r.safer_email_time if r.safer_email_time != "N/A" else "",
                    )
                    st.success(f"Saved — Record #{rid}")

                spacer(4)
                if st.button("Reset Analysis", width="stretch"):
                    next_gen = uploader_gen + 1
                    for k in list(st.session_state.keys()):
                        if k not in ("_user_name", "_analyst_id"):
                            st.session_state.pop(k, None)
                    st.session_state["_uploader_gen"] = next_gen
                    st.rerun()
            else:
                st.markdown(
                    '<div style="padding:28px 0;text-align:center;">'
                    '<div style="font-size:12px;color:var(--ink3);">Upload the four required files<br>'
                    'and run analysis to see actions.</div></div>',
                    unsafe_allow_html=True,
                )
