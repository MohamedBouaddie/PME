"""
Generateur UDP multi-PC - Cisco Packet Tracer

Planification absolue, sans burst de rattrapage.
Un seul paquet maximum par iteration.
"""

import json
import math
import time as _time
from udp import UDPSocket


# =========================================================
# HORLOGE COMPATIBLE PACKET TRACER
# =========================================================

if hasattr(_time, "monotonic"):
    monotonic = _time.monotonic
else:
    monotonic = _time.time

time = _time.time
sleep = _time.sleep


# =========================================================
# CONFIGURATION
# =========================================================

SERVER_IP = "192.168.99.11"
SERVER_PORT = 5202
CONTROL_PORT = 5300

SOURCE_LABEL = "PC2"

PACKET_SIZE_DEFAULT = 1200

REGISTER_RETRY_INTERVAL = 3.0
REGISTER_REFRESH_INTERVAL = 30.0

REPORT_RETRY_INTERVAL = 2.0
REPORT_WARNING_AFTER = 10

MAX_SEND_ERRORS_CONSECUTIFS = 20

LOOP_SLEEP_ACTIVE = 0.001
LOOP_SLEEP_IDLE = 0.01

udp = UDPSocket()


# =========================================================
# ETAT GENERAL
# =========================================================

registered = False
last_register_ack = 0.0

active = False
active_run_id = None
stop_requested = False

rate_mbps = 0.5
packet_size = PACKET_SIZE_DEFAULT
duration_s = 60.0

start_time = 0.0
send_interval = 0.0

sequence = 0
packets_sent = 0
bytes_sent = 0

send_errors = 0
erreurs_consecutives = 0

max_burst = 0

# Mesures des envois.
send_duration_total = 0.0
send_duration_max = 0.0

interval_total = 0.0
interval_max = 0.0
interval_count = 0

ecart_theorique_total_ms = 0.0
ecart_theorique_count = 0
ecart_theorique_max_ms = float("-inf")
ecart_theorique_min_ms = float("inf")

dernier_t1_envoye = None
t0_premier = None
t0_dernier = None

# Planification absolue.
paquets_theoriques_attendus = 0
index_creneau_suivant = 0
paquets_effectivement_envoyes = 0
echeances_sautees = 0

# Rapport final.
report_pending = None
report_next_send = 0.0
report_attempts = 0
report_warning_shown = False

# Template du paquet.
_packet_prefix = None
_packet_middle = ',"data":"'
_packet_suffix = '"}'
_packet_size = 0


# =========================================================
# COMMUNICATION
# =========================================================

def envoyer(message):
    try:
        contenu = json.dumps(message, separators=(",", ":"))
        udp.send(SERVER_IP, SERVER_PORT, contenu)
        return True
    except Exception as erreur:
        print("ERREUR UDP CONTROLE :", str(erreur))
        return False


# =========================================================
# PREPARATION DES PAQUETS
# =========================================================

def preparer_template_paquet(run_id, taille):
    global _packet_prefix
    global _packet_size

    prefix = (
        '{"kind":"load","run_id":'
        + json.dumps(run_id, separators=(",", ":"))
        + ',"sequence":'
    )

    minimum = len(
        (prefix + "0" + _packet_middle + _packet_suffix).encode("utf-8")
    )

    if taille < minimum:
        raise ValueError(
            "Taille {} trop petite, minimum {}".format(taille, minimum)
        )

    _packet_prefix = prefix
    _packet_size = taille

    paquet = creer_paquet_charge(0)

    if len(paquet.encode("utf-8")) != taille:
        raise ValueError("Taille reelle du paquet incorrecte.")

    print("Template prepare :", taille, "octets")
    return True


