"""
Generateur UDP multi-PC - Cisco Packet Tracer
Optimise pour Packet Tracer : gros paquets, burst agressif, calibration.

PC2 : SOURCE_LABEL = "PC2"
PC3 : SOURCE_LABEL = "PC3"
PC4 : SOURCE_LABEL = "PC4"
PC5 : SOURCE_LABEL = "PC5"
PC6 : SOURCE_LABEL = "PC6"
"""

import json
from time import sleep, time
from udp import UDPSocket


# =========================================================
# CONFIGURATION
# =========================================================

SERVER_IP = "192.168.99.11"
SERVER_PORT = 5202
CONTROL_PORT = 5300

# A personnaliser sur chaque PC
SOURCE_LABEL = "PC2"

# TAILLE MAX pour reduire le taux de paquets (Packet Tracer send() est lent)
PACKET_SIZE_DEFAULT = 1200

REGISTER_RETRY_INTERVAL = 3.0
REGISTER_REFRESH_INTERVAL = 30.0

# Tres grand burst pour rattraper le retard cause par send() lent
MAX_BURST = 500

LOOP_SLEEP_ACTIVE = 0.0
LOOP_SLEEP_IDLE = 0.001

udp = UDPSocket()


# =========================================================
# ETAT DU GENERATEUR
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
next_send = 0.0
send_interval = 0.0

sequence = 0
packets_sent = 0
bytes_sent = 0
send_errors = 0

# Mesures locales pour calibration
last_send_completion = 0.0
send_duration_total = 0.0
send_duration_max = 0.0

interval_total = 0.0
interval_max = 0.0
interval_count = 0

# Template paquet pre-calcule
_packet_template = None
_sequence_pos = -1


# =========================================================
# ENVOI DES MESSAGES DE CONTROLE
# =========================================================

def envoyer(message):

    try:
        contenu = json.dumps(
            message,
            separators=(",", ":")
        )

        udp.send(
            SERVER_IP,
            SERVER_PORT,
            contenu
        )

        return True

    except Exception as erreur:

        print("ERREUR UDP CONTROLE :", str(erreur))
        return False


# =========================================================
# PRE-CALCUL DU TEMPLATE DE PAQUET (CORRIGE)
# =========================================================

def preparer_template_paquet(run_id, taille):

    global _packet_template, _sequence_pos

    # Construire un paquet complet avec sequence=0
    message = {
        "kind": "load",
        "run_id": run_id,
        "sequence": 0,
        "data": ""
    }

    base = json.dumps(message, separators=(",", ":"))
    base_bytes = base.encode("utf-8")

    # Calculer la taille de data necessaire
    overhead = len(base_bytes)
    data_len = taille - overhead

    if data_len < 0:
        raise ValueError(f"Taille {taille} trop petite, minimum {overhead}")

    message["data"] = "x" * data_len
    full = json.dumps(message, separators=(",", ":"))
    full_bytes = full.encode("utf-8")

    if len(full_bytes) != taille:
        # Correction fine : ajuster data
        diff = taille - len(full_bytes)
        message["data"] = "x" * (data_len + diff)
        full = json.dumps(message, separators=(",", ":"))
        full_bytes = full.encode("utf-8")

    if len(full_bytes) != taille:
        raise ValueError(f"Impossible d'atteindre taille exacte {taille}")

    # Trouver la position de "0" (sequence) dans la string
    full_str = full
    seq_marker = '"sequence":0'
    pos = full_str.find(seq_marker)
    if pos == -1:
        seq_marker = '"sequence": 0'
        pos = full_str.find(seq_marker)

    if pos == -1:
        raise ValueError("Template invalide: sequence introuvable")

    _sequence_pos = pos + len(seq_marker) - 1  # position du '0'
    _packet_template = full_str

    print(f"Template prepare : {taille} octets, sequence a pos {_sequence_pos}")
    return True


def creer_paquet_charge_rapide(numero):

    if _packet_template is None or _sequence_pos < 0:
        # Fallback (ne devrait pas arriver)
        message = {
            "kind": "load",
            "run_id": active_run_id,
            "sequence": numero,
            "data": "x" * 1000
        }
        return json.dumps(message, separators=(",", ":"))

    # Remplacer le '0' par le numero
    num_str = str(numero)
    # Reconstruire : prefix + num_str + suffix
    return _packet_template[:_sequence_pos] + num_str + _packet_template[_sequence_pos + 1:]


