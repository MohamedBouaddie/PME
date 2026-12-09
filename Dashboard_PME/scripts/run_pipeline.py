"""End-to-end pipeline: ingest -> join -> predict -> store.

Run to populate ``data/processed/network.db`` from ``data/raw/`` (or later
``data/sample/``), then the dashboard reads from the database.
See docs/DASHBOARD_AGENT_BRIEF.md sections 8 and 16.

Step 1 implements ingestion of the two real CSVs. Later steps extend ``run``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from src import schemas
from src.analysis import comparison
from src.config import load_config
from src.ingest import csv_loader, join
from src.model import loader, predict
from src.storage import database, repository

ROOT = Path(__file__).resolve().parents[1]

ML_COLUMNS = [
    "run_id",
    "fenetre",
    "partition",
    *schemas.FEATURE_COLUMNS,
    "target_actual",
    "debut_utc",
    "scenario",
    "target_debut_utc",
    "target_scenario",
    "rf_prediction",
    "baseline_prediction",
]


def _path(cfg: dict, key: str) -> Path:
    """Resolve a config path against the project root."""
    return ROOT / cfg["data"][key]


def _ingest_raw(conn, raw_dir: Path) -> pd.DataFrame:
    src = raw_dir / "mesures_brutes.csv"
    if not src.exists():
        print(f"[skip]   {src} not found")
        database.log_ingest(conn, str(src), 0, 0)
        return pd.DataFrame()
    good, bad = csv_loader.load_raw_windows(src)
    n = database.upsert_dataframe(conn, "raw_windows", good)
    database.log_ingest(conn, str(src), n, len(bad))
    print(f"[ingest] {src.name}: {n} rows, {len(bad)} rejected")
    if not bad.empty:
        bad.insert(0, "source_file", src.name)
    return bad


def _ingest_ml(conn, raw_dir: Path) -> pd.DataFrame:
    src = raw_dir / "dataset_ia_clean.csv"
    if not src.exists():
        print(f"[skip]   {src} not found")
        database.log_ingest(conn, str(src), 0, 0)
        return pd.DataFrame()
    good, bad = csv_loader.load_ml_dataset(src)
    good = good.rename(columns={schemas.TARGET_COLUMN: "target_actual"})
    n = database.upsert_dataframe(conn, "ml_samples", good)
    database.log_ingest(conn, str(src), n, len(bad))
    print(f"[ingest] {src.name}: {n} rows, {len(bad)} rejected")
    if not bad.empty:
        bad.insert(0, "source_file", src.name)
    return bad


def _join_samples(conn) -> None:
    """Attach current- and target-window timestamps/scenarios to each ML sample."""
    raw = repository.raw_windows(conn)
    ml = pd.read_sql_query("SELECT * FROM ml_samples", conn)
    if raw.empty or ml.empty:
        print("[join]   skipped (empty input)")
        return
    joined = join.join_ml_samples(raw, ml)
    cols = [c for c in ML_COLUMNS if c in joined.columns]
    n = database.upsert_dataframe(conn, "ml_samples", joined[cols])
    print(f"[join]   ml_samples: {n} rows matched to raw windows")


def _predict(conn, cfg: dict) -> None:
    """Score every ML sample with the Random Forest and the persistence baseline."""
    model = loader.load_model(cfg["model"]["path"])
    if not model.version_matches:
        print(
            f"[warn]   installed scikit-learn {model.installed_sklearn_version} != "
            f"pickle {model.pickle_sklearn_version}"
        )
    ml = pd.read_sql_query("SELECT * FROM ml_samples", conn)
    if ml.empty:
        print("[predict] skipped (empty ml_samples)")
        return
    ml["rf_prediction"] = predict.predict(model, ml).values
    ml["baseline_prediction"] = predict.baseline(ml).values
    cols = [c for c in ML_COLUMNS if c in ml.columns]
    n = database.upsert_dataframe(conn, "ml_samples", ml[cols])
    print(f"[predict] ml_samples: {n} rows scored (model={type(model.model).__name__})")
    print(predict.partition_scores(ml).to_string(index=False))


def _person_file(raw_dir: Path, sample_dir: Path, name: str) -> tuple[Path | None, bool]:
    """Prefer a real file in ``data/raw/`` over the synthetic ``data/sample/`` one."""
    real = raw_dir / name
    if real.exists():
        return real, False
    sample = sample_dir / name
    if sample.exists():
        return sample, True
    return None, None


def _ingest_qos_inputs(conn, raw_dir: Path, sample_dir: Path) -> list[pd.DataFrame]:
    """Ingest Person 1/2 files (real if present, else synthetic placeholders)."""
    rejected: list[pd.DataFrame] = []

    path, syn = _person_file(raw_dir, sample_dir, "optimization_actions.csv")
    if path:
        df, bad = csv_loader.load_optimization_actions(path, syn)
        n = database.replace_dataframe(conn, "optimization_actions", df)
        database.log_ingest(conn, str(path), n, len(bad))
        print(f"[ingest] {path.name}: {n} actions (synthetic={syn})")

    qos = None
    path, syn = _person_file(raw_dir, sample_dir, "measurements_qos.csv")
    if path:
        qos, bad = csv_loader.load_qos_measurements(path, syn)
        if not bad.empty:
            bad.insert(0, "source_file", path.name)
            rejected.append(bad)
        n = database.replace_dataframe(conn, "qos_measurements", qos)
        database.log_ingest(conn, str(path), n, len(bad))
        print(f"[ingest] {path.name}: {n} rows (synthetic={syn})")

    path, _ = _person_file(raw_dir, sample_dir, "comparison_summary.csv")
    if path:
        summary = csv_loader.load_comparison_summary(path)
        database.replace_dataframe(conn, "comparison_summary", summary)
        print(f"[ingest] {path.name}: {len(summary)} rows (p-values from Person 2)")
    elif qos is not None and not qos.empty:
        summary = comparison.summarize_before_after(qos, schemas.CANONICAL_QOS_METRICS)
        summary["p_value"] = None
        database.replace_dataframe(conn, "comparison_summary", summary)
        print(f"[compare] {len(summary)} rows (indicative, no significance test)")

    return rejected


def run(conn, cfg: dict) -> None:
    raw_dir = _path(cfg, "raw_dir")
    sample_dir = _path(cfg, "sample_dir")
    processed_dir = _path(cfg, "processed_dir")

    rejected = [df for df in (_ingest_raw(conn, raw_dir), _ingest_ml(conn, raw_dir)) if not df.empty]
    _join_samples(conn)
    _predict(conn, cfg)
    rejected += _ingest_qos_inputs(conn, raw_dir, sample_dir)

    n_rejected = csv_loader.write_rejected(rejected, processed_dir / "rejected_rows.csv")
    if n_rejected:
        print(f"[reject] {n_rejected} rows -> {processed_dir / 'rejected_rows.csv'}")

    print("[tables]", repository.table_counts(conn))


def main() -> None:
    cfg = load_config()
    conn = database.connect(_path(cfg, "database"))
    database.create_schema(conn)
    run(conn, cfg)
    conn.close()


if __name__ == "__main__":
    main()