def creer_paquet_charge(numero):
    if _packet_prefix is None or _packet_size <= 0:
        raise ValueError("Template paquet non prepare.")

    numero_texte = str(int(numero))

    longueur_fixe = (
        len(_packet_prefix.encode("utf-8"))
        + len(numero_texte)
        + len(_packet_middle.encode("utf-8"))
        + len(_packet_suffix.encode("utf-8"))
    )

    longueur_donnees = _packet_size - longueur_fixe

    if longueur_donnees < 0:
        raise ValueError("Taille insuffisante pour le numero de sequence.")

    paquet = (
        _packet_prefix
        + numero_texte
        + _packet_middle
        + ("x" * longueur_donnees)
        + _packet_suffix
    )

    if len(paquet.encode("utf-8")) != _packet_size:
        raise ValueError("Taille reelle du paquet incorrecte.")

    return paquet


# =========================================================
# GESTION DES ECHEANCES
# =========================================================

def classer_echeances_expirees(
    maintenant,
    inclure_creneau_courant=False,
    toutes=False
):
    """
    Classe les echeances non traitees.

    Une echeance sautee signifie qu'aucun paquet n'a ete emis
    pour ce creneau. Ce n'est pas une perte reseau.
    """

    global index_creneau_suivant
    global echeances_sautees

    if index_creneau_suivant >= paquets_theoriques_attendus:
        return 0

    if toutes:
        cible = paquets_theoriques_attendus

    else:
        temps_ecoule = max(0.0, maintenant - start_time)

        if send_interval <= 0:
            return 0

        cible = int(temps_ecoule / send_interval)

        if inclure_creneau_courant:
            cible += 1

        cible = min(cible, paquets_theoriques_attendus)

    nombre = cible - index_creneau_suivant

    if nombre <= 0:
        return 0

    echeances_sautees += nombre
    index_creneau_suivant += nombre

    return nombre


# =========================================================
# CONSTRUCTION DU RAPPORT FINAL
# =========================================================

def construire_rapport_final(duree):

    paquets_restants = (
        paquets_theoriques_attendus
        - paquets_effectivement_envoyes
        - echeances_sautees
        - send_errors
    )

    intervalle_moyen = (
        interval_total / interval_count
        if interval_count > 0 else 0.0
    )

    duree_envoi_moyenne = (
        send_duration_total / packets_sent
        if packets_sent > 0 else 0.0
    )

    ecart_moyen = (
        ecart_theorique_total_ms / ecart_theorique_count
        if ecart_theorique_count > 0 else 0.0
    )

    ecart_min = (
        ecart_theorique_min_ms
        if ecart_theorique_min_ms != float("inf") else 0.0
    )

    ecart_max = (
        ecart_theorique_max_ms
        if ecart_theorique_max_ms != float("-inf") else 0.0
    )

    # Meme convention que le nombre de creneaux internes.
    packets_theorique_historique = int(
        math.ceil(duration_s / send_interval)
    ) if send_interval > 0 else 0

    debit_campagne = (
        bytes_sent * 8.0 / (duree * 1000000.0)
        if duree > 0 else 0.0
    )

    if (
        paquets_effectivement_envoyes >= 2
        and t0_premier is not None
        and t0_dernier is not None
    ):
        fenetre = t0_dernier - t0_premier

        debit_fenetre = (
            bytes_sent * 8.0 / (fenetre * 1000000.0)
            if fenetre > 0 else 0.0
        )
    else:
        debit_fenetre = 0.0

    couverture = (
        paquets_effectivement_envoyes
        / float(paquets_theoriques_attendus) * 100.0
        if paquets_theoriques_attendus > 0 else 0.0
    )

    return {
        "kind": "generator_stopped",
        "run_id": active_run_id,

        "packets_sent": packets_sent,
        "bytes_sent": bytes_sent,
        "duration_s": duree,
        "last_sequence": sequence - 1,
        "send_errors": send_errors,
        "send_interval_s": send_interval,
        "packets_theoretical": packets_theorique_historique,
        "max_burst": max_burst,

        "send_duration_avg_ms": duree_envoi_moyenne * 1000.0,
        "send_duration_max_ms": send_duration_max * 1000.0,

        "interval_avg_ms": intervalle_moyen * 1000.0,
        "interval_max_ms": interval_max * 1000.0,

        "ecart_theorique_avg_ms": ecart_moyen,
        "ecart_theorique_max_ms": ecart_max,
        "ecart_theorique_min_ms": ecart_min,

        "packet_size": packet_size,

        "paquets_theoriques_attendus": paquets_theoriques_attendus,
        "paquets_effectivement_envoyes": paquets_effectivement_envoyes,
        "echeances_sautees": echeances_sautees,
        "erreurs_envoi": send_errors,
        "paquets_restants_non_traites": paquets_restants,

        "taux_de_couverture_pct": couverture,
        "debit_campagne_mbps": debit_campagne,
        "debit_fenetre_emission_mbps": debit_fenetre
    }


