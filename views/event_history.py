"""
Event History — search past events, edit references, and manage saved records.
"""

import json
import streamlit as st
from database import (get_all_events, get_event_by_id, update_event,
                       delete_events, get_distinct_users)
from styles import page_header, relevance_badge, class_badge, spacer, md, panel_note


def _safer_time_of(rec: dict) -> str:
    """The E-Call (Safer Email) time for a record — prefers the dedicated
    safer_email_time column (editable), falling back to the value embedded in
    the saved result JSON for records saved before that column existed."""
    col_val = rec.get("safer_email_time")
    if col_val and col_val != "N/A":
        return col_val
    result_json = rec.get("result_json")
    if not result_json:
        return "—"
    try:
        d = json.loads(result_json)
        val = d.get("safer_email_time", "")
        return val if val and val != "N/A" else "—"
    except (TypeError, ValueError):
        return "—"


def _cell(text: str) -> str:
    safe = text.replace('"', "&quot;")
    return f'<div class="dt-cell dt-cell-clip" title="{safe}">{text}</div>'


@st.dialog("L2 Crash Analysis Report", width="large")
def _show_report_dialog(result_json):
    from views.report_view import render_report
    if not result_json:
        st.info("No saved system result for this record (saved before this feature was added).")
        return
    try:
        d = json.loads(result_json)
    except (TypeError, ValueError):
        st.error("Saved result could not be read.")
        return
    render_report(d)


@st.dialog("Edit Record", width="large")
def _show_edit_dialog(row_id: int):
    rec = get_event_by_id(row_id)
    if not rec:
        st.error("Record no longer exists.")
        return

    st.caption(f"Record #{rec['id']}")
    e1, e2 = st.columns(2)
    edit_event_id = e1.text_input("Event ID", value=rec["event_id"] or "", key=f"_edit_eid_{row_id}")
    edit_van = e2.text_input("VAN Number", value=rec["van_number"] or "", key=f"_edit_van_{row_id}")
    edit_safer_time = st.text_input(
        "E-Call (Safer Email Time)", value=_safer_time_of(rec) if _safer_time_of(rec) != "—" else "",
        placeholder="10 June 2026, 20:35:55 CEST", key=f"_edit_safer_{row_id}",
    )
    edit_onenote = st.text_input(
        "OneNote Link", value=rec["onenote_link"] or "",
        placeholder="Paste OneNote page URL here", key=f"_edit_link_{row_id}",
    )
    edit_notes = st.text_area(
        "Notes", value=rec["notes"] or "",
        height=90, placeholder="Optional notes about this event", key=f"_edit_notes_{row_id}",
    )

    col_save, col_cancel = st.columns(2)
    if col_save.button("Save Changes", type="primary", width="stretch"):
        ok = update_event(rec["id"], edit_onenote, edit_notes, edit_event_id, edit_van, edit_safer_time)
        if ok:
            st.success("Record updated.")
            st.rerun()
        else:
            st.error("Update failed.")
    if col_cancel.button("Cancel", width="stretch"):
        st.rerun()


@st.dialog("Delete Record?")
def _show_delete_dialog(selected_ids):
    count = len(selected_ids)
    noun = "record" if count == 1 else "records"
    st.markdown(
        '<div class="del-modal-tag" style="display:none"></div>'
        '<div style="display:flex;align-items:flex-start;gap:13px;">'
        '<div style="width:38px;height:38px;flex-shrink:0;background:var(--bg);border:1px solid #D9756B;'
        'display:flex;align-items:center;justify-content:center;">'
        '<svg width="20" height="20" viewBox="0 0 20 20" fill="none">'
        '<path d="M10 2.5L18.5 17H1.5L10 2.5Z" stroke="#D9756B" stroke-width="1.8" '
        'stroke-linejoin="round"/>'
        '<path d="M10 8v3.2M10 13.7v.1" stroke="#D9756B" stroke-width="1.9" '
        'stroke-linecap="round"/></svg></div>'
        '<div><div style="font-size:13.5px;font-weight:700;color:var(--ink1);">'
        'This cannot be undone.</div>'
        f'<div style="font-size:12.5px;color:var(--ink2);margin-top:3px;">'
        f'Are you sure you want to delete {count} selected {noun}?</div></div></div>',
        unsafe_allow_html=True,
    )
    spacer(10)
    c_cancel, c_delete = st.columns(2)
    if c_cancel.button("Cancel", type="secondary", width="stretch"):
        st.rerun()  # closes without deleting
    if c_delete.button("Yes, Delete", type="primary", width="stretch"):
        delete_events(list(selected_ids))
        st.session_state["_eh_selected_ids"] = set()
        st.rerun()


