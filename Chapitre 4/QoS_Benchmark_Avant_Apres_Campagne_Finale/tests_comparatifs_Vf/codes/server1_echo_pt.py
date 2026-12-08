"""
Serveur UDP QoS multi-PC - Cisco Packet Tracer

Version : 3.0 - fiabilisation du handshake et des mesures.

- Inscription avec expiration (last_seen).
- Deduplication des paquets.
- START/STOP retransmis aux generateurs.
- ACK des rapports finaux et re-ACK des doublons.
- begin_ack partiel si un generateur ne demarre pas.
- stop_ack reel : jamais N/N si un generateur n'a pas confirme.
- Aucune perte inventee : si le rapport final manque, la perte est
  indeterminee et le nombre de paquets emis n'est qu'un minorant.
- Mode charge Windows accepte explicitement.
- Metriques de calibration conservees.

Le protocole JSON existant est conserve et etendu de facon minimale.
"""

import json
from time import sleep, time
from udp import UDPSocket


# =========================================================
# CONFIGURATION
# =========================================================

PORT = 5202

DRAIN_SECONDS = 3.0
MAX_DRAIN_SECONDS = 30.0

START_TIMEOUT = 10.0
START_RETRY_INTERVAL = 2.0
STOP_RETRY_INTERVAL = 2.0

# Un generateur inactif se re-inscrit toutes les 30 s. Trois periodes
# sans nouvelle permettent de le considerer comme absent.
REGISTER_TIMEOUT = 90.0

DEFAULT_PACKET_SIZE = 1000

udp = UDPSocket()


# =========================================================
# ETAT GLOBAL
# =========================================================

active_run_id = None

load_packets_received = 0
load_bytes_received = 0
load_duplicates = 0
load_first_packet_at = None
load_last_packet_at = None

# Adresse IP -> port de controle du generateur
generators = {}
generators_last_seen = {}

# Statistiques par adresse IP
source_stats = {}

# Numeros de sequence deja recus
received_sequences = {}

selected_generators = []
started_generators = set()
stopped_generators = set()
start_failures = set()

pending_begin = None
pending_stop = None

stop_ack_due = None
max_stop_ack_time = None

# Permet de distinguer un arret reel d'un arret force.
stop_ack_sent = False

# Dernier message envoye : permet de le renvoyer si le collecteur
# le perd, sans redemarrer le drainage ni les generateurs.
dernier_stop_ack = None
dernier_begin_ack = None

run_started_at = 0.0
stop_requested_at = 0.0

configured_packet_size = DEFAULT_PACKET_SIZE
run_rate_mbps = 0.5
run_duration_s = 60.0

# Mode "charge Windows" : aucun generateur PT selectionne, mais les
# paquets load du pont doivent etre comptes.
accept_windows_load = False

# Planification des retransmissions START/STOP
begin_deadline = None
start_retry_due = None
stop_retry_due = None


# =========================================================
# OUTILS
# =========================================================

def convertir_texte(donnees):

    if isinstance(donnees, bytes):

        return donnees.decode(
            "utf-8",
            errors="replace"
        )

    return str(donnees)


def convertir_int(valeur, defaut=0):

    try:
        return int(valeur)
    except (TypeError, ValueError):
        return defaut


def convertir_float(valeur, defaut=0.0):

    try:
        return float(valeur)
    except (TypeError, ValueError):
        return defaut


def envoyer(ip, port, message):

    try:

        contenu = json.dumps(
            message,
            separators=(",", ":")
        )

        udp.send(
            ip,
            int(port),
            contenu
        )

        return True

    except Exception as erreur:

        print(
            "ERREUR ENVOI :",
            ip,
            port,
            str(erreur)
        )

        return False


def debit_mbps(nombre_octets, duree):

    if duree <= 0:
        return 0.0

    return (
        nombre_octets * 8
    ) / (
        duree * 1000000.0
    )


def initialiser_statistiques(source_ip):

    source_stats[source_ip] = {

        "packets_sent": 0,
        "bytes_sent": 0,

        "packets_received": 0,
        "bytes_received": 0,

        "duration_s": 0.0,
        "duration_estimated": False,

        "duplicate_packets": 0,

        "last_sequence": -1,
        "last_sequence_sent": -1,

        "send_errors": 0,

        # Fenetre reelle du trafic : premier et dernier paquet recu.
        "first_packet_at": None,
        "last_packet_at": None,
        "packets_sent_estimated": False,
        "report_received": False,

        # Metriques de calibration declarees par le generateur.
        "send_interval_s": 0.0,
        "packets_theoretical": 0,
        "max_burst": 0,
        "send_duration_avg_ms": 0.0,
        "send_duration_max_ms": 0.0,
        "interval_avg_ms": 0.0,
        "interval_max_ms": 0.0,
        "ecart_theorique_avg_ms": 0.0,
        "ecart_theorique_max_ms": 0.0,
        "ecart_theorique_min_ms": 0.0,
        "paquets_theoriques_attendus": 0,
        "paquets_effectivement_envoyes": 0,
        "echeances_sautees": 0,
        "paquets_restants_non_traites": 0,
        "taux_de_couverture_pct": 0.0,
        "debit_campagne_mbps": 0.0,
        "debit_fenetre_emission_mbps": 0.0,

        # Taille observee des paquets recus (preuve de stabilite).
        "packet_size_min": None,
        "packet_size_max": None
    }

    received_sequences[source_ip] = set()


