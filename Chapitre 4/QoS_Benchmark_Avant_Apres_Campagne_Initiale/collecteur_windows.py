"""
Collecteur QoS Windows.
Mesure UDP, pilotage des générateurs Packet Tracer et export CSV.

Architecture :
Windows -> Laptop0 -> Server1
Windows <- Laptop0 <- Server1

Modes :
- Charge Windows
- Générateurs Packet Tracer
- Sans charge

Version : 2.1 - Mesure fiabilisée, durée autoritative, CSV corrigé
"""

import argparse
import csv
import json
import socket
import threading
import time
import uuid

from datetime import datetime, timezone

from config import (
    BRIDGE_IP,
    BRIDGE_PORT,
    SERVER_IP,
    DEFAULT_PROBES,
    DEFAULT_PROBE_INTERVAL,
    DEFAULT_TIMEOUT,
    DEFAULT_PACKET_SIZE,
    MIN_LOAD_PACKET_SIZE,
    MAX_LOAD_PACKET_SIZE,
    RAW_CSV,
    RAW_COLUMNS,
    LOAD_SOURCE_CSV,
    LOAD_SOURCE_COLUMNS,
    RUNS_CSV,
    RUNS_COLUMNS,
    CSV_SEPARATOR,
    creer_dossiers
)


VERSION = "2.1"


# =========================================================
# OUTILS GENERAUX
# =========================================================

def maintenant():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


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


def debit_mbps(octets, duree):
    """
    Calcule le débit en Mbps à partir des octets et secondes.
    """
    if duree <= 0:
        return 0.0

    return octets * 8 / duree / 1_000_000


def envoyer(sock, message):
    """
    Envoie un message JSON au pont Laptop0.
    """
    donnees = json.dumps(
        message,
        separators=(",", ":")
    ).encode("utf-8")

    sock.sendto(
        donnees,
        (BRIDGE_IP, BRIDGE_PORT)
    )


def recevoir(sock):
    """
    Reçoit et décode un message JSON.
    """
    donnees, _ = sock.recvfrom(8192)

    try:
        message = json.loads(
            donnees.decode("utf-8")
        )

        if isinstance(message, dict):
            return message

    except (ValueError, UnicodeDecodeError):
        return None

    return None


def attendre(sock, kind, run_id, timeout):
    """
    Attend une réponse précise correspondant au run_id.
    Les messages non correspondants sont ignorés.
    """
    limite = time.monotonic() + timeout

    while True:
        restant = limite - time.monotonic()

        if restant <= 0:
            return None

        sock.settimeout(restant)

        try:
            message = recevoir(sock)

        except socket.timeout:
            return None

        except OSError as erreur:
            print("Erreur réception UDP :", erreur)
            return None

        if not message:
            continue

        if (
            message.get("kind") == kind
            and message.get("run_id") == run_id
        ):
            return message


def creer_socket():
    """
    Crée le socket UDP local utilisé par le collecteur.
    """
    sock = socket.socket(
        socket.AF_INET,
        socket.SOCK_DGRAM
    )

    sock.bind(("127.0.0.1", 0))

    return sock


# =========================================================
# GENERATION DE CHARGE WINDOWS
# =========================================================

def creer_paquet_charge(run_id, sequence, taille):
    """
    Construit un paquet UDP de taille exacte.
    """
    message = {
        "kind": "load",
        "run_id": run_id,
        "sequence": sequence,
        "data": ""
    }

    base = json.dumps(
        message,
        separators=(",", ":")
    )

    longueur = taille - len(base.encode("utf-8"))

    if longueur < 0:
        raise ValueError(
            "Taille de paquet insuffisante."
        )

    message["data"] = "x" * longueur

    paquet = json.dumps(
        message,
        separators=(",", ":")
    ).encode("utf-8")

    if len(paquet) != taille:
        raise ValueError(
            "La taille réelle du paquet est incorrecte."
        )

    return paquet


