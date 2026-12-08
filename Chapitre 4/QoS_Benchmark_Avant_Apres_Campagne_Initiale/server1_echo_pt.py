
"""
Serveur UDP QoS multi-PC - Cisco Packet Tracer

Version corrigee :
- Inscription sans affichage repetitif.
- Deduplication des paquets.
- Comptabilisation par generateur.
- Arret avec drainage UDP.
- Timeout maximal fonctionnel.
- Statistiques de debit par PC et agregees.
- Estimation des pertes si un rapport generateur manque.

Le protocole JSON existant est conserve.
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

DEFAULT_PACKET_SIZE = 1000

udp = UDPSocket()


# =========================================================
# ETAT GLOBAL
# =========================================================

active_run_id = None

load_packets_received = 0
load_bytes_received = 0
load_duplicates = 0

# Adresse IP -> port de controle du generateur
generators = {}

# Statistiques par adresse IP
source_stats = {}

# Numeros de sequence deja recus
received_sequences = {}

selected_generators = []
started_generators = set()
stopped_generators = set()

pending_begin = None
pending_stop = None

stop_ack_due = None
max_stop_ack_time = None

# Permet de distinguer un arret reel d'un arret force.
stop_ack_sent = False

run_started_at = 0.0
stop_requested_at = 0.0

configured_packet_size = DEFAULT_PACKET_SIZE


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

        "duplicate_packets": 0,

        "last_sequence": -1,
        "last_sequence_sent": -1,

        "send_errors": 0
    }

    received_sequences[source_ip] = set()


def estimer_packets_sent(source_ip):

    """
    Estimation minimale depuis la derniere sequence recue.

    Cette estimation ne peut pas connaitre les paquets perdus
    apres le dernier paquet effectivement recu.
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


# =========================================================
# COMPLETION DES STATISTIQUES MANQUANTES
# =========================================================

def completer_statistiques_manquantes():

    """
    Complete les statistiques des generateurs qui n'ont pas
    envoye generator_stopped.

    Les valeurs reconstruites sont des estimations.
    """

    duree_estimee = duree_experience_estimee()

    for source_ip in selected_generators:

        if source_ip not in source_stats:
            continue

        stats = source_stats[source_ip]

        # Un rapport generator_stopped a deja ete recu.
        if source_ip in stopped_generators:
            continue

        # Estimation minimale du nombre de paquets emis.
        if stats["packets_sent"] == 0:

            paquets_estimes = estimer_packets_sent(source_ip)

            stats["packets_sent"] = paquets_estimes

            if paquets_estimes > 0:

                if stats["packets_received"] > 0:

                    taille_moyenne = (
                        stats["bytes_received"]
                        / stats["packets_received"]
                    )

                else:

                    taille_moyenne = configured_packet_size

                stats["bytes_sent"] = int(
                    paquets_estimes * taille_moyenne
                )

                print(
                    "ESTIMATION :",
                    source_ip,
                    "| paquets emis au minimum :",
                    paquets_estimes
                )

        if stats["duration_s"] <= 0:

            stats["duration_s"] = duree_estimee


# =========================================================
# INITIALISATION DES MESURES DE DEBIT
# =========================================================

