"""Ingestion tests. Oracles come from docs/DASHBOARD_AGENT_BRIEF.md section 15."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from scripts import run_pipeline
from src import schemas
from src.config import load_config
from src.ingest import csv_loader
from src.storage import database, repository

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "mesures_brutes.csv"
DS = ROOT / "data" / "raw" / "dataset_ia_clean.csv"


def _raw_row(**over) -> list:
    base = {
        "run_id": "r1",
        "fenetre": 0,
        "debut_utc": "2026-11-07T14:18:39.014421+00:00",
        "scenario": "faible",
        "duree_s": 1,
        "debit_cible_mbps": 1.0,
        "flux_udp": 1,
        "paquets_envoyes": 100,
        "echos_recus": 100,
        "debit_offert_mbps": 1.0,
        "debit_echo_mbps": 1.0,
        "rtt_moyen_ms": 0.4,
        "rtt_p95_ms": 0.8,
        "perte_echo_pct": 0.0,
        "cpu_client_pct_un_coeur": 1.0,
        "serveur": "127.0.0.1",
    }
    base.update(over)
    return [base[c] for c in schemas.RAW_COLUMNS]


def _write_raw(tmp_path: Path, rows: list[list]) -> Path:
    p = tmp_path / "mesures_brutes.csv"
    pd.DataFrame(rows, columns=schemas.RAW_COLUMNS).to_csv(p, index=False)
    return p


# --- real files -----------------------------------------------------------


def test_raw_windows_real_file():
    good, bad = csv_loader.load_raw_windows(RAW)
    assert len(good) == 144
    assert good["run_id"].nunique() == 6
    assert good.groupby("scenario").size().to_dict() == {"faible": 48, "moyen": 48, "fort": 48}
    assert bad.empty


def test_ml_dataset_real_file():
    good, bad = csv_loader.load_ml_dataset(DS)
    assert len(good) == 126
    assert good["partition"].value_counts().to_dict() == {
        "entrainement": 84,
        "validation": 21,
        "test": 21,
    }
    assert bad.empty


# --- validation rules -----------------------------------------------------


def test_missing_column_raises(tmp_path):
    df = pd.DataFrame([_raw_row()], columns=schemas.RAW_COLUMNS).drop(columns=["perte_echo_pct"])
    p = tmp_path / "mesures_brutes.csv"
    df.to_csv(p, index=False)
    with pytest.raises(csv_loader.SchemaError):
        csv_loader.load_raw_windows(p)


def test_loss_out_of_range_rejected(tmp_path):
    good, bad = csv_loader.load_raw_windows(_write_raw(tmp_path, [_raw_row(perte_echo_pct=150)]))
    assert good.empty and len(bad) == 1
    assert "perte_echo_pct outside 0..100" in bad.loc[0, "reason"]


def test_unknown_scenario_rejected(tmp_path):
    good, bad = csv_loader.load_raw_windows(_write_raw(tmp_path, [_raw_row(scenario="critique")]))
    assert good.empty and len(bad) == 1
    assert "scenario not in" in bad.loc[0, "reason"]


def test_duplicate_run_fenetre_rejected(tmp_path):
    rows = [_raw_row(fenetre=0), _raw_row(fenetre=0, scenario="moyen")]
    good, bad = csv_loader.load_raw_windows(_write_raw(tmp_path, rows))
    assert len(good) == 1 and len(bad) == 1
    assert "duplicate (run_id, fenetre)" in bad.loc[0, "reason"]


# --- pipeline idempotency -------------------------------------------------


def test_pipeline_idempotent(tmp_path):
    cfg = load_config()
    cfg["data"]["raw_dir"] = str(RAW.parent)
    cfg["data"]["processed_dir"] = str(tmp_path)
    cfg["data"]["database"] = str(tmp_path / "network.db")

    conn = database.connect(cfg["data"]["database"])
    database.create_schema(conn)

    run_pipeline.run(conn, cfg)
    first = repository.table_counts(conn)
    run_pipeline.run(conn, cfg)
    second = repository.table_counts(conn)

    # Data tables must not grow on re-run; ingest_log is an append-only history.
    def data(counts):
        return {k: v for k, v in counts.items() if k != "ingest_log"}
    assert data(first) == data(second)
    assert first["raw_windows"] == 144
    assert first["ml_samples"] == 126
    conn.close()