def generer_charge(sock, run_id, args, resultat, arret):
    """
    Génère une charge UDP à débit régulé.

    Le débit configuré est un débit offert théorique.
    Le débit réellement reçu sera calculé avec les statistiques
    de Server1.
    """

    debit_bps = args.debit_offert_mbps * 1_000_000

    if debit_bps <= 0:
        resultat["erreur"] = "Débit offert invalide."
        return

    intervalle = (
        args.taille_charge * 8 / debit_bps
    )

    debut = time.monotonic()
    prochain_envoi = debut

    sequence = 0
    octets = 0

    resultat["debut"] = debut

    while not arret.is_set():

        maintenant_mono = time.monotonic()

        if (
            maintenant_mono - debut
            >= args.duree_charge
        ):
            break

        try:
            paquet = creer_paquet_charge(
                run_id,
                sequence,
                args.taille_charge
            )

            sock.sendto(
                paquet,
                (BRIDGE_IP, BRIDGE_PORT)
            )

        except (OSError, ValueError) as erreur:
            resultat["erreur"] = str(erreur)
            break

        sequence += 1
        octets += len(paquet)

        prochain_envoi += intervalle

        attente = min(
            max(
                0,
                prochain_envoi - time.monotonic()
            ),
            max(
                0,
                args.duree_charge
                - (time.monotonic() - debut)
            )
        )

        if attente > 0:
            arret.wait(attente)

    resultat["fin"] = time.monotonic()
    resultat["packets_sent"] = sequence
    resultat["bytes_sent"] = octets

    resultat["duration_s"] = max(
        0,
        resultat["fin"] - debut
    )


# =========================================================
# SONDES UDP
# =========================================================

def envoyer_sonde(sock, run_id, probe_id):
    message = {
        "kind": "probe",
        "run_id": run_id,
        "probe_id": probe_id
    }

    donnees = json.dumps(
        message,
        separators=(",", ":")
    ).encode("utf-8")

    debut = time.monotonic()

    sock.sendto(
        donnees,
        (BRIDGE_IP, BRIDGE_PORT)
    )

    return debut, len(donnees)


def collecter_sondes(
    sock,
    run_id,
    nombre,
    intervalle,
    timeout
):
    """
    Envoie les sondes et collecte leurs réponses.

    Les réponses sont associées à leur probe_id.
    Les sondes manquantes deviennent des timeouts.
    """

    resultats = {}
    attente_reponse = {}

    prochaine_sonde = 1
    prochain_envoi = time.monotonic()

    while True:

        maintenant_mono = time.monotonic()

        # -------------------------------------------------
        # ENVOI DES SONDES
        # -------------------------------------------------

        if (
            prochaine_sonde <= nombre
            and maintenant_mono >= prochain_envoi
        ):

            numero = prochaine_sonde

            try:
                debut, taille = envoyer_sonde(
                    sock,
                    run_id,
                    numero
                )

                attente_reponse[numero] = {
                    "debut": debut,
                    "taille": taille
                }

                print(
                    f"Sonde {numero}/{nombre} : envoyée"
                )

            except OSError as erreur:

                resultats[numero] = {
                    "probe_status": "send_error",
                    "rtt_ms": "",
                    "probe_size_bytes": 0,
                    "timestamp": maintenant(),
                    "erreur": str(erreur)
                }

            prochaine_sonde += 1

            prochain_envoi = (
                time.monotonic() + intervalle
            )

        # Toutes les sondes ont été traitées
        if (
            prochaine_sonde > nombre
            and not attente_reponse
        ):
            break

        # -------------------------------------------------
        # CALCUL DU DELAI DE RECEPTION
        # -------------------------------------------------

        delai = 0.05

        if prochaine_sonde <= nombre:

            delai = min(
                delai,
                max(
                    0.001,
                    prochain_envoi - time.monotonic()
                )
            )

        if attente_reponse:

            expiration = min(
                info["debut"] + timeout
                for info in attente_reponse.values()
            )

            delai = min(
                delai,
                max(
                    0.001,
                    expiration - time.monotonic()
                )
            )

        sock.settimeout(max(0.001, delai))

        # -------------------------------------------------
        # RECEPTION
        # -------------------------------------------------

        try:
            message = recevoir(sock)

        except socket.timeout:
            message = None

        except OSError as erreur:
            print("Erreur réception sonde :", erreur)
            message = None

        if (
            message
            and message.get("kind") == "echo"
            and message.get("run_id") == run_id
        ):

            numero = message.get("probe_id")

            if numero in attente_reponse:

                info = attente_reponse.pop(numero)

                rtt = (
                    time.monotonic() - info["debut"]
                ) * 1000

                resultats[numero] = {
                    "probe_status": "echo",
                    "rtt_ms": round(rtt, 3),
                    "probe_size_bytes": info["taille"],
                    "timestamp": maintenant()
                }

                print(
                    f"Sonde {numero}/{nombre} : "
                    f"echo {round(rtt, 3)} ms"
                )

        # -------------------------------------------------
        # DETECTION DES TIMEOUTS
        # -------------------------------------------------

        maintenant_mono = time.monotonic()

        for numero, info in list(
            attente_reponse.items()
        ):

            if (
                maintenant_mono - info["debut"]
                >= timeout
            ):

                attente_reponse.pop(numero)

                resultats[numero] = {
                    "probe_status": "timeout",
                    "rtt_ms": "",
                    "probe_size_bytes": info["taille"],
                    "timestamp": maintenant()
                }

                print(
                    f"Sonde {numero}/{nombre} : timeout"
                )

    return [
        resultats[i]
        for i in range(1, nombre + 1)
    ]


