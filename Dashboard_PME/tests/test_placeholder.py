"""Placeholder / synthetic-flag tests. Oracles from brief sections 7.3 and 15."""

from __future__ import annotations

from pathlib import Path

from scripts import generate_placeholder_qos_data as gen
from scripts import run_pipeline
from src import schemas
from src.analysis import comparison
from src.config import load_config
from src.ingest import csv_loader
from src.storage import database, repository

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def test_generator_writes_expected_columns(tmp_path):
    m, a = gen.write_files(tmp_path)
    assert list(m.columns) == schemas.QOS_FLAT_COLUMNS
    assert list(a.columns) == schemas.OPTIMIZATION_ACTIONS_COLUMNS
    assert set(m["scenario"]) == schemas.SCENARIOS
    assert set(m["phase"]) == {"before", "after"}


def test_qos_loader_tags_synthetic(tmp_path):
    gen.write_files(tmp_path)
    good, bad = csv_loader.load_qos_measurements(tmp_path / "measurements_qos.csv", True)
    assert not good.empty and bad.empty
    assert (good["is_synthetic"] == 1).all()


def test_after_better_than_before_in_moyen_and_fort(tmp_path):
    gen.write_files(tmp_path)
    good, _ = csv_loader.load_qos_measurements(tmp_path / "measurements_qos.csv", True)
    s = comparison.summarize_before_after(good, schemas.CANONICAL_QOS_METRICS)
    for scen in ("moyen", "fort"):
        for metric in ("debit_echo_mbps", "rtt_moyen_ms", "perte_echo_pct"):
            row = s[(s.scenario == scen) & (s.metric == metric)].iloc[0]
            if row.before_mean:  # loss is 0 in faible/moyen, skip those
                assert row.improvement_pct > 0, (scen, metric)


def _cfg(tmp_path: Path, sample_dir: Path, raw_dir: Path = RAW) -> dict:
    cfg = load_config()
    cfg["data"]["raw_dir"] = str(raw_dir)
    cfg["data"]["sample_dir"] = str(sample_dir)
    cfg["data"]["processed_dir"] = str(tmp_path)
    cfg["data"]["database"] = str(tmp_path / "network.db")
    return cfg


def test_pipeline_flags_synthetic_and_computes_summary(tmp_path):
    sample = tmp_path / "sample"
    gen.write_files(sample)
    # Empty raw dir: this test covers the synthetic-only path. The real
    # Person 1/2 files now live in data/raw/ and would take precedence.
    cfg = _cfg(tmp_path, sample, raw_dir=tmp_path / "no_raw")
    conn = database.connect(cfg["data"]["database"])
    database.create_schema(conn)
    run_pipeline.run(conn, cfg)

    assert repository.has_synthetic(conn)
    counts = repository.table_counts(conn)
    assert counts["optimization_actions"] == 5
    assert counts["qos_measurements"] == 36
    assert counts["comparison_summary"] == 9  # 3 scenarios x 3 metrics
    # computed summary carries no p-values
    assert conn.execute("SELECT COUNT(*) FROM comparison_summary WHERE p_value IS NOT NULL").fetchone()[0] == 0
    conn.close()


def test_real_file_takes_precedence(tmp_path):
    raw = tmp_path / "raw"
    raw.mkdir()
    for name in ("mesures_brutes.csv", "dataset_ia_clean.csv"):
        (raw / name).write_bytes((RAW / name).read_bytes())
    sample = tmp_path / "sample"
    gen.write_files(sample)
    # promote the placeholders to "real" files
    for name in ("measurements_qos.csv", "optimization_actions.csv"):
        (raw / name).write_bytes((sample / name).read_bytes())

    cfg = _cfg(tmp_path, sample, raw_dir=raw)
    conn = database.connect(cfg["data"]["database"])
    database.create_schema(conn)
    run_pipeline.run(conn, cfg)

    assert not repository.has_synthetic(conn)
    conn.close()
