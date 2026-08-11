"""
styles.py — Global CSS injection and shared UI helpers.
inject_global_css() is called once in app.py, above pg.run() — not per-view —
so the <style> element stays mounted across page navigations.
"""

import base64
import os
import textwrap
import streamlit as st

# ── Design tokens ──────────────────────────────────────────────
# Structural/text tokens are themed (dark vs light); accent/status colors
# stay constant across both themes since they're semantic (relevant/not,
# class colors) and already read fine on either background.
_DARK = {
    "bg": "#1E252E", "surface": "#232B35", "line": "#333D49", "line-soft": "#2C3540",
    "ink1": "#C9D1D9", "ink2": "#8B94A3", "ink3": "#7C8794",
    "on-accent": "#1E252E", "overlay-hover": "rgba(255,255,255,0.04)",
}
_LIGHT = {
    "bg": "#F4F5F7", "surface": "#FFFFFF", "line": "#DDE1E6", "line-soft": "#E7EAED",
    "ink1": "#1E252E", "ink2": "#5B6472", "ink3": "#78808C",
    "on-accent": "#1E252E", "overlay-hover": "rgba(0,0,0,0.04)",
}
AMBER  = "#E0A758"
GREEN  = "#6FBA8C"
RED    = "#D9756B"
BLUE   = "#6E9BD1"
TEAL   = "#5EBCB0"
ORANGE = "#E0A758"

def _root_css(palette: dict) -> str:
    tokens = "\n".join(f"  --{k}: {v};" for k, v in palette.items())
    return f":root {{\n{tokens}\n}}"

# ── CSS ────────────────────────────────────────────────────────
_FONT_URL = "https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap"

