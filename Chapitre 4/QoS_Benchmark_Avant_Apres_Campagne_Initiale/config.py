from pathlib import Path

# Dossiers
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"

RAW_CSV = DATA_DIR / "raw_probes.csv"
LOAD_SOURCE_CSV = DATA_DIR / "raw_load_by_source.csv"
RUNS_CSV = DATA_DIR / "raw_runs.csv"

# Résultats officiels : un fichier par phase
DATASET_CSV_PAR_PHASE = {
    "before": DATA_DIR / "resultats_before.csv",
    "after": DATA_DIR / "resultats_after.csv",
}

# Synthese comparative : une ligne par scenario et par phase.
SYNTHESE_CSV = DATA_DIR / "synthese_before_after.csv"
SYNTHESE_HTML = DATA_DIR / "synthese_before_after.html"

# Dossier pret a transmettre : 3 CSV numerotes + HTML + mode d'emploi.
LIVRABLE_DIR = BASE_DIR / "livrable"

SYNTHESE_COLUMNS = [
    "scenario",
    "phase",
    "profil",
    "runs",
    "runs_ok",
    "runs_echec",
    "taux_reussite_pct",
    "echec_stop_ack",
    "echec_begin_ack",
    "echec_generateurs",
    "echec_stats",
    "echec_interruption",
    "echec_autre",
    "debit_offert_mbps",
    "debit_moyen_mbps",
    "debit_median_mbps",
    "debit_min_mbps",
    "debit_max_mbps",
    "debit_ecart_type_mbps",
    "taux_utilisation_pct",
    "perte_moyenne_pct",
    "perte_mediane_pct",
    "perte_min_pct",
    "perte_max_pct",
    "perte_ecart_type_pct",
    "rtt_moyen_ms",
    "rtt_median_ms",
    "rtt_min_ms",
    "rtt_max_ms",
    "rtt_p95_ms",
    "rtt_ecart_type_ms",
    "dispo_moyenne_pct",
    "paquets_envoyes_total",
    "paquets_recus_total",
    "duree_charge_moyenne_s",
    "nb_generateurs",
    "debit_par_generateur_mbps",
    "delta_debit_pct",
    "delta_perte_pt",
    "delta_p95_ms",
    "delta_taux_utilisation_pt",
    "p_value_debit",
    "p_value_perte",
    "p_value_p95",
    "test_statistique",
    "verdict",
]

# PC8 change d'IP selon le bail DHCP : on garde l'IP canonique
# dans les CSV officiels, quelle que soit l'IP reelle du moment.
ALIASES_IP = {
    "192.168.20.102": "192.168.20.101",
    "192.168.20.100": "192.168.20.101",
}

# Communication Windows <-> Laptop0
BRIDGE_IP = "127.0.0.1"
BRIDGE_PORT = 5204

# Communication Laptop0 <-> Server1 dans Packet Tracer
SERVER_IP = "192.168.99.11"
SERVER_PORT = 5202
LAPTOP0_VIRTUAL_PORT = 5201

# Paramètres des générateurs PC -> Server1
GENERATOR_CONTROL_PORT = 5300
DEFAULT_GENERATOR_PACKET_SIZE = 1000
GENERATOR_REGISTER_INTERVAL = 3.0

# Paramètres par défaut des expériences
DEFAULT_PROBES = 30
DEFAULT_PROBE_INTERVAL = 1.0
DEFAULT_TIMEOUT = 5.0
DEFAULT_PACKET_SIZE = 1200

# Limites du générateur de charge
MIN_LOAD_PACKET_SIZE = 128
MAX_LOAD_PACKET_SIZE = 1200

# Séparateur CSV pour Excel
CSV_SEPARATOR = ";"

# Colonnes du fichier brut : une ligne par sonde
RAW_COLUMNS = [
    "run_id",
    "timestamp",
    "probe_id",
    "scenario",
    "phase",
    "repetition",
    "active_clients",
    "debit_offert_mbps",
    "policy_id",
    "probe_status",
    "rtt_ms",
    "probe_size_bytes",
    "source_ip",
    "destination_ip",
    "load_packets_sent",
    "load_packets_received",
    "load_bytes_received",
    "load_duration_s",
]

# Statistiques détaillées : une ligne par générateur et expérience
LOAD_SOURCE_COLUMNS = [
    "run_id",
    "timestamp",
    "scenario",
    "phase",
    "repetition",
    "source_ip",
    "packets_sent",
    "packets_received",
    "bytes_received",
    "duration_s",
    "debit_mesure_mbps",
    "duplicate_packets",
    "last_sequence",
    "last_sequence_sent",
    "send_errors",
]

# Tentatives d'experience : une ligne par run, reussi ou echoue
RUNS_COLUMNS = [
    "run_id",
    "timestamp",
    "scenario",
    "phase",
    "repetition",
    "active_clients",
    "debit_offert_mbps",
    "policy_id",
    "generators",
    "statut",
    "detail",
]

# Colonnes du dataset final : une ligne par expérience
DATASET_COLUMNS = [
    "run_id",
    "timestamp",
    "scenario",
    "phase",
    "repetition",
    "active_clients",
    "debit_offert_mbps",
    "debit_mesure_mbps",
    "latency_avg_ms",
    "latency_min_ms",
    "latency_max_ms",
    "latency_p95_ms",
    "packet_loss_pct",
    "availability_pct",
    "packets_sent",
    "packets_received",
    "bytes_transferred",
    "transfer_duration_s",
    "source_ip",
    "destination_ip",
    "policy_id",
    "generators",
    "statut",
    "detail",
]

# Délais de drainage et timeouts serveur
DRAIN_SECONDS = 3.0
MAX_DRAIN_SECONDS = 30.0


def creer_dossiers():
    """Crée les dossiers nécessaires s'ils n'existent pas."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)