# =========================================================
# ENREGISTREMENT CSV
# =========================================================

def enregistrer_csv(path, colonnes, lignes):
    creer_dossiers()

    # Vérifier si le fichier existe et a un en-tête valide
    existe = False
    if path.exists() and path.stat().st_size > 0:
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                first_line = f.readline().strip()
                if first_line and CSV_SEPARATOR in first_line:
                    header_cols = first_line.split(CSV_SEPARATOR)
                    if set(header_cols) == set(colonnes):
                        existe = True
        except Exception:
            pass

    with open(
        path,
        "a",
        newline="",
        encoding="utf-8-sig"
    ) as fichier:

        writer = csv.DictWriter(
            fichier,
            fieldnames=colonnes,
            delimiter=CSV_SEPARATOR,
            extrasaction="ignore"
        )

        if not existe:
            writer.writeheader()

        writer.writerows(lignes)


def enregistrer_csv_sondes(lignes):
    enregistrer_csv(
        RAW_CSV,
        RAW_COLUMNS,
        lignes
    )


def construire_lignes_sondes(
    run_id,
    args,
    sondes,
    source_ip,
    packets_sent="",
    packets_received="",
    bytes_received="",
    duree=""
):
    """Une ligne CSV par sonde. Charge inconnue si le run a echoue."""

    lignes = []

    for numero, sonde in enumerate(
        sondes,
        start=1
    ):

        lignes.append({
            "run_id": run_id,
            "timestamp": sonde["timestamp"],
            "probe_id": numero,
            "scenario": args.scenario,
            "phase": args.phase,
            "repetition": args.repetition,
            "active_clients": args.active_clients,
            "debit_offert_mbps": args.debit_offert_mbps,
            "policy_id": args.policy_id,
            "probe_status": sonde["probe_status"],
            "rtt_ms": sonde["rtt_ms"],
            "probe_size_bytes": sonde["probe_size_bytes"],
            "source_ip": source_ip,
            "destination_ip": SERVER_IP,
            "load_packets_sent": packets_sent,
            "load_packets_received": packets_received,
            "load_bytes_received": bytes_received,
            "load_duration_s": duree
        })

    return lignes


def statut_echec(message):
    """Code court pour la cause d'un echec."""

    if "stop_ack" in message:
        return "echec_stop_ack"

    if "begin_ack" in message:
        return "echec_begin_ack"

    if "non enregistrés" in message:
        return "echec_generateurs"

    if "Statistiques" in message:
        return "echec_stats"

    return "echec_autre"


def enregistrer_tentative(args, run_id, statut, detail=""):
    """Trace un run, reussi ou echoue : source de verite du dataset."""

    generateurs = [
        x.strip()
        for x in args.generateurs.split(",")
        if x.strip()
    ]

    enregistrer_csv(
        RUNS_CSV,
        RUNS_COLUMNS,
        [{
            "run_id": run_id,
            "timestamp": maintenant(),
            "scenario": args.scenario,
            "phase": args.phase,
            "repetition": args.repetition,
            "active_clients": args.active_clients,
            "debit_offert_mbps": args.debit_offert_mbps,
            "policy_id": args.policy_id,
            "generators": ",".join(generateurs),
            "statut": statut,
            "detail": detail
        }]
    )


def enregistrer_tentative_sur(args, statut, detail):
    """Enregistre la tentative sans masquer l'erreur d'origine."""

    try:

        enregistrer_tentative(
            args,
            args.run_id,
            statut,
            detail
        )

    except Exception as erreur:

        print(
            "Impossible d'enregistrer la tentative :",
            erreur
        )


