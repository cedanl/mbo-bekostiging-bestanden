"""Streamlit-app entrypoint."""

import streamlit as st

from mbo_bekostiging_bestanden.foutmelding import (
    OPSTARTMELDING,
    begin_opdracht,
    init_foutmelding,
    meld_fout,
)

# De standaardpagina heeft url_path "" (Streamlit); in een melding heet ze zo.
STANDAARDPAGINA = "home"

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
# Elke Streamlit-run is een eigen opdracht: de context van de vorige run telt
# niet mee in een melding (#486).
begin_opdracht("app", pg.url_path or STANDAARDPAGINA)
try:
    pg.run()
except Exception as fout:
    # Streamlit toont de fout zelf; hier alleen melden als dat aan staat (#484).
    meld_fout(fout)
    raise