_CSS = """
""" + _root_css(_DARK) + """

/* ── Reset & base ── */
*, *::before, *::after { box-sizing: border-box; }

html, body, [data-testid="stAppViewContainer"], .stApp {
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    background: var(--bg) !important;
}

/* ── Hide Streamlit chrome ── */
#MainMenu, footer, [data-testid="stToolbar"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] {
    display: none !important;
}

/* ── Sidebar (defensive — the app no longer places anything in st.sidebar,
   navigation lives in the top header bar instead, but hide it in case a
   future addition writes into it unintentionally) ── */
[data-testid="stSidebar"],
[data-testid="stSidebarCollapseButton"] {
    display: none !important;
}

/* ── Top header bar (brand / logo / horizontal nav) ──
   This is a real Streamlit stHorizontalBlock (from the st.columns() call in
   render_top_nav()), not a hand-authored div — it has to be, since it holds
   real interactive st.page_link widgets that a plain st.markdown HTML string
   can't wrap. It's tagged with a hidden .tn-row-tag marker (in the first
   column) so this chrome doesn't leak onto other column rows in the app. */
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) {
    position: sticky !important;
    top: 0 !important;
    z-index: 6 !important;
    height: 54px !important;
    background: var(--surface) !important;
    border-bottom: 1px solid var(--line) !important;
    /* Cancels the block-container's own top padding only — kept within the
       side padding so the bar's left/right edges line up with the cards
       below it instead of overhanging past them. */
    margin: -0.9rem 0 0 !important;
    padding: 0 4px !important;
    align-items: center !important;
    gap: 4px !important;
}
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) > div[data-testid="stColumn"] {
    flex: 0 0 auto !important;
    width: auto !important;
    min-width: 0 !important;
}
/* Last column is an empty spacer that absorbs remaining width, so the brand
   and nav items hug the left edge instead of spreading across the bar. */
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) > div[data-testid="stColumn"]:last-child {
    flex: 1 1 auto !important;
    display: flex !important;
    justify-content: flex-end !important;
}
/* Theme toggle button — icon-only, right-aligned in the nav bar's spacer column. */
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) > div[data-testid="stColumn"]:last-child [data-testid="stButton"] button {
    background: transparent !important;
    border: none !important;
    box-shadow: none !important;
    color: var(--ink2) !important;
    font-size: 15px !important;
    padding: 0 6px !important;
}
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) > div[data-testid="stColumn"]:last-child [data-testid="stButton"] button:hover {
    background: var(--overlay-hover) !important;
    color: var(--ink1) !important;
}
.tn-brand { display: flex; align-items: center; gap: 10px; flex-shrink: 0; padding-right: 24px; }
.tn-logo-img { height: 26px; width: auto; object-fit: contain; display: block; }
.tn-logo-text {
    font-family: 'JetBrains Mono', monospace; font-size: 13px; font-weight: 700;
    color: #E0A758; letter-spacing: 0.08em;
}
.tn-brand-sep { width: 1px; height: 22px; background: var(--line); }
.tn-wordmark {
    font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 700;
    color: var(--ink1); letter-spacing: 0.06em;
}
/* Nav items are real st.page_link widgets (so navigation goes through
   Streamlit's own router) laid out horizontally to the right of the brand. */
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) [data-testid="stPageLink"] {
    padding: 0 !important;
    margin: 0 !important;
}
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) [data-testid="stPageLink-NavLink"] {
    height: 54px !important;
    border-radius: 0 !important;
    padding: 0 14px !important;
    border-bottom: 2px solid transparent !important;
    transition: background 0.15s, color 0.15s !important;
    gap: 8px !important;
}
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) [data-testid="stPageLink-NavLink"] p {
    font-family: 'IBM Plex Sans', sans-serif !important;
    color: var(--ink3) !important;
    font-size: 12.5px !important;
    font-weight: 400 !important;
    transition: color 0.15s !important;
}
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) [data-testid="stPageLink-NavLink"] svg {
    color: var(--ink3) !important;
    fill: var(--ink3) !important;
}
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) [data-testid="stPageLink-NavLink"]:hover {
    background: var(--overlay-hover) !important;
}
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) [data-testid="stPageLink-NavLink"]:hover p,
div[data-testid="stHorizontalBlock"]:has(div.tn-row-tag) [data-testid="stPageLink-NavLink"]:hover svg {
    color: var(--ink1) !important; fill: var(--ink1) !important;
}
/* Active page: marked via a hidden .tn-active-tag sibling rendered by render_top_nav().
   Scoped to stColumn, not stLayoutWrapper — in the main content area (unlike the old
   vertical sidebar) Streamlit also wraps the whole row in a shared outer stLayoutWrapper,
   so a stLayoutWrapper-based :has() over-matches and highlights every nav item, not just
   the active one. Each st.columns() column is its own stColumn with no such shared
   ancestor, since columns are siblings rather than nested — that's the correct scope. */
div[data-testid="stColumn"]:has(div.tn-active-tag) [data-testid="stPageLink-NavLink"] {
    background: rgba(224,167,88,0.12) !important;
    border-bottom-color: #E0A758 !important;
}
div[data-testid="stColumn"]:has(div.tn-active-tag) [data-testid="stPageLink-NavLink"] p {
    color: #E0A758 !important;
    font-weight: 700 !important;
}
div[data-testid="stColumn"]:has(div.tn-active-tag) [data-testid="stPageLink-NavLink"] svg {
    color: #E0A758 !important; fill: #E0A758 !important;
}

/* Upload dropzone cards on the Analysis page — marked via a hidden
   .upload-dropzone-tag so only these bordered containers get the dashed look. */
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.upload-dropzone-tag) {
    border: 2px dashed var(--line) !important;
    border-radius: 0 !important;
    background: var(--surface) !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.upload-dropzone-tag) [data-testid="stFileUploader"] {
    border: none !important;
    background: transparent !important;
    padding: 4px 0 0 !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.upload-dropzone-tag) [data-testid="stFileUploaderDropzone"] {
    border: none !important;
    background: transparent !important;
}
/* Upload dropzone row — fluid, wrapping layout so the two cards reflow
   (side-by-side → stacked) at any viewport width / browser zoom instead of
   squishing. Scoped to the upload row via the existing .upload-dropzone-tag. */
div[data-testid="stHorizontalBlock"]:has(div.upload-dropzone-tag) {
    flex-wrap: wrap !important;
}
div[data-testid="stHorizontalBlock"]:has(div.upload-dropzone-tag) > div[data-testid="stColumn"] {
    flex: 1 1 280px !important;
    min-width: 280px !important;
    width: auto !important;
}
/* ── Main content ── */
.block-container {
    padding: 0.9rem 1.6rem 2rem !important;
    max-width: 1600px !important;
    width: 100% !important;
}

/* Rows produced by st.columns() stretch every column to the height of the
   tallest sibling by default; make sure our own wrapper divs propagate that
   full height down to the .card inside instead of shrink-wrapping their
   content, otherwise cards in the same row end up with mismatched bottoms. */
div[data-testid="stHorizontalBlock"] {
    align-items: stretch !important;
}
div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] {
    display: flex !important;
    flex-direction: column !important;
}
div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] {
    height: 100% !important;
}
div[data-testid="stHorizontalBlock"] > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"]:has(.equal-height) {
    height: 100% !important;
}

/* ── Scrollbar ── */
::-webkit-scrollbar { width: 5px; height: 5px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb { background: var(--line); border-radius: 0; }

/* ── Inputs ── */
input, select, textarea,
[data-testid="stTextInput"] input,
[data-testid="stTextArea"] textarea {
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    border: 1px solid var(--line) !important;
    border-radius: 0 !important;
    font-size: 13px !important;
    color: var(--ink1) !important;
    background: var(--surface) !important;
}
[data-testid="stTextInput"] input:focus,
[data-testid="stTextArea"] textarea:focus {
    border-color: #E0A758 !important;
    box-shadow: 0 0 0 2px rgba(224,167,88,0.25) !important;
}
[data-testid="stTextInput"] label p,
[data-testid="stTextArea"] label p,
[data-testid="stDateInput"] label p,
[data-testid="stSelectbox"] label p {
    font-family: 'JetBrains Mono', monospace !important;
    font-size: 10px !important;
    font-weight: 700 !important;
    color: var(--ink3) !important;
    text-transform: uppercase !important;
    letter-spacing: 0.07em !important;
}

/* ── Buttons ── */
[data-testid="stButton"] button,
[data-testid="stDownloadButton"] button,
[data-testid="stLinkButton"] a {
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    border-radius: 0 !important;
    font-weight: 600 !important;
    font-size: 13px !important;
    transition: background 0.15s, border-color 0.15s !important;
    white-space: nowrap !important;
}
/* Button label text itself must not wrap either — otherwise a button
   squeezed into a narrow column breaks its own word mid-letter (e.g.
   "Report" -> "Repo"/"rt") instead of just staying on one line. */
[data-testid="stButton"] button p,
[data-testid="stButton"] button div,
[data-testid="stDownloadButton"] button p,
[data-testid="stLinkButton"] a p {
    white-space: nowrap !important;
    overflow: visible !important;
}
[data-testid="stButton"] button[kind="primary"],
[data-testid="stBaseButton-primary"] {
    background: #E0A758 !important;
    border: none !important;
    color: var(--on-accent) !important;
}
[data-testid="stButton"] button[kind="primary"]:hover,
[data-testid="stBaseButton-primary"]:hover {
    background: #C99148 !important;
}
[data-testid="stButton"] button[kind="secondary"],
[data-testid="stBaseButton-secondary"],
[data-testid="stLinkButton"] a,
[data-testid="stBaseLinkButton-secondary"] {
    background: var(--surface) !important;
    border: 1px solid var(--line) !important;
    color: var(--ink2) !important;
}
[data-testid="stButton"] button[kind="secondary"]:hover,
[data-testid="stBaseButton-secondary"]:hover,
[data-testid="stLinkButton"] a:hover,
[data-testid="stBaseLinkButton-secondary"]:hover {
    background: var(--overlay-hover) !important;
}
/* "tertiary" buttons get a distinct color per page via a hidden page marker
   (rendered once at the top of each page) — this avoids the ancestor-based
   `:has()` marker trick, which doesn't reliably scope to just one button
   since many unrelated buttons share a distant common ancestor container. */
body:has(.pg-marker-analysis) [data-testid="stButton"] button[kind="tertiary"],
body:has(.pg-marker-analysis) [data-testid="stBaseButton-tertiary"] {
    background: rgba(111,186,140,0.12) !important;
    border: 1px solid #6FBA8C !important;
    color: #6FBA8C !important;
}
body:has(.pg-marker-event-history) [data-testid="stButton"] button[kind="tertiary"],
body:has(.pg-marker-event-history) [data-testid="stBaseButton-tertiary"] {
    background: rgba(217,117,107,0.12) !important;
    border: 1px solid #D9756B !important;
    color: #D9756B !important;
}

/* ── Download button ── */
[data-testid="stDownloadButton"] button {
    background: #E0A758 !important;
    color: var(--on-accent) !important;
    border: none !important;
    border-radius: 0 !important;
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    font-weight: 600 !important;
    font-size: 13px !important;
}
[data-testid="stDownloadButton"] button:hover {
    background: #C99148 !important;
}

/* ── Select / Radio ── */
[data-testid="stSelectbox"] div[data-baseweb="select"] > div {
    border: 1px solid var(--line) !important;
    border-radius: 0 !important;
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    font-size: 13px !important;
    background: var(--surface) !important;
    color: var(--ink1) !important;
    cursor: pointer !important;
}
[data-testid="stSelectbox"] svg { fill: var(--ink3) !important; }
/* filter_mode=None dropdowns (click-to-choose only, no typing) — force the
   pointer cursor and hide the text caret so they don't look editable. */
[data-testid="stSelectbox"] input {
    cursor: pointer !important;
    caret-color: transparent !important;
}
[data-testid="stRadio"] label {
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    font-size: 13px !important;
    color: var(--ink1) !important;
}

/* ── Tabs ── */
[data-testid="stTabs"] [data-baseweb="tab-list"] {
    background: transparent !important;
    border-bottom: 1px solid var(--line) !important;
    gap: 4px !important;
}
[data-testid="stTabs"] [data-baseweb="tab"] {
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    color: var(--ink3) !important;
    border-radius: 0 !important;
    padding: 8px 16px !important;
}
[data-testid="stTabs"] [aria-selected="true"] {
    color: var(--ink1) !important;
    font-weight: 700 !important;
    border-bottom: 2px solid #E0A758 !important;
}

/* ── Alert/info boxes ── */
[data-testid="stAlert"] {
    border-radius: 0 !important;
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    font-size: 13px !important;
    background: var(--surface) !important;
    border: 1px solid var(--line) !important;
    color: var(--ink1) !important;
}

/* ── Expander ── */
[data-testid="stExpander"] {
    border: 1px solid var(--line) !important;
    border-radius: 0 !important;
    background: var(--surface) !important;
}
[data-testid="stExpander"] summary {
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    font-weight: 600 !important;
    font-size: 13px !important;
    color: var(--ink1) !important;
}

/* ── File uploader ── */
[data-testid="stFileUploader"] {
    border: 2px dashed var(--line) !important;
    border-radius: 0 !important;
    background: var(--surface) !important;
}
/* The inner dropzone <section> carries Streamlit's own native secondary-
   background color (from .streamlit/config.toml), which happened to match
   var(--surface) in dark mode but stands out as a stray dark box once the
   surrounding chrome switches to the light palette. */
[data-testid="stFileUploaderDropzone"] {
    background: transparent !important;
}
[data-testid="stFileUploader"] label {
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    font-weight: 600 !important;
    font-size: 13px !important;
    color: var(--ink1) !important;
}

/* ── Caption / small text ── */
[data-testid="stCaptionContainer"] p,
.stCaption {
    font-family: 'IBM Plex Sans', system-ui, sans-serif !important;
    font-size: 11px !important;
    color: var(--ink3) !important;
}

/* ── Divider ── */
hr {
    border: none !important;
    border-top: 1px solid var(--line) !important;
    margin: 12px 0 !important;
}

/* ── Containers with border ── */
[data-testid="stVerticalBlockBorderWrapper"] {
    border: 1px solid var(--line) !important;
    border-radius: 0 !important;
    background: var(--surface) !important;
    box-shadow: none !important;
}

/* ── Dialogs ── */
div[data-testid="stDialog"] [role="dialog"] {
    background: var(--surface) !important;
    border: 1px solid var(--line) !important;
    border-radius: 0 !important;
    color: var(--ink1) !important;
}
div[data-testid="stDialog"] [data-testid="stBaseButton-headerNoPadding"] svg,
div[data-testid="stDialog"] button[aria-label="Close"] svg {
    fill: var(--ink3) !important;
}
div[data-testid="stDialog"] [data-testid="stBaseButton-headerNoPadding"]:hover svg,
div[data-testid="stDialog"] button[aria-label="Close"]:hover svg {
    fill: var(--ink1) !important;
}

/* Delete-confirmation modal — constrain width and make the destructive
   primary button solid red. Scoped via the hidden .del-modal-tag marker so
   the Edit dialog's amber primary button is unaffected. */
div[data-testid="stDialog"]:has(div.del-modal-tag) [role="dialog"] {
    max-width: 400px !important;
}
div[data-testid="stDialog"]:has(div.del-modal-tag) [data-testid="stButton"] button[kind="primary"],
div[data-testid="stDialog"]:has(div.del-modal-tag) [data-testid="stBaseButton-primary"] {
    background: #D9756B !important;
    border: none !important;
    color: var(--on-accent) !important;
}

/* ══════════════════════════════════════════
   Component classes (used in st.markdown)
══════════════════════════════════════════ */

/* ── Page header ── */
.pg-header {
    height: 54px;
    background: var(--surface);
    border-bottom: 1px solid var(--line);
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0 4px;
    /* No horizontal bleed: stays within the block-container's own padding so
       its left/right edges land exactly on top of the cards below it instead
       of overhanging past them. */
    margin: 0 0 20px;
    position: sticky;
    top: 54px;
    z-index: 5;
}
.pg-title {
    font-family: 'JetBrains Mono', monospace;
    font-size: 13px;
    font-weight: 600;
    color: var(--ink1);
    line-height: 1.2;
    letter-spacing: 0.03em;
    text-transform: uppercase;
}
.pg-sub {
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 11px;
    color: var(--ink3);
    margin-top: 2px;
    line-height: 1.2;
}
.pg-header-left { padding-left: 20px; }
.pg-header-right { display: flex; align-items: center; gap: 14px; padding-right: 20px; }
.pg-date { font-family: 'JetBrains Mono', monospace; font-size: 10.5px; color: var(--ink3); }
.pg-divider { width: 1px; height: 14px; background: var(--line); }
.pg-company { font-family: 'JetBrains Mono', monospace; font-size: 10.5px; color: var(--ink3); letter-spacing: 0.01em; }
.pg-badge {
    display: inline-block;
    margin-left: 8px;
    padding: 2px 8px;
    background: transparent;
    border: 1px solid #E0A758;
    color: #E0A758;
    border-radius: 0;
    font-family: 'JetBrains Mono', monospace;
    font-size: 10.5px;
    font-weight: 700;
    letter-spacing: 0.05em;
    vertical-align: middle;
}

/* ── Card ── */
.card {
    background: var(--surface);
    border: 1px solid var(--line);
    border-radius: 0;
    padding: 18px 20px;
    margin-bottom: 14px;
}
.card-title {
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    font-weight: 700;
    color: var(--ink1);
    letter-spacing: 0.04em;
    margin-bottom: 13px;
    line-height: 1.3;
}
.equal-height { height: 100%; min-height: 220px; box-sizing: border-box; display: flex; flex-direction: column; }

/* ── Panel instruction caption ── */
.panel-note {
    display: flex;
    align-items: baseline;
    gap: 6px;
    margin-bottom: 6px;
}
.panel-note.below { margin-top: -8px; margin-bottom: 14px; }
.panel-note-marker {
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    font-weight: 700;
    color: #E0A758;
    flex-shrink: 0;
}
.panel-note-text {
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 11.5px;
    color: var(--ink3);
    line-height: 1.4;
}

/* ── Metric strip ── */
.metric-strip {
    display: flex;
    border: 1px solid var(--line);
    background: var(--surface);
    margin-bottom: 14px;
}
.metric-col {
    flex: 1;
    padding: 14px 18px;
    border-right: 1px solid var(--line);
}
.metric-col:last-child { border-right: none; }
.metric-label {
    font-family: 'JetBrains Mono', monospace;
    font-size: 9.5px;
    font-weight: 700;
    color: var(--ink3);
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-bottom: 8px;
}
.metric-value {
    font-family: 'JetBrains Mono', monospace;
    font-size: 28px;
    font-weight: 700;
    color: var(--ink1);
    line-height: 1;
    margin-bottom: 3px;
}
.metric-value.green { color: #6FBA8C; }
.metric-value.red   { color: #D9756B; }
.metric-value.teal  { color: #5EBCB0; }
.metric-sub {
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 10.5px;
    color: var(--ink3);
}

/* ── Progress bar ── */
.prog-wrap {
    margin-bottom: 14px;
}
.prog-label-row {
    display: flex;
    justify-content: space-between;
    margin-bottom: 5px;
}
.prog-label { font-family: 'JetBrains Mono', monospace; font-size: 10.5px; color: var(--ink2); }
.prog-track {
    height: 6px;
    border-radius: 0;
    overflow: hidden;
    margin-bottom: 4px;
    background: var(--line-soft);
}
.prog-fill {
    height: 100%;
    border-radius: 0;
    transition: width 0.7s ease;
}
.prog-foot {
    display: flex;
    justify-content: space-between;
}
.prog-foot-rel { font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #6FBA8C; font-weight: 600; }
.prog-foot-not { font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #D9756B; font-weight: 600; }

/* ── Classification bar row ── */
.cls-row { margin-bottom: 10px; }
.cls-head { display: flex; justify-content: space-between; margin-bottom: 3px; }
.cls-name { font-family: 'JetBrains Mono', monospace; font-size: 11px; font-weight: 700; }
.cls-name.swa  { color: #6E9BD1; }
.cls-name.eswa { color: #E0A758; }
.cls-name.alc  { color: #5EBCB0; }
.cls-name.na   { color: var(--ink3); }
.cls-count { font-family: 'JetBrains Mono', monospace; font-size: 10.5px; color: var(--ink2); }
.cls-track {
    height: 4px;
    border-radius: 0;
    overflow: hidden;
    background: var(--line-soft);
}
.cls-fill { height: 100%; border-radius: 0; transition: width 0.7s ease; }

/* ── Activity feed ── */
.activity-row {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 9px 0;
    border-bottom: 1px solid var(--line-soft);
}
.activity-row:last-child { border-bottom: none; }
.activity-dot {
    width: 6px; height: 6px;
    border-radius: 0;
    flex-shrink: 0;
}
.activity-dot.green { background: #6FBA8C; }
.activity-dot.red   { background: #D9756B; }
.activity-main {
    flex: 1;
    min-width: 0;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11.5px;
    color: var(--ink1);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.activity-meta {
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 10px;
    color: var(--ink3);
    font-weight: 400;
    margin-top: 1px;
}
.activity-tag {
    font-family: 'JetBrains Mono', monospace;
    font-size: 10px;
    font-weight: 600;
    flex-shrink: 0;
}
.activity-tag.green { color: #6FBA8C; }
.activity-tag.red   { color: #D9756B; }

/* ── Quick start steps ── */
.instr-row {
    display: flex;
    gap: 11px;
    align-items: flex-start;
    margin-bottom: 10px;
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 12px;
    color: var(--ink2);
    line-height: 1.6;
}
.instr-num {
    width: 20px; height: 20px;
    background: #E0A758;
    border-radius: 0;
    display: flex; align-items: center; justify-content: center;
    font-family: 'JetBrains Mono', monospace;
    font-size: 9.5px; font-weight: 700; color: var(--on-accent);
    flex-shrink: 0; margin-top: 2px;
}
.req-tag {
    display: inline-block;
    padding: 1px 6px;
    border: 1px solid #E0A758; color: #E0A758;
    border-radius: 0; font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 700;
    letter-spacing: 0.05em; margin-left: 4px;
}
.opt-tag {
    display: inline-block;
    padding: 1px 6px;
    border: 1px solid #6E9BD1; color: #6E9BD1;
    border-radius: 0; font-family: 'JetBrains Mono', monospace; font-size: 9.5px; font-weight: 700;
    letter-spacing: 0.05em; margin-left: 4px;
}

/* ── Cross-tab table ── */
.xtab-table {
    width: 100%; border-collapse: collapse;
    font-family: 'JetBrains Mono', monospace;
    font-size: 12.5px;
}
.xtab-table th {
    background: var(--surface); color: var(--ink1);
    padding: 7px 11px; text-align: left;
    font-weight: 600; font-size: 11px;
    border: 1px solid var(--line);
}
.xtab-table td {
    padding: 7px 11px;
    border: 1px solid var(--line);
    color: var(--ink1);
}
.xtab-table tr:nth-child(even) td { background: var(--bg); }
.xtab-row-label { font-weight: 700; color: #6E9BD1 !important; }
.num { text-align: right; }

/* ── File status row ── */
.fstatus {
    display: flex;
    align-items: center;
    gap: 11px;
    padding: 9px 13px;
    background: var(--bg);
    border: 1px solid var(--line);
    border-radius: 0;
    margin-bottom: 6px;
}
.fdot {
    width: 6px; height: 6px;
    border-radius: 0; flex-shrink: 0;
}
.fdot.ok  { background: #6FBA8C; }
.fdot.err { background: #D9756B; }
.fdot.unk { background: var(--ink3); }
.fname {
    font-family: 'JetBrains Mono', monospace;
    font-size: 12px;
    color: var(--ink1); flex: 1;
}
.ftype { font-family: 'IBM Plex Sans', sans-serif; font-size: 11.5px; color: var(--ink3); }

/* ── Verdict banners ── */
.verdict-rel {
    background: var(--surface);
    border: 1px solid #6FBA8C;
    border-radius: 0;
    padding: 12px 16px;
    margin-bottom: 13px;
    display: flex;
    align-items: center;
    gap: 10px;
}
.verdict-not {
    background: var(--surface);
    border: 1px solid #D9756B;
    border-radius: 0;
    padding: 12px 16px;
    margin-bottom: 13px;
}
.verdict-label-rel {
    font-family: 'JetBrains Mono', monospace;
    font-size: 13px; font-weight: 700; color: #6FBA8C;
}
.verdict-label-not {
    font-family: 'JetBrains Mono', monospace;
    font-size: 13px; font-weight: 700; color: #D9756B;
    margin-bottom: 3px;
}
.verdict-reason {
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 11.5px; color: #6FBA8C; margin-top: 2px;
}
.verdict-not .verdict-reason { color: #D9756B; }

/* ── Summary rows ── */
.srow {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 7px 0;
    border-bottom: 1px solid var(--line-soft);
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 12.5px;
}
.srow:last-child { border-bottom: none; }
.srow-label { color: var(--ink2); }
.srow-val   { font-family: 'JetBrains Mono', monospace; font-weight: 500; color: var(--ink1); text-align: right; }
.srow-val.green { color: #6FBA8C; font-weight: 700; }
.srow-val.red   { color: #D9756B; font-weight: 700; }
.srow-val.blue  { color: #6E9BD1; font-weight: 700; }
.srow-val.grey  { color: var(--ink3); }

/* ── Data table ── */
.dt-head {
    background: var(--bg);
    border: 1px solid var(--line);
    border-bottom: none;
    padding: 9px 14px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 9.5px; font-weight: 700;
    color: var(--ink3);
    text-transform: uppercase;
    letter-spacing: 0.07em;
    border-radius: 0;
}
/* Table rows — each is a bordered st.container() tagged with a hidden marker
   so only these get the flat, seamlessly-stacked "table row" treatment
   (not the rounded card look other bordered containers get). */
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-tag) {
    border-radius: 0 !important;
    border-left: 1px solid var(--line) !important;
    border-right: 1px solid var(--line) !important;
    border-top: none !important;
    border-bottom: 1px solid var(--line-soft) !important;
    box-shadow: none !important;
    margin-top: -1px !important;
    padding: 6px 14px !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-tag):hover {
    background: var(--overlay-hover) !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-selected-tag) {
    background: rgba(224,167,88,0.08) !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-last-tag) {
    border-radius: 0 !important;
    border-bottom: 1px solid var(--line) !important;
}
/* Vertically center every cell in a table row. The row is a Streamlit flex
   block; reinforce center alignment on the flex container and each column, and
   neutralize the checkbox widget's default wrapper offset so its glyph lines up
   with the text/badges/buttons. Alignment only — widths/padding/fonts untouched. */
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-tag) div[data-testid="stHorizontalBlock"],
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-last-tag) div[data-testid="stHorizontalBlock"] {
    align-items: center !important;
}
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-tag) div[data-testid="stColumn"],
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-last-tag) div[data-testid="stColumn"] {
    align-self: center !important;
}
/* Checkbox cell — the wrapper adds top spacing that breaks row alignment. */
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-tag) [data-testid="stCheckbox"],
div[data-testid="stVerticalBlockBorderWrapper"]:has(div.dt-row-last-tag) [data-testid="stCheckbox"] {
    margin-top: 0 !important;
    margin-bottom: 0 !important;
    display: flex !important;
    align-items: center !important;
}
.dt-cell {
    font-family: 'JetBrains Mono', monospace;
    font-size: 12px;
    color: var(--ink1);
    padding-right: 8px;
}
.dt-cell-clip {
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}

/* ── Badges (dot + bracketed mono text, no fill) ── */
.badge {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 10.5px; font-weight: 600;
}
.badge::before {
    content: '';
    width: 6px; height: 6px;
    background: currentColor;
    flex-shrink: 0;
}
.badge-rel     { color: #6FBA8C; }
.badge-notrel  { color: #D9756B; }
.badge-swa     { color: #6E9BD1; }
.badge-eswa    { color: #E0A758; }
.badge-alc     { color: #5EBCB0; }
.badge-na      { color: var(--ink3); }

/* ── Report section bar ── */
.rpt-section {
    background: var(--surface); color: var(--ink1);
    border: 1px solid var(--line);
    font-family: 'JetBrains Mono', monospace;
    font-weight: 700; font-size: 12px;
    text-transform: uppercase;
    padding: 9px 14px;
    margin: 18px 0 10px;
    border-radius: 0;
    letter-spacing: 0.03em;
}
.rpt-sub {
    font-family: 'JetBrains Mono', monospace;
    font-weight: 700; font-size: 12.5px;
    color: var(--ink1); margin: 10px 0 4px;
}
.rpt-note {
    font-family: 'IBM Plex Sans', sans-serif;
    font-style: italic; font-size: 11.5px;
    color: var(--ink2); margin-bottom: 4px;
}
.rpt-body {
    font-family: 'IBM Plex Sans', sans-serif;
    font-size: 12.5px; color: var(--ink1); margin-bottom: 4px;
    line-height: 1.65;
}
.rpt-verdict-rel {
    background: var(--surface); border: 1px solid #6FBA8C;
    color: #6FBA8C; text-align: center;
    font-family: 'JetBrains Mono', monospace;
    font-weight: 700; font-size: 13.5px;
    padding: 13px; border-radius: 0;
    margin: 12px 0; letter-spacing: 0.04em;
}
.rpt-verdict-not {
    background: var(--surface); border: 1px solid #D9756B;
    color: #D9756B; text-align: center;
    font-family: 'JetBrains Mono', monospace;
    font-weight: 700; font-size: 13.5px;
    padding: 13px; border-radius: 0;
    margin: 12px 0; letter-spacing: 0.04em;
}
"""


