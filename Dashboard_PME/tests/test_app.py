"""Smoke tests: every Streamlit page runs without raising (brief acceptance criteria).

Uses Streamlit's AppTest so a broken page fails the suite instead of only the browser.
"""

from __future__ import annotations

import threading
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.storage import database, repository

ROOT = Path(__file__).resolve().parents[1]
PAGES = [
    "app/main.py",
    "app/pages/1_Overview.py",
    "app/pages/2_Predictions.py",
    "app/pages/3_Alerts.py",
    "app/pages/4_Optimization.py",
    "app/pages/5_Before_After.py",
    "app/pages/6_Data_and_Limitations.py",
]


@pytest.mark.parametrize("page", PAGES)
def test_page_runs_without_exception(page):
    at = AppTest.from_file(str(ROOT / page)).run(timeout=120)
    assert not at.exception


def _banner_app(db: Path) -> str:
    """A tiny Streamlit script that calls the synthetic banner on a given database."""
    return f"""
from src import ui
from src.storage import database

conn = database.connect({str(db)!r})
ui.synthetic_banner(conn)
"""


def test_synthetic_banner_shown_when_data_is_flagged(tmp_path):
    """A synthetic row must raise the banner (brief section 7.3)."""
    db = tmp_path / "network.db"
    conn = database.connect(db)
    database.create_schema(conn)
    conn.execute("INSERT INTO optimization_actions (is_synthetic) VALUES (1)")
    conn.commit()
    conn.close()

    at = AppTest.from_string(_banner_app(db)).run()
    assert not at.exception
    assert any("DONNÉES DE DÉMONSTRATION" in w.value for w in at.warning)


def test_no_banner_without_synthetic_rows(tmp_path):
    """Real data must not raise the banner."""
    db = tmp_path / "network.db"
    conn = database.connect(db)
    database.create_schema(conn)
    conn.close()

    at = AppTest.from_string(_banner_app(db)).run()
    assert not at.exception
    assert not at.warning


def test_session_connections_are_independent(tmp_path):
    """Each Streamlit session opens its own connection and they run in parallel.

    One connection must not be shared between threads at the same time.
    """
    db = tmp_path / "network.db"
    setup = database.connect(db)
    database.create_schema(setup)
    setup.close()

    n_threads, loops = 4, 10
    errors: list[Exception] = []

    def work(worker: int):
        conn = database.connect(db)  # one connection per session
        try:
            for _ in range(loops):
                repository.table_counts(conn)
                database.log_ingest(conn, f"worker-{worker}", 1, 0)
        except Exception as exc:
            errors.append(exc)
        finally:
            conn.close()

    threads = [threading.Thread(target=work, args=(i,)) for i in range(n_threads)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors, errors
    check = database.connect(db)
    assert repository.table_counts(check)["ingest_log"] == n_threads * loops
    check.close()
