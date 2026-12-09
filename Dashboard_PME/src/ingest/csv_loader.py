"""CSV loading and validation for the delivered real files.

Loads ``mesures_brutes.csv`` (brief section 4.1) and ``dataset_ia_clean.csv``
(section 4.2), validates them, and returns a ``(valid, rejected)`` pair of
DataFrames. Rejected rows carry a ``reason`` column; the caller writes them to
``data/processed/rejected_rows.csv``.

Validation rules (brief section 8): required columns present; ``scenario`` in
{faible, moyen, fort}; loss 0..100; throughput/RTT/counts non-negative;
``debut_utc`` parseable; no duplicate ``(run_id, fenetre)``.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

from src import schemas

PARTITIONS = {"entrainement", "validation", "test"}

# Numeric columns that must be present and non-negative in mesures_brutes.csv.
_RAW_NUMERIC = [
    "duree_s",
    "debit_cible_mbps",
    "flux_udp",
    "paquets_envoyes",
    "echos_recus",
    "debit_offert_mbps",
    "debit_echo_mbps",
    "rtt_moyen_ms",
    "rtt_p95_ms",
    "perte_echo_pct",
    "cpu_client_pct_un_coeur",
]


class SchemaError(ValueError):
    """Raised when a required column is missing (a whole-file failure)."""


def _require_columns(df: pd.DataFrame, required: list[str], name: str) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise SchemaError(f"{name}: missing required columns: {missing}")


def _append(reasons: pd.Series, mask: pd.Series, msg: str) -> pd.Series:
    """Append ``msg`` to every row where ``mask`` is True."""
    return reasons.mask(mask.fillna(True), reasons + msg + "; ")


def _split(df: pd.DataFrame, reasons: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    ok = reasons.eq("")
    good = df[ok].reset_index(drop=True)
    bad = df[~ok].reset_index(drop=True)
    bad["reason"] = reasons[~ok].str.rstrip("; ").values
    return good, bad


def load_raw_windows(path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load and validate ``mesures_brutes.csv``."""
    df = pd.read_csv(path)
    _require_columns(df, schemas.RAW_COLUMNS, "mesures_brutes.csv")
    df = df[schemas.RAW_COLUMNS].copy()

    reasons = pd.Series("", index=df.index, dtype=object)
    df["fenetre"] = pd.to_numeric(df["fenetre"], errors="coerce")
    for col in _RAW_NUMERIC:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    ts = pd.to_datetime(df["debut_utc"], errors="coerce", utc=True)
    reasons = _append(reasons, df["run_id"].isna() | df["run_id"].eq(""), "run_id missing")
    reasons = _append(reasons, df["fenetre"].isna(), "fenetre not numeric")
    reasons = _append(reasons, ~df["scenario"].isin(schemas.SCENARIOS), "scenario not in {faible,moyen,fort}")
    reasons = _append(reasons, ts.isna(), "debut_utc not parseable")
    for col in _RAW_NUMERIC:
        reasons = _append(reasons, df[col].isna(), f"{col} missing/not numeric")
        reasons = _append(reasons, df[col] < 0, f"{col} negative")
    reasons = _append(reasons, ~df["perte_echo_pct"].between(0, 100), "perte_echo_pct outside 0..100")
    reasons = _append(reasons, df.duplicated(["run_id", "fenetre"], keep="first"), "duplicate (run_id, fenetre)")

    good, bad = _split(df, reasons)
    good["fenetre"] = good["fenetre"].astype(int)
    return good, bad


