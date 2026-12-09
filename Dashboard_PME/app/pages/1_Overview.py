"""Page 1 : Vue d'ensemble (données réelles). Mise en page uniquement."""

from __future__ import annotations

import streamlit as st

from src import ui
from src.analysis import kpis
from src.viz import charts

ui.page_header("Vue d'ensemble")

conn, cfg = ui.get_context()
cap = cfg["network"]["link_capacity_mbps"]
loss_max = cfg["network"]["availability_loss_max_pct"]
sessions, scenarios, _ = ui.sidebar(conn, cfg, show_partition=False)
raw = ui.read_table(conn, "raw_windows")
if raw.empty:
    st.info("Aucune donnée. Lancez `python scripts/run_pipeline.py`.")
    st.stop()

sel = raw[raw["run_id"].isin(sessions) & raw["scenario"].isin(scenarios)]
if sel.empty:
    st.warning("Aucune fenêtre pour cette sélection.")
    st.stop()

cards = kpis.kpi_cards(sel, cfg)
top = st.columns(4)
top[0].metric("Débit écho (Mbit/s)", f"{cards['debit_echo_mbps']:.3f}", help="Débit écho moyen de la sélection")
top[1].metric("Débit offert (Mbit/s)", f"{cards['debit_offert_mbps']:.3f}", help="Charge offerte moyenne")
top[2].metric("Utilisation (%)", f"{cards['utilization_pct']:.1f}", help=f"Débit écho / plafond de {cap:g} Mbit/s")
top[3].metric("Disponibilité % (dérivée)", f"{cards['availability_pct']:.1f}", help=f"Part des fenêtres avec pertes sous {loss_max:g} %")
mid = st.columns(3)
mid[0].metric("RTT moyen (ms)", f"{cards['rtt_moyen_ms']:.3f}")
mid[1].metric("RTT p95 (ms)", f"{cards['rtt_p95_ms']:.3f}")
mid[2].metric("Pertes (%)", f"{cards['perte_echo_pct']:.3f}")

st.divider()
st.plotly_chart(charts.throughput_timeseries(sel, cap), width="stretch")
log_rtt = st.toggle("Échelle log pour le RTT", value=False)
st.plotly_chart(charts.rtt_loss_timeseries(sel, log_rtt=log_rtt), width="stretch")

st.subheader("Médianes par scénario")
summary = kpis.scenario_summary(raw[raw["scenario"].isin(scenarios)]).reset_index()
summary = summary.rename(
    columns={
        "scenario": "Scénario",
        "fenetres": "Fenêtres",
        "debit_offert_median": "Débit offert médian",
        "debit_echo_median": "Débit écho médian",
        "rtt_moyen_median": "RTT moyen médian",
        "perte_median": "Pertes médianes",
    }
)
st.dataframe(ui.format_table(summary), width="stretch", hide_index=True)
st.caption(f"La disponibilité est dérivée (part des fenêtres avec pertes sous {loss_max:g} %).")