def estimer_packets_sent_minimum(source_ip):

    """
    Minorant du nombre de paquets emis, deduit de la derniere sequence
    recue.

    Ce n'est PAS une preuve du nombre exact : les paquets perdus apres
    le dernier paquet recu sont invisibles. Il ne doit donc jamais
    servir a calculer un taux de perte exact.
    """

    stats = source_stats.get(source_ip)

    if not stats:
        return 0

    last_seq = stats["last_sequence"]

    if last_seq >= 0:
        return last_seq + 1

    return 0


def duree_experience_estimee():

    if run_started_at <= 0:
        return 0.0

    fin = stop_requested_at

    if fin <= 0:
        fin = time()

    return max(
        0.001,
        fin - run_started_at
    )


def duree_reception_source(stats, duree_globale):

    """Duree de reception propre a une source, si disponible."""

    debut = stats.get("first_packet_at")
    fin = stats.get("last_packet_at")

    if (
        debut is not None
        and fin is not None
        and fin > debut
    ):
        return fin - debut

    duree = convertir_float(stats.get("duration_s", 0))

    if duree > 0:
        return duree

    return duree_globale


# =========================================================
# COMPLETION DES STATISTIQUES MANQUANTES
# =========================================================

def completer_statistiques_manquantes():

    """
    Complete les statistiques des generateurs qui n'ont pas envoye
    generator_stopped.

    Les valeurs reconstruites sont des minorants ou des estimations.
    Elles ne doivent jamais etre presentees comme des mesures exactes.
    """

    duree_estimee = duree_experience_estimee()

    for source_ip in selected_generators:

        if source_ip not in source_stats:
            continue

        stats = source_stats[source_ip]

        # Un rapport generator_stopped a deja ete recu.
        if source_ip in stopped_generators:
            continue

        stats["report_received"] = False
        stats["packets_sent_estimated"] = True

        # Minorant : ne jamais le presenter comme le nombre exact.
        if stats["packets_sent"] == 0:
            stats["packets_sent"] = estimer_packets_sent_minimum(
                source_ip
            )

        # Aucun octet emis n'est invente.
        stats["bytes_sent"] = 0

        if stats["duration_s"] <= 0:
            stats["duration_s"] = duree_estimee
            stats["duration_estimated"] = True

        print(
            "ESTIMATION :",
            source_ip,
            "| paquets emis au minimum :",
            stats["packets_sent"],
            "| perte indeterminee"
        )


# =========================================================
# AFFICHAGE DES MESURES
# =========================================================

def afficher_mesures_debit():

    print("")
    print("=================================================")
    print("       MESURES DE DEBIT ET DE PERTES")
    print("=================================================")

    # Mode charge Windows / sans charge : aucun generateur PT.
    if not selected_generators:

        duree = 0.0

        if (
            load_first_packet_at is not None
            and load_last_packet_at is not None
            and load_last_packet_at > load_first_packet_at
        ):
            duree = load_last_packet_at - load_first_packet_at

        if duree <= 0:
            duree = duree_experience_estimee()

        print("Paquets uniques recus :", load_packets_received)
        print("Octets uniques recus :", load_bytes_received)
        print("Doublons :", load_duplicates)
        print(
            "Debit recu :",
            round(debit_mbps(load_bytes_received, duree), 6),
            "Mbps"
        )
        print(
            "Duree de reception :",
            round(duree, 3),
            "s"
        )
        print("=================================================")
        print("")
        return

    total_bytes_sent = 0
    total_bytes_received = 0

    total_packets_sent = 0
    total_packets_received = 0

    estimation_globale = False
    duree_aggregate = 0.0

    for source_ip in selected_generators:

        stats = source_stats.get(source_ip)

        if not stats:
            continue

        envoyes = stats["packets_sent"]
        recus = stats["packets_received"]

        octets_envoyes = stats["bytes_sent"]
        octets_recus = stats["bytes_received"]

        estime = bool(stats.get("packets_sent_estimated", False))
        estimation_globale = estimation_globale or estime

        duree = duree_reception_source(
            stats,
            duree_experience_estimee()
        )

        if duree > duree_aggregate:
            duree_aggregate = duree

        total_bytes_sent += octets_envoyes
        total_bytes_received += octets_recus

        total_packets_sent += envoyes
        total_packets_received += recus

        print("")
        print("GENERATEUR :", source_ip)

        if estime:
            print(
                "Paquets emis :",
                ">=", envoyes,
                "(minorant estime, rapport final manquant)"
            )
        else:
            print(
                "Paquets emis :",
                envoyes,
                "(rapport)"
            )

        print("Paquets recus uniques :", recus)

        if estime:
            print("Pertes : indeterminees (rapport final manquant)")
            print("Taux de perte : indetermine")
        else:
            pertes = max(0, envoyes - recus)
            taux_perte = (
                pertes * 100.0 / envoyes
                if envoyes > 0 else 0.0
            )
            print("Pertes :", pertes)
            print("Taux de perte :", round(taux_perte, 3), "%")

        print("Octets emis :", octets_envoyes)
        print("Octets recus :", octets_recus)

        if estime:
            print("Debit applicatif emis : indetermine")
        else:
            print(
                "Debit applicatif emis :",
                round(debit_mbps(octets_envoyes, duree), 6),
                "Mbps"
            )

        print(
            "Debit applicatif recu :",
            round(debit_mbps(octets_recus, duree), 6),
            "Mbps"
        )

        print(
            "Duree de reception :",
            round(duree, 3),
            "s"
        )

        print(
            "Doublons :",
            stats["duplicate_packets"]
        )

        print(
            "Erreurs d'envoi declarees :",
            stats["send_errors"]
        )

        if stats.get("packet_size_min") is not None:
            print(
                "Taille paquets recus :",
                stats["packet_size_min"],
                "a",
                stats["packet_size_max"],
                "octets"
            )

        if estime:
            print(
                "ATTENTION : statistiques partiellement estimees."
            )

    # -----------------------------------------------------
    # DEBIT AGREGÉ
    # -----------------------------------------------------

    if duree_aggregate <= 0:
        duree_aggregate = duree_experience_estimee()

    debit_total_recu = debit_mbps(
        total_bytes_received,
        duree_aggregate
    )

    print("")
    print("---------------- DEBIT AGREGÉ ----------------")

    if estimation_globale:
        print(
            "Total paquets emis :",
            ">=", total_packets_sent,
            "(minorant estime)"
        )
        print("Total pertes : indeterminees")
        print("Taux de perte global : indetermine")
        print("Debit agrege emis : indetermine")
    else:
        pertes_totales = max(
            0,
            total_packets_sent - total_packets_received
        )
        taux_perte_total = (
            pertes_totales * 100.0 / total_packets_sent
            if total_packets_sent > 0 else 0.0
        )

        print("Total paquets emis :", total_packets_sent)
        print("Total pertes :", pertes_totales)
        print(
            "Taux de perte global :",
            round(taux_perte_total, 3),
            "%"
        )
        print(
            "Debit agrege emis :",
            round(
                debit_mbps(total_bytes_sent, duree_aggregate),
                6
            ),
            "Mbps"
        )

    print(
        "Total paquets recus uniques :",
        total_packets_received
    )
    print("Total octets recus :", total_bytes_received)
    print(
        "Debit agrege recu :",
        round(debit_total_recu, 6),
        "Mbps"
    )
    print(
        "Duree utilisee pour le debit agrege :",
        round(duree_aggregate, 3),
        "s"
    )

    print("=================================================")
    print("")