def inject_global_css():
    # Fonts are loaded via real <link> tags (not @import inside the <style>
    # block) so the browser fetches them in parallel instead of blocking
    # CSSOM construction of the rest of the stylesheet on every page
    # navigation — @import is synchronous-parse and was the main cause of
    # the visible style "glitch" flash when switching pages.
    # Rendered as a SEPARATE st.markdown call from the <style> block below.
    # Reason: CommonMark decides an HTML block's *type* from the tag that
    # starts it. With the <link> tags and <style> concatenated into one
    # string, <style> was no longer the first thing on its own block, so it
    # inherited the <link> block's "ends at next blank line" rule instead of
    # style's own "ends only at </style>" rule — and since _CSS is full of
    # blank lines between rule groups, that truncated the block early and
    # dumped the remaining CSS onto the page as literal text.
    st.markdown(
        '<link rel="preconnect" href="https://fonts.googleapis.com">'
        '<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>'
        f'<link rel="stylesheet" href="{_FONT_URL}">',
        unsafe_allow_html=True,
    )
    st.markdown(f"<style>{_CSS}</style>", unsafe_allow_html=True)


def inject_theme_style():
    """Overrides the dark :root variables baked into inject_global_css() with
    the light palette when the user has toggled to light mode. Rendered fresh
    on every rerun (cheap — just variable redefinitions, not the full 900-line
    stylesheet), and always after inject_global_css() in source order so the
    browser cascade lets it win over the persistent dark defaults."""
    if st.session_state.get("theme", "dark") == "light":
        st.markdown(f"<style>{_root_css(_LIGHT)}</style>", unsafe_allow_html=True)