def rapport_secours(duree):
    """
    Rapport de secours : conserve les compteurs disponibles
    si une erreur survient pendant la construction normale.
    """

    paquets_restants = (
        paquets_theoriques_attendus
        - paquets_effectivement_envoyes
        - echeances_sautees
        - send_errors
    )

    duree = max(0.001, duree)

    intervalle_moyen = (
        interval_total / interval_count
        if interval_count > 0 else 0.0
    )

    duree_envoi_moyenne = (
        send_duration_total / packets_sent
        if packets_sent > 0 else 0.0
    )

    ecart_moyen = (
        ecart_theorique_total_ms / ecart_theorique_count
        if ecart_theorique_count > 0 else 0.0
    )

    couverture = (
        paquets_effectivement_envoyes
        / float(paquets_theoriques_attendus) * 100.0
        if paquets_theoriques_attendus > 0 else 0.0
    )

    debit = bytes_sent * 8.0 / (duree * 1000000.0)

    return {
        "kind": "generator_stopped",
        "run_id": active_run_id,

        "packets_sent": packets_sent,
        "bytes_sent": bytes_sent,
        "duration_s": duree,
        "last_sequence": sequence - 1,
        "send_errors": send_errors,
        "send_interval_s": send_interval,
        "packets_theoretical": paquets_theoriques_attendus,
        "max_burst": max_burst,

        "send_duration_avg_ms": duree_envoi_moyenne * 1000.0,
        "send_duration_max_ms": send_duration_max * 1000.0,

        "interval_avg_ms": intervalle_moyen * 1000.0,
        "interval_max_ms": interval_max * 1000.0,

        "ecart_theorique_avg_ms": ecart_moyen,
        "ecart_theorique_max_ms": (
            ecart_theorique_max_ms
            if ecart_theorique_max_ms != float("-inf") else 0.0
        ),
        "ecart_theorique_min_ms": (
            ecart_theorique_min_ms
            if ecart_theorique_min_ms != float("inf") else 0.0
        ),

        "packet_size": packet_size,

        "paquets_theoriques_attendus": paquets_theoriques_attendus,
        "paquets_effectivement_envoyes": paquets_effectivement_envoyes,
        "echeances_sautees": echeances_sautees,
        "erreurs_envoi": send_errors,
        "paquets_restants_non_traites": paquets_restants,

        "taux_de_couverture_pct": couverture,
        "debit_campagne_mbps": debit,
        "debit_fenetre_emission_mbps": 0.0
    }


# =========================================================
# ENVOI ET ACQUITTEMENT DU RAPPORT
# =========================================================

def envoyer_rapport():
    global report_next_send
    global report_attempts
    global report_warning_shown

    if report_pending is None:
        return False

    succes = envoyer(report_pending)

    report_attempts += 1
    report_next_send = time() + REPORT_RETRY_INTERVAL

    if not succes:
        print("Echec envoi rapport, tentative", report_attempts)

    if (
        report_attempts >= REPORT_WARNING_AFTER
        and not report_warning_shown
    ):
        report_warning_shown = True
        print(
            "AVERTISSEMENT : rapport non acquitte apres",
            REPORT_WARNING_AFTER,
            "tentatives."
        )

    return succes


