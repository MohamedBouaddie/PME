"""Read helpers for the dashboard.

Pages never open a connection themselves; they go through these functions so the
data source stays hidden (brief sections 8 and 11).
"""

from __future__ import annotations

import sqlite3
from typing import Any

import pandas as pd

from src.storage.database import TABLES


def table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    """Row count per known table (missing tables count as 0)."""
    counts: dict[str, int] = {}
    for table in TABLES:
        try:
            counts[table] = conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        except sqlite3.OperationalError:
            counts[table] = 0
    return counts


def last_ingest(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """Most recent ``ingest_log`` row, or None if the log is empty."""
    try:
        row = conn.execute(
            "SELECT source_file, rows_loaded, rows_rejected, ran_at"
            " FROM ingest_log ORDER BY id DESC LIMIT 1"
        ).fetchone()
    except sqlite3.OperationalError:
        return None
    return dict(row) if row else None


def raw_windows(conn: sqlite3.Connection) -> pd.DataFrame:
    """All raw windows, ordered by session then window index."""
    return pd.read_sql_query(
        "SELECT * FROM raw_windows ORDER BY run_id, fenetre", conn
    )


def has_synthetic(conn: sqlite3.Connection) -> bool:
    """True if any optimization/QoS row is flagged synthetic (drives the banner)."""
    for table in ("optimization_actions", "qos_measurements"):
        try:
            n = conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE is_synthetic = 1').fetchone()[0]
        except sqlite3.OperationalError:
            n = 0
        if n:
            return True
    return False
