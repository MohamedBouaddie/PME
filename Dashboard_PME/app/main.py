"""Point d'entrée Streamlit : définit la navigation entre les pages.

Pas de page d'accueil. La mise en page vit dans les fichiers de page.
Voir docs/DASHBOARD_AGENT_BRIEF.md section 9.
"""

from __future__ import annotations

import streamlit as st

from src import ui

ui.configure()

st.navigation(
    [
        st.Page("pages/1_Overview.py", title="Vue d'ensemble", default=True),
        st.Page("pages/2_Predictions.py", title="Prédictions"),
        st.Page("pages/3_Alerts.py", title="Alertes"),
        st.Page("pages/4_Optimization.py", title="Optimisation"),
        st.Page("pages/5_Before_After.py", title="Avant / Après"),
        st.Page("pages/6_Data_and_Limitations.py", title="Données & limites"),
    ]
).run()
