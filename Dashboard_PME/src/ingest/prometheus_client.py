"""Optional Prometheus client (live mode). Stub.

Off by default (``prometheus.enabled: false``). This is the one deliverable that
depends on another member's files: the team's exporter ``supervision.py`` (serves
``/metrics`` on ``127.0.0.1:9108``) plus ``prometheus.yml`` (scrape on
``127.0.0.1:9091``), both under ``group/01. Methode1_collecte_clinique/``.

Do not build this until everything else works. See docs/DASHBOARD_AGENT_BRIEF.md section 11.

Caveats to handle when implemented: a 1 s scrape of ~1.3 s-spaced windows repeats
values (de-duplicate by change), a live prediction needs three consecutive distinct
windows for the lag features, and Prometheus must be reachable or the app falls back
to the database with a warning.
"""

from __future__ import annotations


def fetch_latest_window(cfg: dict):
    """Return the most recent window from the team's Prometheus exporter.

    STUB: requires the teammate's exporter (`supervision.py`) and a running
    Prometheus. Raises until implemented so a mis-enabled flag fails loudly.
    """
    raise NotImplementedError(
        "Live Prometheus mode is optional (brief section 11) and needs the team's "
        "exporter (group/01. Methode1_collecte_clinique/supervision.py) on :9108 "
        "and Prometheus on :9091. Not built yet."
    )