# =========================================================
# BEGIN ACK / STOP ACK
# =========================================================

def construire_begin_ack(partial=False, missing=None, failed_start=None):

    if missing is None:
        missing = sorted(
            set(selected_generators) - started_generators
        )

    if failed_start is None:
        failed_start = sorted(
            set(selected_generators) - started_generators
        )

    message = {
        "kind": "begin_ack",
        "run_id": active_run_id,
        "generators_started": len(started_generators),
        "generators_requested": len(selected_generators),
        "missing_generators": list(missing),
        "failed_start": list(failed_start),
        "partial": bool(partial)
    }

    if partial:
        message["registered_generators"] = sorted(generators)

    return message


def envoyer_begin_ack(partial=False, missing=None, failed_start=None):

    global pending_begin
    global dernier_begin_ack
    global begin_deadline
    global start_retry_due

    if pending_begin is None:
        return False

    ip, port, run_id = pending_begin

    message = construire_begin_ack(
        partial=partial,
        missing=missing,
        failed_start=failed_start
    )

    # Memoriser AVANT l'envoi : si l'envoi echoue, un BEGIN duplique
    # doit renvoyer ce meme ACK, sans reinitialiser le run.
    dernier_begin_ack = {
        "ip": ip,
        "port": int(port),
        "message": message
    }

    succes = envoyer(ip, port, message)

    if not succes:
        print("BEGIN_ACK non envoye, il sera renvoye.")
        return False

    print("BEGIN_ACK envoye.")

    print(
        "Generateurs demarres :",
        len(started_generators),
        "/",
        len(selected_generators)
    )

    if partial:
        print(
            "Demarrage partiel. Manquants :",
            message["missing_generators"]
        )

    pending_begin = None
    begin_deadline = None
    start_retry_due = None

    return True


def envoyer_dernier_begin_ack(ip=None, port=None):

    if dernier_begin_ack is None:
        return False

    if ip is not None:
        dernier_begin_ack["ip"] = ip

    if port is not None:
        dernier_begin_ack["port"] = int(port)

    return envoyer(
        dernier_begin_ack["ip"],
        dernier_begin_ack["port"],
        dernier_begin_ack["message"]
    )