def enregistrer_stats_sources(
    run_id,
    args,
    statistiques,
    duree_globale
):
    """
    Enregistre les statistiques de chaque générateur.

    Utilise la durée rapportée par chaque générateur (via Server1)
    pour calculer le débit par générateur.
    """

    sources = statistiques.get("sources", {})

    lignes = []

    for source_ip, stats in sources.items():

        octets = convertir_int(
            stats.get("bytes_received", 0)
        )

        duree_brute = convertir_float(
            stats.get("duration_s", 0)
        )

        if duree_brute > 0:
            duree = duree_brute
            duree_estimee = False
        else:
            duree = duree_globale
            duree_estimee = True

        debit = debit_mbps(
            octets,
            duree
        )

        lignes.append({
            "run_id": run_id,
            "timestamp": maintenant(),
            "scenario": args.scenario,
            "phase": args.phase,
            "repetition": args.repetition,
            "source_ip": source_ip,
            "packets_sent": convertir_int(
                stats.get("packets_sent", 0)
            ),
            "packets_received": convertir_int(
                stats.get("packets_received", 0)
            ),
            "bytes_received": octets,
            "duration_s": round(duree, 6),
            "debit_mesure_mbps": round(debit, 6),
            "duplicate_packets": convertir_int(
                stats.get("duplicate_packets", 0)
            ),
            "last_sequence": convertir_int(
                stats.get("last_sequence", -1)
            ),
            "last_sequence_sent": convertir_int(
                stats.get("last_sequence_sent", -1)
            ),
            "send_errors": convertir_int(
                stats.get("send_errors", 0)
            )
        })

    if lignes:
        enregistrer_csv(
            LOAD_SOURCE_CSV,
            LOAD_SOURCE_COLUMNS,
            lignes
        )


# =========================================================
# STATISTIQUES
# =========================================================

def calculer_statistiques_sources(sources, duree_globale):

    resultat = {}

    for source_ip, stats in sources.items():

        octets = convertir_int(
            stats.get("bytes_received", 0)
        )

        duree_brute = convertir_float(
            stats.get("duration_s", 0)
        )

        duree_estimee = duree_brute <= 0

        duree = (
            duree_globale
            if duree_estimee
            else duree_brute
        )

        resultat[source_ip] = {
            "packets_sent": convertir_int(
                stats.get("packets_sent", 0)
            ),
            "packets_received": convertir_int(
                stats.get("packets_received", 0)
            ),
            "bytes_received": octets,
            "duration_s": duree,
            "duration_estimated": duree_estimee,
            "debit_mbps": debit_mbps(
                octets,
                duree
            ),
            "duplicate_packets": convertir_int(
                stats.get("duplicate_packets", 0)
            ),
            "last_sequence": convertir_int(
                stats.get("last_sequence", -1)
            ),
            "last_sequence_sent": convertir_int(
                stats.get("last_sequence_sent", -1)
            ),
            "send_errors": convertir_int(
                stats.get("send_errors", 0)
            )
        }

    return resultat


def afficher_stats_sources(sources_calculees):

    print("\nStatistiques par générateur :")

    for source_ip, stats in sources_calculees.items():

        mention = (
            " (estimée)"
            if stats["duration_estimated"]
            else ""
        )

        print(
            source_ip,
            "| envoyés :", stats["packets_sent"],
            "| reçus :", stats["packets_received"],
            "| octets :", stats["bytes_received"],
            "| durée :",
            round(stats["duration_s"], 3),
            "s" + mention,
            "| débit :",
            round(stats["debit_mbps"], 6),
            "Mbps"
        )


# =========================================================
# EXPERIENCE PRINCIPALE
# =========================================================