# =========================================================
# RAPPORT FINAL DU GENERATEUR
# =========================================================

def arreter_generateur(run_id):

    global active
    global stop_requested

    if not active:
        return

    if run_id != active_run_id:
        return

    active = False
    stop_requested = False

    duree = max(0.001, time() - start_time)

    debit_reel = bytes_sent * 8 / duree / 1_000_000.0
    debit_theorique = rate_mbps
    efficacite = debit_reel / debit_theorique * 100 if debit_theorique > 0 else 0

    intervalle_moyen = interval_total / interval_count if interval_count > 0 else 0
    duree_envoi_moyenne = send_duration_total / packets_sent if packets_sent > 0 else 0

    dernier_numero = sequence - 1

    rapport = {
        "kind": "generator_stopped",
        "run_id": active_run_id,
        "packets_sent": packets_sent,
        "bytes_sent": bytes_sent,
        "duration_s": duree,
        "last_sequence": dernier_numero,
        "send_errors": send_errors
    }

    envoyer(rapport)

    print("========================================")
    print("GENERATEUR ARRETE :", SOURCE_LABEL)
    print("Run ID :", active_run_id)
    print("Paquets envoyes :", packets_sent)
    print("Derniere sequence :", dernier_numero)
    print("Octets envoyes :", bytes_sent)
    print("Erreurs d'envoi :", send_errors)
    print("Duree reelle :", round(duree, 3), "s")
    print("Debit demande :", round(debit_theorique, 6), "Mbps")
    print("Debit emis :", round(debit_reel, 6), "Mbps")
    print("EFFICACITE :", round(efficacite, 1), "%")
    print("--- CALIBRATION Packet Tracer ---")
    print("Duree moy. udp.send :", round(duree_envoi_moyenne * 1000, 1), "ms")
    print("Duree max udp.send  :", round(send_duration_max * 1000, 1), "ms")
    print("Intervalle moyen    :", round(intervalle_moyen * 1000, 1), "ms")
    print("Intervalle max      :", round(interval_max * 1000, 1), "ms")
    print("Paquets theorique   :", round(duree / send_interval) if send_interval > 0 else "N/A")
    print("========================================")


# =========================================================
# RECEPTION DES COMMANDES SERVER1
# =========================================================

def recevoir(ip, port, donnees):

    global registered
    global last_register_ack
    global active
    global active_run_id
    global rate_mbps
    global packet_size
    global duration_s
    global start_time
    global next_send
    global send_interval
    global sequence
    global packets_sent
    global bytes_sent
    global send_errors
    global stop_requested
    global last_send_completion
    global send_duration_total
    global send_duration_max
    global interval_total
    global interval_max
    global interval_count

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

    # REGISTER ACK
    if kind == "register_ack":
        premiere_confirmation = not registered
        registered = True
        last_register_ack = time()
        if premiere_confirmation:
            print("INSCRIPTION CONFIRMEE PAR SERVER1 :", SOURCE_LABEL)
        return

    # START
    if kind == "start":
        if active:
            print("GENERATEUR DEJA ACTIF :", SOURCE_LABEL)
            return

        nouveau_run_id = message.get("run_id")
        try:
            nouveau_debit = float(message.get("rate_mbps", 0.5))
            nouvelle_duree = float(message.get("duration_s", 60))
            nouvelle_taille = int(message.get("packet_size", PACKET_SIZE_DEFAULT))
        except Exception:
            print("Parametres START invalides.")
            return

        if not nouveau_run_id:
            print("START sans run_id.")
            return
        if nouveau_debit <= 0 or nouvelle_duree <= 0:
            print("Parametres START invalides.")
            return
        if not 128 <= nouvelle_taille <= 1200:
            print("Taille de paquet invalide (128-1200).")
            return

        rate_mbps = nouveau_debit
        duration_s = nouvelle_duree
        packet_size = nouvelle_taille

        send_interval = (packet_size * 8) / (rate_mbps * 1_000_000.0)

        # Preparer template
        preparer_template_paquet(nouveau_run_id, packet_size)

        # Reset compteurs
        sequence = 0
        packets_sent = 0
        bytes_sent = 0
        send_errors = 0
        last_send_completion = 0.0
        send_duration_total = 0.0
        send_duration_max = 0.0
        interval_total = 0.0
        interval_max = 0.0
        interval_count = 0

        active_run_id = nouveau_run_id
        start_time = time()
        next_send = start_time
        stop_requested = False
        active = True

        envoyer({"kind": "generator_started", "run_id": active_run_id})

        print("========================================")
        print("GENERATEUR DEMARRE :", SOURCE_LABEL)
        print("Run ID :", active_run_id)
        print("Debit demande :", rate_mbps, "Mbps")
        print("Taille paquet :", packet_size, "octets")
        print("Intervalle theorique :", round(send_interval * 1000, 1), "ms")
        print("Paquets theorique/30s :", round(30 / send_interval))
        print("Duree max :", duration_s, "s")
        print("========================================")
        return

    # STOP
    if kind == "stop":
        if message.get("run_id") != active_run_id:
            return
        if active:
            stop_requested = True
        return