def md(html: str, **kwargs):
    """Render a multi-line HTML literal safely.

    Two CommonMark gotchas break naive st.markdown(f\"\"\"...\"\"\", unsafe_allow_html=True)
    calls written with Python-source-matching indentation:
    1. Any line indented 4+ spaces is read as a preformatted code block.
    2. An HTML block is terminated by a blank line — so even after fixing (1),
       a blank line inside the literal ends the HTML block, and whatever
       (still-indented) line follows gets misread as a *new* code block.
    Dedenting alone only fixes (1). This strips blank lines too, which fixes (2)
    without changing the rendered layout (HTML ignores whitespace-only lines).
    """
    lines = [ln for ln in textwrap.dedent(html).split("\n") if ln.strip()]
    st.markdown("\n".join(lines), unsafe_allow_html=True, **kwargs)


def page_header(title: str, subtitle: str = "", marker: str = "", analyst: str = ""):
    """marker: optional page identifier (e.g. "analysis") used by page-scoped
    CSS — see the `body:has(.pg-marker-*)` rules for `type="tertiary"` buttons.
    analyst: optional name shown as a pill in the header (used by the Analysis
    page to reflect the currently selected analyst)."""
    import datetime
    try:
        today = datetime.date.today().strftime("%a, %-d %b %Y")  # Linux/macOS: no leading zero
    except ValueError:
        today = datetime.date.today().strftime("%a, %#d %b %Y")  # Windows equivalent
    marker_html = f'<div class="pg-marker-{marker}" style="display:none"></div>' if marker else ""
    analyst_html = f'<span class="pg-badge">👤 {analyst}</span>' if analyst else ""
    st.markdown(
        f'{marker_html}'
        f'<div class="pg-header">'
        f'<div class="pg-header-left">'
        f'<div class="pg-title">{title}</div>'
        f'{"<div class=\"pg-sub\">" + subtitle + "</div>" if subtitle else ""}'
        f'</div>'
        f'<div class="pg-header-right">'
        f'{analyst_html}'
        f'<span class="pg-date">{today}</span>'
        f'</div>'
        f'</div>',
        unsafe_allow_html=True,
    )