def lancer_collecte(args):

    run_id = args.run_id or str(uuid.uuid4())

    generateurs = [
        x.strip()
        for x in args.generateurs.split(",")
        if x.strip()
    ]

    sock = creer_socket()

    print("\n--- PARAMETRES DE L'EXPERIENCE ---")

    print("Version :", VERSION)
    print("Run ID :", run_id)
    print("Scenario :", args.scenario)
    print("Phase :", args.phase)
    print("Repetition :", args.repetition)

    # Calculer le debit effectif pour les generateurs (avec calibration)
    if generateurs and args.calibrate:
        debit_par_gen_effectif = args.debit_par_generateur_mbps * args.calibration_factor
    else:
        debit_par_gen_effectif = args.debit_par_generateur_mbps

    if generateurs:
        mode = "GENERATEURS PC"
    elif args.sans_charge:
        mode = "SANS CHARGE"
    else:
        mode = "CHARGE WINDOWS"

    print("Mode :", mode)
    print("Générateurs :", generateurs)

    print(
        "Débit total offert :",
        args.debit_offert_mbps,
        "Mbps"
    )

    if generateurs:
        print(
            "Débit par générateur (config) :",
            args.debit_par_generateur_mbps,
            "Mbps"
        )
        if args.calibrate:
            print(
                "Débit par générateur (effectif PT) :",
                round(debit_par_gen_effectif, 3),
                "Mbps (facteur x" + str(args.calibration_factor) + ")"
            )

    print("Nombre de sondes :", args.nombre)
    print("Intervalle :", args.intervalle, "s")
    print("Timeout :", args.timeout, "s")

    # -----------------------------------------------------
    # BEGIN
    # -----------------------------------------------------

    debut_experience = time.monotonic()

    commande_begin = {
        "kind": "begin",
        "run_id": run_id,
        "generators": generateurs,
        "generator_rate_mbps": debit_par_gen_effectif,
        "generator_duration_s": args.duree_charge,
        "generator_packet_size": args.taille_charge
    }

    try:
        envoyer(sock, commande_begin)

    except OSError as erreur:
        sock.close()
        raise RuntimeError(
            f"Impossible d'envoyer BEGIN : {erreur}"
        )

    confirmation = attendre(
        sock,
        "begin_ack",
        run_id,
        args.timeout_stats + args.timeout
    )

    if confirmation is None:
        sock.close()

        raise RuntimeError(
            "Pas de réponse begin_ack de Server1."
        )

    manquants = confirmation.get(
        "missing_generators",
        []
    )

    if manquants:
        sock.close()

        detail = ""

        if "registered_generators" in confirmation:

            enregistres = confirmation.get(
                "registered_generators"
            ) or []

            detail = (
                " | enregistrés : "
                + (
                    ", ".join(enregistres)
                    if enregistres
                    else "aucun"
                )
            )

        raise RuntimeError(
            "Générateurs non enregistrés : "
            + ", ".join(manquants)
            + detail
        )

    nombre_demarre = convertir_int(
        confirmation.get("generators_started", 0)
    )

    print(
        "\nServer1 prêt. Générateurs démarrés :",
        nombre_demarre
    )

    if generateurs and nombre_demarre != len(generateurs):

        sock.close()

        raise RuntimeError(
            "Tous les générateurs n'ont pas confirmé leur démarrage."
        )

    # -----------------------------------------------------
    # CHARGE WINDOWS EVENTUELLE
    # -----------------------------------------------------

    arret = threading.Event()

    resultat_charge = {}

    charge = None

    if not args.sans_charge:

        charge = threading.Thread(
            target=generer_charge,
            args=(
                sock,
                run_id,
                args,
                resultat_charge,
                arret
            ),
            daemon=True
        )

        charge.start()

    # -----------------------------------------------------
    # COLLECTE DES SONDES
    # -----------------------------------------------------

    try:

        sondes = collecter_sondes(
            sock,
            run_id,
            args.nombre,
            args.intervalle,
            args.timeout
        )

    finally:

        if charge:

            arret.set()
            charge.join(timeout=5)

    # -----------------------------------------------------
    # STOP GENERATEURS
    # -----------------------------------------------------

    stop_ack = None

    fin_generateurs = time.monotonic()

    if generateurs:

        print("\nDemande d'arrêt des générateurs...")

        try:

            envoyer(
                sock,
                {
                    "kind": "stop_generators",
                    "run_id": run_id
                }
            )

        except OSError as erreur:

            sock.close()

            raise RuntimeError(
                f"Impossible d'envoyer STOP : {erreur}"
            )

        stop_ack = attendre(
            sock,
            "stop_ack",
            run_id,
            args.timeout_stats
        )

        if stop_ack is None:

            enregistrer_csv_sondes(
                construire_lignes_sondes(
                    run_id,
                    args,
                    sondes,
                    ",".join(generateurs)
                )
            )

            sock.close()

            raise RuntimeError(
                "Pas de stop_ack. "
                "Vérifie Laptop0, Server1 et les générateurs."
            )

        fin_generateurs = time.monotonic()

        arretes = convertir_int(
            stop_ack.get("generators_stopped", 0)
        )

        demandes = convertir_int(
            stop_ack.get(
                "generators_requested",
                len(generateurs)
            )
        )

        print(
            "Arrêt confirmé :",
            arretes,
            "/",
            demandes
        )

        if arretes != demandes:

            enregistrer_csv_sondes(
                construire_lignes_sondes(
                    run_id,
                    args,
                    sondes,
                    ",".join(generateurs)
                )
            )

            sock.close()

            raise RuntimeError(
                "Arrêt incomplet des générateurs."
            )

    # -----------------------------------------------------
    # DUREE DE CHARGE : utiliser stats serveur (autoritaire)
    # -----------------------------------------------------

    # On attend les stats pour avoir les durées par générateur
    # -----------------------------------------------------
    # STATS REQUEST
    # -----------------------------------------------------

    try:

        envoyer(
            sock,
            {
                "kind": "stats_request",
                "run_id": run_id
            }
        )

    except OSError as erreur:

        sock.close()

        raise RuntimeError(
            f"Impossible de demander les statistiques : {erreur}"
        )

    statistiques = attendre(
        sock,
        "stats",
        run_id,
        args.timeout_stats
    )

    sock.close()

    if statistiques is None:

        enregistrer_csv_sondes(
            construire_lignes_sondes(
                run_id,
                args,
                sondes,
                ",".join(generateurs)
            )
        )

        raise RuntimeError(
            "Statistiques finales indisponibles. "
            "Aucun CSV de charge ne sera enregistré."
        )

    # -----------------------------------------------------
    # EXTRACTION STATISTIQUES
    # -----------------------------------------------------

    sources = statistiques.get(
        "sources",
        {}
    )

    if not isinstance(sources, dict):
        raise RuntimeError(
            "Format des statistiques par source invalide."
        )

    # Durée globale = max des durées individuelles réelles
    durees_reelles = [
        convertir_float(stats.get("duration_s", 0))
        for stats in sources.values()
        if convertir_float(stats.get("duration_s", 0)) > 0
    ]

    if durees_reelles:
        duree_globale = max(durees_reelles)
    else:
        # Fallback : durée mesurée entre BEGIN et STOP_ACK
        duree_globale = max(
            0.001,
            fin_generateurs - debut_experience
        )

    duree_globale = max(
        0.001,
        duree_globale
    )

    sources_calculees = calculer_statistiques_sources(
        sources,
        duree_globale
    )

    # -----------------------------------------------------
    # COMPTEURS GLOBAUX
    # -----------------------------------------------------

    packets_received = convertir_int(
        statistiques.get(
            "load_packets_received",
            0
        )
    )

    bytes_received = convertir_int(
        statistiques.get(
            "load_bytes_received",
            0
        )
    )

    if generateurs:

        packets_sent = sum(
            stats["packets_sent"]
            for stats in sources_calculees.values()
        )

    else:

        packets_sent = convertir_int(
            resultat_charge.get(
                "packets_sent",
                0
            )
        )

    bytes_sent = convertir_int(
        resultat_charge.get(
            "bytes_sent",
            0
        )
    )

    debit_mesure = debit_mbps(
        bytes_received,
        duree_globale
    )

    # -----------------------------------------------------
    # CONTROLE DE COHERENCE
    # -----------------------------------------------------

    total_sources_recues = sum(
        stats["packets_received"]
        for stats in sources_calculees.values()
    )

    if generateurs and sources_calculees:

        if total_sources_recues != packets_received:

            print(
                "\nATTENTION : incohérence entre le total "
                "global et les statistiques par source."
            )

            print(
                "Total global :",
                packets_received
            )

            print(
                "Somme des sources :",
                total_sources_recues
            )

    if generateurs:

        if packets_sent < packets_received:

            print(
                "\nATTENTION : le nombre de paquets reçus "
                "dépasse le nombre déclaré comme envoyé."
            )

    # -----------------------------------------------------
    # SOURCE IP
    # -----------------------------------------------------

    if args.source_ip:

        source_ip = args.source_ip

    elif generateurs:

        source_ip = ",".join(generateurs)

    else:

        source_ip = confirmation.get(
            "source_ip",
            "192.168.40.10"
        )

    # -----------------------------------------------------
    # ENREGISTREMENT CSV PAR SOURCE
    # -----------------------------------------------------

    if generateurs:

        enregistrer_stats_sources(
            run_id,
            args,
            statistiques,
            duree_globale
        )

    # -----------------------------------------------------
    # CSV DES SONDES
    # -----------------------------------------------------

    enregistrer_csv_sondes(
        construire_lignes_sondes(
            run_id,
            args,
            sondes,
            source_ip,
            packets_sent,
            packets_received,
            bytes_received,
            round(duree_globale, 6)
        )
    )

    enregistrer_tentative(args, run_id, "ok")

    # -----------------------------------------------------
    # RESULTATS SONDES
    # -----------------------------------------------------

    recus = sum(
        1
        for sonde in sondes
        if sonde["probe_status"] == "echo"
    )

    perdus = sum(
        1
        for sonde in sondes
        if sonde["probe_status"] == "timeout"
    )

    erreurs_envoi = sum(
        1
        for sonde in sondes
        if sonde["probe_status"] == "send_error"
    )

    taux_perte = (
        perdus / args.nombre * 100
    )

    # -----------------------------------------------------
    # AFFICHAGE FINAL
    # -----------------------------------------------------

    print("\n--- RESULTAT DE L'EXPERIENCE ---")

    print("Sondes envoyées :", len(sondes))
    print("Sondes reçues :", recus)
    print("Sondes perdues :", perdus)
    print("Erreurs d'envoi :", erreurs_envoi)

    print(
        "Taux de perte sondes :",
        round(taux_perte, 2),
        "%"
    )

    print("\n--- CHARGE RESEAU ---")

    print(
        "Débit offert configuré :",
        args.debit_offert_mbps,
        "Mbps"
    )

    print(
        "Paquets de charge envoyés :",
        packets_sent
    )

    print(
        "Paquets de charge reçus :",
        packets_received
    )

    print(
        "Octets reçus :",
        bytes_received
    )

    print(
        "Durée de charge :",
        round(duree_globale, 3),
        "s"
    )

    print(
        "Débit reçu calculé :",
        round(debit_mesure, 6),
        "Mbps"
    )

    if generateurs:

        afficher_stats_sources(
            sources_calculees
        )

    else:

        print(
            "\nPaquets générés depuis Windows :",
            packets_sent
        )

        print(
            "Octets générés depuis Windows :",
            bytes_sent
        )

        if resultat_charge.get("erreur"):
            print(
                "Erreur génération charge :",
                resultat_charge["erreur"]
            )

    print("\n--- FICHIERS CSV ---")

    print("CSV sondes :", RAW_CSV)
    print("CSV par source :", LOAD_SOURCE_CSV)

    print("\nExpérience terminée :", run_id)


