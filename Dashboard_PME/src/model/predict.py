"""Prediction and the persistence baseline.

``predict`` rejects frames that are missing feature columns or that present them
out of order. ``baseline`` implements the trivial "next = last observed" rule so
both can be plotted and scored. See docs/DASHBOARD_AGENT_BRIEF.md sections 5.2, 5.4.
"""

from __future__ import annotations

import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error

from src import schemas
from src.model.loader import LoadedModel


class FeatureError(ValueError):
    """Raised when a feature frame is missing or has reordered columns."""


def _feature_frame(frame: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in schemas.FEATURE_COLUMNS if c not in frame.columns]
    if missing:
        raise FeatureError(f"missing feature columns: {missing}")
    present = [c for c in frame.columns if c in schemas.FEATURE_COLUMNS]
    if present != schemas.FEATURE_COLUMNS:
        raise FeatureError("feature columns are not in the expected order")
    return frame[schemas.FEATURE_COLUMNS]


def predict(model: LoadedModel, frame: pd.DataFrame) -> pd.Series:
    """Random Forest prediction of the next window's echo throughput (Mbit/s)."""
    x = _feature_frame(frame)
    return pd.Series(model.model.predict(x), index=frame.index, name="rf_prediction")


def baseline(frame: pd.DataFrame) -> pd.Series:
    """Persistence baseline: next window = current window's ``debit_echo_mbps``."""
    return pd.Series(frame["debit_echo_mbps"], index=frame.index, name="baseline_prediction")


def partition_scores(ml: pd.DataFrame) -> pd.DataFrame:
    """MAE/RMSE for RF and MAE for the baseline, per partition."""
    rows = []
    for part, g in ml.groupby("partition"):
        rows.append(
            {
                "partition": part,
                "n": len(g),
                "rf_mae": mean_absolute_error(g["target_actual"], g["rf_prediction"]),
                "rf_rmse": mean_squared_error(g["target_actual"], g["rf_prediction"]) ** 0.5,
                "baseline_mae": mean_absolute_error(g["target_actual"], g["baseline_prediction"]),
            }
        )
    return pd.DataFrame(rows).sort_values("partition").reset_index(drop=True)


def rf_trails_baseline(ml: pd.DataFrame) -> bool:
    """True if the RF MAE exceeds the baseline MAE on every out-of-sample partition.

    Partitions whose target the model learned from (``entrainement``) are excluded,
    because their scores are in-sample.
    """
    scores = partition_scores(ml)
    out_of_sample = scores[scores["partition"].isin(["validation", "test"])]
    if out_of_sample.empty:
        return False
    return bool((out_of_sample["rf_mae"] > out_of_sample["baseline_mae"]).all())