def afficher_mesures_debit():

    print("")
    print("=================================================")
    print("       MESURES DE DEBIT ET DE PERTES")
    print("=================================================")

    total_bytes_sent = 0
    total_bytes_received = 0

    total_packets_sent = 0
    total_packets_received = 0

    duree_aggregate = 0.0

    for source_ip in selected_generators:

        stats = source_stats.get(source_ip)

        if not stats:
            continue

        envoyes = stats["packets_sent"]
        recus = stats["packets_received"]

        octets_envoyes = stats["bytes_sent"]
        octets_recus = stats["bytes_received"]

        duree = stats["duration_s"]

        if duree <= 0:
            duree = duree_experience_estimee()

        if duree > duree_aggregate:
            duree_aggregate = duree

        # Pertes calculees a partir des compteurs disponibles.
        pertes = max(
            0,
            envoyes - recus
        )

        if envoyes > 0:

            taux_perte = (
                pertes * 100.0
            ) / envoyes

        else:

            taux_perte = 0.0

        debit_emis = debit_mbps(
            octets_envoyes,
            duree
        )

        debit_recu = debit_mbps(
            octets_recus,
            duree
        )

        total_bytes_sent += octets_envoyes
        total_bytes_received += octets_recus

        total_packets_sent += envoyes
        total_packets_received += recus

        estimation = (
            source_ip not in stopped_generators
        )

        print("")
        print("GENERATEUR :", source_ip)

        print(
            "Paquets emis :",
            envoyes,
            "(estimation)" if estimation else "(rapport)"
        )

        print("Paquets recus uniques :", recus)

        print("Pertes estimees :", pertes)

        print(
            "Taux de perte estime :",
            round(taux_perte, 3),
            "%"
        )

        print(
            "Octets emis :",
            octets_envoyes
        )

        print(
            "Octets recus :",
            octets_recus
        )

        print(
            "Debit applicatif emis :",
            round(debit_emis, 6),
            "Mbps"
        )

        print(
            "Debit applicatif recu :",
            round(debit_recu, 6),
            "Mbps"
        )

        print(
            "Doublons :",
            stats["duplicate_packets"]
        )

        print(
            "Erreurs d'envoi declarees :",
            stats["send_errors"]
        )

        print(
            "Duree utilisee :",
            round(duree, 3),
            "s"
        )

        if estimation:

            print(
                "ATTENTION : statistiques partiellement estimees."
            )

    # -----------------------------------------------------
    # DEBIT AGREGÉ
    # -----------------------------------------------------

    if duree_aggregate <= 0:
        duree_aggregate = duree_experience_estimee()

    debit_total_emis = debit_mbps(
        total_bytes_sent,
        duree_aggregate
    )

    debit_total_recu = debit_mbps(
        total_bytes_received,
        duree_aggregate
    )

    pertes_totales = max(
        0,
        total_packets_sent - total_packets_received
    )

    if total_packets_sent > 0:

        taux_perte_total = (
            pertes_totales * 100.0
        ) / total_packets_sent

    else:

        taux_perte_total = 0.0

    print("")
    print("---------------- DEBIT AGREGÉ ----------------")

    print(
        "Total paquets emis :",
        total_packets_sent
    )

    print(
        "Total paquets recus uniques :",
        total_packets_received
    )

    print(
        "Total pertes estimees :",
        pertes_totales
    )

    print(
        "Taux de perte global estime :",
        round(taux_perte_total, 3),
        "%"
    )

    print(
        "Total octets emis :",
        total_bytes_sent
    )

    print(
        "Total octets recus :",
        total_bytes_received
    )

    print(
        "Debit agrege emis :",
        round(debit_total_emis, 6),
        "Mbps"
    )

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
# ENVOI BEGIN ACK
# =========================================================

def envoyer_begin_ack():

    global pending_begin

    if pending_begin is None:
        return

    ip, port, run_id = pending_begin

    succes = envoyer(
        ip,
        port,
        {
            "kind": "begin_ack",
            "run_id": run_id,
            "generators_started": len(started_generators),
            "generators_requested": len(selected_generators),
            "missing_generators": []
        }
    )

    if not succes:
        return

    print("BEGIN_ACK envoye.")

    print(
        "Generateurs demarres :",
        len(started_generators)
    )

    pending_begin = None


# =========================================================
# ENVOI STOP ACK
# =========================================================

def envoyer_stop_ack(force=False):

    global pending_stop
    global stop_ack_due
    global max_stop_ack_time
    global stop_ack_sent

    if pending_stop is None:
        return

    if stop_ack_sent:
        return

    tous_arretes = (
        len(stopped_generators) == len(selected_generators)
    )

    if not tous_arretes and not force:
        return

    ip, port, run_id = pending_stop

    # Completer les donnees manquantes sans inventer
    # de confirmation de la part des generateurs.
    completer_statistiques_manquantes()

    manquants = [
        g for g in selected_generators
        if g not in stopped_generators
    ]

    succes = envoyer(
        ip,
        port,
        {
            "kind": "stop_ack",
            "run_id": run_id,
            "generators_stopped": len(selected_generators),
            "generators_requested": len(selected_generators)
        }
    )

    if not succes:

        # Reessayer dans une seconde si l'envoi echoue.
        stop_ack_due = time() + 1.0
        return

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