def envoyer_stop_ack(force=False, resend=False, dest=None):

    global pending_stop
    global stop_ack_due
    global max_stop_ack_time
    global stop_ack_sent
    global dernier_stop_ack
    global stop_retry_due

    # Renvoi explicite : le collecteur a retente STOP, donc il n'a
    # probablement pas recu le premier ACK. On reutilise le message
    # exact sans relancer le drainage ni les generateurs.
    if resend:
        if dernier_stop_ack is None:
            return False

        ip, port = dest or (
            dernier_stop_ack["ip"],
            dernier_stop_ack["port"]
        )

        if envoyer(ip, port, dernier_stop_ack["message"]):
            print("STOP_ACK RENVOYE (ACK precedent perdu).")
            return True

        return False

    if pending_stop is None:
        return False

    if stop_ack_sent:
        return False

    tous_arretes = (
        len(stopped_generators) == len(selected_generators)
    )

    if not tous_arretes and not force:
        return False

    ip, port, run_id = pending_stop

    # Completer les donnees manquantes sans inventer de confirmation.
    completer_statistiques_manquantes()

    manquants = sorted(
        set(selected_generators) - stopped_generators
    )

    message = {
        "kind": "stop_ack",
        "run_id": run_id,
        "generators_stopped": len(stopped_generators),
        "generators_requested": len(selected_generators),
        "missing_generators": manquants,
        "forced": bool(force and manquants)
    }

    # Memoriser avant l'envoi pour pouvoir re-ACK un STOP duplique.
    dernier_stop_ack = {
        "ip": ip,
        "port": int(port),
        "message": message
    }

    succes = envoyer(ip, port, message)

    if not succes:

        # Reessayer dans une seconde si l'envoi echoue.
        stop_ack_due = time() + 1.0
        return False

    stop_ack_sent = True

    print("--------------------------------")

    if force and manquants:

        print("STOP_ACK FORCE APRES TIMEOUT.")

        print(
            "Generateurs sans confirmation :",
            manquants
        )

    else:

        print("STOP_ACK envoye apres drainage UDP.")

    print(
        "Generateurs avec rapport recu :",
        len(stopped_generators)
    )

    print(
        "Generateurs sans rapport :",
        len(manquants)
    )

    print("--------------------------------")

    pending_stop = None
    stop_ack_due = None
    max_stop_ack_time = None
    stop_retry_due = None

    return True


# =========================================================
# PLANIFICATION DU STOP ACK
# =========================================================

def planifier_stop_ack():

    global stop_ack_due

    if pending_stop is None:
        return

    if stop_ack_sent:
        return

    if len(stopped_generators) != len(selected_generators):
        return

    if stop_ack_due is None:

        stop_ack_due = time() + DRAIN_SECONDS

        print("Tous les generateurs ont confirme leur arret.")

        print(
            "Drainage UDP :",
            DRAIN_SECONDS,
            "secondes."
        )


# =========================================================
# DEMARRAGE / ARRET DES GENERATEURS
# =========================================================

def envoyer_start(source_ip):

    port_controle = generators.get(source_ip)

    if port_controle is None:
        return False

    return envoyer(
        source_ip,
        port_controle,
        {
            "kind": "start",
            "run_id": active_run_id,
            "rate_mbps": run_rate_mbps,
            "duration_s": run_duration_s,
            "packet_size": configured_packet_size
        }
    )


def demarrer_generateurs():

    global start_retry_due

    if pending_begin is None:
        return

    for source_ip in selected_generators:

        if source_ip in started_generators:
            continue

        succes = envoyer_start(source_ip)

        if succes:
            print("START envoye a :", source_ip)
        else:
            start_failures.add(source_ip)
            print("START NON ENVOYE a :", source_ip)

    start_retry_due = time() + START_RETRY_INTERVAL


def envoyer_stop_aux_generateurs():

    global stop_retry_due

    for source_ip in selected_generators:

        if source_ip in stopped_generators:
            continue

        port_controle = generators.get(source_ip)

        if port_controle is not None:
            envoyer(
                source_ip,
                port_controle,
                {
                    "kind": "stop",
                    "run_id": active_run_id
                }
            )
            print("STOP envoye a :", source_ip)

    stop_retry_due = time() + STOP_RETRY_INTERVAL


def envoyer_stopped_ack(source_ip, run_id, accepted, reason=""):

    port_controle = generators.get(source_ip)

    if port_controle is None:
        return False

    message = {
        "kind": "generator_stopped_ack",
        "run_id": run_id,
        "accepted": bool(accepted)
    }

    if reason:
        message["reason"] = reason

    return envoyer(source_ip, port_controle, message)


# =========================================================
# RECEPTION DES MESSAGES
# =========================================================

