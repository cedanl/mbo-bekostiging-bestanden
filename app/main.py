"""Streamlit-app entrypoint."""

import streamlit as st

from mbo_bekostiging_bestanden.foutmelding import (
    OPSTARTMELDING,
    init_foutmelding,
    meld_fout,
)

st.set_page_config(
    page_title="MBO-bekostigingsbestanden",
    page_icon="📊",
    layout="wide",
)

pg = st.navigation(
    [
        st.Page("pages/home.py", title="Home", default=True),
        st.Page("pages/werkbare_data.py", title="Werkbare data"),
        st.Page("pages/analysemodel.py", title="Analysemodel"),
        st.Page("pages/dashboard.py", title="Dashboard"),
    ],
    position="sidebar",
)
if init_foutmelding():
    st.sidebar.caption(OPSTARTMELDING)
try:
    pg.run()
except Exception as fout:
    # Streamlit toont de fout zelf; hier alleen melden als dat aan staat (#484).
    meld_fout(fout)
    raise