# =========================================================
# ENVOI PAQUET CHARGE (MESURE send() LATENCY)
# =========================================================

def envoyer_paquet_charge():

    global sequence, packets_sent, bytes_sent
    global last_send_completion
    global send_duration_total, send_duration_max
    global interval_total, interval_max, interval_count

    numero = sequence
    paquet = creer_paquet_charge_rapide(numero)

    t0 = time()
    udp.send(SERVER_IP, SERVER_PORT, paquet)
    t1 = time()

    duree_envoi = max(0.0, t1 - t0)

    sequence += 1
    packets_sent += 1
    taille_reelle = len(paquet.encode("utf-8"))
    bytes_sent += taille_reelle

    send_duration_total += duree_envoi
    if duree_envoi > send_duration_max:
        send_duration_max = duree_envoi

    if last_send_completion > 0:
        intervalle = max(0.0, t1 - last_send_completion)
        interval_total += intervalle
        interval_count += 1
        if intervalle > interval_max:
            interval_max = intervalle

    last_send_completion = t1


# =========================================================
# PROGRAMME PRINCIPAL
# =========================================================

def main():

    global next_send, active, stop_requested, send_errors, registered

    udp.onReceive(recevoir)

    if not udp.begin(CONTROL_PORT):
        print("Impossible d'ouvrir le port de controle", CONTROL_PORT)
        return

    print("Generateur pret :", SOURCE_LABEL)
    print("Serveur :", SERVER_IP, "port", SERVER_PORT)
    print("Port controle :", CONTROL_PORT)
    print(f"MAX_BURST = {MAX_BURST}")
    print(f"Taille paquet par defaut = {PACKET_SIZE_DEFAULT}")

    prochain_enregistrement = 0.0

    try:
        while True:
            maintenant = time()

            if not active:
                if not registered:
                    if maintenant >= prochain_enregistrement:
                        envoyer({"kind": "register", "label": SOURCE_LABEL})
                        prochain_enregistrement = maintenant + REGISTER_RETRY_INTERVAL
                else:
                    if maintenant >= (last_register_ack + REGISTER_REFRESH_INTERVAL):
                        envoyer({"kind": "register", "label": SOURCE_LABEL})
                        prochain_enregistrement = maintenant + REGISTER_RETRY_INTERVAL
                        registered = False
                sleep(LOOP_SLEEP_IDLE)
                continue

            maintenant = time()

            if stop_requested:
                arreter_generateur(active_run_id)
                continue

            if maintenant - start_time >= duration_s:
                arreter_generateur(active_run_id)
                continue

            # Calcul retard en paquets
            temps_ecoule = maintenant - start_time
            paquets_cibles = int(temps_ecoule / send_interval)
            retard_paquets = paquets_cibles - packets_sent

            # Burst dynamique pour rattraper
            envois_cette_boucle = 0
            limite_burst = min(MAX_BURST, max(1, retard_paquets + 10))

            while (
                active
                and not stop_requested
                and envois_cette_boucle < limite_burst
                and (retard_paquets > 0 or time() >= next_send)
            ):
                if time() - start_time >= duration_s:
                    break
                try:
                    envoyer_paquet_charge()
                    next_send += send_interval
                    envois_cette_boucle += 1
                    retard_paquets -= 1
                except Exception as erreur:
                    send_errors += 1
                    print("ERREUR GENERATION :", str(erreur))
                    arreter_generateur(active_run_id)
                    break

            # Petit sleep seulement si a jour
            if retard_paquets <= 0:
                sleep(0.0005)

    finally:
        if active:
            try:
                arreter_generateur(active_run_id)
            except Exception:
                pass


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