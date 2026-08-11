"""
On-screen L2 Crash Analysis Report — renders the saved system result as the
same report shown in the generated PDF, including K2 dashboard graph screenshots.
Redesigned view; all logic is unchanged from original report_view.py.
"""

import base64
import re
import streamlit as st
from engine import SWA_STATE_NAMES, is_manual_indicator_only_not_relevant, build_team_style_summary_bullets
from styles import page_header, spacer, panel_note

SECTION_CAPTIONS = {
    "any_signal":       "Figure: Any Signal — all values = 1 (data present)",
    "hoo_active":       "Figure: HOO Active based on ActiveControlNominalState",
    "hoo_lane_change":  "Figure: HOO Lane Change",
    "acns_warning_hoo": "Figure: Active Control Nominal State, Warning State and HOO130 State",
    "swa_initiated":    "Figure: SWA Initiated",
    "swa_indicator":    "Figure: SWA & Indicator Direction & Stalks-Up-Down",
    "airbag":           "Figure: Airbag Deploy Status",
    "is_crash":         "Figure: Is Crash",
}

INDICATOR_NAMES = {0: "Inactive (no turn signal)", 1: "Right indicator", 8: "Left indicator"}
OPSTALK_NAMES   = {0: "No Action",1: "Tap Up",2: "Press-and-Hold Up",4: "Tap Down",8: "Press-and-Hold Down",16: "Tap Forward",32: "Tap Backward",64: "Axial Tap 1",128: "Axial Tap 2",255: "Signal Invalid"}
SWA_SHORT  = {16: "Ready", 145: "Initiated", 146: "Executed",
              147: "Completed", 148: "Aborted", 224: "Not Available"}
STATE_WORD = {145: "initiated", 146: "executed", 147: "completed", 148: "aborted"}

TEAL    = "var(--surface)"
NAVY    = "var(--surface)"
MID     = "var(--line)"
LGREY   = "var(--bg)"
SURFACE = "var(--surface)"
INK1    = "var(--ink1)"
INK2    = "var(--ink2)"


# ── HTML helpers ──────────────────────────────────────────────

def _section(text: str):
    st.markdown(
        f'<div class="rpt-section">{text}</div>',
        unsafe_allow_html=True,
    )


def _sub(text: str):
    st.markdown(f'<div class="rpt-sub">{text}</div>', unsafe_allow_html=True)


def _note(text: str):
    st.markdown(f'<div class="rpt-note">{text}</div>', unsafe_allow_html=True)


def _body(text: str):
    st.markdown(f'<div class="rpt-body">{text}</div>', unsafe_allow_html=True)


_VIN_VAN_RE = re.compile(r'(?:VinToVanConversion:\s*)?VIN:\s*(\S+)\s+VAN:\s*(\S+)', re.IGNORECASE)

def _format_van_display(raw):
    """Prettify a raw 'VinToVanConversion: VIN: ... VAN: ...' string into a
    labeled, chunked, monospace layout instead of one unbroken blob."""
    if not raw:
        return raw
    m = _VIN_VAN_RE.search(str(raw))
    if not m:
        return raw
    vin, van = m.group(1), m.group(2)
    van_chunked = " ".join(van[i:i+4] for i in range(0, len(van), 4))
    return (
        f'<div style="line-height:1.6;">'
        f'<span style="font-weight:600;color:{INK2};font-size:10.5px;">VIN</span> '
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:12px;color:{INK1};">{vin}</span><br/>'
        f'<span style="font-weight:600;color:{INK2};font-size:10.5px;">VAN</span> '
        f'<span style="font-family:\'JetBrains Mono\',monospace;font-size:11px;color:{INK1};'
        f'word-break:break-all;">{van_chunked}</span>'
        f'</div>'
    )


def _info_table(rows: list):
    trs = "".join(
        f'<tr>'
        f'<td style="padding:7px 11px;font-weight:600;color:{INK2};width:36%;'
        f'border:1px solid {MID};background:{SURFACE if i%2==0 else LGREY};font-size:12px;">{k}</td>'
        f'<td style="padding:7px 11px;border:1px solid {MID};color:{INK1};'
        f'background:{SURFACE if i%2==0 else LGREY};font-size:12px;">{v}</td>'
        f'</tr>'
        for i, (k, v) in enumerate(rows)
    )
    st.markdown(
        f'<table style="width:100%;border-collapse:collapse;margin-bottom:12px;">{trs}</table>',
        unsafe_allow_html=True,
    )