def load_ml_dataset(path: str | Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load and validate ``dataset_ia_clean.csv``."""
    df = pd.read_csv(path)
    _require_columns(df, schemas.DATASET_COLUMNS, "dataset_ia_clean.csv")
    df = df[schemas.DATASET_COLUMNS].copy()

    reasons = pd.Series("", index=df.index, dtype=object)
    df["fenetre"] = pd.to_numeric(df["fenetre"], errors="coerce")
    for col in [*schemas.FEATURE_COLUMNS, schemas.TARGET_COLUMN]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    reasons = _append(reasons, df["run_id"].isna() | df["run_id"].eq(""), "run_id missing")
    reasons = _append(reasons, df["fenetre"].isna(), "fenetre not numeric")
    reasons = _append(reasons, ~df["partition"].isin(PARTITIONS), "partition not in {entrainement,validation,test}")
    for col in [*schemas.FEATURE_COLUMNS, schemas.TARGET_COLUMN]:
        reasons = _append(reasons, df[col].isna(), f"{col} missing/not numeric")
    reasons = _append(reasons, df.duplicated(["run_id", "fenetre"], keep="first"), "duplicate (run_id, fenetre)")

    good, bad = _split(df, reasons)
    good["fenetre"] = good["fenetre"].astype(int)
    return good, bad


def write_rejected(rejected: list[pd.DataFrame], out_path: str | Path) -> int:
    """Write all rejected rows (with a ``source_file`` column) to ``out_path``."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames = [r for r in rejected if not r.empty]
    if not frames:
        out.write_text("", encoding="utf-8")
        return 0
    combined = pd.concat(frames, ignore_index=True)
    combined.to_csv(out, index=False)
    return len(combined)


# --- not-yet-delivered inputs (Person 1 / Person 2) -----------------------


def _run_id(*parts: object) -> str:
    """Deterministic 32-char hex id for synthetic (scenario, phase) rows."""
    return hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()


def load_optimization_actions(path: str | Path, is_synthetic: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load ``optimization_actions.csv`` (brief section 7.1)."""
    df = pd.read_csv(path)
    _require_columns(df, schemas.OPTIMIZATION_ACTIONS_COLUMNS, "optimization_actions.csv")
    df = df[schemas.OPTIMIZATION_ACTIONS_COLUMNS].copy()
    df["applied"] = (
        df["applied"].astype(str).str.strip().str.lower().isin({"true", "1", "yes", "vrai"}).astype(int)
    )
    for col in ("predicted_echo_mbps", "bandwidth_limit_pct"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["is_synthetic"] = int(is_synthetic)
    return df, pd.DataFrame()


def load_qos_measurements(path: str | Path, is_synthetic: bool) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load before/after QoS windows.

    Accepts Person 2's flat format (``throughput_mbps``, ``latency_ms``,
    ``packet_loss_pct``) and/or the brief's raw-column format, normalizing both
    to the dashboard's canonical metric names.
    """
    df = pd.read_csv(path)
    df = df.rename(columns={k: v for k, v in schemas.QOS_METRIC_MAP.items() if k in df.columns})
    if "phase" not in df.columns and "qos" in df.columns:  # OFF/ON -> before/after
        df["phase"] = df["qos"].map(lambda v: "after" if str(v).strip().lower() in {"on", "true", "1", "after"} else "before")
    if "debut_utc" not in df.columns and "timestamp" in df.columns:
        df["debut_utc"] = df["timestamp"]

    _require_columns(df, ["scenario", "phase", *schemas.CANONICAL_QOS_METRICS], "measurements_qos.csv")
    df["scenario"] = df["scenario"].astype(str).str.strip().str.lower()
    df["phase"] = df["phase"].astype(str).str.strip().str.lower().replace({"off": "before", "on": "after"})
    for col in schemas.CANONICAL_QOS_METRICS:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    reasons = pd.Series("", index=df.index, dtype=object)
    reasons = _append(reasons, ~df["scenario"].isin(schemas.SCENARIOS), "scenario not in {faible,moyen,fort}")
    reasons = _append(reasons, ~df["phase"].isin(schemas.PHASES), "phase not in {before,after}")
    for col in schemas.CANONICAL_QOS_METRICS:
        reasons = _append(reasons, df[col].isna(), f"{col} missing/not numeric")

    good, bad = _split(df, reasons)
    good["run_id"] = [_run_id(r.scenario, r.phase) for r in good.itertuples()]
    good["fenetre"] = good.groupby(["run_id", "phase"]).cumcount()
    if "policy_id" not in good.columns:
        good["policy_id"] = None
    good["is_synthetic"] = int(is_synthetic)

    cols = [
        "run_id", "fenetre", "debut_utc", "scenario",
        "debit_echo_mbps", "rtt_moyen_ms", "perte_echo_pct",
        "phase", "policy_id", "is_synthetic",
    ]
    return good.reindex(columns=cols), bad


def load_comparison_summary(path: str | Path) -> pd.DataFrame:
    """Load Person 2's optional ``comparison_summary.csv`` (brief section 7.2)."""
    df = pd.read_csv(path)
    _require_columns(df, schemas.COMPARISON_SUMMARY_COLUMNS, "comparison_summary.csv")
    df = df[schemas.COMPARISON_SUMMARY_COLUMNS].copy()
    df["metric"] = df["metric"].replace(schemas.QOS_METRIC_MAP)
    return df
