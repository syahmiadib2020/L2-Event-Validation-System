"""
Automated L2 Event Validation and Reporting System

Run: streamlit run app.py
"""

import streamlit as st
from database import init_db

init_db()

st.set_page_config(
    page_title="L2 Event Validation System",
    page_icon="🚗",
    layout="wide",
)
from views import home, analysis, event_history, report_view
from styles import inject_global_css, inject_theme_style, render_top_nav

st.session_state.setdefault("theme", "dark")

# Injected once here, above pg.run() — outside the part of the tree that
# Streamlit tears down and rebuilds on every page switch. Calling this inside
# each view's render() instead (as before) meant the <style> element itself
# was unmounted/remounted on every navigation, causing a visible flash of
# unstyled defaults between pages.
inject_global_css()
inject_theme_style()

pages = {
    "home":          st.Page(home.render,          title="Dashboard",      url_path="home",        default=True),
    "analysis":      st.Page(analysis.render,      title="Analysis",       url_path="analysis"),
    "event-history": st.Page(event_history.render, title="Event History",  url_path="event-history"),
    "report-view":   st.Page(report_view.render,   title="Report View",    url_path="report-view"),
}
pg = st.navigation(list(pages.values()), position="hidden")
render_top_nav(pg.url_path, pages)
pg.run()