def recevoir(ip, port, donnees):

    global active_run_id

    global load_packets_received
    global load_bytes_received
    global load_duplicates
    global load_first_packet_at
    global load_last_packet_at

    global source_stats
    global received_sequences

    global selected_generators
    global started_generators
    global stopped_generators
    global start_failures

    global pending_begin
    global pending_stop

    global stop_ack_due
    global max_stop_ack_time
    global stop_ack_sent
    global dernier_stop_ack
    global dernier_begin_ack

    global run_started_at
    global stop_requested_at

    global configured_packet_size
    global run_rate_mbps
    global run_duration_s
    global accept_windows_load

    global begin_deadline
    global start_retry_due
    global stop_retry_due

    texte = convertir_texte(donnees)

    try:

        message = json.loads(texte)

    except Exception:

        print("Message JSON invalide.")
        return

    if not isinstance(message, dict):
        return

    kind = message.get("kind")
    run_id = message.get("run_id")

    source = str(ip)

    # =====================================================
    # REGISTER
    # =====================================================

    if kind == "register":

        nouveau_port = convertir_int(port, -1)

        if nouveau_port <= 0:
            print("REGISTER invalide :", source)
            return

        ancien_port = generators.get(source)

        premiere_inscription = (
            source not in generators
        )

        port_modifie = (
            ancien_port is not None
            and ancien_port != nouveau_port
        )

        generators[source] = nouveau_port
        generators_last_seen[source] = time()

        envoyer(
            ip,
            nouveau_port,
            {
                "kind": "register_ack",
                "source_ip": "192.168.99.11"
            }
        )

        if premiere_inscription or port_modifie:

            print(
                "GENERATEUR ENREGISTRE :",
                source,
                "port",
                nouveau_port
            )

        return

    # =====================================================
    # GENERATOR STARTED
    # =====================================================

    if kind == "generator_started":

        if run_id != active_run_id:
            return

        if source not in selected_generators:

            print(
                "STARTED IGNORE : source non selectionnee",
                source
            )

            return

        generators_last_seen[source] = time()

        if source not in started_generators:

            started_generators.add(source)

            print(
                "GENERATEUR DEMARRE :",
                source
            )

        start_failures.discard(source)

        if len(started_generators) == len(selected_generators):

            if pending_begin is not None:
                envoyer_begin_ack(partial=False)

        return

    # =====================================================
    # GENERATOR STOPPED
    # =====================================================

    if kind == "generator_stopped":

        if run_id != active_run_id:

            # Rapport d'un run deja remplace : l'acquitter en refus pour
            # arreter les retransmissions, sans compter les paquets.
            envoyer_stopped_ack(
                source,
                run_id,
                False,
                "run inactif"
            )
            return

        if source not in selected_generators:

            print(
                "STOPPED IGNORE : source non selectionnee",
                source
            )

            return

        generators_last_seen[source] = time()

        # Rapport deja traite : re-ACK sans recompter.
        if source in stopped_generators:

            print(
                "STOPPED DUPLIQUE : re-ACK",
                source
            )

            envoyer_stopped_ack(source, run_id, True)
            return

        if source not in source_stats:

            print(
                "STOPPED sans statistiques initialisees :",
                source
            )

            envoyer_stopped_ack(
                source,
                run_id,
                False,
                "statistiques non initialisees"
            )
            return

        stats = source_stats[source]

        try:

            packets_sent = convertir_int(
                message.get("packets_sent", 0),
                -1
            )

            bytes_sent = convertir_int(
                message.get("bytes_sent", 0),
                -1
            )

            duration_s = convertir_float(
                message.get("duration_s", 0.0),
                -1.0
            )

            last_sequence = convertir_int(
                message.get("last_sequence", -1),
                -2
            )

            send_errors = convertir_int(
                message.get("send_errors", 0),
                -1
            )

        except Exception:

            envoyer_stopped_ack(
                source,
                run_id,
                False,
                "rapport illisible"
            )
            return

        if (
            packets_sent < 0
            or bytes_sent < 0
            or duration_s <= 0
            or last_sequence < -1
            or send_errors < 0
        ):

            print(
                "Rapport generator_stopped invalide :",
                source
            )

            envoyer_stopped_ack(
                source,
                run_id,
                False,
                "valeurs invalides"
            )
            return

        stats["packets_sent"] = packets_sent
        stats["bytes_sent"] = bytes_sent
        stats["duration_s"] = duration_s
        stats["duration_estimated"] = False
        stats["last_sequence_sent"] = last_sequence
        stats["send_errors"] = send_errors
        stats["report_received"] = True

        # Coherence declaree : packets_sent doit valoir last_sequence+1.
        # Une incoherence rend le decompte non exact.
        if (
            packets_sent > 0
            and last_sequence != packets_sent - 1
        ):

            print(
                "ANOMALIE : packets_sent incoherent avec last_sequence pour",
                source
            )

            stats["packets_sent_estimated"] = True

        stats["send_interval_s"] = convertir_float(
            message.get("send_interval_s", 0)
        )

        stats["packets_theoretical"] = convertir_int(
            message.get("packets_theoretical", 0)
        )

        stats["max_burst"] = convertir_int(
            message.get("max_burst", 0)
        )

        stats["send_duration_avg_ms"] = convertir_float(
            message.get("send_duration_avg_ms", 0)
        )

        stats["send_duration_max_ms"] = convertir_float(
            message.get("send_duration_max_ms", 0)
        )

        stats["interval_avg_ms"] = convertir_float(
            message.get("interval_avg_ms", 0)
        )

        stats["interval_max_ms"] = convertir_float(
            message.get("interval_max_ms", 0)
        )

        stats["ecart_theorique_avg_ms"] = convertir_float(
            message.get("ecart_theorique_avg_ms", 0)
        )

        stats["ecart_theorique_max_ms"] = convertir_float(
            message.get("ecart_theorique_max_ms", 0)
        )

        stats["ecart_theorique_min_ms"] = convertir_float(
            message.get("ecart_theorique_min_ms", 0)
        )

        stats["paquets_theoriques_attendus"] = convertir_int(
            message.get("paquets_theoriques_attendus", 0)
        )

        stats["paquets_effectivement_envoyes"] = convertir_int(
            message.get("paquets_effectivement_envoyes", 0)
        )

        stats["echeances_sautees"] = convertir_int(
            message.get("echeances_sautees", 0)
        )

        stats["paquets_restants_non_traites"] = convertir_int(
            message.get("paquets_restants_non_traites", 0)
        )

        stats["taux_de_couverture_pct"] = convertir_float(
            message.get("taux_de_couverture_pct", 0)
        )

        stats["debit_campagne_mbps"] = convertir_float(
            message.get("debit_campagne_mbps", 0)
        )

        stats["debit_fenetre_emission_mbps"] = convertir_float(
            message.get("debit_fenetre_emission_mbps", 0)
        )

        stopped_generators.add(source)

        # ACK du rapport : le generateur peut arreter ses retransmissions.
        envoyer_stopped_ack(source, run_id, True)

        print("--------------------------------")
        print("GENERATEUR ARRETE :", source)

        print(
            "Paquets declares envoyes :",
            stats["packets_sent"]
        )

        print(
            "Derniere sequence declaree :",
            stats["last_sequence_sent"]
        )

        print(
            "Paquets uniques recus :",
            stats["packets_received"]
        )

        print(
            "Octets declares envoyes :",
            stats["bytes_sent"]
        )

        print(
            "Duree declaree :",
            round(stats["duration_s"], 3),
            "s"
        )

        print(
            "Erreurs d'envoi :",
            stats["send_errors"]
        )

        print(
            "Doublons detectes :",
            stats["duplicate_packets"]
        )

        print("--------------------------------")

        planifier_stop_ack()

        return

    # =====================================================
    # BEGIN
    # =====================================================

    if kind == "begin":

        nouveau_run_id = run_id

        if not nouveau_run_id:

            print("BEGIN sans run_id.")
            return

        # BEGIN duplique : renvoyer le dernier ACK sans reinitialiser.
        if (
            nouveau_run_id == active_run_id
            and (
                pending_begin is not None
                or dernier_begin_ack is not None
            )
        ):

            print("BEGIN DUPLIQUE : aucun reset.")

            if dernier_begin_ack is not None:
                envoyer_dernier_begin_ack(ip, port)
            else:
                # Le premier BEGIN attend encore ses generator_started.
                # La boucle principale continue les retransmissions START.
                print("Demarrage deja en cours.")

            return

        # Un nouveau run remplace l'ancien. On arrete d'abord les
        # generateurs de l'ancien run pour eviter les orphelins.
        if active_run_id is not None and selected_generators:

            print(
                "NOUVEAU RUN : arret de l'ancien run",
                active_run_id
            )

            for source_ip in selected_generators:

                if source_ip in stopped_generators:
                    continue

                port_controle = generators.get(source_ip)

                if port_controle is not None:
                    envoyer(
                        source_ip,
                        port_controle,
                        {
                            "kind": "stop",
                            "run_id": active_run_id
                        }
                    )

        active_run_id = nouveau_run_id

        load_packets_received = 0
        load_bytes_received = 0
        load_duplicates = 0
        load_first_packet_at = None
        load_last_packet_at = None

        source_stats = {}
        received_sequences = {}

        started_generators = set()
        stopped_generators = set()
        start_failures = set()

        pending_stop = None

        stop_ack_due = None
        max_stop_ack_time = None
        stop_ack_sent = False
        dernier_stop_ack = None
        stop_retry_due = None

        run_started_at = time()
        stop_requested_at = 0.0

        run_rate_mbps = convertir_float(
            message.get("generator_rate_mbps", 0.5),
            0.5
        )

        run_duration_s = convertir_float(
            message.get("generator_duration_s", 60),
            60.0
        )

        configured_packet_size = convertir_int(
            message.get("generator_packet_size", DEFAULT_PACKET_SIZE),
            DEFAULT_PACKET_SIZE
        )

        accept_windows_load = bool(
            message.get("windows_load", False)
        )

        brut = message.get("generators", [])

        if not isinstance(brut, list):
            print("BEGIN : liste de generateurs invalide.")
            brut = []

        selected_generators = []

        for valeur in brut:

            source_ip = str(valeur)

            if source_ip and source_ip not in selected_generators:
                selected_generators.append(source_ip)

        pending_begin = (
            ip,
            int(port),
            nouveau_run_id
        )

        dernier_begin_ack = None
        begin_deadline = None
        start_retry_due = None

        print("--------------------------------")
        print("NOUVELLE EXPERIENCE :", active_run_id)

        print(
            "Generateurs demandes :",
            selected_generators
        )

        print(
            "Charge Windows acceptee :",
            accept_windows_load
        )

        print("--------------------------------")

        # Generateurs non enregistres ou trop anciens.
        maintenant = time()

        missing = [
            source_ip
            for source_ip in selected_generators
            if (
                source_ip not in generators
                or (
                    maintenant
                    - generators_last_seen.get(source_ip, 0.0)
                    > REGISTER_TIMEOUT
                )
            )
        ]

        if missing:

            print(
                "GENERATEURS ENREGISTRES :",
                sorted(generators)
            )

            print(
                "GENERATEURS MANQUANTS :",
                missing
            )

            envoyer_begin_ack(
                partial=True,
                missing=missing,
                failed_start=[]
            )

            return

        for source_ip in selected_generators:
            initialiser_statistiques(source_ip)

        if not selected_generators:

            # Mode sans charge ou charge Windows : aucun generateur PT.
            envoyer_begin_ack(partial=False)
            return

        begin_deadline = time() + START_TIMEOUT
        demarrer_generateurs()

        return

    # =====================================================
    # PROBE
    # =====================================================

    if kind == "probe":

        envoyer(
            ip,
            port,
            {
                "kind": "echo",
                "run_id": run_id,
                "probe_id": message.get("probe_id"),
                "source_ip": ip,
                "source_port": port
            }
        )

        return

    # =====================================================
    # LOAD
    # =====================================================

    if kind == "load":

        if run_id != active_run_id:
            return

        source_generee = source in selected_generators

        source_windows = (
            accept_windows_load
            and not selected_generators
        )

        if not source_generee and not source_windows:

            print(
                "LOAD IGNORE : source non selectionnee",
                source
            )

            return

        if source_generee and source not in received_sequences:
            return

        if source_windows and source not in received_sequences:
            received_sequences[source] = set()

        sequence = message.get("sequence")

        if (
            not isinstance(sequence, int)
            or isinstance(sequence, bool)
            or sequence < 0
        ):

            print(
                "LOAD IGNORE : sequence invalide",
                source
            )

            return

        sequences = received_sequences[source]

        # Detection des doublons.
        if sequence in sequences:

            load_duplicates += 1

            if source_generee:
                source_stats[source]["duplicate_packets"] += 1

            return

        sequences.add(sequence)

        taille = len(
            texte.encode("utf-8")
        )

        # Comptabiliser uniquement les paquets uniques.
        load_packets_received += 1
        load_bytes_received += taille

        maintenant_reception = time()

        if load_first_packet_at is None:
            load_first_packet_at = maintenant_reception

        load_last_packet_at = maintenant_reception

        if source_generee:

            stats = source_stats[source]

            if stats["first_packet_at"] is None:
                stats["first_packet_at"] = maintenant_reception

            stats["last_packet_at"] = maintenant_reception

            stats["packets_received"] += 1
            stats["bytes_received"] += taille

            if sequence > stats["last_sequence"]:
                stats["last_sequence"] = sequence

            if stats["packet_size_min"] is None:
                stats["packet_size_min"] = taille
                stats["packet_size_max"] = taille
            else:
                if taille < stats["packet_size_min"]:
                    stats["packet_size_min"] = taille
                if taille > stats["packet_size_max"]:
                    stats["packet_size_max"] = taille

            generators_last_seen[source] = maintenant_reception

        return

    # =====================================================
    # STOP GENERATORS
    # =====================================================

    if kind == "stop_generators":

        if run_id != active_run_id:
            return

        # Le collecteur retente STOP tant qu'il n'a pas recu l'ACK.
        # Si l'ACK a deja ete envoye, le renvoyer sans redemarrer.
        if stop_ack_sent:

            envoyer_stop_ack(
                resend=True,
                dest=(ip, int(port))
            )
            return

        # Drainage deja en cours : mettre a jour la destination et
        # laisser la boucle principale envoyer l'ACK.
        if pending_stop is not None:

            pending_stop = (
                ip,
                int(port),
                run_id
            )

            print("STOP DEJA EN COURS : attente du drainage.")
            return

        print("Commande STOP recue.")

        pending_stop = (
            ip,
            int(port),
            run_id
        )

        stop_requested_at = time()

        max_stop_ack_time = (
            stop_requested_at + MAX_DRAIN_SECONDS
        )

        stop_ack_due = None
        stop_retry_due = time()

        envoyer_stop_aux_generateurs()

        # Si les generateurs ont deja termine automatiquement,
        # le drainage commence maintenant.
        planifier_stop_ack()

        return

    # =====================================================
    # STATS REQUEST
    # =====================================================

    if kind == "stats_request":

        if run_id != active_run_id:
            return

        # Un STOP_ACK force autorise aussi les statistiques.
        # On ne pretend pas que les generateurs manquants
        # ont reellement confirme leur arret.
        tous_arretes = (
            len(stopped_generators) == len(selected_generators)
        )

        if not stop_ack_sent and not tous_arretes:

            print(
                "STATISTIQUES NON ENVOYEES :",
                len(stopped_generators),
                "/",
                len(selected_generators),
                "rapports recus"
            )

            return

        completer_statistiques_manquantes()

        sources_a_envoyer = {}

        for source_ip in selected_generators:

            stats = source_stats.get(source_ip)

            # Generateur jamais demarre : aucune statistique a envoyer.
            if stats is None:
                continue

            sources_a_envoyer[source_ip] = {

                "packets_sent": stats["packets_sent"],
                "packets_sent_estimated": stats["packets_sent_estimated"],
                "bytes_sent": stats["bytes_sent"],

                "packets_received": stats["packets_received"],
                "bytes_received": stats["bytes_received"],

                "duration_s": stats["duration_s"],
                "duration_estimated": stats["duration_estimated"],

                "duplicate_packets": stats["duplicate_packets"],

                "last_sequence": stats["last_sequence"],
                "last_sequence_sent": stats["last_sequence_sent"],

                "send_errors": stats["send_errors"],

                "first_packet_at": stats["first_packet_at"],
                "last_packet_at": stats["last_packet_at"],

                "report_received": stats["report_received"],

                "send_interval_s": stats["send_interval_s"],
                "packets_theoretical": stats["packets_theoretical"],
                "max_burst": stats["max_burst"],
                "send_duration_avg_ms": stats["send_duration_avg_ms"],
                "send_duration_max_ms": stats["send_duration_max_ms"],
                "interval_avg_ms": stats["interval_avg_ms"],
                "interval_max_ms": stats["interval_max_ms"],
                "ecart_theorique_avg_ms": stats["ecart_theorique_avg_ms"],
                "ecart_theorique_max_ms": stats["ecart_theorique_max_ms"],
                "ecart_theorique_min_ms": stats["ecart_theorique_min_ms"],
                "paquets_theoriques_attendus": stats["paquets_theoriques_attendus"],
                "paquets_effectivement_envoyes": stats["paquets_effectivement_envoyes"],
                "echeances_sautees": stats["echeances_sautees"],
                "paquets_restants_non_traites": stats["paquets_restants_non_traites"],
                "taux_de_couverture_pct": stats["taux_de_couverture_pct"],
                "debit_campagne_mbps": stats["debit_campagne_mbps"],
                "debit_fenetre_emission_mbps": stats["debit_fenetre_emission_mbps"],

                "packet_size_min": stats["packet_size_min"],
                "packet_size_max": stats["packet_size_max"]
            }

        # Fenetre globale : premier paquet recu au dernier paquet recu,
        # tous generateurs et charge Windows confondus.
        fenetre_debut = load_first_packet_at
        fenetre_fin = load_last_packet_at

        fenetre_duree = 0.0

        if (
            fenetre_debut is not None
            and fenetre_fin is not None
            and fenetre_fin > fenetre_debut
        ):
            fenetre_duree = fenetre_fin - fenetre_debut

        envoyer(
            ip,
            port,
            {
                "kind": "stats",
                "run_id": active_run_id,

                "load_packets_received": load_packets_received,
                "load_bytes_received": load_bytes_received,
                "load_duplicates": load_duplicates,

                "measurement_start": fenetre_debut,
                "measurement_end": fenetre_fin,
                "measurement_duration_s": fenetre_duree,

                "sources": sources_a_envoyer
            }
        )

        print("--------------------------------")
        print("STATISTIQUES ENVOYEES")

        print(
            "Paquets uniques :",
            load_packets_received
        )

        print(
            "Octets uniques :",
            load_bytes_received
        )

        print(
            "Doublons :",
            load_duplicates
        )

        for source_ip in selected_generators:

            stats = source_stats.get(source_ip)

            if stats is None:
                continue

            envoyes = stats["packets_sent"]
            recus = stats["packets_received"]

            print(
                source_ip,
                "| envoyes :",
                (">=" if stats["packets_sent_estimated"] else ""),
                envoyes,
                "| recus uniques :",
                recus,
                "| doublons :",
                stats["duplicate_packets"],
                "| duree :",
                round(stats["duration_s"], 3),
                "s",
                "(estimee)" if stats["duration_estimated"] else ""
            )

            if recus > envoyes:

                print(
                    "ANOMALIE : plus de paquets recus que declares envoyes pour",
                    source_ip
                )

        print("--------------------------------")

        afficher_mesures_debit()

        return

    print("Type de message inconnu :", kind)


