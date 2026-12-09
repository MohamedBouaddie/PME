"""Model tests. Oracles come from docs/DASHBOARD_AGENT_BRIEF.md sections 4.3 and 5.3."""

from __future__ import annotations

from pathlib import Path

import pytest

from src import schemas
from src.ingest import csv_loader, join
from src.model import loader, predict

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "mesures_brutes.csv"
DS = ROOT / "data" / "raw" / "dataset_ia_clean.csv"


def _ml():
    raw, _ = csv_loader.load_raw_windows(RAW)
    ml, _ = csv_loader.load_ml_dataset(DS)
    ml = ml.rename(columns={schemas.TARGET_COLUMN: "target_actual"})
    return join.join_ml_samples(raw, ml)


def test_loader_features_and_version():
    m = loader.load_model()
    assert m.feature_names == schemas.FEATURE_COLUMNS
    assert m.pickle_sklearn_version == "1.9.1"
    assert m.version_matches


def test_scores_match_published():
    m = loader.load_model()
    ml = _ml()
    ml["rf_prediction"] = predict.predict(m, ml).values
    ml["baseline_prediction"] = predict.baseline(ml).values
    s = {r.partition: r for r in predict.partition_scores(ml).itertuples()}
    assert abs(s["validation"].rf_mae - 0.6454) < 0.002
    assert abs(s["test"].rf_mae - 0.8090) < 0.002
    assert abs(s["entrainement"].rf_mae - 0.3079) < 0.002
    assert abs(s["validation"].baseline_mae - 0.2898) < 0.002
    assert abs(s["test"].baseline_mae - 0.4681) < 0.002


def test_rf_does_not_beat_baseline_out_of_sample():
    m = loader.load_model()
    ml = _ml()
    ml["rf_prediction"] = predict.predict(m, ml).values
    ml["baseline_prediction"] = predict.baseline(ml).values
    s = {r.partition: r for r in predict.partition_scores(ml).itertuples()}
    assert s["validation"].rf_mae > s["validation"].baseline_mae
    assert s["test"].rf_mae > s["test"].baseline_mae


def test_predict_rejects_missing_columns():
    m = loader.load_model()
    with pytest.raises(predict.FeatureError):
        predict.predict(m, _ml().drop(columns=["rtt_moyen_ms"]))


def test_predict_rejects_reordered_columns():
    m = loader.load_model()
    ml = _ml()
    cols = list(ml.columns)
    i, j = cols.index("debit_offert_mbps"), cols.index("flux_udp")
    cols[i], cols[j] = cols[j], cols[i]
    with pytest.raises(predict.FeatureError):
        predict.predict(m, ml[cols])
