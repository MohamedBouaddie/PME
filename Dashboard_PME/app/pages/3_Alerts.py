"""Page 3 : Alertes (données réelles). Mise en page uniquement."""

from __future__ import annotations

import streamlit as st

from src import ui
from src.analysis import alerts

METRIC_LABELS = {
    "utilization_pct": "Utilisation (%)",
    "rtt_mean_ms": "RTT moyen (ms)",
    "packet_loss_pct": "Pertes (%)",
}
LEVEL_LABELS = {"warning": "avertissement", "critical": "critique"}

ui.page_header("Alertes")

conn, cfg = ui.get_context()
sessions, scenarios, _ = ui.sidebar(conn, cfg, show_partition=False)
raw = ui.read_table(conn, "raw_windows")
ml = ui.read_table(conn, "ml_samples")
if raw.empty:
    st.info("Aucune donnée. Lancez `python scripts/run_pipeline.py`.")
    st.stop()

df = alerts.evaluate_alerts(raw, ml, cfg)
df = df[df["run_id"].isin(sessions) & df["scenario"].isin(scenarios)]

counts = alerts.severity_counts(df)
c = st.columns(2)
c[0].metric("Critiques", counts["critical"])
c[1].metric("Avertissements", counts["warning"])

st.divider()
st.subheader(f"Alertes ({len(df)})")
if df.empty:
    st.success("Aucune alerte pour cette sélection.")
else:
    labels = ui.session_labels(raw)
    disp = df.copy()
    disp["run_id"] = disp["run_id"].map(labels).fillna(disp["run_id"])
    disp["metric"] = disp["metric"].map(METRIC_LABELS).fillna(disp["metric"])
    disp["level"] = disp["level"].map(LEVEL_LABELS).fillna(disp["level"])
    disp["source"] = disp["source"].replace({"actual": "réel", "predicted": "prédit"})
    disp = disp.rename(
        columns={
            "timestamp": "Horodatage",
            "run_id": "Session",
            "scenario": "Scénario",
            "metric": "Métrique",
            "value": "Valeur",
            "warning": "Seuil avertissement",
            "critical": "Seuil critique",
            "level": "Niveau",
            "source": "Source",
        }
    )
    st.dataframe(ui.format_table(disp), width="stretch", hide_index=True)

st.subheader("Règles")
st.json(cfg["alerts"])
st.caption("Heuristiques dérivées de trois types de scénario ; ce ne sont pas des objectifs de service validés.")