_NAV_ITEMS = [
    ("home",          "Dashboard",     ":material/dashboard:"),
    ("analysis",      "Analysis",      ":material/search:"),
    ("event-history", "Event History", ":material/history:"),
    ("report-view",   "Report View",   ":material/description:"),
]

_LOGO_PATH = os.path.join(os.path.dirname(__file__), "assets", "app_logo.png")


@st.cache_resource
def _logo_data_uri() -> str:
    """Base64-encode the app logo once per process. Returns "" if no asset
    has been placed at assets/app_logo.png — render_top_nav() falls back
    to a plain text wordmark in that case."""
    if not os.path.isfile(_LOGO_PATH):
        return ""
    with open(_LOGO_PATH, "rb") as f:
        data = f.read()
    return f"data:image/png;base64,{base64.b64encode(data).decode()}"


def render_top_nav(active_url_path: str, pages: dict):
    """Render the top header bar (brand/logo + horizontal nav) above the page
    content. Replaces the old left sidebar entirely.

    active_url_path should be the current page's pg.url_path (the default
    page resolves to "" — callers should pass that through as-is). `pages`
    maps each nav key ("home", "analysis", ...) to its StreamlitPage object
    (from st.Page), so navigation goes through Streamlit's real page-link
    mechanism instead of a raw <a href> (which triggers a full browser
    reload that Streamlit's client router doesn't recognize as a valid
    page, producing a "Page not found" dialog)."""
    active = active_url_path or "home"
    logo_uri = _logo_data_uri()
    brand_html = (
        f'<img class="tn-logo-img" src="{logo_uri}" alt="Logo">'
        if logo_uri else
        '<span class="tn-logo-text">L2</span>'
    )

    cols = st.columns([0.16] + [0.1] * len(_NAV_ITEMS) + [1.0])

    with cols[0]:
        st.markdown(
            '<div class="tn-row-tag" style="display:none"></div>'
            f'<div class="tn-brand">{brand_html}'
            '<span class="tn-brand-sep"></span>'
            '<span class="tn-wordmark">L2 &middot; EVS</span></div>',
            unsafe_allow_html=True,
        )

    for i, (key, label, icon) in enumerate(_NAV_ITEMS, start=1):
        with cols[i]:
            with st.container():
                if active == key:
                    st.markdown('<div class="tn-active-tag" style="display:none"></div>', unsafe_allow_html=True)
                st.page_link(pages[key], label=label, icon=icon)

    with cols[-1]:
        theme = st.session_state.get("theme", "dark")
        icon, tooltip = ("☀️", "Switch to light mode") if theme == "dark" else ("🌙", "Switch to dark mode")
        if st.button(icon, key="theme_toggle_btn", help=tooltip):
            st.session_state["theme"] = "light" if theme == "dark" else "dark"
            st.rerun()