def arreter_generateur(run_id, motif="inconnu"):
    global active
    global stop_requested
    global report_pending
    global report_next_send
    global report_attempts
    global report_warning_shown

    if not active or run_id != active_run_id:
        return

    duree = max(0.001, monotonic() - start_time)

    try:
        rapport = construire_rapport_final(duree)
    except Exception as erreur:
        print("ERREUR PREPARATION RAPPORT :", str(erreur))
        rapport = rapport_secours(duree)

    # Desactivation apres la construction du rapport.
    active = False
    stop_requested = False

    envoyes = paquets_effectivement_envoyes
    sautees = echeances_sautees
    erreurs = send_errors
    restants = rapport["paquets_restants_non_traites"]

    invariant_ok = (
        envoyes + sautees + erreurs + restants
        == paquets_theoriques_attendus
        and restants >= 0
    )

    print("========================================")
    print("GENERATEUR ARRETE :", SOURCE_LABEL)
    print("Motif :", motif)
    print("Run ID :", rapport["run_id"])
    print("Paquets envoyes :", rapport["packets_sent"])
    print("Derniere sequence :", rapport["last_sequence"])
    print("Octets envoyes :", rapport["bytes_sent"])
    print("Erreurs d'envoi :", rapport["send_errors"])
    print("Echeances sautees :", rapport["echeances_sautees"])
    print("Echeances restantes :", restants)
    print("Invariant :", "OK" if invariant_ok else "ERREUR")
    print("Duree reelle :", round(duree, 3), "s")
    print("Debit demande :", round(rate_mbps, 6), "Mbps")
    print("Debit emis :", round(rapport["debit_campagne_mbps"], 6), "Mbps")

    efficacite = (
        rapport["debit_campagne_mbps"] / rate_mbps * 100.0
        if rate_mbps > 0 else 0.0
    )
    print("EFFICACITE :", round(efficacite, 1), "%")

    print("--- MESURES ---")
    print(
        "Duree moyenne udp.send :",
        round(rapport["send_duration_avg_ms"], 3), "ms"
    )
    print(
        "Duree max udp.send :",
        round(rapport["send_duration_max_ms"], 3), "ms"
    )
    print(
        "Intervalle moyen fin-fin :",
        round(rapport["interval_avg_ms"], 3), "ms"
    )
    print(
        "Intervalle maximum fin-fin :",
        round(rapport["interval_max_ms"], 3), "ms"
    )
    print(
        "Ecart theorique moyen :",
        round(rapport["ecart_theorique_avg_ms"], 3), "ms"
    )
    print(
        "Ecart theorique min / max :",
        round(rapport["ecart_theorique_min_ms"], 3),
        "/",
        round(rapport["ecart_theorique_max_ms"], 3),
        "ms"
    )
    print("Burst maximal :", rapport["max_burst"])
    print("========================================")

    report_pending = rapport
    report_next_send = 0.0
    report_attempts = 0
    report_warning_shown = False

    envoyer_rapport()


# =========================================================
# ENVOI D'UN PAQUET DE CHARGE
# =========================================================