# =========================================================
# ARGUMENTS
# =========================================================

def construire_arguments():

    parser = argparse.ArgumentParser(
        description="Collecteur QoS Packet Tracer"
    )

    parser.add_argument(
        "--scenario",
        choices=["faible", "moyen", "fort", "calibration"],
        required=True
    )

    parser.add_argument(
        "--phase",
        choices=["before", "after"],
        required=True
    )

    parser.add_argument(
        "--repetition",
        type=int,
        default=1
    )

    parser.add_argument(
        "--active-clients",
        type=int,
        default=1
    )

    parser.add_argument(
        "--debit-offert-mbps",
        type=float,
        default=0.0
    )

    parser.add_argument(
        "--debit-par-generateur-mbps",
        type=float,
        default=0.0
    )

    parser.add_argument(
        "--generateurs",
        default=""
    )

    parser.add_argument(
        "--policy-id",
        default="sans_qos"
    )

    parser.add_argument(
        "--nombre",
        type=int,
        default=DEFAULT_PROBES
    )

    parser.add_argument(
        "--intervalle",
        type=float,
        default=DEFAULT_PROBE_INTERVAL
    )

    parser.add_argument(
        "--timeout",
        type=float,
        default=max(DEFAULT_TIMEOUT, 5.0)
    )

    parser.add_argument(
        "--timeout-stats",
        type=float,
        # > MAX_DRAIN_SECONDS (30 s) de server1_echo_pt.py :
        # sinon le stop_ack force arrive apres l'abandon du collecteur.
        default=40.0
    )

    parser.add_argument(
        "--taille-charge",
        type=int,
        default=1200,
        help="Taille paquet charge (max 1200 pour reduire taux paquets)"
    )

    parser.add_argument(
        "--duree-charge",
        type=float,
        default=60.0
    )

    parser.add_argument(
        "--delai-stats",
        type=float,
        default=1.0
    )

    parser.add_argument(
        "--source-ip",
        default=""
    )

    parser.add_argument(
        "--run-id",
        default=""
    )

    parser.add_argument(
        "--sans-charge",
        action="store_true"
    )

    parser.add_argument(
        "--calibrate",
        action="store_true",
        help="Mode calibration: demande un debit superieur pour compenser la limite Packet Tracer"
    )

    parser.add_argument(
        "--calibration-factor",
        type=float,
        default=4.0,
        help="Facteur multiplication debit demande (defaut 4.0 pour PT)"
    )

    return parser


