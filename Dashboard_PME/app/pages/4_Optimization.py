"""Page 4 : Optimisation (synthétique tant que la Personne 1 n'a pas livré)."""

from __future__ import annotations

import streamlit as st

from src import ui
from src.viz import charts

ui.page_header("Optimisation")

conn, cfg = ui.get_context()
ui.sidebar(conn, cfg, show_partition=False)
ui.synthetic_banner(conn)

actions = ui.read_table(conn, "optimization_actions")
if actions.empty:
    st.info("Aucune action. Lancez `python scripts/generate_placeholder_qos_data.py` puis `python scripts/run_pipeline.py`.")
    st.stop()

c = st.columns(2)
c[0].metric("Actions", len(actions))
c[1].metric("Appliquées", int(actions["applied"].fillna(0).sum()) if "applied" in actions else 0)

st.divider()
st.plotly_chart(charts.actions_counts(actions), width="stretch")

st.subheader("Répartition par condition et politique")
counts = actions.groupby(["condition", "policy_id", "qos_class"]).size().reset_index(name="n")
counts = counts.rename(columns={"condition": "Condition", "policy_id": "Politique", "qos_class": "Classe QoS", "n": "n"})
st.dataframe(ui.format_table(counts), width="stretch", hide_index=True)

st.subheader("Actions")
timeline = actions.sort_values("timestamp").rename(
    columns={
        "timestamp": "Horodatage",
        "condition": "Condition",
        "predicted_echo_mbps": "Débit écho prédit",
        "policy_id": "Politique",
        "qos_class": "Classe QoS",
        "bandwidth_limit_pct": "Limite (%)",
        "applied": "Appliquée",
        "reason": "Motif",
    }
)
st.dataframe(ui.format_table(timeline), width="stretch", hide_index=True)
