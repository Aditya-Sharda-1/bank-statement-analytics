"""Run from the project root with python -m streamlit run app.py."""

from base64 import b64encode
from copy import copy
from pathlib import Path

import streamlit as st
from statement_ui.session import Desk

st.set_page_config(
    page_title="Statement Analytics", layout="wide", initial_sidebar_state="collapsed"
)
ASSETS = Path(__file__).resolve().parent / "statement_ui"
FONT = b64encode((ASSETS / "inter.woff2").read_bytes()).decode()
st.markdown(
    """<style>
@font-face{font-family:DeskInter;src:url(data:font/woff2;base64,"""
    + FONT
    + """) format('woff2');font-weight:100 900}
[data-testid="stHeader"],[data-testid="stToolbar"],[data-testid="stStatusWidget"],#MainMenu,footer{display:none!important}
[data-testid="stMainBlockContainer"],.block-container{padding:0!important;max-width:none!important}
[data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"]{gap:0!important}
[data-testid="stAppViewContainer"],[data-testid="stApp"]{background:#f5f7f9}
</style>""",
    unsafe_allow_html=True,
)

dashboard = st.components.v2.component(
    "statement_desk",
    html='<div id="desk"></div>',
    css=(ASSETS / "desk.css").read_text(encoding="utf-8"),
    js=(ASSETS / "desk.js").read_text(encoding="utf-8"),
)
state = st.session_state
if "workspace" not in state:
    state.workspace = Desk()
    state.serial = 0


def respond():
    event = st.session_state.panel.action
    if not event:
        return
    current = st.session_state.workspace
    if event.get("token") != current.token:
        return
    try:
        updated, extra = copy(current).change(event)
        st.session_state.workspace = updated
        st.session_state.message = extra
    except Exception:
        # Never interpolate uploaded values, filenames or raw exceptions.
        st.session_state.message = {
            "error": {
                "filters": "Check both dates, the minimum amount and the number of rows.",
                "confirm": "Choose an unused debit and an equal credit on the same or a later date.",
                "pair-filter": "Enter a positive amount or leave it blank for all amounts.",
                "budget": "Enter a nonnegative amount for funds and unpaid bills, or leave them blank.",
                "category": "Choose an existing transaction and a category up to 60 characters.",
                "export": "Export failed. Try a shorter date range.",
            }.get(
                event.get("kind"),
                "Could not complete that action. Check the CSV and import settings.",
            )
        }
    st.session_state.serial += 1


dashboard(
    key="panel",
    data={**state.workspace.view(), "serial": state.serial, **state.pop("message", {})},
    on_action_change=respond,
)