# =========================================================
# VALIDATION
# =========================================================

def valider_arguments(parser, args):

    generateurs = [
        x.strip()
        for x in args.generateurs.split(",")
        if x.strip()
    ]

    if len(generateurs) != len(set(generateurs)):
        parser.error(
            "La liste des générateurs contient des doublons."
        )

    if generateurs:

        if not args.sans_charge:
            parser.error(
                "Avec --generateurs, utilise aussi --sans-charge."
            )

        if args.debit_par_generateur_mbps <= 0:
            parser.error(
                "--debit-par-generateur-mbps doit être positif."
            )

        debit_attendu = (
            len(generateurs)
            * args.debit_par_generateur_mbps
        )

        # Mode calibration : multiplier le debit demande aux generateurs
        if args.calibrate:
            debit_par_gen_effectif = args.debit_par_generateur_mbps * args.calibration_factor
            print(
                f"MODE CALIBRATION : debit demande aux generateurs = "
                f"{args.debit_par_generateur_mbps} * {args.calibration_factor} = "
                f"{debit_par_gen_effectif:.2f} Mbps par generateur"
            )
        else:
            debit_par_gen_effectif = args.debit_par_generateur_mbps

        # Validation assouplie : avertissement seulement, pas erreur
        if abs(
            args.debit_offert_mbps - debit_attendu
        ) > 0.001:

            print(
                f"AVERTISSEMENT : debit_offert_mbps ({args.debit_offert_mbps}) "
                f"!= nb_generateurs * debit_par_generateur ({debit_attendu}). "
                f"Utilisation de debit_offert_mbps pour l'étiquette, "
                f"mais le débit réel sera mesuré par Server1."
            )

    else:

        if args.debit_par_generateur_mbps != 0:
            parser.error(
                "--debit-par-generateur-mbps nécessite --generateurs."
            )

        if args.sans_charge:

            if args.debit_offert_mbps != 0:
                parser.error(
                    "Sans charge, le débit offert doit être égal à 0."
                )

        elif args.debit_offert_mbps <= 0:

            parser.error(
                "--debit-offert-mbps doit être positif."
            )

    if args.nombre <= 0:
        parser.error(
            "--nombre doit être positif."
        )

    if args.intervalle <= 0:
        parser.error(
            "--intervalle doit être positif."
        )

    if args.timeout <= 0:
        parser.error(
            "--timeout doit être positif."
        )

    if args.timeout_stats <= 0:
        parser.error(
            "--timeout-stats doit être positif."
        )

    if args.repetition <= 0:
        parser.error(
            "--repetition doit être positif."
        )

    if args.active_clients <= 0:
        parser.error(
            "--active-clients doit être positif."
        )

    if args.duree_charge <= 0:
        parser.error(
            "--duree-charge doit être positive."
        )

    if args.delai_stats < 0:
        parser.error(
            "--delai-stats ne peut pas être négatif."
        )

    if not (
        MIN_LOAD_PACKET_SIZE
        <= args.taille_charge
        <= MAX_LOAD_PACKET_SIZE
    ):

        parser.error(
            f"La taille doit être comprise entre "
            f"{MIN_LOAD_PACKET_SIZE} et "
            f"{MAX_LOAD_PACKET_SIZE} octets."
        )


# =========================================================
# MAIN
# =========================================================

def main():

    parser = construire_arguments()

    args = parser.parse_args()

    valider_arguments(
        parser,
        args
    )

    args.run_id = args.run_id or str(uuid.uuid4())

    try:

        lancer_collecte(args)

    except KeyboardInterrupt:

        print(
            "\nCollecte interrompue par l'utilisateur."
        )

        enregistrer_tentative_sur(
            args,
            "echec_interruption",
            "Collecte interrompue par l'utilisateur"
        )

        raise SystemExit(130)

    except Exception as erreur:

        print(
            "\nERREUR :",
            erreur
        )

        enregistrer_tentative_sur(
            args,
            statut_echec(str(erreur)),
            str(erreur)
        )

        raise SystemExit(1)


if __name__ == "__main__":
    main()