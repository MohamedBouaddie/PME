"""Page 2 : Prédictions (données réelles). Mise en page uniquement."""

from __future__ import annotations

import streamlit as st

from src import ui
from src.model import predict
from src.viz import charts

ui.page_header("Prédictions")

conn, cfg = ui.get_context()
sessions, scenarios, partitions = ui.sidebar(conn, cfg, show_partition=True)
ml = ui.read_table(conn, "ml_samples")
if ml.empty:
    st.info("Aucune prédiction. Lancez `python scripts/run_pipeline.py`.")
    st.stop()

st.subheader("Modèle vs référence (persistance)")
scores = predict.partition_scores(ml).rename(
    columns={"partition": "Partition", "n": "n", "rf_mae": "MAE forêt", "rf_rmse": "RMSE forêt", "baseline_mae": "MAE référence"}
)
scores["Partition"] = scores["Partition"].map(ui.PARTITION_LABELS).fillna(scores["Partition"])
st.dataframe(ui.format_table(scores), width="stretch", hide_index=True)
if predict.rf_trails_baseline(ml):
    st.error(
        "La forêt aléatoire est en retrait par rapport à la référence triviale (persistance) "
        "en validation et en test. Les scores d'entraînement sont en échantillon "
        "(calculés sur les données d'apprentissage)."
    )
else:
    st.success(
        "La forêt aléatoire égale ou dépasse la référence de persistance hors échantillon "
        "pour cette sélection. Les scores d'entraînement restent en échantillon."
    )

sel = ml[ml["run_id"].isin(sessions) & ml["target_scenario"].isin(scenarios) & ml["partition"].isin(partitions)]
if sel.empty:
    st.warning("Aucune prédiction pour cette sélection.")
    st.stop()

st.plotly_chart(charts.predictions_timeseries(sel, cfg["network"]["link_capacity_mbps"]), width="stretch")

cap = cfg["network"]["link_capacity_mbps"]
warn = cfg["alerts"]["utilization_pct"]["warning"]
flagged = sel[(sel["rf_prediction"] / cap * 100) >= warn]
st.caption(f"{len(flagged)} fenêtre(s) dont l'utilisation prédite atteint ou dépasse {warn} %.")
if not flagged.empty:
    labels = ui.session_labels(ui.read_table(conn, "raw_windows"))
    disp = flagged[["run_id", "fenetre", "target_scenario", "target_debut_utc", "rf_prediction", "baseline_prediction", "target_actual"]].copy()
    disp["run_id"] = disp["run_id"].map(labels).fillna(disp["run_id"])
    disp = disp.rename(
        columns={
            "run_id": "Session",
            "fenetre": "Fenêtre",
            "target_scenario": "Scénario cible",
            "target_debut_utc": "Horodatage cible",
            "rf_prediction": "Prédiction forêt",
            "baseline_prediction": "Référence",
            "target_actual": "Réel",
        }
    )
    st.dataframe(ui.format_table(disp), width="stretch", hide_index=True)

st.subheader("Résidus")
st.plotly_chart(charts.residuals(sel), width="stretch")
st.caption(
    "Le modèle prédit le débit écho, plafonné par le lien. Il signale la saturation "
    f"(proche de {cap:g} Mbit/s) mais ne dit pas de combien la charge offerte dépasse la capacité."
)