def envoyer_paquet_charge():
    global sequence
    global packets_sent
    global bytes_sent
    global send_errors
    global erreurs_consecutives

    global index_creneau_suivant
    global paquets_effectivement_envoyes

    global t0_premier
    global t0_dernier
    global dernier_t1_envoye

    global send_duration_total
    global send_duration_max
    global interval_total
    global interval_max
    global interval_count

    global ecart_theorique_total_ms
    global ecart_theorique_count
    global ecart_theorique_max_ms
    global ecart_theorique_min_ms

    if index_creneau_suivant >= paquets_theoriques_attendus:
        return False

    index_courant = index_creneau_suivant
    echeance = start_time + index_courant * send_interval

    try:
        paquet = creer_paquet_charge(sequence)
    except Exception as erreur:
        print("ERREUR PREPARATION PAQUET :", str(erreur))
        send_errors += 1
        erreurs_consecutives += 1
        index_creneau_suivant += 1
        return False

    t0 = monotonic()

    try:
        udp.send(SERVER_IP, SERVER_PORT, paquet)
        t1 = monotonic()

    except Exception as erreur:
        t1 = monotonic()

        send_errors += 1
        erreurs_consecutives += 1

        # Une tentative echouee consomme son creneau.
        index_creneau_suivant += 1

        print("ERREUR GENERATION :", str(erreur))
        return False

    # Envoi reussi.
    sequence += 1
    packets_sent += 1
    paquets_effectivement_envoyes += 1

    bytes_sent += len(paquet.encode("utf-8"))

    if t0_premier is None:
        t0_premier = t0

    t0_dernier = t0

    duree_envoi = max(0.0, t1 - t0)
    send_duration_total += duree_envoi

    if duree_envoi > send_duration_max:
        send_duration_max = duree_envoi

    # Intervalle historique : fin d'un envoi -> fin du suivant.
    if dernier_t1_envoye is not None:
        intervalle = max(0.0, t1 - dernier_t1_envoye)

        interval_total += intervalle
        interval_count += 1

        if intervalle > interval_max:
            interval_max = intervalle

    dernier_t1_envoye = t1

    ecart_ms = (t0 - echeance) * 1000.0

    ecart_theorique_total_ms += ecart_ms
    ecart_theorique_count += 1

    if ecart_ms > ecart_theorique_max_ms:
        ecart_theorique_max_ms = ecart_ms

    if ecart_ms < ecart_theorique_min_ms:
        ecart_theorique_min_ms = ecart_ms

    erreurs_consecutives = 0

    # Le creneau est traite.
    index_creneau_suivant += 1

    return True


# =========================================================
# RECEPTION DES COMMANDES SERVER1
# =========================================================