def _signal_table(headers: list, rows: list, highlight_rows: set | None = None):
    highlight_rows = highlight_rows or set()
    head = "".join(
        f'<th style="background:{SURFACE};color:{INK1};border:1px solid {MID};padding:7px 10px;'
        f'text-align:left;font-size:11px;font-weight:600;">{h}</th>'
        for h in headers
    )
    body = "".join(
        "<tr>" + "".join(
            f'<td style="padding:7px 10px;border:1px solid {MID};color:{INK1};'
            f'background:{"#FFE9A8" if i in highlight_rows else (SURFACE if i%2==0 else LGREY)};'
            f'font-size:11.5px;">{c}</td>'
            for c in row
        ) + "</tr>"
        for i, row in enumerate(rows)
    )
    st.markdown(
        f'<table style="width:100%;border-collapse:collapse;margin-bottom:12px;">'
        f'<tr>{head}</tr>{body}</table>',
        unsafe_allow_html=True,
    )


def _verdict(is_relevant: bool):
    if is_relevant:
        cls, text = "rpt-verdict-rel", "CONCLUSION: REPORTING RELEVANT"
    else:
        cls, text = "rpt-verdict-not", "CONCLUSION: NOT REPORTING RELEVANT"
    st.markdown(f'<div class="{cls}">{text}</div>', unsafe_allow_html=True)


