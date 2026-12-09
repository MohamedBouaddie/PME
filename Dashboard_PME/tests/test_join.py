"""Join tests (brief section 15: both joins match all 126 rows)."""

from __future__ import annotations

from pathlib import Path

import pytest

from src import schemas
from src.ingest import csv_loader, join

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "mesures_brutes.csv"
DS = ROOT / "data" / "raw" / "dataset_ia_clean.csv"


def _frames():
    raw, _ = csv_loader.load_raw_windows(RAW)
    ml, _ = csv_loader.load_ml_dataset(DS)
    return raw, ml.rename(columns={schemas.TARGET_COLUMN: "target_actual"})


def test_join_matches_all_126():
    raw, ml = _frames()
    out = join.join_ml_samples(raw, ml)
    assert len(out) == 126
    assert out["debut_utc"].notna().all()
    assert out["target_debut_utc"].notna().all()
    assert out["scenario"].isin(schemas.SCENARIOS).all()
    assert out["target_scenario"].isin(schemas.SCENARIOS).all()


def test_join_uses_next_window_for_target():
    raw, ml = _frames()
    row = join.join_ml_samples(raw, ml).iloc[0]
    cur = raw[(raw.run_id == row.run_id) & (raw.fenetre == row.fenetre)].iloc[0]
    tgt = raw[(raw.run_id == row.run_id) & (raw.fenetre == row.fenetre + 1)].iloc[0]
    assert row["debut_utc"] == cur["debut_utc"]
    assert row["target_debut_utc"] == tgt["debut_utc"]
    assert row["target_scenario"] == tgt["scenario"]


def test_join_raises_on_unmatched():
    raw, ml = _frames()
    ml = ml.copy()
    ml.loc[ml.index[0], "fenetre"] = 999  # no raw window at t=999 or t=1000
    with pytest.raises(ValueError):
        join.join_ml_samples(raw, ml)
