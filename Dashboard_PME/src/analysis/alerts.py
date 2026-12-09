"""Rule-based alerting on actual metrics and predicted utilization.

Thresholds come from ``config.yaml`` (brief section 6.2). Each alert records
whether it came from an **actual** reading or a **prediction**.
"""

from __future__ import annotations

import pandas as pd

from src.config import load_config

ALERT_COLUMNS = [
    "timestamp",
    "run_id",
    "scenario",
    "metric",
    "value",
    "warning",
    "critical",
    "level",
    "source",
]


def classify(value: float, warning: float, critical: float) -> str | None:
    """Return ``"critical"``, ``"warning"`` or ``None`` (boundaries inclusive)."""
    if value >= critical:
        return "critical"
    if value >= warning:
        return "warning"
    return None


def _row(ts, run_id, scenario, metric, value, thr, source, level) -> dict:
    return {
        "timestamp": ts,
        "run_id": run_id,
        "scenario": scenario,
        "metric": metric,
        "value": float(value),
        "warning": thr["warning"],
        "critical": thr["critical"],
        "level": level,
        "source": source,
    }


def evaluate_alerts(raw: pd.DataFrame, ml: pd.DataFrame, cfg: dict | None = None) -> pd.DataFrame:
    """Alerts on actual metrics (raw windows) and predicted utilization (ml_samples)."""
    cfg = cfg or load_config()
    cap = cfg["network"]["link_capacity_mbps"]
    a = cfg["alerts"]
    rows: list[dict] = []

    for r in raw.itertuples():
        checks = [
            ("utilization_pct", r.debit_echo_mbps / cap * 100, "utilization_pct"),
            ("rtt_mean_ms", r.rtt_moyen_ms, "rtt_mean_ms"),
            ("packet_loss_pct", r.perte_echo_pct, "packet_loss_pct"),
        ]
        for metric, value, key in checks:
            level = classify(value, a[key]["warning"], a[key]["critical"])
            if level:
                rows.append(_row(r.debut_utc, r.run_id, r.scenario, metric, value, a[key], "actual", level))

    for r in ml.itertuples():
        value = r.rf_prediction / cap * 100
        level = classify(value, a["utilization_pct"]["warning"], a["utilization_pct"]["critical"])
        if level:
            rows.append(
                _row(r.target_debut_utc, r.run_id, r.target_scenario, "utilization_pct", value,
                     a["utilization_pct"], "predicted", level)
            )

    return pd.DataFrame(rows, columns=ALERT_COLUMNS)


def severity_counts(alerts: pd.DataFrame) -> dict[str, int]:
    """Alert counts by level."""
    counts = alerts["level"].value_counts().to_dict() if not alerts.empty else {}
    return {"critical": counts.get("critical", 0), "warning": counts.get("warning", 0)}
