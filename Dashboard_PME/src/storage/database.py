"""SQLite access: connection, schema creation, idempotent upserts, ingest log.

Uses the Python standard library ``sqlite3`` (see docs/DASHBOARD_AGENT_BRIEF.md section 8).
Idempotency comes from a natural primary key per table plus ``INSERT OR REPLACE``,
so running the pipeline twice never duplicates rows.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

# Tables in insertion-friendly order (referenced by repository helpers/tests).
TABLES = [
    "raw_windows",
    "ml_samples",
    "optimization_actions",
    "qos_measurements",
    "comparison_summary",
    "ingest_log",
]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_windows (
    run_id                    TEXT    NOT NULL,
    fenetre                   INTEGER NOT NULL,
    debut_utc                 TEXT    NOT NULL,
    scenario                  TEXT    NOT NULL,
    duree_s                   REAL,
    debit_cible_mbps          REAL,
    flux_udp                  INTEGER,
    paquets_envoyes           INTEGER,
    echos_recus               INTEGER,
    debit_offert_mbps         REAL,
    debit_echo_mbps           REAL,
    rtt_moyen_ms              REAL,
    rtt_p95_ms                REAL,
    perte_echo_pct            REAL,
    cpu_client_pct_un_coeur   REAL,
    serveur                   TEXT,
    PRIMARY KEY (run_id, fenetre)
);

CREATE TABLE IF NOT EXISTS ml_samples (
    run_id                          TEXT    NOT NULL,
    fenetre                         INTEGER NOT NULL,
    partition                       TEXT,
    debut_utc                       TEXT,
    scenario                        TEXT,
    debit_offert_mbps               REAL,
    debit_offert_mbps_moins_1       REAL,
    debit_offert_mbps_moins_2       REAL,
    debit_echo_mbps                 REAL,
    debit_echo_mbps_moins_1         REAL,
    debit_echo_mbps_moins_2         REAL,
    rtt_moyen_ms                    REAL,
    rtt_moyen_ms_moins_1            REAL,
    rtt_moyen_ms_moins_2            REAL,
    rtt_p95_ms                      REAL,
    rtt_p95_ms_moins_1              REAL,
    rtt_p95_ms_moins_2              REAL,
    perte_echo_pct                  REAL,
    perte_echo_pct_moins_1          REAL,
    perte_echo_pct_moins_2          REAL,
    flux_udp                        INTEGER,
    flux_udp_moins_1                INTEGER,
    flux_udp_moins_2                INTEGER,
    target_actual                   REAL,
    target_debut_utc                TEXT,
    target_scenario                 TEXT,
    rf_prediction                   REAL,
    baseline_prediction             REAL,
    PRIMARY KEY (run_id, fenetre)
);

CREATE TABLE IF NOT EXISTS optimization_actions (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp            TEXT,
    condition            TEXT,
    predicted_echo_mbps  REAL,
    policy_id            TEXT,
    qos_class            TEXT,
    bandwidth_limit_pct  REAL,
    applied              INTEGER,
    reason               TEXT,
    is_synthetic         INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS qos_measurements (
    run_id                    TEXT    NOT NULL,
    fenetre                   INTEGER NOT NULL,
    debut_utc                 TEXT,
    scenario                  TEXT,
    duree_s                   REAL,
    debit_cible_mbps          REAL,
    flux_udp                  INTEGER,
    paquets_envoyes           INTEGER,
    echos_recus               INTEGER,
    debit_offert_mbps         REAL,
    debit_echo_mbps           REAL,
    rtt_moyen_ms              REAL,
    rtt_p95_ms                REAL,
    perte_echo_pct            REAL,
    cpu_client_pct_un_coeur   REAL,
    serveur                   TEXT,
    phase                     TEXT    NOT NULL,
    policy_id                 TEXT,
    is_synthetic              INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, fenetre, phase)
);

CREATE TABLE IF NOT EXISTS comparison_summary (
    scenario         TEXT NOT NULL,
    metric           TEXT NOT NULL,
    before_mean      REAL,
    after_mean       REAL,
    improvement_pct  REAL,
    p_value          REAL,
    PRIMARY KEY (scenario, metric)
);

CREATE TABLE IF NOT EXISTS ingest_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    source_file    TEXT,
    rows_loaded    INTEGER,
    rows_rejected  INTEGER,
    ran_at         TEXT
);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open (creating parent dirs and the file) a SQLite connection.

    ``check_same_thread=False``: Streamlit reruns a page in a different thread
    than the one that created the connection. The connection is stored per
    session (see ``src.ui.get_context``), so it is never used by two threads at
    the same time. Do not share one connection between threads concurrently.
    """
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def create_schema(conn: sqlite3.Connection) -> None:
    """Create every table if it does not already exist."""
    conn.executescript(_SCHEMA)
    conn.commit()


def upsert_dataframe(conn: sqlite3.Connection, table: str, df: pd.DataFrame) -> int:
    """Insert ``df`` into ``table`` using ``INSERT OR REPLACE`` on its primary key.

    Rows are keyed by the table's PRIMARY KEY, so re-running is idempotent.
    Returns the number of rows written.
    """
    if df.empty:
        return 0
    cols = list(df.columns)
    placeholders = ", ".join("?" * len(cols))
    # Table and column names come from internal schemas only, never from user input.
    sql = f'INSERT OR REPLACE INTO "{table}" ({", ".join(cols)}) VALUES ({placeholders})'
    # Convert NaN/NaT to None so sqlite stores real NULLs.
    records = df.astype(object).where(pd.notna(df), None).values.tolist()
    conn.executemany(sql, records)
    conn.commit()
    return len(records)


def replace_dataframe(conn: sqlite3.Connection, table: str, df: pd.DataFrame) -> int:
    """Clear ``table`` and insert ``df`` wholesale.

    Used for tables that are fully regenerated each run (optimization actions,
    QoS windows, comparison summary): switching from synthetic to real files must
    not leave stale rows behind.
    """
    conn.execute(f'DELETE FROM "{table}"')
    n = upsert_dataframe(conn, table, df)
    conn.commit()
    return n


def log_ingest(
    conn: sqlite3.Connection,
    source_file: str,
    rows_loaded: int,
    rows_rejected: int,
) -> None:
    """Append one row to ``ingest_log`` describing a single file load."""
    conn.execute(
        "INSERT INTO ingest_log (source_file, rows_loaded, rows_rejected, ran_at)"
        " VALUES (?, ?, ?, ?)",
        (source_file, rows_loaded, rows_rejected, datetime.now(UTC).isoformat()),
    )
    conn.commit()