def recevoir(ip, port, donnees):

    global registered
    global last_register_ack

    global active
    global active_run_id
    global stop_requested

    global rate_mbps
    global packet_size
    global duration_s
    global start_time
    global send_interval

    global sequence
    global packets_sent
    global bytes_sent
    global send_errors
    global erreurs_consecutives
    global max_burst

    global send_duration_total
    global send_duration_max
    global interval_total
    global interval_max
    global interval_count

    global ecart_theorique_total_ms
    global ecart_theorique_count
    global ecart_theorique_max_ms
    global ecart_theorique_min_ms

    global report_pending
    global report_next_send
    global report_attempts
    global report_warning_shown

    global paquets_theoriques_attendus
    global index_creneau_suivant
    global paquets_effectivement_envoyes
    global echeances_sautees

    global t0_premier
    global t0_dernier
    global dernier_t1_envoye

    try:
        if isinstance(donnees, bytes):
            texte = donnees.decode("utf-8", errors="replace")
        else:
            texte = str(donnees)

        message = json.loads(texte)

    except Exception:
        print("Message recu invalide.")
        return

    if not isinstance(message, dict):
        return

    kind = message.get("kind")

    # -----------------------------------------------------
    # CONFIRMATION INSCRIPTION
    # -----------------------------------------------------

    if kind == "register_ack":
        premiere_confirmation = not registered
        registered = True
        last_register_ack = time()

        if premiere_confirmation:
            print("INSCRIPTION CONFIRMEE :", SOURCE_LABEL)

        return

    # -----------------------------------------------------
    # ACQUITTEMENT RAPPORT
    # -----------------------------------------------------

    if kind == "generator_stopped_ack":

        if message.get("run_id") != active_run_id:
            return

        if report_pending is None:
            return

        if bool(message.get("accepted", True)):
            report_pending = None
            report_attempts = 0
            print(
                "RAPPORT FINAL CONFIRME PAR SERVER1 :",
                SOURCE_LABEL
            )
        else:
            report_pending = None
            report_attempts = 0
            print(
                "RAPPORT FINAL REFUSE PAR SERVER1 :",
                message.get("reason", "raison inconnue")
            )

        return

    # -----------------------------------------------------
    # START
    # -----------------------------------------------------

    if kind == "start":

        nouveau_run_id = message.get("run_id")

        if not nouveau_run_id:
            print("START sans run_id.")
            return

        if active and nouveau_run_id == active_run_id:
            envoyer({
                "kind": "generator_started",
                "run_id": active_run_id
            })
            return

        if not active and nouveau_run_id == active_run_id:
            if report_pending is not None:
                envoyer_rapport()
            return

        if active:
            print("NOUVEAU START : arret du run precedent.")

            classer_echeances_expirees(
                monotonic(),
                inclure_creneau_courant=True
            )

            arreter_generateur(active_run_id, "nouveau_start")

        try:
            nouveau_debit = float(message.get("rate_mbps", 0.5))
            nouvelle_duree = float(message.get("duration_s", 60))
            nouvelle_taille = int(
                message.get("packet_size", PACKET_SIZE_DEFAULT)
            )

        except Exception:
            print("Parametres START invalides.")
            return

        if (
            nouveau_debit <= 0
            or nouvelle_duree <= 0
            or math.isnan(nouveau_debit)
            or math.isnan(nouvelle_duree)
            or math.isinf(nouveau_debit)
            or math.isinf(nouvelle_duree)
        ):
            print("Debit ou duree START invalide.")
            return

        if not 128 <= nouvelle_taille <= 1200:
            print("Taille de paquet invalide (128-1200).")
            return

        nouvel_intervalle = (
            nouvelle_taille * 8.0
        ) / (nouveau_debit * 1000000.0)

        # Nombre de creneaux : arrondi superieur.
        nouveaux_creneaux = int(
            math.ceil(nouvelle_duree / nouvel_intervalle)
        )

        try:
            preparer_template_paquet(
                nouveau_run_id,
                nouvelle_taille
            )
        except Exception as erreur:
            print("ERREUR PREPARATION PAQUET :", str(erreur))
            return

        # Parametres du nouveau run.
        rate_mbps = nouveau_debit
        duration_s = nouvelle_duree
        packet_size = nouvelle_taille
        send_interval = nouvel_intervalle

        # Remise a zero des compteurs.
        sequence = 0
        packets_sent = 0
        bytes_sent = 0

        send_errors = 0
        erreurs_consecutives = 0
        max_burst = 0

        send_duration_total = 0.0
        send_duration_max = 0.0

        interval_total = 0.0
        interval_max = 0.0
        interval_count = 0

        ecart_theorique_total_ms = 0.0
        ecart_theorique_count = 0
        ecart_theorique_max_ms = float("-inf")
        ecart_theorique_min_ms = float("inf")

        paquets_theoriques_attendus = nouveaux_creneaux
        index_creneau_suivant = 0
        paquets_effectivement_envoyes = 0
        echeances_sautees = 0

        t0_premier = None
        t0_dernier = None
        dernier_t1_envoye = None

        # Le chronometre demarre apres la preparation.
        start_time = monotonic()

        report_pending = None
        report_next_send = 0.0
        report_attempts = 0
        report_warning_shown = False

        active_run_id = nouveau_run_id
        stop_requested = False
        active = True

        envoyer({
            "kind": "generator_started",
            "run_id": active_run_id
        })

        print("========================================")
        print("GENERATEUR DEMARRE :", SOURCE_LABEL)
        print("Run ID :", active_run_id)
        print("Debit demande :", rate_mbps, "Mbps")
        print("Taille paquet :", packet_size, "octets")
        print(
            "Intervalle theorique :",
            round(send_interval * 1000.0, 3),
            "ms"
        )
        print("Creneaux attendus :", paquets_theoriques_attendus)
        print("Duree configuree :", duration_s, "s")
        print("========================================")

        return

    # -----------------------------------------------------
    # STOP
    # -----------------------------------------------------

    if kind == "stop":

        if message.get("run_id") != active_run_id:
            return

        if active:
            stop_requested = True

        elif report_pending is not None:
            envoyer_rapport()

        return


# =========================================================
# BOUCLE PRINCIPALE
# =========================================================