def render():
    page_header(
        "Event History",
        "Search, filter, and manage saved event records",
        marker="event-history",
    )

    # Filter bar
    panel_note("Search by VAN, Event ID, or analyst name, and narrow the list by relevance, classification, or who saved it.")
    fc1, fc2, fc3, fc4, fc5 = st.columns([2.2, 1, 1, 1, 0.5], vertical_alignment="bottom")
    search      = fc1.text_input("Search", placeholder="🔍  Search VAN, Event ID, Analyst…",
                                 label_visibility="collapsed")
    filter_rel  = fc2.selectbox("Relevance",      ["All", "Relevant", "Not Relevant"],
                                label_visibility="visible", filter_mode=None)
    filter_cls  = fc3.selectbox("Classification", ["All", "SWA", "eSWA", "ALC", "N/A"],
                                label_visibility="visible", filter_mode=None)
    filter_user = fc4.selectbox("Saved By",       ["All"] + get_distinct_users(),
                                label_visibility="visible", filter_mode=None)

    total_count = len(get_all_events())
    records = get_all_events(search, filter_rel, filter_cls, filter_user)
    fc5.markdown(
        f'<div style="font-family:\'JetBrains Mono\',monospace;font-size:11.5px;color:var(--ink3);text-align:right;">{len(records)} / {total_count}</div>',
        unsafe_allow_html=True,
    )

    if not records:
        md("""
        <div style="background:var(--surface);border:1px solid var(--line);border-radius:0;
                    padding:56px;text-align:center;color:var(--ink3);margin-top:8px;">
            <div style="font-size:13.5px;font-weight:600;color:var(--ink2);">No records found</div>
            <div style="font-size:12px;margin-top:4px;">Adjust your filters or save an analysis result.</div>
        </div>
        """)
        return

    panel_note("Select rows with the checkbox to delete in bulk, or use Report/Edit on a row for that event.")
    selected_ids = st.session_state.setdefault("_eh_selected_ids", set())

    # Column ratios: checkbox | analysis date | e-call time | VAN | event ID |
    # analyst | relevant | class | notes | link | report | edit
    # Report/Edit each get their own top-level column (instead of sharing one
    # narrow column split in two) so they always have enough room for their
    # label on one line.
    ratios = [0.22, 1.0, 1.0, 0.65, 0.95, 0.75, 0.7, 0.55, 0.32, 0.32, 0.62, 0.55]

    md("""
    <div class="dt-head" style="display:flex;align-items:center;gap:0;">
        <span style="flex:0 0 2.6%;"></span>
        <span style="flex:1 1 0;padding-right:8px;">Analysis Created</span>
        <span style="flex:1 1 0;padding-right:8px;">E-Call (Safer Email)</span>
        <span style="flex:0 0 7.6%;padding-right:8px;">VAN</span>
        <span style="flex:1 1 0;padding-right:8px;">Event ID</span>
        <span style="flex:0 0 8.8%;padding-right:8px;">Analyst</span>
        <span style="flex:0 0 8.2%;padding-right:8px;">Relevant</span>
        <span style="flex:0 0 6.4%;padding-right:8px;">Class</span>
        <span style="flex:0 0 3.7%;text-align:center;">Notes</span>
        <span style="flex:0 0 3.7%;text-align:center;">Link</span>
        <span style="flex:0 0 15%;text-align:right;">Actions</span>
    </div>
    """)

    n = len(records)
    for i, rec in enumerate(records):
        safer_time = _safer_time_of(rec)
        is_last = (i == n - 1)

        with st.container(border=True):
            tag_cls = "dt-row-last-tag" if is_last else "dt-row-tag"
            marker = f'<div class="{tag_cls}" style="display:none"></div>'
            if rec["id"] in selected_ids:
                marker += '<div class="dt-row-selected-tag" style="display:none"></div>'
            st.markdown(marker, unsafe_allow_html=True)

            rcols = st.columns(ratios, vertical_alignment="center")

            checked = rcols[0].checkbox(
                "sel", value=rec["id"] in selected_ids,
                key=f"chk_{rec['id']}", label_visibility="collapsed",
            )
            if checked: selected_ids.add(rec["id"])
            else:       selected_ids.discard(rec["id"])

            rcols[1].markdown(_cell(rec["date_time"] or "—"), unsafe_allow_html=True)
            rcols[2].markdown(
                f'<div class="dt-cell dt-cell-clip" style="color:var(--ink2);" title="{safer_time}">{safer_time}</div>',
                unsafe_allow_html=True,
            )
            rcols[3].markdown(_cell(rec["van_number"]  or "—"), unsafe_allow_html=True)
            rcols[4].markdown(_cell(rec["event_id"]    or "—"), unsafe_allow_html=True)
            rcols[5].markdown(_cell(rec["user_name"]   or "—"), unsafe_allow_html=True)
            rcols[6].markdown(relevance_badge(rec["relevant"]),  unsafe_allow_html=True)
            rcols[7].markdown(class_badge(rec["classification"]), unsafe_allow_html=True)

            notes_val = (rec.get("notes") or "").strip()
            link_val  = (rec.get("onenote_link") or "").strip()

            with rcols[8]:
                if notes_val:
                    with st.popover("", icon=":material/sticky_note_2:", width="stretch"):
                        st.caption("Notes")
                        st.write(notes_val)
                else:
                    st.markdown(
                        '<div style="text-align:center;color:var(--line);">—</div>',
                        unsafe_allow_html=True,
                    )

            with rcols[9]:
                if link_val:
                    st.link_button("", link_val, icon=":material/open_in_new:", width="stretch")
                else:
                    st.markdown(
                        '<div style="text-align:center;color:var(--line);">—</div>',
                        unsafe_allow_html=True,
                    )

            if rcols[10].button("Report", key=f"view_{rec['id']}", type="primary", width="stretch"):
                _show_report_dialog(rec.get("result_json"))
            if rcols[11].button("Edit", key=f"edit_{rec['id']}", width="stretch"):
                _show_edit_dialog(rec["id"])

    spacer(6)
    st.caption(f"{len(records)} record(s) shown")

    # Bulk delete — only shown once at least one row is selected
    sel_count = len(selected_ids)
    if sel_count > 0:
        del_col, _ = st.columns([1.6, 4])
        with del_col:
            if st.button(f"Delete Selected ({sel_count})", type="tertiary", width="stretch"):
                _show_delete_dialog(selected_ids)
