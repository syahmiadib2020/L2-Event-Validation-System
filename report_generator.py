import math
"""
PDF Report Generator — OneNote Format
"""

import io
import re
from dataclasses import asdict
from datetime import timedelta
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
from reportlab.lib.enums import TA_CENTER
from reportlab.graphics.shapes import Drawing, Line, String, Rect, Polygon

from time_utils import format_dt, format_local
from engine import STALK_CODE_NAMES, is_manual_indicator_only_not_relevant, build_team_style_summary_bullets

NAVY  = colors.HexColor("#0D1B2A")
TEAL  = colors.HexColor("#1B7F79")
ORANGE= colors.HexColor("#E8630A")
MID   = colors.HexColor("#C8D6E5")
WHITE = colors.white
GREY  = colors.HexColor("#555555")
LGREY = colors.HexColor("#EEEEEE")
BLACK     = colors.black
TL_BLUE   = colors.HexColor("#0043CE")   # axis & connector arrows on the time-range visual
TL_GREY   = colors.HexColor("#9A9A9A")   # gap indicator on the time-range visual

def _styles():
    base = getSampleStyleSheet()
    return {
        "page_title":   ParagraphStyle("page_title",   parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11, textColor=WHITE),
        "page_sub":     ParagraphStyle("page_sub",     parent=base["Normal"], fontName="Helvetica",      fontSize=8,  textColor=MID),
        "sub_header":   ParagraphStyle("sub_header",   parent=base["Normal"], fontName="Helvetica-Bold", fontSize=10, textColor=NAVY, spaceBefore=10, spaceAfter=3),
        "body":         ParagraphStyle("body",         parent=base["Normal"], fontName="Helvetica",      fontSize=9,  textColor=NAVY, leading=14, spaceAfter=3),
        "note":         ParagraphStyle("note",         parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=8.5, textColor=GREY, leading=13),
        "bold_body":    ParagraphStyle("bold_body",    parent=base["Normal"], fontName="Helvetica-Bold", fontSize=9,  textColor=NAVY, leading=14),
        "label":        ParagraphStyle("label",        parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8,  textColor=GREY),
        "bullet":       ParagraphStyle("bullet",       parent=base["Normal"], fontName="Helvetica",      fontSize=9,  textColor=NAVY, leading=14, leftIndent=12, spaceAfter=4),
        "footer":       ParagraphStyle("footer",       parent=base["Normal"], fontName="Helvetica",      fontSize=7,  textColor=GREY, alignment=TA_CENTER),
    }

def _section_bar(text, st, W):
    tbl = Table([[Paragraph(text, st["page_title"])]], colWidths=[W])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,-1),NAVY),
        ("LEFTPADDING",(0,0),(-1,-1),10),("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7),
    ]))
    return tbl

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
        f'<font face="Helvetica-Bold" size="8" color="#5F7182">VIN</font> '
        f'<font face="Courier" size="9">{vin}</font><br/>'
        f'<font face="Helvetica-Bold" size="8" color="#5F7182">VAN</font> '
        f'<font face="Courier" size="7.5">{van_chunked}</font>'
    )

def _info_table(rows, W):
    st = _styles()
    data = [[Paragraph(k, st["label"]), Paragraph(str(v), st["body"])] for k,v in rows]
    tbl = Table(data, colWidths=[W*0.35, W*0.65])
    tbl.setStyle(TableStyle([
        ("ROWBACKGROUNDS",(0,0),(-1,-1),[WHITE, LGREY]),
        ("GRID",(0,0),(-1,-1),0.3,MID),
        ("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),8),
        ("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4),
        ("VALIGN",(0,0),(-1,-1),"TOP"),
    ]))
    return tbl

def _signal_table(rows, W):
    st = _styles()
    header = [Paragraph(h, st["label"]) for h in ["Signal", "Value / State", "Description"]]
    data = [header] + [[Paragraph(a, st["body"]), Paragraph(b, st["bold_body"]), Paragraph(c, st["body"])] for a,b,c in rows]
    tbl = Table(data, colWidths=[W*0.30, W*0.28, W*0.42])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),TEAL),("TEXTCOLOR",(0,0),(-1,0),WHITE),
        ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("FONTSIZE",(0,0),(-1,0),8),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[WHITE,LGREY]),
        ("GRID",(0,0),(-1,-1),0.3,MID),
        ("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),8),
        ("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4),
        ("VALIGN",(0,0),(-1,-1),"TOP"),
    ]))
    return tbl

def _swa_calc_table(result, W):
    st = _styles()
    header = [Paragraph(h, st["label"]) for h in
              ["State", "Timestamp (trelms)", "Time (min)", "Time Difference", "Classification"]]
    ts145  = f"{result.state_145_trelms:.0f}" if result.state_145_trelms else "-"
    ts146  = f"{result.state_146_trelms:.0f}" if result.state_146_trelms else "-"
    min145 = f"{result.state_145_min:.2f} min" if result.state_145_min is not None else "-"
    min146 = f"{result.state_146_min:.2f} min" if result.state_146_min is not None else "-"
    dur    = f"{result.duration_s:.3f}s ({result.duration_ms:.0f}ms)" if result.duration_s is not None else "-"
    cls    = result.classification

    data = [
        header,
        [Paragraph("145 (Initiated)", st["body"]), Paragraph(ts145, st["body"]),
         Paragraph(min145, st["body"]), Paragraph("-", st["body"]), Paragraph("-", st["body"])],
        [Paragraph("146 (Executed)",  st["body"]), Paragraph(ts146, st["body"]),
         Paragraph(min146, st["body"]), Paragraph(dur, st["bold_body"]), Paragraph(cls, st["bold_body"])],
    ]
    tbl = Table(data, colWidths=[W*0.20, W*0.22, W*0.18, W*0.25, W*0.15])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),TEAL),("TEXTCOLOR",(0,0),(-1,0),WHITE),
        ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("FONTSIZE",(0,0),(-1,0),8),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[WHITE,LGREY]),
        ("GRID",(0,0),(-1,-1),0.3,MID),
        ("LEFTPADDING",(0,0),(-1,-1),8),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
    ]))
    return tbl

def _verdict_table(result, W):
    if result.is_relevant:
        text, bg, fg = "CONCLUSION: REPORTING RELEVANT", colors.HexColor("#EAF7ED"), colors.HexColor("#1E8449")
    else:
        text, bg, fg = "CONCLUSION: NOT REPORTING RELEVANT", colors.HexColor("#FDEDEC"), colors.HexColor("#C0392B")
    vstyle = ParagraphStyle("vs", fontName="Helvetica-Bold", fontSize=12, textColor=fg, alignment=TA_CENTER)
    tbl = Table([[Paragraph(text, vstyle)]], colWidths=[W])
    tbl.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,-1),bg),("BOX",(0,0),(-1,-1),1.5,fg),
        ("TOPPADDING",(0,0),(-1,-1),10),("BOTTOMPADDING",(0,0),(-1,-1),10),
    ]))
    return tbl