def _fmt_gap(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.0f} second(s)"
    m, s = int(seconds // 60), int(seconds % 60)
    return f"{m} min {s} sec"


def _make_embedder(d: dict):
    images_b64 = d.get("dashboard_images") or {}

    def _embed(key: str):
        b64 = images_b64.get(key)
        if not b64:
            return
        st.image(base64.b64decode(b64), width="stretch")
        st.caption(SECTION_CAPTIONS.get(key, ""))

    return _embed


# ── Main render ───────────────────────────────────────────────

def render_report(d: dict):
    """Render a full report. d = json.loads(result_json)."""
    embed  = _make_embedder(d)
    has_img = bool(d.get("dashboard_images"))

    # Report header banner
    st.markdown(
        f'<div style="background:{NAVY};border:1px solid {MID};color:{INK1};padding:14px 18px;border-radius:0;'
        f'display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">'
        f'<div>'
        f'<div style="font-family:\'JetBrains Mono\',monospace;font-weight:700;font-size:13px;'
        f'letter-spacing:0.03em;text-transform:uppercase;">K2 Crash Analysis Report</div>'
        f'<div style="font-family:\'IBM Plex Sans\',sans-serif;font-size:11px;color:{INK2};margin-top:3px;">'
        f'Automated Vehicle Safety Analysis</div>'
        f'</div>'
        f'<div style="text-align:right;font-family:\'JetBrains Mono\',monospace;">'
        f'<div style="font-size:12px;font-weight:600;color:{INK1};">{d.get("event_id","N/A")}</div>'
        f'<div style="font-size:10.5px;color:{INK2};margin-top:2px;">{d.get("analysis_date","")}</div>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    # ── 01 Event Information ──
    _section("01 &nbsp;&nbsp; Event Information")
    _note("Received event notification for vehicle equipped with HOO function.")

    sdm  = d.get("session_duration_min")
    sdms = d.get("session_duration_ms")

    ev_rows = [
        ("Event ID",            d.get("event_id",      "N/A")),
        ("Vehicle VAN Number",  _format_van_display(d.get("vehicle_van", "N/A"))),
    ]
    if d.get("session_id", "N/A") != "N/A":
        ev_rows.append(("Session ID", d["session_id"]))
    if d.get("user_name"):
        ev_rows.append(("Analyst", d["user_name"]))
    if d.get("safer_email_time", "N/A") != "N/A":
        ev_rows.append(("E-Call (Safer Email Time)", d["safer_email_time"]))
    if d.get("dashboard_timestamp", "N/A") != "N/A":
        ev_rows.append(("Dashboard Timestamp", d["dashboard_timestamp"]))
    if d.get("cdc_utc_time", "N/A") != "N/A":
        ev_rows.append(("CDC Time (UTC)", d["cdc_utc_time"]))
    if d.get("ecall_utc_time", "N/A") != "N/A":
        ev_rows.append(("E-Call Time (UTC)", d["ecall_utc_time"]))
    if d.get("utc_gap_seconds") is not None:
        ev_rows.append(("UTC Time Gap", _fmt_gap(d["utc_gap_seconds"])))
    ev_rows += [
        ("Analysis Date",    d.get("analysis_date", "")),
        ("Session Duration", (f"{sdm:.2f} min ({sdms:.0f}ms)" if sdm and sdms is not None
                              else f"{sdm:.2f} min" if sdm else "N/A")),
        ("Session Window",   "30 seconds pre-crash"),
    ]
    if d.get("crash_minute") is not None:
        anchor_label = {
            "is_crash":    "Is Crash signal",
            "airbag":      "Airbag Deploy signal",
            "session_end": "Session end (no crash signal)",
        }.get(d.get("crash_anchor_source"), d.get("crash_anchor_source"))
        ev_rows.append(("30s Window Anchored To",   anchor_label))
        ev_rows.append(("Crash/Anchor at Minute",   f"{d['crash_minute']:.2f} min"))
    _info_table(ev_rows)

    # ── 02 K2 Dashboard ──
    _section("02 &nbsp;&nbsp; K2 Crash Analysis Dashboard")
    if not has_img:
        st.caption("No K2 Dashboard PDF was uploaded when this event was saved — graph screenshots unavailable.")

    _sub("Any Signal Graph")
    _note("1 = Any Signal (is_hoo_active, is_airbag_deployed, is_crash, swa_initiated, is_hands_on, is_request_indicator, is_driver_attentiveness)")
    embed("any_signal")
    _body("From the graph above, the signals show a value equal to 1, which is considered "
          "\"True\" — meaning there is data present that is not equal to null.")

    _sub('HOO Active based on "Active Control Nominal State"')
    embed("hoo_active")
    if d.get("hoo_active") and d.get("hoo_start_min") is not None:
        _body(
            f"For the last 30 seconds before the crash, the graph shows a value of 1, indicating "
            f"that activeControlNominalState is not in Idle State. HOO was active from minute "
            f"<b>{d['hoo_start_min']:.2f}</b> to minute <b>{d['hoo_end_min']:.2f}</b> "
            f"(trelms {d['hoo_start_trelms']:.0f} → {d['hoo_end_trelms']:.0f})."
        )
    else:
        _body("For the last 30 seconds before the crash, the graph shows a value of 0, indicating "
              "that activeControlNominalState is in Idle State. HOO was not active.")

    _sub('HOO Lane Change based on "Active Control Nominal State"')
    _note("0 = No Lane Change Occur")
    embed("hoo_lane_change")
    _body(
        "For the last 30 seconds before the crash, the graph shows a value of 1, which indicates "
        "that a lane change occurred."
        if d.get("alc_active") else
        "For the last 30 seconds before the crash, the graph shows a value of 0, which indicates "
        "that no lane change occurred."
    )
    _note("Note: this graph gives a value of 1 when a lane change occurs.")

    _sub("Active Control Nominal State & Warning State & HOO130 State")
    _body("For the last 30 seconds before the crash:")
    embed("acns_warning_hoo")
    acns_disp = (f"({int(d['acns_value'])}) {d.get('acns_name')}"
                 if d.get("acns_value") is not None else "N/A")
    ws_disp   = (f"({int(d['warning_state_value'])}) {d.get('warning_state_name')}"
                 if d.get("warning_state_value") is not None else "N/A")
    hoo_disp  = "(1) HOOActive" if d.get("hoo_active") else "(0) HOONotActive"
    _signal_table(
        ["Signal", "Value / State", "Description"],
        [
            ("(Blue) Active Control Nominal State", acns_disp,
             f"Active control nominal state has a value of {acns_disp}."),
            ("(Purple) Warning State", ws_disp,
             f"Warning state has a value of {ws_disp}."),
            ("(Green) Is_Hoo_Active", hoo_disp,
             "HOO is active." if d.get("hoo_active") else "HOO is not active."),
        ],
    )
    _note("Additional Note: HOO Active = 1 if ActiveControlNominalState is in => HooLaneChange (1), "
          "Hoo (4), HooFollowLaneWithObject (5), HooFollowObject (6), HooFollowLane (9).")

    _sub("SWA")
    _body("For the last 30 seconds before the crash:")
    embed("swa_initiated")
    embed("swa_indicator")
    swa_all = d.get("swa_all_states_found") or []
    swa_ts  = d.get("swa_all_state_timestamps") or {}
    swa_rows = []
    if swa_all:
        for s in sorted(swa_all):
            name    = SWA_STATE_NAMES.get(s, str(s))
            ts_list = swa_ts.get(str(s), swa_ts.get(s, []))
            ts_str  = f"trelms: {', '.join(str(int(t)) for t in ts_list[:3])}"
            tag     = " [ALC]" if s in (145, 146, 147, 148) else ""
            swa_rows.append(("qualifierFunctionSWA", f"({s}) {name}{tag}", ts_str))
        primary_s = sorted(swa_all)[0]
        _body(f"qualifierFunctionSWA has a value of ({primary_s}) "
              f"{SWA_STATE_NAMES.get(primary_s, str(primary_s))}.")
    else:
        swa_rows.append(("qualifierFunctionSWA", "Not detected", "No SWA states found in window"))
        _body("qualifierFunctionSWA was not detected in the 30-second window.")
    _signal_table(["Signal", "Value / State", "Description"], swa_rows)

    _sub("Airbag Deploy Status")
    _note("1 = Airbag is deployed, 0 = Airbag is not deployed")
    embed("airbag")
    airbag_min = d.get("airbag_first_min")
    if d.get("airbag_deployed") is True:
        minute_str = f" at minute {airbag_min:.2f}" if airbag_min is not None else ""
        _body(f"This graph shows whether the car's airbag deployed or not. Based on the last 30 "
              f"seconds of data before the crash, the Airbag signal is visible{minute_str}.")
    elif d.get("airbag_deployed") is False:
        _body("This graph shows whether the car's airbag deployed or not. Based on the last 30 "
              "seconds of data before the crash, the Airbag signal is not visible.")
    else:
        _note("Airbag file not uploaded — status unknown.")

    _sub("Is Crash")
    _note("1 = Crash did occur, 0 = Crash did not occur")
    embed("is_crash")
    crash_min = d.get("crash_first_min")
    if d.get("is_crash_visible") is True:
        minute_str = f" at minute {crash_min:.2f}" if crash_min is not None else ""
        _body(f"This graph shows whether the vehicle was involved in a crash or not. Based on the "
              f"last 30 seconds of data before the crash, the crash event signal is visible{minute_str}.")
    else:
        _body("This graph shows whether the vehicle was involved in a crash or not. Based on the "
              "last 30 seconds of data before the crash, the crash event signal is not visible in "
              "the CDC window.")

    # ── SWA Calculation ──
    alc_states = d.get("alc_states_found") or []
    if alc_states:
        _sub("SWA Classification Calculation")
        _body("This event is further analysed to determine ALC / SWA / eSWA classification.")
        ts145  = f"{d['state_145_trelms']:.0f}"    if d.get("state_145_trelms") else "—"
        ts146  = f"{d['state_146_trelms']:.0f}"    if d.get("state_146_trelms") else "—"
        min145 = f"{d['state_145_min']:.2f} min"   if d.get("state_145_min") is not None else "—"
        min146 = f"{d['state_146_min']:.2f} min"   if d.get("state_146_min") is not None else "—"
        dur    = (f"{d['duration_s']:.3f}s ({d['duration_ms']:.0f}ms)"
                  if d.get("duration_s") is not None else "—")
        cls    = d.get("classification", "N/A")
        _signal_table(
            ["State", "Timestamp (trelms)", "Time (min)", "Time Difference", "Classification"],
            [
                ("145 (Initiated)", ts145, min145, "—", "—"),
                ("146 (Executed)",  ts146, min146, dur, cls),
            ],
        )
        if d.get("duration_s") is not None:
            if cls == "SWA":
                note = (
                    f"Time difference State 145 (min {d['state_145_min']:.2f}) → "
                    f"State 146 (min {d['state_146_min']:.2f}) is <b>{d['duration_s']:.3f}s</b> "
                    f"({d['duration_ms']:.0f}ms) — greater than 1s → classified as <b>SWA</b>."
                )
            elif cls == "eSWA":
                note = (
                    f"Time difference is <b>{d['duration_s']:.3f}s</b> ({d['duration_ms']:.0f}ms) "
                    f"— less than 1s → classified as <b>eSWA</b>."
                )
            else:
                note = f"Indicator inactive at State 145 → classified as <b>ALC</b>. Duration: {d['duration_s']:.3f}s."
            _body(note)

        ind_ctx = d.get("indicator_context") or []
        if ind_ctx:
            ind_val  = d.get("indicator_at_145")
            ind_int  = int(ind_val) if ind_val is not None else 0
            ind_mean = {
                0: "Inactive — no turn signal → ALC",
                1: "Right indicator active → SWA/eSWA",
                8: "Left indicator active → SWA/eSWA",
            }.get(ind_int, f"Value {ind_int}")
            def _ops_int_of(row):
                v = row.get("opstalk")
                return int(v) if (v is not None and v == v) else 0

            idx_145 = next((i for i, row in enumerate(ind_ctx) if int(row["qualifier_state"]) == 145), None)
            opstalk_before = opstalk_after = None
            if idx_145 is not None:
                for i in range(idx_145 - 1, -1, -1):
                    if _ops_int_of(ind_ctx[i]) != 0:
                        opstalk_before = ind_ctx[i]
                        break
                for i in range(idx_145 + 1, len(ind_ctx)):
                    if _ops_int_of(ind_ctx[i]) != 0:
                        opstalk_after = ind_ctx[i]
                        break

            if opstalk_before is not None:
                ob = _ops_int_of(opstalk_before)
                opstalk_line = (f"opStalksUpDown signal detected before State 145, at trelms "
                                f"{int(opstalk_before['trelms'])}: ({ob}) {OPSTALK_NAMES.get(ob, f'Value {ob}')}.")
            elif opstalk_after is not None:
                oa = _ops_int_of(opstalk_after)
                opstalk_line = (f"opStalksUpDown signal detected after State 145, at trelms "
                                f"{int(opstalk_after['trelms'])}: ({oa}) {OPSTALK_NAMES.get(oa, f'Value {oa}')}.")
            else:
                opstalk_line = "No opStalksUpDown signal detected before or after State 145 in the surrounding window."

            _sub("Indicator Direction Evidence")
            _body(
                f"requestIndicatorDirection at State 145: ({ind_int}) {ind_mean}.<br/>"
                f"{opstalk_line}<br/>"
                f"Readings surrounding the lane change initiation:"
            )

            ind_rows = []
            opstalk_row_idxs = set()
            for i, row in enumerate(ind_ctx):
                ts    = int(row["trelms"])
                state = int(row["qualifier_state"])

                ind   = int(row["indicator"]) if row.get("indicator") is not None else 0
                ind_n = INDICATOR_NAMES.get(ind, f"Value {ind}")

                ops   = _ops_int_of(row)
                ops_n = OPSTALK_NAMES.get(ops, f"Value {ops}")

                notes = []
                if state == 145:
                    notes.append("State 145 — classification check")
                if ops != 0:
                    notes.append("opStalksUpDown signal")
                    opstalk_row_idxs.add(i)
                ind_rows.append((
                    str(ts),
                    f"{state} ({SWA_SHORT.get(state, str(state))})",
                    f"({ind}) {ind_n}",
                    f"({ops}) {ops_n}",
                    " / ".join(notes),
                ))
            _signal_table(
                ["Timestamp (trelms)", "SWA State", "Indicator / Meaning", "Opstalk Stalk / Meaning", "Note"],
                ind_rows,
                highlight_rows=opstalk_row_idxs,
            )
    else:
        _sub("SWA Calculation")
        _body("No ALC lane change states (145/146/147/148) detected in the 30-second window. "
              "SWA/eSWA/ALC calculation does not apply.")

    # ── Summary ──
    _section("03 &nbsp;&nbsp; Summary of Analysis")

    if d.get("cdc_utc_time", "N/A") != "N/A" or d.get("ecall_utc_time", "N/A") != "N/A":
        _sub("E-Call vs. CDC Time Alignment (UTC)")
        align_rows = []
        if d.get("safer_email_time", "N/A") != "N/A":
            align_rows.append(("E-Call",                    d["safer_email_time"]))
        if d.get("cdc_utc_time", "N/A") != "N/A":
            align_rows.append(("CDC Based on UTC Time",     d["cdc_utc_time"]))
        if d.get("ecall_utc_time", "N/A") != "N/A":
            align_rows.append(("E-Call Based on UTC Time",  d["ecall_utc_time"]))
        if d.get("utc_gap_seconds") is not None:
            align_rows.append(("Gap",                       _fmt_gap(d["utc_gap_seconds"])))
        _info_table(align_rows)

    # ── Summary Bullets Generation ──
    if is_manual_indicator_only_not_relevant(d):
        bullets = build_team_style_summary_bullets(d)
    else:
        bullets = []
        if sdm:
            bullets.append(f"CDC Data is available for this vehicle, spanning {sdm:.2f} minutes.")

        # Format session/time window description matching team style
        hoo_desc = (
            f"active from minute {d['hoo_start_min']:.2f} to minute {d['hoo_end_min']:.2f}"
            if (d.get("hoo_active") and d.get("hoo_start_min") is not None)
            else "is not active within last 30 seconds of data"
        )

        if alc_states or d.get("duration_s") is not None:
            dur_str = f"{d.get('duration_s'):.3f}s" if d.get('duration_s') is not None else 'duration_s'
            bullets.append(
                f"From {sdm:.2f} minutes available data, HOO function {hoo_desc}, "
                f"however, Lane change was initiated and completed within the window. "
                f"Difference of time between function initiated and executed is {dur_str} "
                f"which could be categorized as ALC."
            )
        else:
            bullets.append(f"HOO function {hoo_desc} within last 30 seconds of data.")

        airbag_min = d.get("airbag_first_min")
        crash_min  = d.get("crash_first_min")
        if d.get("airbag_deployed") or d.get("is_crash_visible"):
            bullets.append("Airbag signal and/or crash event signal are visible in the data window.")
        else:
            bullets.append("For the last 30 seconds before the crash, the Airbag signal and crash event signal are not visible.")

        # Final conclusion bullet matching client agreement
        if d.get("is_relevant"):
            bullets.append("Since we could observe lane change performed for the last 30 second, therefore the event is concluded as Reporting Relevant.")
        else:
            bullets.append("Since HOO functions were not active and lane change criteria were not met, this event is considered not relevant for reporting.")

    st.markdown(
        "".join(
            f'<div class="rpt-body" style="padding-left:14px;">• {b}</div>'
            for b in bullets
        ),
        unsafe_allow_html=True,
    )

    spacer(8)
    _verdict(d.get("is_relevant", False))

    for w in d.get("warnings") or []:
        st.warning(w)
    for e in d.get("errors") or []:
        st.error(e)

    st.caption(
        f"Automated L2 Event Validation and Reporting System · "
        f"Report generated: {d.get('analysis_date', '')} · For regulatory compliance use only."
    )


def render():
    """Entry point when opened as a standalone page."""
    page_header("Report View", "Full L2 Crash Analysis Report")

    records = []
    try:
        from database import get_all_events
        records = get_all_events()
    except Exception:
        pass

    if not records:
        st.info("No saved records. Run an analysis and save it to the database first.")
        return

    options = {
        f"#{r['id']} — {r['event_id'] or r['van_number'] or 'Unlabelled'} "
        f"({r['date_time']})": r
        for r in records
    }
    panel_note("Pick a saved event below to view its full validation report.")
    chosen_label = st.selectbox("Select event", list(options.keys()),
                                label_visibility="collapsed")
    rec = options[chosen_label]

    if not rec.get("result_json"):
        st.info("No saved system result for this record.")
        return

    import json
    try:
        d = json.loads(rec["result_json"])
    except (TypeError, ValueError):
        st.error("Saved result could not be read.")
        return

    render_report(d)