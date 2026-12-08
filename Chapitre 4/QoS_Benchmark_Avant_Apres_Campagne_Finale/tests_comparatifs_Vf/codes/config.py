import os

from pathlib import Path

# Dossiers
BASE_DIR = Path(__file__).resolve().parent.parent

# Une campagne isolee evite d'ecraser les CSV historiques :
#   set QOS_CAMPAGNE=campagne_2026_12_03
CAMPAGNE = os.environ.get("QOS_CAMPAGNE", "").strip()

if CAMPAGNE:
    DATA_DIR = BASE_DIR / "campagnes" / CAMPAGNE
else:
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
if CAMPAGNE:
    LIVRABLE_DIR = BASE_DIR / "livrables" / CAMPAGNE
else:
    LIVRABLE_DIR = BASE_DIR / "livrable"

SYNTHESE_COLUMNS = [
    "scenario",
    "phase",
    "profil",
    "runs",
    "runs_ok",
    "runs_valides",
    "runs_degradees",
    "runs_echec",
    "taux_reussite_pct",
    "taux_valide_pct",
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
    "debit_non_essentiel_moyen_mbps",
    "perte_non_essentielle_moyenne_pct",
    "debit_essentiel_moyen_mbps",
    "perte_essentielle_moyenne_pct",
    "delta_debit_pct",
    "delta_perte_pt",
    "delta_debit_non_essentiel_pct",
    "delta_perte_non_essentielle_pt",
    "delta_debit_essentiel_pct",
    "delta_perte_essentielle_pt",
    "delta_p95_ms",
    "delta_taux_utilisation_pt",
    "p_value_debit",
    "p_value_perte",
    "p_value_p95",
    "test_statistique",
    "verdict",
]

# Plan d'adressage officiel (2026-12-04) :
# PC0 192.168.10.102, PC1 192.168.10.101,
# PC8 192.168.20.101, Laptop1 192.168.20.103,
# PC2 192.168.30.102, PC3 192.168.30.101, Laptop0 192.168.40.100,
# PC5 192.168.50.100, PC6 192.168.50.101, PC4 192.168.60.102,
# PC7 192.168.60.101.
# Aucun alias d'IP : deux equipements distincts gardent leurs adresses.

# Classes QoS relevees dans les ACL de SW-L3-COEUR (2026-12-03).
# Classification par /24 de l'IP du generateur ; toute IP hors de ces
# reseaux tombe dans CLASSE_QOS_DEFAUT.
CLASSES_QOS_PAR_RESEAU = {
    "192.168.70.": "VOICE",
    "192.168.30.": "CRITICAL",
    "192.168.40.": "CRITICAL",
    "192.168.50.": "CRITICAL",
    "192.168.20.": "NONESSENTIAL",
    "192.168.10.": "ADMIN",
    "192.168.60.": "DEFAULT",
}
CLASSE_QOS_DEFAUT = "DEFAULT"
CLASSES_QOS = ("VOICE", "CRITICAL", "NONESSENTIAL", "ADMIN", "DEFAULT")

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
    "send_timestamp",
    "schedule_delay_ms",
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
    "duration_estimated",
    "fenetre_mesure_s",
    "fenetre_source_s",
    "first_packet_at",
    "last_packet_at",
    "packets_sent_estimated",
    "debit_mesure_mbps",
    "duplicate_packets",
    "last_sequence",
    "last_sequence_sent",
    "send_errors",
    "send_interval_s",
    "packets_theoretical",
    "max_burst",
    "send_duration_avg_ms",
    "send_duration_max_ms",
    "interval_avg_ms",
    "interval_max_ms",
    "ecart_theorique_avg_ms",
    "ecart_theorique_max_ms",
    "ecart_theorique_min_ms",
    "packet_size_min",
    "packet_size_max",
    "paquets_theoriques_attendus",
    "paquets_effectivement_envoyes",
    "echeances_sautees",
    "paquets_restants_non_traites",
    "taux_de_couverture_pct",
    "debit_campagne_mbps",
    "debit_fenetre_emission_mbps",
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
    "duree_totale_s",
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
    "fenetre_mesure_s",
    "duree_controle_s",
    "duree_totale_s",
    "packets_sent_estimes",
    "debit_non_essentiel_mbps",
    "perte_non_essentielle_pct",
    "debit_essentiel_mbps",
    "perte_essentielle_pct",
    "nb_non_essentiels",
    "nb_essentiels",
    "classes_qos",
    "nb_voice",
    "debit_voice_mbps",
    "perte_voice_pct",
    "nb_critical",
    "debit_critical_mbps",
    "perte_critical_pct",
    "nb_nonessential",
    "debit_nonessential_mbps",
    "perte_nonessential_pct",
    "nb_admin",
    "debit_admin_mbps",
    "perte_admin_pct",
    "nb_default",
    "debit_default_mbps",
    "perte_default_pct",
    "source_ip",
    "destination_ip",
    "policy_id",
    "generators",
    "statut",
    "detail",
    "statut_analyse",
    "categorie",
    "motif_qualite",
]

# Délais de drainage et timeouts serveur
DRAIN_SECONDS = 3.0
MAX_DRAIN_SECONDS = 30.0


def creer_dossiers():
    """Crée les dossiers nécessaires s'ils n'existent pas."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)