"""Comparaison avant / après.

``improvement_pct`` est signé de sorte que **positif = mieux**, quelle que soit
la métrique. Utilise ``comparison_summary.csv`` de la Personne 2 (et ses p-values)
si fourni ; sinon ne calcule que les moyennes et les écarts relatifs.
Voir docs/DASHBOARD_AGENT_BRIEF.md section 7.2.
"""

from __future__ import annotations

import math

import pandas as pd

# Métriques où une valeur plus basse est meilleure.
LOWER_IS_BETTER = {"rtt_moyen_ms", "rtt_p95_ms", "perte_echo_pct"}
UNITS = {
    "debit_echo_mbps": "Mbit/s",
    "debit_offert_mbps": "Mbit/s",
    "rtt_moyen_ms": "ms",
    "rtt_p95_ms": "ms",
    "perte_echo_pct": "%",
}
LABELS = {
    "debit_echo_mbps": "Débit écho",
    "debit_offert_mbps": "Débit offert",
    "rtt_moyen_ms": "RTT moyen",
    "rtt_p95_ms": "RTT p95",
    "perte_echo_pct": "Pertes",
}

SUMMARY_COLUMNS = ["scenario", "metric", "before_mean", "after_mean", "improvement_pct"]


def higher_is_better(metric: str) -> bool:
    return metric not in LOWER_IS_BETTER


def improvement_pct(before: float, after: float, metric: str) -> float:
    """Écart relatif, positif = amélioration."""
    if before is None or math.isnan(before) or before == 0:
        return float("nan")
    delta = (after - before) / abs(before) * 100
    return delta if higher_is_better(metric) else -delta


def summarize_before_after(measurements: pd.DataFrame, metrics: list[str]) -> pd.DataFrame:
    """Moyennes par scénario/métrique à partir d'un tableau avec une colonne ``phase``."""
    rows = []
    for scenario, g in measurements.groupby("scenario"):
        for m in metrics:
            b = g.loc[g["phase"] == "before", m].mean()
            a = g.loc[g["phase"] == "after", m].mean()
            rows.append(
                {
                    "scenario": scenario,
                    "metric": m,
                    "before_mean": b,
                    "after_mean": a,
                    "improvement_pct": improvement_pct(b, a, m),
                }
            )
    return pd.DataFrame(rows, columns=SUMMARY_COLUMNS)


def has_pvalues(summary: pd.DataFrame) -> bool:
    """Vrai si le résumé de la Personne 2 porte des p-values exploitables."""
    return "p_value" in summary.columns and summary["p_value"].notna().any()


def headline(scenario: str, metric: str, before: float, after: float) -> str:
    """Phrase lisible, ex. « RTT moyen en fort : 70.4 ms → 45.2 ms (−35.8 %) »."""
    label = LABELS.get(metric, metric)
    unit = UNITS.get(metric, "")
    rel = (after - before) / abs(before) * 100 if before else float("nan")
    sign = "−" if rel < 0 else "+"
    return f"{label} en {scenario} : {before:.1f} {unit} → {after:.1f} {unit} ({sign}{abs(rel):.1f} %)"