# =========================================================
# NETTOYAGE
# =========================================================

def cleanUp():

    try:
        udp.stop()
    except Exception:
        pass


# =========================================================
# PROGRAMME PRINCIPAL
# =========================================================

def main():

    global stop_ack_due
    global max_stop_ack_time
    global begin_deadline
    global start_retry_due
    global stop_retry_due

    udp.onReceive(recevoir)

    if not udp.begin(PORT):

        print(
            "Impossible d'ouvrir le port UDP",
            PORT
        )

        return

    print("Serveur Echo QoS actif")
    print("Adresse : 192.168.99.11")
    print("Port UDP :", PORT)

    while True:

        maintenant = time()

        # -------------------------------------------------
        # TIMEOUT DE DEMARRAGE
        # -------------------------------------------------

        if (
            pending_begin is not None
            and begin_deadline is not None
            and maintenant >= begin_deadline
        ):

            manquants = sorted(
                set(selected_generators) - started_generators
            )

            print(
                "TIMEOUT DEMARRAGE - BEGIN_ACK PARTIEL"
            )

            envoyer_begin_ack(
                partial=True,
                missing=manquants,
                failed_start=sorted(
                    set(selected_generators) - started_generators
                )
            )

            # Securite : arreter les generateurs qui ont demarre.
            for source_ip in list(started_generators):
                port_controle = generators.get(source_ip)
                if port_controle is not None:
                    envoyer(
                        source_ip,
                        port_controle,
                        {
                            "kind": "stop",
                            "run_id": active_run_id
                        }
                    )

            begin_deadline = None
            start_retry_due = None

        # -------------------------------------------------
        # RETRANSMISSION START
        # -------------------------------------------------

        if (
            pending_begin is not None
            and start_retry_due is not None
            and maintenant >= start_retry_due
        ):

            demarrer_generateurs()

        # -------------------------------------------------
        # RETRANSMISSION STOP
        # -------------------------------------------------

        if (
            pending_stop is not None
            and not stop_ack_sent
            and stop_retry_due is not None
            and maintenant >= stop_retry_due
            and (
                max_stop_ack_time is None
                or maintenant < max_stop_ack_time
            )
        ):

            envoyer_stop_aux_generateurs()

        # -------------------------------------------------
        # DRAINAGE NORMAL
        # -------------------------------------------------

        if (
            pending_stop is not None
            and stop_ack_due is not None
            and maintenant >= stop_ack_due
        ):

            envoyer_stop_ack(force=False)

        # -------------------------------------------------
        # TIMEOUT MAXIMAL
        # -------------------------------------------------

        if (
            pending_stop is not None
            and max_stop_ack_time is not None
            and maintenant >= max_stop_ack_time
        ):

            print(
                "TIMEOUT MAX ATTEINT - STOP_ACK FORCE"
            )

            envoyer_stop_ack(force=True)

        sleep(0.05)


if __name__ == "__main__":
    main()
