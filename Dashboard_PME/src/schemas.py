"""Column schemas for real files (section 4) and input contracts (section 7).

Single source of truth for column names and order; import these in loaders,
validators and the model feature frame instead of re-typing names.
"""

from __future__ import annotations

# --- Real files -----------------------------------------------------------

RAW_COLUMNS = [
    "run_id",
    "fenetre",
    "debut_utc",
    "scenario",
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
    "serveur",
]

# 18 model features, exact names and order (section 4.3).
FEATURE_COLUMNS = [
    "debit_offert_mbps",
    "debit_offert_mbps_moins_1",
    "debit_offert_mbps_moins_2",
    "debit_echo_mbps",
    "debit_echo_mbps_moins_1",
    "debit_echo_mbps_moins_2",
    "rtt_moyen_ms",
    "rtt_moyen_ms_moins_1",
    "rtt_moyen_ms_moins_2",
    "rtt_p95_ms",
    "rtt_p95_ms_moins_1",
    "rtt_p95_ms_moins_2",
    "perte_echo_pct",
    "perte_echo_pct_moins_1",
    "perte_echo_pct_moins_2",
    "flux_udp",
    "flux_udp_moins_1",
    "flux_udp_moins_2",
]

TARGET_COLUMN = "cible_debit_echo_t_plus_1_mbps"
DATASET_COLUMNS = ["run_id", "fenetre", "partition", *FEATURE_COLUMNS, TARGET_COLUMN]

SCENARIOS = {"faible", "moyen", "fort"}

# --- Contracts for not-yet-delivered inputs (section 7) -------------------

OPTIMIZATION_ACTIONS_COLUMNS = [
    "timestamp",
    "condition",
    "predicted_echo_mbps",
    "policy_id",
    "qos_class",
    "bandwidth_limit_pct",
    "applied",
    "reason",
]

MEASUREMENTS_QOS_EXTRA_COLUMNS = ["phase", "policy_id"]
COMPARISON_SUMMARY_COLUMNS = [
    "scenario",
    "metric",
    "before_mean",
    "after_mean",
    "improvement_pct",
    "p_value",
]

# --- Before/after QoS input (Person 2) ------------------------------------
# Dashboard canonical metric names <-> Person 2's flat column names.
QOS_METRIC_MAP = {
    "throughput_mbps": "debit_echo_mbps",
    "latency_ms": "rtt_moyen_ms",
    "packet_loss_pct": "perte_echo_pct",
}
CANONICAL_QOS_METRICS = ["debit_echo_mbps", "rtt_moyen_ms", "perte_echo_pct"]
# Flat before/after file (as agreed with Person 2).
QOS_FLAT_COLUMNS = [
    "timestamp",
    "scenario",
    "phase",
    "throughput_mbps",
    "latency_ms",
    "packet_loss_pct",
    "availability_pct",
    "policy_id",
]
QOS_REQUIRED = ["scenario", "phase", "throughput_mbps", "latency_ms", "packet_loss_pct"]
PHASES = {"before", "after"}

__all__ = [
    "CANONICAL_QOS_METRICS",
    "COMPARISON_SUMMARY_COLUMNS",
    "DATASET_COLUMNS",
    "FEATURE_COLUMNS",
    "MEASUREMENTS_QOS_EXTRA_COLUMNS",
    "OPTIMIZATION_ACTIONS_COLUMNS",
    "PHASES",
    "QOS_FLAT_COLUMNS",
    "QOS_METRIC_MAP",
    "QOS_REQUIRED",
    "RAW_COLUMNS",
    "SCENARIOS",
    "TARGET_COLUMN",
]
