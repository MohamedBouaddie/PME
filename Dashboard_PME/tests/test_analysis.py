"""Analysis tests. Oracles from docs/DASHBOARD_AGENT_BRIEF.md sections 6 and 15."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from src import schemas
from src.analysis import alerts, comparison, kpis
from src.config import load_config
from src.ingest import csv_loader, join
from src.model import loader, predict

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "mesures_brutes.csv"
DS = ROOT / "data" / "raw" / "dataset_ia_clean.csv"


def _scored():
    raw, _ = csv_loader.load_raw_windows(RAW)
    ml, _ = csv_loader.load_ml_dataset(DS)
    ml = ml.rename(columns={schemas.TARGET_COLUMN: "target_actual"})
    ml = join.join_ml_samples(raw, ml)
    m = loader.load_model()
    ml["rf_prediction"] = predict.predict(m, ml).values
    ml["baseline_prediction"] = predict.baseline(ml).values
    return raw, ml


# --- KPIs -----------------------------------------------------------------


def test_utilization_formula():
    assert kpis.utilization_pct(2.0, 4.0) == 50.0


def test_scenario_medians_match_resultats():
    raw, _ = _scored()
    s = kpis.scenario_summary(raw)
    expected = {
        "faible": (1.003, 1.003, 0.457, 0.000),
        "moyen": (2.952, 2.952, 0.502, 0.000),
        "fort": (5.832, 4.291, 70.433, 27.285),
    }
    for scen, (off, echo, rtt, loss) in expected.items():
        row = s.loc[scen]
        # 0.001 tolerance: resultats.md uses half-up rounding, Python's round() is
        # half-even (e.g. true median 70.4325 -> 70.433 there, 70.432 here).
        assert abs(row.debit_offert_median - off) < 0.001
        assert abs(row.debit_echo_median - echo) < 0.001
        assert abs(row.rtt_moyen_median - rtt) < 0.001
        assert abs(row.perte_median - loss) < 0.001


def test_derived_availability_is_100_on_real_data():
    raw, _ = _scored()
    cfg = load_config()
    assert kpis.derived_availability_pct(raw, cfg["network"]["availability_loss_max_pct"]) == 100.0


# --- alerts ---------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected",
    [(74.9, None), (75, "warning"), (89.9, "warning"), (90, "critical"), (120, "critical")],
)
def test_classify_boundaries(value, expected):
    assert alerts.classify(value, 75, 90) == expected


def test_alerts_have_actual_and_predicted_sources():
    raw, ml = _scored()
    df = alerts.evaluate_alerts(raw, ml)
    assert set(df["source"]) == {"actual", "predicted"}
    assert (df["level"].isin(["warning", "critical"])).all()


def test_config_change_changes_alerts():
    raw, ml = _scored()
    base = len(alerts.evaluate_alerts(raw, ml, load_config()))
    cfg = load_config()
    cfg["alerts"]["utilization_pct"] = {"warning": 200, "critical": 300}
    assert len(alerts.evaluate_alerts(raw, ml, cfg)) < base


# --- comparison -----------------------------------------------------------


def test_improvement_pct_signs():
    assert comparison.improvement_pct(1.0, 2.0, "debit_echo_mbps") == 100.0   # higher better
    assert comparison.improvement_pct(10.0, 5.0, "rtt_moyen_ms") == 50.0      # lower better
    assert comparison.improvement_pct(5.0, 10.0, "rtt_moyen_ms") == -100.0    # degraded
    assert comparison.improvement_pct(20.0, 10.0, "perte_echo_pct") == 50.0


def test_summarize_before_after():
    df = pd.DataFrame(
        {
            "scenario": ["fort"] * 4,
            "phase": ["before", "before", "after", "after"],
            "rtt_moyen_ms": [80.0, 60.0, 40.0, 20.0],
            "debit_echo_mbps": [3.0, 3.0, 4.0, 4.0],
        }
    )
    s = comparison.summarize_before_after(df, ["rtt_moyen_ms", "debit_echo_mbps"]).set_index("metric")
    assert s.loc["rtt_moyen_ms", "before_mean"] == 70.0
    assert s.loc["rtt_moyen_ms", "after_mean"] == 30.0
    assert abs(s.loc["rtt_moyen_ms", "improvement_pct"] - 57.142857) < 0.01
    assert abs(s.loc["debit_echo_mbps", "improvement_pct"] - 33.333333) < 0.01


def test_headline():
    h = comparison.headline("fort", "rtt_moyen_ms", 70.4, 45.2)
    assert "fort" in h and "ms" in h and "→" in h and "−" in h