# =========================================================
# RECEPTION DES MESSAGES
# =========================================================

def recevoir(ip, port, donnees):

    global active_run_id

    global load_packets_received
    global load_bytes_received
    global load_duplicates

    global source_stats
    global received_sequences

    global selected_generators
    global started_generators
    global stopped_generators

    global pending_begin
    global pending_stop

    global stop_ack_due
    global max_stop_ack_time
    global stop_ack_sent

    global run_started_at
    global stop_requested_at

    global configured_packet_size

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

        ancien_port = generators.get(source)

        nouveau_port = int(port)

        premiere_inscription = (
            source not in generators
        )

        port_modifie = (
            ancien_port is not None
            and ancien_port != nouveau_port
        )

        generators[source] = nouveau_port

        envoyer(
            ip,
            nouveau_port,
            {
                "kind": "register_ack",
                "source_ip": "192.168.99.11"
            }
        )

        # Ne pas afficher un message a chaque rafraichissement.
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

        if source not in started_generators:

            started_generators.add(source)

            print(
                "GENERATEUR DEMARRE :",
                source
            )

        if (
            pending_begin is not None
            and len(started_generators) == len(selected_generators)
        ):

            envoyer_begin_ack()

        return

    # =====================================================
    # GENERATOR STOPPED
    # =====================================================

    if kind == "generator_stopped":

        if run_id != active_run_id:
            return

        if source not in selected_generators:

            print(
                "STOPPED IGNORE : source non selectionnee",
                source
            )

            return

        if source in stopped_generators:

            print(
                "STOPPED DUPLIQUE IGNORE :",
                source
            )

            return

        if source not in source_stats:

            print(
                "STOPPED sans statistiques initialisees :",
                source
            )

            return

        stats = source_stats[source]

        try:

            stats["packets_sent"] = int(
                message.get("packets_sent", 0)
            )

            stats["bytes_sent"] = int(
                message.get("bytes_sent", 0)
            )

            stats["duration_s"] = float(
                message.get("duration_s", 0.0)
            )

            stats["last_sequence_sent"] = int(
                message.get("last_sequence", -1)
            )

            stats["send_errors"] = int(
                message.get("send_errors", 0)
            )

        except Exception:

            print(
                "Rapport generator_stopped invalide :",
                source
            )

            return

        stopped_generators.add(source)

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

        active_run_id = nouveau_run_id

        load_packets_received = 0
        load_bytes_received = 0
        load_duplicates = 0

        source_stats = {}
        received_sequences = {}

        started_generators = set()
        stopped_generators = set()

        pending_stop = None

        stop_ack_due = None
        max_stop_ack_time = None
        stop_ack_sent = False

        run_started_at = time()
        stop_requested_at = 0.0

        try:

            configured_packet_size = int(
                message.get(
                    "generator_packet_size",
                    DEFAULT_PACKET_SIZE
                )
            )

        except Exception:

            configured_packet_size = DEFAULT_PACKET_SIZE

        selected_generators = [
            str(x)
            for x in message.get("generators", [])
        ]

        pending_begin = (
            ip,
            int(port),
            nouveau_run_id
        )

        print("--------------------------------")
        print("NOUVELLE EXPERIENCE :", active_run_id)

        print(
            "Generateurs demandes :",
            selected_generators
        )

        print("--------------------------------")

        missing = [
            source_ip
            for source_ip in selected_generators
            if source_ip not in generators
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

            envoyer(
                ip,
                port,
                {
                    "kind": "begin_ack",
                    "run_id": active_run_id,
                    "generators_started": 0,
                    "generators_requested": len(selected_generators),
                    "missing_generators": missing,
                    "registered_generators": sorted(generators)
                }
            )

            pending_begin = None
            return

        for source_ip in selected_generators:

            initialiser_statistiques(source_ip)

        # Envoyer START aux generateurs.
        for source_ip in selected_generators:

            port_controle = generators[source_ip]

            succes = envoyer(
                source_ip,
                port_controle,
                {
                    "kind": "start",
                    "run_id": active_run_id,

                    "rate_mbps": float(
                        message.get(
                            "generator_rate_mbps",
                            0.5
                        )
                    ),

                    "duration_s": float(
                        message.get(
                            "generator_duration_s",
                            60
                        )
                    ),

                    "packet_size": configured_packet_size
                }
            )

            if succes:

                print(
                    "START envoye a :",
                    source_ip
                )

        if not selected_generators:
            envoyer_begin_ack()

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

        if source not in selected_generators:

            print(
                "LOAD IGNORE : source non selectionnee",
                source
            )

            return

        if source not in received_sequences:
            return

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

            source_stats[source]["duplicate_packets"] += 1

            return

        sequences.add(sequence)

        taille = len(
            texte.encode("utf-8")
        )

        # Comptabiliser uniquement les paquets uniques.
        load_packets_received += 1
        load_bytes_received += taille

        stats = source_stats[source]

        stats["packets_received"] += 1
        stats["bytes_received"] += taille

        if sequence > stats["last_sequence"]:
            stats["last_sequence"] = sequence

        return

    # =====================================================
    # STOP GENERATORS
    # =====================================================

    if kind == "stop_generators":

        if run_id != active_run_id:
            return

        if stop_ack_sent:
            return

        print("Commande STOP recue.")

        pending_stop = (
            ip,
            int(port),
            run_id
        )

        stop_requested_at = time()

        # IMPORTANT :
        # Le timeout maximal commence immediatement.
        # Il ne depend plus de la reception des rapports
        # generator_stopped.
        max_stop_ack_time = (
            stop_requested_at + MAX_DRAIN_SECONDS
        )

        stop_ack_due = None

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

                print(
                    "STOP envoye a :",
                    source_ip
                )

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

        # Preparer les statistiques sans exposer les sets.
        sources_a_envoyer = {}

        for source_ip in selected_generators:

            stats = source_stats[source_ip]

            sources_a_envoyer[source_ip] = {

                "packets_sent": stats["packets_sent"],
                "bytes_sent": stats["bytes_sent"],

                "packets_received": stats["packets_received"],
                "bytes_received": stats["bytes_received"],

                "duration_s": stats["duration_s"],

                "duplicate_packets": stats["duplicate_packets"],

                "last_sequence": stats["last_sequence"],
                "last_sequence_sent": stats["last_sequence_sent"],

                "send_errors": stats["send_errors"]
            }

        # Conserver exactement la structure attendue par
        # collecteur_windows.py.
        envoyer(
            ip,
            port,
            {
                "kind": "stats",
                "run_id": active_run_id,

                "load_packets_received": load_packets_received,
                "load_bytes_received": load_bytes_received,
                "load_duplicates": load_duplicates,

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

            stats = source_stats[source_ip]

            envoyes = stats["packets_sent"]
            recus = stats["packets_received"]

            derniere_sequence = stats["last_sequence"]
            derniere_sequence_envoyee = stats["last_sequence_sent"]

            print(
                source_ip,
                "| envoyes :",
                envoyes,
                "| recus uniques :",
                recus,
                "| doublons :",
                stats["duplicate_packets"],
                "| duree :",
                round(stats["duration_s"], 3),
                "s"
            )

            if recus > envoyes:

                print(
                    "ANOMALIE : plus de paquets recus que declares envoyes pour",
                    source_ip
                )

            if (
                derniere_sequence >= envoyes
                and envoyes > 0
            ):

                print(
                    "ANOMALIE : numero de sequence superieur au compteur envoye pour",
                    source_ip
                )

            if (
                derniere_sequence != derniere_sequence_envoyee
                and source_ip in stopped_generators
            ):

                print(
                    "INFO : derniere sequence recue differente de la derniere sequence declaree pour",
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