def main():

    global active
    global stop_requested
    global registered
    global max_burst

    if not udp.begin(CONTROL_PORT):
        print(
            "Impossible d'ouvrir le port de controle",
            CONTROL_PORT
        )
        return

    udp.onReceive(recevoir)

    print("Generateur pret :", SOURCE_LABEL)
    print("Serveur :", SERVER_IP, "port", SERVER_PORT)
    print("Port controle :", CONTROL_PORT)
    print("Planification absolue : sans burst de rattrapage")
    print("Maximum : un paquet par iteration")
    print("Taille par defaut :", PACKET_SIZE_DEFAULT)

    prochain_enregistrement = 0.0

    try:
        while True:

            # -------------------------------------------------
            # MODE INACTIF
            # -------------------------------------------------

            if not active:

                maintenant_wall = time()

                if (
                    report_pending is not None
                    and maintenant_wall >= report_next_send
                ):
                    envoyer_rapport()

                if not registered:

                    if maintenant_wall >= prochain_enregistrement:
                        envoyer({
                            "kind": "register",
                            "label": SOURCE_LABEL
                        })

                        prochain_enregistrement = (
                            maintenant_wall + REGISTER_RETRY_INTERVAL
                        )

                elif (
                    maintenant_wall
                    >= last_register_ack + REGISTER_REFRESH_INTERVAL
                ):

                    envoyer({
                        "kind": "register",
                        "label": SOURCE_LABEL
                    })

                    prochain_enregistrement = (
                        maintenant_wall + REGISTER_RETRY_INTERVAL
                    )

                    registered = False

                sleep(LOOP_SLEEP_IDLE)
                continue

            # -------------------------------------------------
            # MODE ACTIF
            # -------------------------------------------------

            maintenant = monotonic()

            # STOP manuel.
            if stop_requested:

                classer_echeances_expirees(
                    maintenant,
                    inclure_creneau_courant=True
                )

                arreter_generateur(active_run_id, "stop")
                continue

            # Fin de la duree configuree.
            if maintenant - start_time >= duration_s:

                classer_echeances_expirees(
                    maintenant,
                    toutes=True
                )

                arreter_generateur(active_run_id, "fin_fenetre")
                continue

            # Tous les creneaux ont ete traites.
            if index_creneau_suivant >= paquets_theoriques_attendus:

                arreter_generateur(active_run_id, "fin_creneaux")
                continue

            # Classe uniquement les echeances strictement depassees.
            classer_echeances_expirees(maintenant)

            if index_creneau_suivant >= paquets_theoriques_attendus:

                arreter_generateur(active_run_id, "fin_creneaux")
                continue

            # Echeance absolue du prochain creneau.
            echeance = (
                start_time
                + index_creneau_suivant * send_interval
            )

            if maintenant < echeance:
                sleep(LOOP_SLEEP_ACTIVE)
                continue

            # Un seul envoi pour ce creneau.
            succes = envoyer_paquet_charge()

            if succes:
                max_burst = 1

            elif erreurs_consecutives >= MAX_SEND_ERRORS_CONSECUTIFS:

                print(
                    "ARRET :",
                    erreurs_consecutives,
                    "erreurs consecutives."
                )

                arreter_generateur(active_run_id, "erreurs")
                continue

            sleep(LOOP_SLEEP_ACTIVE)

    finally:

        if active:

            try:
                maintenant = monotonic()

                if stop_requested:

                    classer_echeances_expirees(
                        maintenant,
                        inclure_creneau_courant=True
                    )

                    motif = "finally_stop"

                elif maintenant - start_time >= duration_s:

                    classer_echeances_expirees(
                        maintenant,
                        toutes=True
                    )

                    motif = "finally_duree"

                else:
                    motif = "finally_else"

                arreter_generateur(active_run_id, motif)

            except Exception as erreur:
                print("ERREUR ARRET FINAL :", str(erreur))


# =========================================================
# NETTOYAGE
# =========================================================

def cleanUp():

    global stop_requested

    if active:
        stop_requested = True

    try:
        udp.stop()
    except Exception:
        pass


if __name__ == "__main__":
    main()