def card_open(title: str = "") -> str:
    title_html = f'<div class="card-title">{title}</div>' if title else ""
    return f'<div class="card">{title_html}'


def card_close() -> str:
    return '</div>'


def srow(label: str, value: str, cls: str = "") -> str:
    return (
        f'<div class="srow">'
        f'<span class="srow-label">{label}</span>'
        f'<span class="srow-val {cls}">{value}</span>'
        f'</div>'
    )


def relevance_badge(val: str) -> str:
    css = "badge-rel" if val == "Relevant" else "badge-notrel"
    label = val.upper() if val else "—"
    return f'<span class="badge {css}">[{label}]</span>'


def class_badge(val: str) -> str:
    css = {"SWA": "badge-swa", "eSWA": "badge-eswa", "ALC": "badge-alc"}.get(val, "badge-na")
    label = val.upper() if val else "—"
    return f'<span class="badge {css}">[{label}]</span>'


def spacer(px: int = 12):
    st.markdown(f'<div style="height:{px}px"></div>', unsafe_allow_html=True)


def panel_note(text: str, below: bool = False):
    """Short instructional caption placed above (default) or below a panel,
    explaining what that panel is for / how to use it."""
    cls = "panel-note below" if below else "panel-note"
    st.markdown(
        f'<div class="{cls}">'
        f'<span class="panel-note-marker">&rsaquo;</span>'
        f'<span class="panel-note-text">{text}</span>'
        f'</div>',
        unsafe_allow_html=True,
    )
