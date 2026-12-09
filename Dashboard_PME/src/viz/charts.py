"""Générateurs de graphiques Plotly. Les données sont préparées dans ``src/analysis``.
Voir docs/DASHBOARD_AGENT_BRIEF.md section 9.
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

SCENARIO_COLORS = {"faible": "#16a34a", "moyen": "#f59e0b", "fort": "#dc2626"}
CAP_COLOR = "#dc2626"
_LAYOUT = {
    "template": "plotly_white",
    "height": 380,
    "margin": {"l": 10, "r": 10, "t": 30, "b": 10},
    "legend": {"orientation": "h", "y": -0.2},
    "font": {"family": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif", "color": "#0f172a"},
    "colorway": ["#2563eb", "#16a34a", "#f59e0b", "#7c3aed", "#dc2626"],
}


def _sorted_time(df: pd.DataFrame, xcol: str) -> pd.DataFrame:
    d = df.copy()
    d[xcol] = pd.to_datetime(d[xcol])
    return d.sort_values(xcol)


def _scenario_bands(fig, df: pd.DataFrame, xcol: str):
    """Colore en arrière-plan les blocs de scénario contigus."""
    if df.empty:
        return fig
    d = df.sort_values(xcol).reset_index(drop=True)
    start, scen = d[xcol].iloc[0], d["scenario"].iloc[0]
    for i in range(1, len(d)):
        if d["scenario"].iloc[i] != scen:
            fig.add_vrect(x0=start, x1=d[xcol].iloc[i], fillcolor=SCENARIO_COLORS.get(scen, "#ccc"), opacity=0.10, line_width=0)
            start, scen = d[xcol].iloc[i], d["scenario"].iloc[i]
    fig.add_vrect(x0=start, x1=d[xcol].iloc[-1], fillcolor=SCENARIO_COLORS.get(scen, "#ccc"), opacity=0.10, line_width=0)
    return fig


def throughput_timeseries(df: pd.DataFrame, cap_mbps: float, xcol: str = "debut_utc"):
    """Débit offert vs écho, avec la ligne de plafond et les bandes de scénario."""
    d = _sorted_time(df, xcol)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d[xcol], y=d["debit_offert_mbps"], name="Offert", mode="lines+markers", line={"color": "#2563eb", "width": 2}, marker={"size": 4}))
    fig.add_trace(go.Scatter(x=d[xcol], y=d["debit_echo_mbps"], name="Écho", mode="lines+markers", line={"color": "#16a34a", "width": 2}, marker={"size": 4}))
    fig.add_hline(y=cap_mbps, line_dash="dash", line_color=CAP_COLOR, annotation_text=f"plafond {cap_mbps} Mbit/s", annotation_position="top left")
    fig.update_layout(**_LAYOUT, yaxis_title="Mbit/s")
    return _scenario_bands(fig, d, xcol)


def rtt_loss_timeseries(df: pd.DataFrame, xcol: str = "debut_utc", log_rtt: bool = False):
    """RTT moyen/p95 (échelle log optionnelle) et pertes sur un second axe."""
    d = _sorted_time(df, xcol)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d[xcol], y=d["rtt_moyen_ms"], name="RTT moyen (ms)", line={"color": "#7c3aed", "width": 2}))
    fig.add_trace(go.Scatter(x=d[xcol], y=d["rtt_p95_ms"], name="RTT p95 (ms)", line={"color": "#a78bfa", "width": 2, "dash": "dot"}))
    fig.add_trace(go.Bar(x=d[xcol], y=d["perte_echo_pct"], name="Pertes (%)", yaxis="y2", marker_color="#fca5a5"))
    fig.update_layout(
        **_LAYOUT,
        yaxis={"title": "RTT (ms)", "type": "log" if log_rtt else "linear"},
        yaxis2={"title": "Pertes (%)", "overlaying": "y", "side": "right", "showgrid": False},
    )
    return fig


def predictions_timeseries(df: pd.DataFrame, cap_mbps: float, xcol: str = "target_debut_utc"):
    """Réel (fenêtre suivante) vs forêt aléatoire vs référence de persistance."""
    d = _sorted_time(df, xcol)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=d[xcol], y=d["target_actual"], name="Réel (fenêtre suivante)", mode="markers", marker={"color": "#0f172a", "size": 6}))
    fig.add_trace(go.Scatter(x=d[xcol], y=d["rf_prediction"], name="Forêt aléatoire", line={"color": "#2563eb", "width": 2}))
    fig.add_trace(go.Scatter(x=d[xcol], y=d["baseline_prediction"], name="Référence (persistance)", line={"color": "#f59e0b", "width": 2, "dash": "dash"}))
    fig.add_hline(y=cap_mbps, line_dash="dash", line_color=CAP_COLOR)
    fig.update_layout(**_LAYOUT, yaxis_title="Débit écho (Mbit/s)")
    return fig


def residuals(df: pd.DataFrame, xcol: str = "target_debut_utc"):
    """Résidus de la forêt aléatoire (réel − prédit)."""
    d = _sorted_time(df, xcol)
    residual = d["target_actual"] - d["rf_prediction"]
    colors = ["#2563eb" if v >= 0 else "#dc2626" for v in residual]
    fig = go.Figure(go.Bar(x=d[xcol], y=residual, marker_color=colors))
    fig.update_layout(**_LAYOUT, yaxis_title="réel − forêt (Mbit/s)")
    return fig


def before_after_bars(summary: pd.DataFrame, metric: str, ylabel: str = ""):
    """Barres groupées avant/après par scénario pour une métrique."""
    d = summary[summary["metric"] == metric].set_index("scenario")
    d = d.reindex([s for s in ["faible", "moyen", "fort"] if s in d.index]).reset_index()
    fig = go.Figure()
    fig.add_trace(go.Bar(x=d["scenario"], y=d["before_mean"], name="avant", marker_color="#94a3b8"))
    fig.add_trace(go.Bar(x=d["scenario"], y=d["after_mean"], name="après", marker_color="#2563eb"))
    fig.update_layout(**_LAYOUT, barmode="group", yaxis_title=ylabel or metric)
    return fig


def actions_counts(actions: pd.DataFrame):
    """Actions par condition, empilées par classe QoS."""
    fig = go.Figure()
    if actions.empty:
        return fig
    counts = actions.groupby(["condition", "qos_class"]).size().reset_index(name="n")
    for qclass, g in counts.groupby("qos_class"):
        fig.add_trace(go.Bar(x=g["condition"], y=g["n"], name=qclass))
    fig.update_layout(**_LAYOUT, barmode="stack", yaxis_title="actions")
    return fig
