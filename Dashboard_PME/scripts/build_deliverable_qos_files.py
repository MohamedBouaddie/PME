"""Build the two Person 1/2 files in ``data/raw/`` from the QoS campaign.

Sources (person 2, real before/after campaign) live in
``Optimisation tache4/livrable/``:

- ``01_AVANT_sans_qos.csv`` -> phase ``before``
- ``02_APRES_avec_qos.csv`` -> phase ``after``

Outputs (contracts in docs/DASHBOARD_AGENT_BRIEF.md sections 7.1 and 7.2):

- ``data/raw/measurements_qos.csv`` : one row per successful window.
- ``data/raw/optimization_actions.csv`` : one row per successful ``after`` run.

Only rows with ``statut == ok`` are kept. Failed rows carry no throughput or
latency, and the pipeline would reject them anyway.

``optimization_actions.csv`` has no Person 1 file. It is derived from the
applied ``after`` profiles. The mapping is documented below and must be
confirmed with Person 1/Person 2.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src import schemas
from src.analysis import comparison

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "Optimisation tache4" / "livrable"
OUT = ROOT / "data" / "raw"

# Scenario -> decision-engine condition (task_4_unzipped/decision_engine.py).
# The campaign applied one profile per scenario, just like the engine maps one
# condition to one profile.
SCENARIO_CONDITION = {
    "faible": "normal",            # -> STANDARD
    "moyen": "high_congestion",    # -> PROTECT_CRITICAL
    "fort": "severe_congestion",   # -> EMERGENCY
}

# Profile -> (DSCP class, visitor bandwidth cap %).
# DSCP class follows the brief's examples (EF/AF31/BE). The cap comes from the
# Packet Tracer table in task_4_unzipped/README.md (visitor column).
# shortcut: numbers copied from the README table, re-check them in Packet Tracer.
PROFILE_QOS = {
    "STANDARD": ("BE", 10.0),
    "PROTECT_CRITICAL": ("AF31", 5.0),
    "EMERGENCY": ("EF", 5.0),
}

MEASUREMENT_COLUMNS = [
    "timestamp", "scenario", "phase", "throughput_mbps", "latency_ms",
    "packet_loss_pct", "availability_pct", "policy_id",
]
ACTION_COLUMNS = [
    "timestamp", "condition", "predicted_echo_mbps", "policy_id", "qos_class",
    "bandwidth_limit_pct", "applied", "reason",
]

# Output metric -> (before/after column in 03_COMPARATIF.csv, p-value column).
# rtt_moyen_ms has no p-value in the source; the campaign tested p95 latency.
COMPARISON_METRICS = {
    "debit_echo_mbps": ("debit_moyen_mbps", "p_value_debit"),
    "rtt_moyen_ms": ("rtt_moyen_ms", None),
    "rtt_p95_ms": ("rtt_p95_ms", "p_value_p95"),
    "perte_echo_pct": ("perte_moyenne_pct", "p_value_perte"),
}
COMPARISON_COLUMNS = schemas.COMPARISON_SUMMARY_COLUMNS


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(SRC / name, sep=";", encoding="utf-8-sig")


def build_measurements() -> pd.DataFrame:
    frames = []
    for name in ("01_AVANT_sans_qos.csv", "02_APRES_avec_qos.csv"):
        df = _read(name)
        df = df[df["statut"] == "ok"].copy()
        out = pd.DataFrame({
            "timestamp": df["timestamp"],
            "scenario": df["scenario"],
            "phase": df["phase"],
            "throughput_mbps": df["debit_mesure_mbps"],
            "latency_ms": df["latency_avg_ms"],
            "packet_loss_pct": df["packet_loss_pct"],
            "availability_pct": df["availability_pct"],
            # Before has no QoS: clear the "sans_qos" marker.
            "policy_id": df["policy_id"].where(df["phase"] == "after", None),
        })
        frames.append(out)
    return pd.concat(frames, ignore_index=True)[MEASUREMENT_COLUMNS]


def build_actions() -> pd.DataFrame:
    df = _read("02_APRES_avec_qos.csv")
    df = df[(df["statut"] == "ok") & df["scenario"].isin(SCENARIO_CONDITION)]
    rows = []
    for row in df.itertuples():
        qos_class, cap = PROFILE_QOS.get(row.policy_id, (None, None))
        rows.append({
            "timestamp": row.timestamp,
            "condition": SCENARIO_CONDITION[row.scenario],
            "predicted_echo_mbps": None,  # the model prediction is not logged
            "policy_id": row.policy_id,
            "qos_class": qos_class,
            "bandwidth_limit_pct": cap,
            "applied": True,
            "reason": f"Profil {row.policy_id} appliqué (scénario {row.scenario}).",
        })
    return pd.DataFrame(rows, columns=ACTION_COLUMNS)


def build_comparison() -> pd.DataFrame:
    """Reshape 03_COMPARATIF.csv into one row per scenario and metric."""
    df = _read("03_COMPARATIF.csv")
    rows = []
    for scenario in ("faible", "moyen", "fort"):
        g = df[df["scenario"] == scenario]
        if g.empty:
            continue
        before = g[g["phase"] == "before"].iloc[0]
        after = g[g["phase"] == "after"].iloc[0]
        for metric, (col, pcol) in COMPARISON_METRICS.items():
            b, a = float(before[col]), float(after[col])
            rows.append({
                "scenario": scenario,
                "metric": metric,
                "before_mean": b,
                "after_mean": a,
                "improvement_pct": comparison.improvement_pct(b, a, metric),
                "p_value": float(after[pcol]) if pcol else None,
            })
    return pd.DataFrame(rows, columns=COMPARISON_COLUMNS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    measurements = build_measurements()
    actions = build_actions()
    summary = build_comparison()
    measurements.to_csv(OUT / "measurements_qos.csv", index=False, encoding="utf-8")
    actions.to_csv(OUT / "optimization_actions.csv", index=False, encoding="utf-8")
    summary.to_csv(OUT / "comparison_summary.csv", index=False, encoding="utf-8")
    print(f"[raw] measurements_qos.csv: {len(measurements)} rows")
    print(f"[raw] optimization_actions.csv: {len(actions)} rows")
    print(f"[raw] comparison_summary.csv: {len(summary)} rows")


if __name__ == "__main__":
    main()