def _fmt_gap(seconds):
    if seconds < 60:
        return f"{seconds:.0f} second(s)"
    m, s = int(seconds // 60), int(seconds % 60)
    return f"{m} min {s} sec"


def _fmt_gap_label(seconds):
    """Gap label for the timeline visual, e.g. '9 seconds' / '2 min 5 sec'."""
    if seconds < 60:
        n = int(round(seconds))
        return f"{n} second" if n == 1 else f"{n} seconds"
    m, s = int(seconds // 60), int(seconds % 60)
    return f"{m} min {s} sec"


def _time_range_visual(result, W):
    """Schematic timeline matching the reference diagram: the E-Call (local
    time received) box sits at the top, with the CDC UTC time and E-Call UTC time
    plotted on a blue time axis and connected by vertical arrows, the gap between
    them labelled by a grey dashed double-arrow. Not drawn to scale — the gap is a
    fixed schematic distance whose magnitude is given by the label."""
    t_cdc, t_ecall = result.cdc_utc_dt, result.ecall_utc_dt
    if t_cdc is None or t_ecall is None:
        return None

    # Axis spans the clock hour(s) containing both points.
    axis_start = min(t_cdc, t_ecall).replace(minute=0, second=0, microsecond=0)
    axis_end = axis_start + timedelta(hours=1)
    while max(t_cdc, t_ecall) >= axis_end:
        axis_end += timedelta(hours=1)

    BOX_W, BOX_H = 5.9 * cm, 1.25 * cm
    TOP_BOX_W = 6.5 * cm
    ARROW_UP = 1.0 * cm         # axis -> CDC box (leaves room for the gap indicator)
    ARROW_DOWN = 0.9 * cm       # axis -> E-Call UTC box
    EDGE_MARGIN = 0.3 * cm
    ROW_GAP = 0.7 * cm          # clearance between CDC box and the E-Call (local) box above it
    GAP_X = 3.4 * cm            # fixed horizontal separation between the two arrows
    HEAD_W, HEAD_H = 0.17 * cm, 0.3 * cm

    label_y = 0.15 * cm
    ec_cy = label_y + 0.85 * cm + BOX_H / 2
    axis_y = ec_cy + BOX_H / 2 + ARROW_DOWN
    cdc_cy = axis_y + ARROW_UP + BOX_H / 2
    top_cy = cdc_cy + BOX_H / 2 + ROW_GAP + BOX_H / 2
    H = top_cy + BOX_H / 2 + 0.2 * cm

    axis_x0, axis_x1 = 1.6 * cm, W - 1.6 * cm

    # Earlier time on the left, later on the right (schematic — fixed gap).
    center = W / 2
    left_x, right_x = center - GAP_X / 2, center + GAP_X / 2
    if t_cdc <= t_ecall:
        x_cdc, x_ecall = left_x, right_x
    else:
        x_cdc, x_ecall = right_x, left_x

    d = Drawing(W, H)

    # ── Blue time axis ──
    d.add(Line(axis_x0, axis_y, axis_x1, axis_y, strokeColor=TL_BLUE, strokeWidth=3.2))
    for x in (axis_x0, axis_x1):
        d.add(Line(x, axis_y - 0.22 * cm, x, axis_y + 0.22 * cm, strokeColor=TL_BLUE, strokeWidth=3.2))
    d.add(String(axis_x0, label_y, axis_start.strftime("%I:%M:%S %p"),
                 fontName="Helvetica-Bold", fontSize=10, fillColor=TL_BLUE, textAnchor="start"))
    d.add(String(axis_x1, label_y, axis_end.strftime("%I:%M:%S %p"),
                 fontName="Helvetica-Bold", fontSize=10, fillColor=TL_BLUE, textAnchor="end"))

    def box(cx, cy, w, h, title, value):
        cx = min(max(cx, w / 2 + EDGE_MARGIN), W - w / 2 - EDGE_MARGIN)
        d.add(Rect(cx - w / 2, cy - h / 2, w, h, fillColor=WHITE, strokeColor=BLACK, strokeWidth=1.3))
        d.add(String(cx, cy + 3, title, fontName="Helvetica-Bold", fontSize=10, fillColor=BLACK, textAnchor="middle"))
        d.add(String(cx, cy - 11, value, fontName="Helvetica", fontSize=9.3, fillColor=BLACK, textAnchor="middle"))

    def varrow(x, y_from, y_to):
        """Vertical blue arrow from the axis to a box, head pointing into the box."""
        up = y_to > y_from
        base = y_to - HEAD_H if up else y_to + HEAD_H
        d.add(Line(x, y_from, x, base, strokeColor=TL_BLUE, strokeWidth=3.2))
        d.add(Polygon(points=[x - HEAD_W, base, x + HEAD_W, base, x, y_to],
                       fillColor=TL_BLUE, strokeColor=TL_BLUE))

    # CDC Based on UTC Time — above axis, arrow points up into it
    varrow(x_cdc, axis_y, cdc_cy - BOX_H / 2)
    box(x_cdc, cdc_cy, BOX_W, BOX_H, "CDC Based on UTC Time", format_dt(t_cdc))

    # E-Call Based on UTC Time — below axis, arrow points down into it
    varrow(x_ecall, axis_y, ec_cy + BOX_H / 2)
    box(x_ecall, ec_cy, BOX_W, BOX_H, "E-Call Based on UTC Time", format_dt(t_ecall))

    # E-Call (local time received) — top, unconnected reference box
    box(W / 2, top_cy, TOP_BOX_W, BOX_H, "E-Call", format_local(result.ecall_local_dt, result.ecall_tz))

    # Grey dashed double-arrow between the two arrows, with the gap label above it
    gap_y = axis_y + ARROW_UP * 0.5
    lo, hi = sorted([x_cdc, x_ecall])
    if result.utc_gap_seconds is not None:
        d.add(String((lo + hi) / 2, gap_y + 0.15 * cm, _fmt_gap_label(result.utc_gap_seconds),
                     fontName="Helvetica", fontSize=9.5, fillColor=TL_GREY, textAnchor="middle"))
    d.add(Line(lo, gap_y, hi, gap_y, strokeColor=TL_GREY, strokeWidth=1.1, strokeDashArray=[4, 3]))
    for x, sign in ((lo, 1), (hi, -1)):
        d.add(Polygon(points=[x, gap_y, x + sign * 0.13 * cm, gap_y + 0.08 * cm, x + sign * 0.13 * cm, gap_y - 0.08 * cm],
                       fillColor=TL_GREY, strokeColor=TL_GREY))

    return d


def _find_nearest_opstalk_event(indicator_context):
    """Find the nearest non-zero opStalksUpDown reading before and after State 145."""
    rows = indicator_context or []
    idx_145 = None
    for i, row in enumerate(rows):
        if int(row["qualifier_state"]) == 145:
            idx_145 = i
            break

    def _ops_int(row):
        v = row.get("opstalk")
        return int(v) if (v is not None and v == v) else 0

    before = None
    after = None
    if idx_145 is not None:
        for i in range(idx_145 - 1, -1, -1):
            if _ops_int(rows[i]) != 0:
                before = rows[i]
                break
        for i in range(idx_145 + 1, len(rows)):
            if _ops_int(rows[i]) != 0:
                after = rows[i]
                break
    return before, after


def _indicator_evidence_table(result, W):
    """Table showing indicator and opstalk readings around State 145 as evidence."""
    st = _styles()
    INDICATOR_NAMES = {0: "Inactive (no turn signal)", 1: "Right indicator", 8: "Left indicator"}
    OPSTALK_NAMES = STALK_CODE_NAMES
    SWA_SHORT = {16:"Ready", 145:"Initiated", 146:"Executed",
                 147:"Completed", 148:"Aborted", 224:"Not Available"}

    header = [Paragraph(h, st["label"]) for h in
              ["Timestamp (trelms)", "SWA State", "Indicator / Meaning", "Opstalk Stalk / Meaning", "Note"]]
    rows = [header]
    highlight_rows = []
    opstalk_highlight_rows = []

    for i, row in enumerate(result.indicator_context, 1):
        ts       = int(row["trelms"])
        state    = int(row["qualifier_state"])
        ind_int  = int(row["indicator"]) if (row.get("indicator") is not None and row["indicator"] == row["indicator"]) else 0
        ind_name = INDICATOR_NAMES.get(ind_int, f"Value {ind_int}")

        ops_int  = int(row["opstalk"]) if (row.get("opstalk") is not None and row["opstalk"] == row["opstalk"]) else 0
        ops_name = OPSTALK_NAMES.get(ops_int, f"Value {ops_int}")

        is_145   = (state == 145)
        notes    = []
        if is_145:
            notes.append("State 145 — classification check")
            highlight_rows.append(i)
        if ops_int != 0:
            notes.append("opStalksUpDown signal")
            opstalk_highlight_rows.append(i)
        note = " / ".join(notes)
        s = st["bold_body"] if is_145 else st["body"]
        rows.append([
            Paragraph(str(ts), s),
            Paragraph(f"{state} ({SWA_SHORT.get(state, str(state))})", s),
            Paragraph(f"({ind_int}) {ind_name}", s),
            Paragraph(f"({ops_int}) {ops_name}", s),
            Paragraph(note, st["note"]),
        ])

    tbl = Table(rows, colWidths=[W*0.18, W*0.20, W*0.24, W*0.24, W*0.14])
    style = [
        ("BACKGROUND",(0,0),(-1,0),TEAL),("TEXTCOLOR",(0,0),(-1,0),WHITE),
        ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"),("FONTSIZE",(0,0),(-1,0),8),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[WHITE,colors.HexColor("#EEEEEE")]),
        ("GRID",(0,0),(-1,-1),0.3,MID),
        ("LEFTPADDING",(0,0),(-1,-1),5),("RIGHTPADDING",(0,0),(-1,-1),5),
        ("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4),
        ("VALIGN",(0,0),(-1,-1),"TOP"),
    ]
    for r_idx in opstalk_highlight_rows:
        style.append(("BACKGROUND",(0,r_idx),(-1,r_idx),colors.HexColor("#FFE4B5")))
    for r_idx in highlight_rows:
        style.append(("BACKGROUND",(0,r_idx),(-1,r_idx),colors.HexColor("#FFF8DC")))
    tbl.setStyle(TableStyle(style))
    return tbl


def generate_pdf_report(result, buffer=None):
    if buffer is None:
        buffer = io.BytesIO()

    doc = SimpleDocTemplate(buffer, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm,
        title=f"L2 Event Analysis - {result.event_id}")

    st = _styles()
    W  = A4[0] - 4*cm
    story = []

    # Header
    hdr = Table([[
        Paragraph("K2 Crash Analysis Report", st["page_title"]),
        Paragraph(f"Generated: {result.analysis_date}", st["page_sub"]),
    ]], colWidths=[W*0.6, W*0.4])
    hdr.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,-1),NAVY),
        ("LEFTPADDING",(0,0),(-1,-1),12),("RIGHTPADDING",(0,0),(-1,-1),12),
        ("TOPPADDING",(0,0),(-1,-1),10),("BOTTOMPADDING",(0,0),(-1,-1),10),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
    ]))
    story.append(hdr)
    story.append(Spacer(1, 0.5*cm))

    # ════════════════════════
    # 01 Event Information
    # ════════════════════════
    story.append(_section_bar("01  Event Information", st, W))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph("Email Safer Service:", st["sub_header"]))
    story.append(Paragraph("Received event notification for vehicle equipped with HOO function.", st["body"]))
    story.append(Spacer(1, 0.15*cm))

    ev_rows = [("Event ID", result.event_id), ("Vehicle VAN Number", _format_van_display(result.vehicle_van))]
    if result.session_id != "N/A":
        ev_rows.append(("Session ID", result.session_id))
    if result.safer_email_time != "N/A":
        ev_rows.append(("E-Call (Safer Email Time)", result.safer_email_time))
    if result.dashboard_timestamp != "N/A":
        ev_rows.append(("Dashboard Timestamp", result.dashboard_timestamp))
    if result.cdc_utc_time != "N/A":
        ev_rows.append(("CDC Time (UTC)", result.cdc_utc_time))
    if result.ecall_utc_time != "N/A":
        ev_rows.append(("E-Call Time (UTC)", result.ecall_utc_time))
    if result.utc_gap_seconds is not None:
        ev_rows.append(("UTC Time Gap", _fmt_gap(result.utc_gap_seconds)))
    ev_rows += [
        ("Analysis Date",    result.analysis_date),
        ("CDC Data",         "Available"),
        ("Session Duration", f"{result.session_duration_min:.2f} min ({result.session_duration_ms:.0f}ms)" if result.session_duration_min else "N/A"),
        ("Session Window",   "30 seconds pre-crash"),
    ]
    if result.crash_minute is not None:
        anchor_label = {
            "is_crash": "Is Crash signal",
            "airbag": "Airbag Deploy signal",
            "session_end": "Session end (no crash signal)",
        }.get(result.crash_anchor_source, result.crash_anchor_source)
        ev_rows.append(("30s Window Anchored To", anchor_label))
        ev_rows.append(("Crash/Anchor at Minute", f"{result.crash_minute:.2f} min"))
    story.append(_info_table(ev_rows, W))
    story.append(Spacer(1, 0.4*cm))

    # ════════════════════════
    # 02 K2 Crash Analysis Dashboard
    # ════════════════════════
    story.append(_section_bar("02  K2 Crash Analysis Dashboard", st, W))
    story.append(Spacer(1, 0.2*cm))

    # Any Signal
    story.append(Paragraph("Any Signal Graph", st["sub_header"]))
    story.append(Paragraph("1 = Any Signal", st["note"]))
    story.append(Paragraph(
        "0 = no signal, 1 = any signal (is_hoo_active, is_airbag_deployed, is_crash, "
        "swa_initiated, is_hands_on, is_request_indicator, is_driver_attentiveness)", st["note"]))
    story.append(Paragraph(
        "From the graph above, the signals show a value equal to 1, which is considered "
        "\"True\" — meaning there is data present that is not equal to null.", st["body"]))
    story.append(Spacer(1, 0.3*cm))

    # HOO Active
    story.append(Paragraph('HOO Active based on "Active Control Nominal State"', st["sub_header"]))
    if result.hoo_active and result.hoo_start_min is not None:
        story.append(Paragraph(
            f"For the last 30 seconds before the crash, the graph shows a value of 1, indicating "
            f"that activeControlNominalState is not in Idle State. HOO was active from minute "
            f"{result.hoo_start_min:.2f} to minute {result.hoo_end_min:.2f} "
            f"(trelms {result.hoo_start_trelms:.0f} to {result.hoo_end_trelms:.0f}).", st["body"]))
    else:
        story.append(Paragraph(
            "For the last 30 seconds before the crash, the graph shows a value of 0, indicating "
            "that activeControlNominalState is in Idle State. HOO was not active.", st["body"]))
    story.append(Spacer(1, 0.3*cm))

    # HOO Lane Change
    story.append(Paragraph('HOO Lane Change based on "Active Control Nominal State"', st["sub_header"]))
    story.append(Paragraph("0 = No Lane Change Occur", st["note"]))
    story.append(Paragraph(
        "For the last 30 seconds before the crash, the graph shows a value of 1, which indicates "
        "that a lane change occurred."
        if result.alc_active else
        "For the last 30 seconds before the crash, the graph shows a value of 0, which indicates "
        "that no lane change occurred.",
        st["body"]))
    story.append(Paragraph(
        "Note: this graph gives a value of 1 when a lane change occurs.", st["note"]))
    story.append(Spacer(1, 0.3*cm))

    # ACNS & Warning State & HOO130
    story.append(Paragraph("Active Control Nominal State & Warning State & HOO130 State", st["sub_header"]))
    story.append(Paragraph("For the last 30 seconds before the crash:", st["body"]))
    acns_display = f"({int(result.acns_value)}) {result.acns_name}" if (result.acns_value is not None and not (isinstance(result.acns_value, float) and math.isnan(result.acns_value))) else "N/A"
    ws_display   = f"({int(result.warning_state_value)}) {result.warning_state_name}" if (result.warning_state_value is not None and not (isinstance(result.warning_state_value, float) and math.isnan(result.warning_state_value))) else "N/A"
    hoo_display  = f"(1) HOOActive" if result.hoo_active else f"(0) HOONoActive"
    story.append(_signal_table([
        ("(Blue) Active Control Nominal State", acns_display,
         f"Active control nominal state has a value of {acns_display}."),
        ("(Purple) Warning State", ws_display,
         f"Warning state has a value of {ws_display}."),
        ("(Green) Is_Hoo_Active", hoo_display,
         "HOO is active." if result.hoo_active else "HOO is not active."),
    ], W))
    story.append(Paragraph(
        "Additional Note: HOO Active = 1 if ActiveControlNominalState is in => HooLaneChange (1), "
        "Hoo (4), HooFollowLaneWithObject (5), HooFollowObject (6), HooFollowLane (9).", st["note"]))
    story.append(Spacer(1, 0.3*cm))


    # SWA
    story.append(Paragraph("SWA", st["sub_header"]))
    story.append(Paragraph("For the last 30 seconds before the crash:", st["body"]))

    swa_rows = []
    if result.swa_all_states_found:
        from engine import SWA_STATE_NAMES
        for s in sorted(result.swa_all_states_found):
            name = SWA_STATE_NAMES.get(s, str(s))
            ts_list = result.swa_all_state_timestamps.get(s, [])
            ts_str  = f"trelms: {', '.join(str(int(t)) for t in ts_list[:3])}"
            is_alc  = s in (145, 146, 147, 148)
            tag     = " [ALC]" if is_alc else ""
            swa_rows.append(("qualifierFunctionSWA", f"({s}) {name}{tag}", ts_str))
        primary_s = sorted(result.swa_all_states_found)[0]
        story.append(Paragraph(
            f"qualifierFunctionSWA has a value of ({primary_s}) "
            f"{SWA_STATE_NAMES.get(primary_s, str(primary_s))}.", st["body"]))
    else:
        swa_rows.append(("qualifierFunctionSWA", "Not detected", "No SWA states found in window"))
        story.append(Paragraph("qualifierFunctionSWA was not detected in the 30-second window.", st["body"]))
    story.append(_signal_table(swa_rows, W))
    story.append(Spacer(1, 0.3*cm))

    # Airbag
    story.append(Paragraph("Airbag Deploy Status", st["sub_header"]))
    story.append(Paragraph("1 = Airbag is deployed, 0 = Airbag is not deployed", st["note"]))
    if result.airbag_deployed is True:
        minute_str = f" at minute {result.airbag_first_min:.2f}" if result.airbag_first_min is not None else ""
        story.append(Paragraph(
            f"This graph shows whether the car's airbag deployed or not. Based on the last 30 seconds "
            f"of data before the crash, the Airbag signal is visible{minute_str}.", st["body"]))
    elif result.airbag_deployed is False:
        story.append(Paragraph(
            f"This graph shows whether the car's airbag deployed or not. Based on the last 30 seconds "
            f"of data before the crash, the Airbag signal is not visible.", st["body"]))
    else:
        story.append(Paragraph("Airbag file not uploaded — status unknown.", st["note"]))
    story.append(Spacer(1, 0.3*cm))

    # Is Crash
    story.append(Paragraph("Is Crash", st["sub_header"]))
    story.append(Paragraph("1 = Crash did occur, 0 = Crash did not occur", st["note"]))
    if result.is_crash_visible is True:
        minute_str = f" at minute {result.crash_first_min:.2f}" if result.crash_first_min is not None else ""
        story.append(Paragraph(
            f"This graph shows whether the vehicle was involved in a crash or not. Based on the last "
            f"30 seconds of data before the crash, the crash event signal is visible{minute_str}.", st["body"]))
    else:
        story.append(Paragraph(
            f"This graph shows whether the vehicle was involved in a crash or not. Based on the last "
            f"30 seconds of data before the crash, the crash event signal is not visible in the CDC window.",
            st["body"]))
    story.append(Spacer(1, 0.4*cm))

    # SWA Calculation — only if ALC states present
    if result.alc_states_found:
        story.append(Paragraph("SWA Calculation", st["sub_header"]))
        story.append(Paragraph(
            "This event is further analysed to determine ALC / SWA / eSWA classification.",
            st["body"]))
        story.append(Spacer(1, 0.15*cm))
        story.append(_swa_calc_table(result, W))
        story.append(Spacer(1, 0.15*cm))

        if result.duration_s is not None:
            if result.classification == "SWA":
                note = (f"The time difference between State 145 (initiated, minute {result.state_145_min:.2f}) "
                        f"and State 146 (executed, minute {result.state_146_min:.2f}) "
                        f"is {result.duration_s:.3f} seconds ({result.duration_ms:.0f}ms). "
                        f"Since time difference is more than 1 second, categorised as SWA.")
            elif result.classification == "eSWA":
                note = (f"The time difference between State 145 (minute {result.state_145_min:.2f}) "
                        f"and State 146 (minute {result.state_146_min:.2f}) "
                        f"is {result.duration_s:.3f} seconds ({result.duration_ms:.0f}ms). "
                        f"Since time difference is less than 1 second, categorised as eSWA.")
            else:
                note = (f"Indicator inactive at State 145 — categorised as ALC. "
                        f"Duration: {result.duration_s:.3f}s.")
            story.append(Paragraph(note, st["body"]))
        # Indicator evidence table
        if result.indicator_context:
            ind_val = result.indicator_at_145
            ind_int = int(ind_val) if ind_val is not None else 0
            ind_meaning = {0:"Inactive — no turn signal → ALC", 1:"Right indicator active → SWA/eSWA",
                           8:"Left indicator active → SWA/eSWA"}.get(ind_int, f"Value {ind_int}")
            
            opstalk_before, opstalk_after = _find_nearest_opstalk_event(result.indicator_context)
            if opstalk_before is not None:
                ob_int = int(opstalk_before["opstalk"])
                opstalk_line = (f"opStalksUpDown signal detected before State 145, at trelms "
                                f"{int(opstalk_before['trelms'])}: ({ob_int}) {STALK_CODE_NAMES.get(ob_int, f'Value {ob_int}')}.")
            elif opstalk_after is not None:
                oa_int = int(opstalk_after["opstalk"])
                opstalk_line = (f"opStalksUpDown signal detected after State 145, at trelms "
                                f"{int(opstalk_after['trelms'])}: ({oa_int}) {STALK_CODE_NAMES.get(oa_int, f'Value {oa_int}')}.")
            else:
                opstalk_line = "No opStalksUpDown signal detected before or after State 145 in the surrounding window."

            story.append(Paragraph("Indicator Direction Evidence", st["sub_header"]))
            story.append(Paragraph(
                f"requestIndicatorDirection value at State 145: ({ind_int}) {ind_meaning}.<br/>"
                f"{opstalk_line}<br/>"
                f"The table below shows the indicator and stalk readings surrounding the lane change initiation.",
                st["body"]))
            story.append(Spacer(1, 0.1*cm))
            story.append(_indicator_evidence_table(result, W))
            story.append(Spacer(1, 0.3*cm))
        story.append(Spacer(1, 0.4*cm))
    else:
        story.append(Paragraph("SWA Calculation", st["sub_header"]))
        story.append(Paragraph(
            "No ALC lane change states (145/146/147/148) detected in the 30-second window. "
            "SWA/eSWA/ALC calculation does not apply for this event.", st["body"]))
        story.append(Spacer(1, 0.4*cm))

    # ════════════════════════
    # Summary Of Analysis
    # ════════════════════════
    story.append(_section_bar("Summary Of Analysis", st, W))
    story.append(Spacer(1, 0.25*cm))

    time_visual = _time_range_visual(result, W)
    if time_visual is not None:
        story.append(Paragraph("E-Call vs. CDC Time Alignment (UTC)", st["sub_header"]))
        story.append(time_visual)
        story.append(Spacer(1, 0.3*cm))

    result_dict = asdict(result)
    if is_manual_indicator_only_not_relevant(result_dict):
        bullets = build_team_style_summary_bullets(result_dict)
    else:
        bullets = [
            f"CDC Data is available for this vehicle, spanning {result.session_duration_min:.2f} minutes."
        ]

        if result.utc_gap_seconds is not None:
            if result.utc_gap_seconds < 60:
                bullets.append(
                    f"There is a slight time difference of {result.utc_gap_seconds:.0f} seconds "
                    f"between the crash timestamp and the CDC data.")
            else:
                gap_min = int(result.utc_gap_seconds // 60)
                gap_sec = int(result.utc_gap_seconds % 60)
                bullets.append(
                    f"There is a time difference of {gap_min} minute(s) {gap_sec} second(s) "
                    f"between the crash timestamp and the CDC data.")

        if result.hoo_active and result.hoo_start_min is not None:
            bullets.append(
                f"For the last 30 seconds before the crash, the HOO function was active from "
                f"minute {result.hoo_start_min:.2f} to minute {result.hoo_end_min:.2f} "
                f"(trelms {result.hoo_start_trelms:.0f} to {result.hoo_end_trelms:.0f}).")
        else:
            bullets.append(
                "For the last 30 seconds before the crash, the HOO and lane change functions were not active.")

        if result.alc_states_found:
            state_word = {145:"initiated",146:"executed",147:"completed",148:"aborted"}
            states_str = ", ".join(state_word.get(s, str(s)) for s in sorted(result.alc_states_found))
            bullets.append(f"A lane change was initiated within the last 30 seconds — states observed: {states_str}.")
            if result.duration_s is not None:
                bullets.append(
                    f"The time difference between State 145 (minute {result.state_145_min:.2f}) "
                    f"and State 146 (minute {result.state_146_min:.2f}) "
                    f"is {result.duration_s:.3f} seconds — classified as {result.classification}.")
        else:
            bullets.append("No lane change was initiated within the last 30 seconds.")

        # Airbag + crash
        if result.airbag_deployed and result.is_crash_visible:
            if result.airbag_first_min is not None and result.crash_first_min is not None \
                    and abs(result.airbag_first_min - result.crash_first_min) < 0.01:
                bullets.append(
                    f"For the last 30 seconds before the crash, the Airbag signal and crash event "
                    f"signal are visible at minute {result.crash_first_min:.2f}.")
            else:
                bullets.append(
                    f"For the last 30 seconds before the crash, the Airbag signal is visible at minute "
                    f"{result.airbag_first_min:.2f}, and the crash event signal is visible at minute "
                    f"{result.crash_first_min:.2f}.")
        elif result.airbag_deployed:
            bullets.append(
                f"For the last 30 seconds before the crash, the Airbag signal is visible at minute "
                f"{result.airbag_first_min:.2f}; the crash event signal is not visible in the data.")
        elif result.is_crash_visible:
            bullets.append(
                f"For the last 30 seconds before the crash, the crash event signal is visible at minute "
                f"{result.crash_first_min:.2f}; the Airbag signal is not visible in the data.")
        else:
            bullets.append(
                "For the last 30 seconds before the crash, the Airbag signal and crash event signal "
                "are not visible in the data.")

        if result.is_relevant:
            if result.hoo_active and result.alc_active:
                reason = "the HOO and lane change functions were both active"
            elif result.hoo_active:
                reason = "the HOO function was active"
            else:
                reason = "a lane change occurred"
            bullets.append(
                f"Since {reason} within 30 seconds prior to the crash, this event is considered "
                f"relevant for reporting.")
        else:
            bullets.append(
                "Since HOO was not active and no lane change occurred within 30 seconds prior to "
                "the crash, this event is considered not relevant for reporting.")

    for b in bullets:
        story.append(Paragraph(f"• {b}", st["bullet"]))

    story.append(Spacer(1, 0.4*cm))
    story.append(_verdict_table(result, W))
    story.append(Spacer(1, 0.4*cm))

    if result.warnings or result.errors:
        story.append(HRFlowable(width=W, thickness=0.5, color=ORANGE))
        story.append(Spacer(1, 0.1*cm))
        for w in result.warnings:
            story.append(Paragraph(f"Note: {w}", st["note"]))
        for e in result.errors:
            story.append(Paragraph(f"Error: {e}", st["note"]))

    story.append(HRFlowable(width=W, thickness=0.5, color=MID))
    story.append(Spacer(1, 0.15*cm))
    story.append(Paragraph(
        f"Automated L2 Event Validation and Reporting System  •  "
        f"Report generated: {result.analysis_date}  •  For regulatory compliance use only.",
        st["footer"]))

    doc.build(story)
    buffer.seek(0)
    return buffer




# ─────────────────────────────────────────────────────────────────
# EXTENDED: generate report with embedded dashboard PDF images
# ─────────────────────────────────────────────────────────────────
def generate_pdf_report_with_dashboard(result, dashboard_data=None, buffer=None):
    """
    Generate PDF report with embedded K2 Dashboard graph screenshots.
    Falls back to standard report if no dashboard data provided.
    """
    if dashboard_data is None or not dashboard_data.images:
        return generate_pdf_report(result, buffer)

    if buffer is None:
        buffer = io.BytesIO()

    from reportlab.platypus import Image as RLImage
    from reportlab.lib.utils import ImageReader

    doc = SimpleDocTemplate(buffer, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm,
        title=f"L2 Event Analysis - {result.event_id}")

    st = _styles()
    W  = A4[0] - 4*cm
    story = []

    # ── Header ──
    hdr = Table([[
        Paragraph("K2 Crash Analysis Report", st["page_title"]),
        Paragraph(f"Generated: {result.analysis_date}", st["page_sub"]),
    ]], colWidths=[W*0.6, W*0.4])
    hdr.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,-1),NAVY),
        ("LEFTPADDING",(0,0),(-1,-1),12),("RIGHTPADDING",(0,0),(-1,-1),12),
        ("TOPPADDING",(0,0),(-1,-1),10),("BOTTOMPADDING",(0,0),(-1,-1),10),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
    ]))
    story.append(hdr)
    story.append(Spacer(1, 0.5*cm))

    # ════════════════════════
    # 01 Event Information
    # ════════════════════════
    story.append(_section_bar("01  Event Information", st, W))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph("Email Safer Service:", st["sub_header"]))
    story.append(Paragraph("Received event notification for vehicle equipped with HOO function.", st["body"]))
    story.append(Spacer(1, 0.15*cm))

    ev_rows = [("Event ID", result.event_id), ("Vehicle VAN Number", _format_van_display(result.vehicle_van))]
    sid = result.session_id if result.session_id != "N/A" else dashboard_data.session_id
    if sid:
        ev_rows.append(("Session ID", sid))
    if dashboard_data.date_range:
        ev_rows.append(("Date Range", dashboard_data.date_range))
    if dashboard_data.time_window:
        ev_rows.append(("Time Window (min)", dashboard_data.time_window))
    if result.safer_email_time != "N/A":
        ev_rows.append(("E-Call (Safer Email Time)", result.safer_email_time))
    if result.cdc_utc_time != "N/A":
        ev_rows.append(("CDC Time (UTC)", result.cdc_utc_time))
    if result.ecall_utc_time != "N/A":
        ev_rows.append(("E-Call Time (UTC)", result.ecall_utc_time))
    if result.utc_gap_seconds is not None:
        ev_rows.append(("UTC Time Gap", _fmt_gap(result.utc_gap_seconds)))
    ev_rows += [
        ("Analysis Date",    result.analysis_date),
        ("CDC Data",         "Available"),
        ("Session Duration", f"{result.session_duration_min:.2f} min" if result.session_duration_min else
                             f"{dashboard_data.session_duration_min:.2f} min" if dashboard_data.session_duration_min else "N/A"),
        ("Session Window",   "30 seconds pre-crash"),
    ]
    if result.crash_minute is not None:
        anchor_label = {
            "is_crash": "Is Crash signal",
            "airbag": "Airbag Deploy signal",
            "session_end": "Session end (no crash signal)",
        }.get(result.crash_anchor_source, result.crash_anchor_source)
        ev_rows.append(("30s Window Anchored To", anchor_label))
        ev_rows.append(("Crash/Anchor at Minute", f"{result.crash_minute:.2f} min"))
    story.append(_info_table(ev_rows, W))
    story.append(Spacer(1, 0.4*cm))

    # ════════════════════════
    # 02 K2 Crash Analysis Dashboard
    # ════════════════════════
    story.append(_section_bar("02  K2 Crash Analysis Dashboard", st, W))
    story.append(Spacer(1, 0.2*cm))

    def _embed_image(key, caption):
        """Embed a dashboard section image with caption."""
        if key not in dashboard_data.images:
            return
        img_bytes = dashboard_data.images[key]
        img_buf   = io.BytesIO(img_bytes)
        # Scale to fit page width
        from PIL import Image as PILImage
        pil = PILImage.open(io.BytesIO(img_bytes))
        orig_w, orig_h = pil.size
        scale    = W / (orig_w / 72 * 72)  # fit width
        img_w    = W
        img_h    = (orig_h / orig_w) * img_w
        # Cap height
        if img_h > 5*cm:
            img_h = 5*cm
            img_w = (orig_w / orig_h) * img_h
        rl_img = RLImage(img_buf, width=img_w, height=img_h)
        story.append(rl_img)
        story.append(Paragraph(caption, st["note"]))
        story.append(Spacer(1, 0.2*cm))

    # Any Signal
    story.append(Paragraph("Any Signal Graph", st["sub_header"]))
    story.append(Paragraph("1 = Any Signal (is_hoo_active, is_airbag_deployed, is_crash, swa_initiated, is_hands_on, is_request_indicator, is_driver_attentiveness)", st["note"]))
    _embed_image("any_signal", "Figure: Any Signal — all values = 1 (data present)")
    story.append(Paragraph(
        "From the graph above, the signals show a value equal to 1, which is considered "
        "\"True\" — meaning there is data present that is not equal to null.", st["body"]))
    story.append(Spacer(1, 0.2*cm))

    # HOO Active
    story.append(Paragraph('HOO Active based on "Active Control Nominal State"', st["sub_header"]))
    _embed_image("hoo_active", "Figure: HOO Active based on ActiveControlNominalState")
    if result.hoo_active and result.hoo_start_min is not None:
        story.append(Paragraph(
            f"For the last 30 seconds before the crash, the graph shows a value of 1, indicating "
            f"that activeControlNominalState is not in Idle State. HOO was active from minute "
            f"{result.hoo_start_min:.2f} to minute {result.hoo_end_min:.2f} "
            f"(trelms {result.hoo_start_trelms:.0f} to {result.hoo_end_trelms:.0f}).", st["body"]))
    else:
        story.append(Paragraph(
            "For the last 30 seconds before the crash, the graph shows a value of 0, indicating "
            "that activeControlNominalState is in Idle State. HOO was not active.", st["body"]))
    story.append(Spacer(1, 0.2*cm))

    # HOO Lane Change
    story.append(Paragraph('HOO Lane Change based on "Active Control Nominal State"', st["sub_header"]))
    story.append(Paragraph("0 = No Lane Change Occur", st["note"]))
    _embed_image("hoo_lane_change", "Figure: HOO Lane Change")
    story.append(Paragraph(
        "For the last 30 seconds before the crash, the graph shows a value of 1, which indicates "
        "that a lane change occurred." if result.alc_active else
        "For the last 30 seconds before the crash, the graph shows a value of 0, which indicates "
        "that no lane change occurred.", st["body"]))
    story.append(Paragraph(
        "Note: this graph gives a value of 1 when a lane change occurs.", st["note"]))
    story.append(Spacer(1, 0.2*cm))

    # ACNS & Warning & HOO130
    story.append(Paragraph("Active Control Nominal State & Warning State & HOO130 State", st["sub_header"]))
    story.append(Paragraph("For the last 30 seconds before the crash:", st["body"]))
    _embed_image("acns_warning_hoo", "Figure: Active Control Nominal State, Warning State and HOO130 State")
    acns_display = f"({int(result.acns_value)}) {result.acns_name}" if (result.acns_value is not None and not (isinstance(result.acns_value, float) and math.isnan(result.acns_value))) else "N/A"
    ws_display   = f"({int(result.warning_state_value)}) {result.warning_state_name}" if (result.warning_state_value is not None and not (isinstance(result.warning_state_value, float) and math.isnan(result.warning_state_value))) else "N/A"
    hoo_display  = "(1) HOOActive" if result.hoo_active else "(0) HOONotActive"
    story.append(_signal_table([
        ("(Blue) Active Control Nominal State", acns_display, f"Active control nominal state has a value of {acns_display}."),
        ("(Purple) Warning State",              ws_display,   f"Warning state has a value of {ws_display}."),
        ("(Green) Is_Hoo_Active",               hoo_display,  "HOO is active." if result.hoo_active else "HOO is not active."),
    ], W))
    story.append(Paragraph(
        "Additional Note: HOO Active = 1 if ActiveControlNominalState is in => HooLaneChange (1), "
        "Hoo (4), HooFollowLaneWithObject (5), HooFollowObject (6), HooFollowLane (9).", st["note"]))
    story.append(Spacer(1, 0.3*cm))


    # SWA
    story.append(Paragraph("SWA", st["sub_header"]))
    story.append(Paragraph("For the last 30 seconds before the crash:", st["body"]))
    _embed_image("swa_initiated", "Figure: SWA Initiated")
    _embed_image("swa_indicator", "Figure: SWA & Indicator Direction & Stalks-Up-Down")
    swa_rows = []
    if result.swa_all_states_found:
        from engine import SWA_STATE_NAMES
        for s in sorted(result.swa_all_states_found):
            name    = SWA_STATE_NAMES.get(s, str(s))
            ts_list = result.swa_all_state_timestamps.get(s, [])
            ts_str  = f"trelms: {', '.join(str(int(t)) for t in ts_list[:3])}"
            tag     = " [ALC]" if s in (145,146,147,148) else ""
            swa_rows.append(("qualifierFunctionSWA", f"({s}) {name}{tag}", f"{ts_str}"))
        primary_s = sorted(result.swa_all_states_found)[0]
        story.append(Paragraph(
            f"qualifierFunctionSWA has a value of ({primary_s}) "
            f"{SWA_STATE_NAMES.get(primary_s, str(primary_s))}.", st["body"]))
    else:
        swa_rows.append(("qualifierFunctionSWA", "Not detected", "No SWA states found"))
        story.append(Paragraph("qualifierFunctionSWA was not detected in the 30-second window.", st["body"]))
    story.append(_signal_table(swa_rows, W))
    story.append(Spacer(1, 0.3*cm))

    # Airbag
    story.append(Paragraph("Airbag Deploy Status", st["sub_header"]))
    story.append(Paragraph("1 = Airbag is deployed, 0 = Airbag is not deployed", st["note"]))
    _embed_image("airbag", "Figure: Airbag Deploy Status")
    if result.airbag_deployed is True:
        minute_str = f" at minute {result.airbag_first_min:.2f}" if result.airbag_first_min is not None else ""
        story.append(Paragraph(
            f"This graph shows whether the car's airbag deployed or not. Based on the last 30 seconds "
            f"of data before the crash, the Airbag signal is visible{minute_str}.", st["body"]))
    else:
        story.append(Paragraph(
            "This graph shows whether the car's airbag deployed or not. Based on the last 30 seconds "
            "of data before the crash, the Airbag signal is not visible.", st["body"]))
    story.append(Spacer(1, 0.2*cm))

    # Is Crash
    story.append(Paragraph("Is Crash", st["sub_header"]))
    story.append(Paragraph("1 = Crash did occur, 0 = Crash did not occur", st["note"]))
    _embed_image("is_crash", "Figure: Is Crash")
    if result.is_crash_visible is True:
        minute_str = f" at minute {result.crash_first_min:.2f}" if result.crash_first_min is not None else ""
        story.append(Paragraph(
            f"This graph shows whether the vehicle was involved in a crash or not. Based on the last "
            f"30 seconds of data before the crash, the crash event signal is visible{minute_str}.", st["body"]))
    else:
        story.append(Paragraph(
            "This graph shows whether the vehicle was involved in a crash or not. Based on the last "
            "30 seconds of data before the crash, the crash event signal is not visible in the CDC window.",
            st["body"]))
    story.append(Spacer(1, 0.4*cm))

    # SWA Calculation
    if result.alc_states_found:
        story.append(Paragraph("SWA Calculation", st["sub_header"]))
        story.append(Paragraph("This event is further analysed to determine ALC / SWA / eSWA classification.", st["body"]))
        story.append(Spacer(1, 0.15*cm))
        story.append(_swa_calc_table(result, W))
        story.append(Spacer(1, 0.15*cm))
        if result.duration_s is not None:
            if result.classification == "SWA":
                note = (f"Time difference between State 145 (minute {result.state_145_min:.2f}) and State 146 (minute {result.state_146_min:.2f}) "
                        f"is {result.duration_s:.3f} seconds ({result.duration_ms:.0f}ms). More than 1 second → SWA.")
            elif result.classification == "eSWA":
                note = (f"Time difference between State 145 (minute {result.state_145_min:.2f}) and State 146 (minute {result.state_146_min:.2f}) "
                        f"is {result.duration_s:.3f} seconds ({result.duration_ms:.0f}ms). Less than 1 second → eSWA.")
            else:
                note = f"Indicator inactive at State 145 → ALC. Duration: {result.duration_s:.3f}s."
            story.append(Paragraph(note, st["body"]))
        # Indicator evidence table
        if result.indicator_context:
            ind_val = result.indicator_at_145
            ind_int = int(ind_val) if ind_val is not None else 0
            ind_meaning = {0:"Inactive — no turn signal → ALC", 1:"Right indicator active → SWA/eSWA",
                           8:"Left indicator active → SWA/eSWA"}.get(ind_int, f"Value {ind_int}")
            
            opstalk_before, opstalk_after = _find_nearest_opstalk_event(result.indicator_context)
            if opstalk_before is not None:
                ob_int = int(opstalk_before["opstalk"])
                opstalk_line = (f"opStalksUpDown signal detected before State 145, at trelms "
                                f"{int(opstalk_before['trelms'])}: ({ob_int}) {STALK_CODE_NAMES.get(ob_int, f'Value {ob_int}')}.")
            elif opstalk_after is not None:
                oa_int = int(opstalk_after["opstalk"])
                opstalk_line = (f"opStalksUpDown signal detected after State 145, at trelms "
                                f"{int(opstalk_after['trelms'])}: ({oa_int}) {STALK_CODE_NAMES.get(oa_int, f'Value {oa_int}')}.")
            else:
                opstalk_line = "No opStalksUpDown signal detected before or after State 145 in the surrounding window."

            story.append(Paragraph("Indicator Direction Evidence", st["sub_header"]))
            story.append(Paragraph(
                f"requestIndicatorDirection value at State 145: ({ind_int}) {ind_meaning}.<br/>"
                f"{opstalk_line}<br/>"
                f"The table below shows the indicator and stalk readings surrounding the lane change initiation.",
                st["body"]))
            story.append(Spacer(1, 0.1*cm))
            story.append(_indicator_evidence_table(result, W))
            story.append(Spacer(1, 0.3*cm))
    else:
        story.append(Paragraph("SWA Calculation", st["sub_header"]))
        story.append(Paragraph("No ALC lane change states (145/146/147/148) detected. SWA calculation does not apply.", st["body"]))
    story.append(Spacer(1, 0.4*cm))

    # ════════════════════════
    # Summary
    # ════════════════════════
    story.append(_section_bar("Summary Of Analysis", st, W))
    story.append(Spacer(1, 0.25*cm))

    time_visual = _time_range_visual(result, W)
    if time_visual is not None:
        story.append(Paragraph("E-Call vs. CDC Time Alignment (UTC)", st["sub_header"]))
        story.append(time_visual)
        story.append(Spacer(1, 0.3*cm))

    result_dict = asdict(result)
    if is_manual_indicator_only_not_relevant(result_dict):
        bullets = build_team_style_summary_bullets(result_dict)
    else:
        bullets = [f"CDC Data is available for this vehicle, spanning {result.session_duration_min:.2f} minutes."]

        if result.utc_gap_seconds is not None:
            if result.utc_gap_seconds < 60:
                bullets.append(
                    f"There is a slight time difference of {result.utc_gap_seconds:.0f} seconds "
                    f"between the crash timestamp and the CDC data.")
            else:
                gap_min = int(result.utc_gap_seconds // 60)
                gap_sec = int(result.utc_gap_seconds % 60)
                bullets.append(
                    f"There is a time difference of {gap_min} minute(s) {gap_sec} second(s) "
                    f"between the crash timestamp and the CDC data.")

        if result.hoo_active and result.hoo_start_min is not None:
            bullets.append(
                f"For the last 30 seconds before the crash, the HOO function was active from "
                f"minute {result.hoo_start_min:.2f} to minute {result.hoo_end_min:.2f} "
                f"(trelms {result.hoo_start_trelms:.0f} to {result.hoo_end_trelms:.0f}).")
        else:
            bullets.append(
                "For the last 30 seconds before the crash, the HOO and lane change functions were not active.")

        if result.alc_states_found:
            state_word = {145:"initiated", 146:"executed", 147:"completed", 148:"aborted"}
            states_str = ", ".join(state_word.get(s,str(s)) for s in sorted(result.alc_states_found))
            bullets.append(f"A lane change was initiated within the last 30 seconds — states observed: {states_str}.")
            if result.duration_s is not None:
                bullets.append(
                    f"The time difference between State 145 (minute {result.state_145_min:.2f}) "
                    f"and State 146 (minute {result.state_146_min:.2f}) "
                    f"is {result.duration_s:.3f} seconds — classified as {result.classification}.")
        else:
            bullets.append("No lane change was initiated within the last 30 seconds.")

        if result.airbag_deployed and result.is_crash_visible:
            if result.airbag_first_min is not None and result.crash_first_min is not None \
                    and abs(result.airbag_first_min - result.crash_first_min) < 0.01:
                bullets.append(
                    f"For the last 30 seconds before the crash, the Airbag signal and crash event "
                    f"signal are visible at minute {result.crash_first_min:.2f}.")
            else:
                bullets.append(
                    f"For the last 30 seconds before the crash, the Airbag signal is visible at minute "
                    f"{result.airbag_first_min:.2f}, and the crash event signal is visible at minute "
                    f"{result.crash_first_min:.2f}.")
        elif result.airbag_deployed:
            bullets.append(
                f"For the last 30 seconds before the crash, the Airbag signal is visible at minute "
                f"{result.airbag_first_min:.2f}; the crash event signal is not visible in the data.")
        elif result.is_crash_visible:
            bullets.append(
                f"For the last 30 seconds before the crash, the crash event signal is visible at minute "
                f"{result.crash_first_min:.2f}; the Airbag signal is not visible in the data.")
        else:
            bullets.append(
                "For the last 30 seconds before the crash, the Airbag signal and crash event signal "
                "are not visible in the data.")

        if result.is_relevant:
            if result.hoo_active and result.alc_active:
                reason = "the HOO and lane change functions were both active"
            elif result.hoo_active:
                reason = "the HOO function was active"
            else:
                reason = "a lane change occurred"
            bullets.append(
                f"Since {reason} within 30 seconds prior to the crash, this event is considered "
                f"relevant for reporting.")
        else:
            bullets.append(
                "Since HOO was not active and no lane change occurred within 30 seconds prior to "
                "the crash, this event is considered not relevant for reporting.")

    for b in bullets:
        story.append(Paragraph(f"• {b}", st["bullet"]))

    story.append(Spacer(1, 0.4*cm))
    story.append(_verdict_table(result, W))
    story.append(Spacer(1, 0.4*cm))

    if result.warnings or result.errors:
        story.append(HRFlowable(width=W, thickness=0.5, color=ORANGE))
        for w in result.warnings: story.append(Paragraph(f"Note: {w}", st["note"]))
        for e in result.errors:   story.append(Paragraph(f"Error: {e}", st["note"]))

    story.append(HRFlowable(width=W, thickness=0.5, color=MID))
    story.append(Spacer(1, 0.15*cm))
    story.append(Paragraph(
        f"Automated L2 Event Validation and Reporting System  •  "
        f"Report generated: {result.analysis_date}  •  For regulatory compliance use only.", st["footer"]))

    doc.build(story)
    buffer.seek(0)
    return buffer