"""KPI and derived-metric computation.

Echo/offered throughput, RTT mean and p95, packet loss, utilization
(``debit_echo_mbps / link_capacity_mbps * 100``) and **derived** availability.
See docs/DASHBOARD_AGENT_BRIEF.md sections 6.1 and 6.3.
"""

from __future__ import annotations

import pandas as pd

from src.config import load_config

SCENARIO_ORDER = ["faible", "moyen", "fort"]


def utilization_pct(echo_mbps: pd.Series | float, capacity_mbps: float) -> pd.Series | float:
    """Utilization = echo throughput / link capacity × 100."""
    return echo_mbps / capacity_mbps * 100


def derived_availability_pct(df: pd.DataFrame, loss_max_pct: float) -> float:
    """Share of windows with ``perte_echo_pct < loss_max_pct`` (derived, not measured)."""
    if df.empty:
        return float("nan")
    return float((df["perte_echo_pct"] < loss_max_pct).mean() * 100)


def scenario_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Per-scenario medians; reproduces ``data/reference/resultats.md``."""
    summary = df.groupby("scenario").agg(
        fenetres=("fenetre", "size"),
        debit_offert_median=("debit_offert_mbps", "median"),
        debit_echo_median=("debit_echo_mbps", "median"),
        rtt_moyen_median=("rtt_moyen_ms", "median"),
        perte_median=("perte_echo_pct", "median"),
    )
    order = [s for s in SCENARIO_ORDER if s in summary.index]
    return summary.reindex(order)


def kpi_cards(df: pd.DataFrame, cfg: dict | None = None) -> dict[str, float]:
    """Headline KPIs for a window selection."""
    cfg = cfg or load_config()
    cap = cfg["network"]["link_capacity_mbps"]
    loss_max = cfg["network"]["availability_loss_max_pct"]
    echo = df["debit_echo_mbps"].mean()
    return {
        "debit_echo_mbps": float(echo),
        "debit_offert_mbps": float(df["debit_offert_mbps"].mean()),
        "rtt_moyen_ms": float(df["rtt_moyen_ms"].mean()),
        "rtt_p95_ms": float(df["rtt_p95_ms"].mean()),
        "perte_echo_pct": float(df["perte_echo_pct"].mean()),
        "utilization_pct": float(utilization_pct(echo, cap)),
        "availability_pct": derived_availability_pct(df, loss_max),
    }


def dataset_facts(raw: pd.DataFrame, ml: pd.DataFrame) -> dict[str, int]:
    """Counts for the Data & Limitations page, read from the stored tables."""
    facts: dict[str, int] = {}
    if not raw.empty:
        facts["fenetres"] = len(raw)
        facts["sessions"] = int(raw["run_id"].nunique())
        facts["fenetres_par_session"] = int(raw.groupby("run_id").size().max())
        facts["scenarios"] = int(raw["scenario"].nunique())
    if not ml.empty:
        facts["entrainement"] = int((ml["partition"] == "entrainement").sum())
        facts["validation"] = int((ml["partition"] == "validation").sum())
        facts["test"] = int((ml["partition"] == "test").sum())
    return facts
