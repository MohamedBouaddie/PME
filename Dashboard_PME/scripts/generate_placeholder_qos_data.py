"""Generate synthetic placeholder data for the not-yet-delivered inputs.

Writes ``data/sample/optimization_actions.csv`` (Person 1, brief 7.1) and
``data/sample/measurements_qos.csv`` (Person 2, brief 7.2) with a fixed seed.
"After" QoS is modestly better than "before" in ``moyen``/``fort``. Every row is
flagged synthetic on ingest; real files in ``data/raw/`` take precedence.
See docs/DASHBOARD_AGENT_BRIEF.md section 7.3.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from src import schemas
from src.config import load_config

ROOT = Path(__file__).resolve().parents[1]

SEED = 42
WINDOWS_PER_BLOCK = 6
SCENARIO_ORDER = ["faible", "moyen", "fort"]

# Scenario base values (echo throughput Mbit/s, RTT mean ms, loss %).
BASE = {
    "faible": (1.003, 0.457, 0.0),
    "moyen": (2.952, 0.502, 0.0),
    "fort": (4.291, 70.433, 27.285),
}
# "after" multipliers per scenario (throughput, latency, loss); ~1 = unchanged.
AFTER = {
    "faible": (1.02, 0.95, 1.0),
    "moyen": (1.08, 0.80, 0.90),
    "fort": (1.05, 0.65, 0.50),
}

_ACTIONS = [
    ("utilisation_elevee", "POL-QOS-01", "AF31", 50.0, True, "Débit proche du plafond : priorisation des flux critiques"),
    ("rtt_eleve", "POL-QOS-02", "EF", 40.0, True, "RTT élevé : file dédiée à la voix"),
    ("perte_elevee", "POL-QOS-01", "AF31", 50.0, True, "Pertes détectées : limitation du trafic de fond"),
    ("utilisation_elevee", "POL-QOS-03", "scavenger", 30.0, True, "Trafic de fond bridé en période de congestion"),
    ("perte_elevee", "POL-QOS-04", "BE", 60.0, False, "Alerte seulement : action non appliquée"),
]


def generate_measurements(rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    t0 = pd.Timestamp("2026-11-08T10:00:00Z")
    k = 0
    for scen in SCENARIO_ORDER:
        base_tp, base_lat, base_loss = BASE[scen]
        for phase in ["before", "after"]:
            m_tp, m_lat, m_loss = AFTER[scen] if phase == "after" else (1.0, 1.0, 1.0)
            for _ in range(WINDOWS_PER_BLOCK):
                rows.append(
                    {
                        "timestamp": (t0 + pd.Timedelta(minutes=k)).isoformat(),
                        "scenario": scen,
                        "phase": phase,
                        "throughput_mbps": round(max(0.1, base_tp * m_tp * (1 + rng.normal(0, 0.03))), 4),
                        "latency_ms": round(max(0.0, base_lat * m_lat * (1 + rng.normal(0, 0.05))), 3),
                        "packet_loss_pct": round(max(0.0, base_loss * m_loss * (1 + rng.normal(0, 0.10))), 3),
                        "availability_pct": 100.0,
                        "policy_id": "POL-QOS-01" if phase == "after" else "",
                    }
                )
                k += 1
    return pd.DataFrame(rows, columns=schemas.QOS_FLAT_COLUMNS)


def generate_actions(rng: np.random.Generator) -> pd.DataFrame:
    t0 = pd.Timestamp("2026-11-08T10:00:00Z")
    rows = []
    for i, (cond, pid, qclass, bw, applied, reason) in enumerate(_ACTIONS):
        rows.append(
            {
                "timestamp": (t0 + pd.Timedelta(minutes=3 * i)).isoformat(),
                "condition": cond,
                "predicted_echo_mbps": round(3.5 + rng.normal(0, 0.3), 3),
                "policy_id": pid,
                "qos_class": qclass,
                "bandwidth_limit_pct": bw,
                "applied": applied,
                "reason": reason,
            }
        )
    return pd.DataFrame(rows, columns=schemas.OPTIMIZATION_ACTIONS_COLUMNS)


def write_files(out_dir: str | Path, seed: int = SEED) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Write both placeholder CSVs into ``out_dir``; return the frames."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    measurements = generate_measurements(rng)
    actions = generate_actions(rng)
    measurements.to_csv(out / "measurements_qos.csv", index=False)
    actions.to_csv(out / "optimization_actions.csv", index=False)
    return measurements, actions


def main() -> None:
    cfg = load_config()
    out = ROOT / cfg["data"]["sample_dir"]
    measurements, actions = write_files(out)
    print(f"[sample] {out / 'measurements_qos.csv'}: {len(measurements)} rows")
    print(f"[sample] {out / 'optimization_actions.csv'}: {len(actions)} rows")


if __name__ == "__main__":
    main()
