"""
Pont UDP Windows <-> Cisco Packet Tracer

Laptop0 :
    IP         : 192.168.40.100
    UDP simule : 5201
    UDP reel   : 5204

Windows :
    127.0.0.1:5204

Server1 :
    192.168.99.11:5202

Version : 7 - Multi-run support (map run_id -> collecteur)
"""

import json
from time import sleep

from udp import UDPSocket
from realudp import RealUDPSocket


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

SERVER_IP = "192.168.99.11"
SERVER_PORT = 5202

VIRTUAL_PORT = 5201
HOST_PORT = 5204

VERSION = "7-multi-run"

reseau_pt = UDPSocket()
reseau_windows = RealUDPSocket()

# Map run_id -> (ip, port) collecteur Windows
collecteurs = {}


# ---------------------------------------------------------
# OUTILS
# ---------------------------------------------------------

def convertir_texte(donnees):
    if isinstance(donnees, bytes):
        return donnees.decode("utf-8", errors="replace")

    return str(donnees)


def adresse_locale(ip):
    adresse = str(ip).lower()

    adresses_autorisees = (
        "127.0.0.1",
        "::1",
        "::ffff:127.0.0.1",
    )

    if adresse in adresses_autorisees:
        return "127.0.0.1"

    return None


def envoyer_windows(ip, port, donnees):
    try:
        reseau_windows.send(
            str(ip),
            int(port),
            donnees
        )

        print(
            "REPONSE TRANSMISE A WINDOWS :",
            ip,
            port
        )

        return True

    except Exception as erreur:
        print(
            "ERREUR ENVOI WINDOWS :",
            str(erreur)
        )

        return False


def envoyer_serveur(donnees, kind):
    try:
        reseau_pt.send(
            SERVER_IP,
            SERVER_PORT,
            donnees
        )

        # Ne pas imprimer chaque paquet de charge : a ~50 paquets/s,
        # le log ralentit le pont et fausse la cadence mesuree.
        if kind != "load":
            print(
                "TRANSMIS A SERVER1 :",
                kind
            )

        return True

    except Exception as erreur:
        print(
            "ERREUR ENVOI SERVER1 :",
            str(erreur)
        )

        return False


# ---------------------------------------------------------
# WINDOWS -> LAPTOP0 -> SERVER1
# ---------------------------------------------------------

def depuis_windows(ip, port, donnees):

    # Vérification de la source
    destination_locale = adresse_locale(ip)

    if destination_locale is None:
        print(
            "SOURCE WINDOWS REFUSEE :",
            ip
        )
        return

    texte = convertir_texte(donnees)

    # Test simple du pont
    if texte.startswith("PT_PING:"):
        envoyer_windows(
            destination_locale,
            port,
            "PT_PONG:" + texte[8:]
        )
        return

    # Décodage JSON
    try:
        message = json.loads(texte)

    except Exception as erreur:
        print(
            "ERREUR JSON WINDOWS :",
            str(erreur)
        )
        return

    if not isinstance(message, dict):
        print("MESSAGE WINDOWS INVALIDE")
        return

    kind = message.get("kind")

    if kind != "load":
        print(
            "RECU WINDOWS :",
            kind
        )

    # Liste blanche des messages autorisés
    messages_autorises = (
        "begin",
        "probe",
        "load",
        "stats_request",
        "stop_generators",
    )

    if kind not in messages_autorises:
        print(
            "TYPE DE MESSAGE REFUSE :",
            kind
        )
        return

    run_id = message.get("run_id")

    # Mémoriser le collecteur Windows pour ce run_id
    if run_id:
        collecteurs[run_id] = (
            destination_locale,
            int(port)
        )

    # Relayer le message original
    envoyer_serveur(
        texte,
        kind
    )


# ---------------------------------------------------------
# SERVER1 -> LAPTOP0 -> WINDOWS
# ---------------------------------------------------------

def depuis_serveur(ip, port, donnees):

    print(
        "PAQUET RECU DEPUIS SERVER1 :",
        ip,
        port
    )

    # Vérification de la source
    if str(ip) != SERVER_IP:
        print(
            "REPONSE REFUSEE : IP INATTENDUE :",
            ip
        )
        return

    texte = convertir_texte(donnees)

    # Décodage JSON
    try:
        message = json.loads(texte)

    except Exception as erreur:
        print(
            "ERREUR JSON SERVER1 :",
            str(erreur)
        )
        return

    if not isinstance(message, dict):
        print("REPONSE SERVER1 INVALIDE")
        return

    kind = message.get("kind")
    run_id = message.get("run_id")

    print(
        "REPONSE SERVER1 :",
        kind,
        "| run_id:", run_id
    )

    # Liste blanche des réponses autorisées
    reponses_autorisees = (
        "echo",
        "begin_ack",
        "stop_ack",
        "stats",
    )

    if kind not in reponses_autorisees:
        print(
            "TYPE DE REPONSE NON AUTORISE :",
            kind
        )
        return

    # Trouver le collecteur pour ce run_id
    if run_id and run_id in collecteurs:
        collecteur = collecteurs[run_id]
    elif collecteurs:
        # Fallback : dernier collecteur connu
        collecteur = list(collecteurs.values())[-1]
        print("FALLBACK : run_id non trouvé, utilisation dernier collecteur")
    else:
        print(
            "AUCUN COLLECTEUR WINDOWS ENREGISTRE"
        )
        return

    # Relayer vers Windows
    envoyer_windows(
        collecteur[0],
        collecteur[1],
        texte
    )


# ---------------------------------------------------------
# NETTOYAGE
# ---------------------------------------------------------

def cleanUp():
    try:
        reseau_pt.stop()
    except Exception:
        pass

    try:
        reseau_windows.stop()
    except Exception:
        pass


# ---------------------------------------------------------
# PROGRAMME PRINCIPAL
# ---------------------------------------------------------

def demarrer_reseau_windows(max_tentatives=5, delai=1.0):
    """Tente de démarrer le socket Windows avec réessais."""
    for tentative in range(1, max_tentatives + 1):
        # Nettoyer d'abord toute socket précédente
        try:
            reseau_windows.stop()
        except Exception:
            pass

        sleep(0.2)  # Laisser le temps à l'OS de libérer le port

        if reseau_windows.begin(HOST_PORT):
            print(f"Port Windows {HOST_PORT} ouvert (tentative {tentative})")
            return True

        print(f"Tentative {tentative}/{max_tentatives} : port {HOST_PORT} occupé, réessai dans {delai}s...")
        sleep(delai)

    return False


def main():

    reseau_pt.onReceive(depuis_serveur)
    reseau_windows.onReceive(depuis_windows)

    # Démarrer le réseau simulé (Packet Tracer)
    if not reseau_pt.begin(VIRTUAL_PORT):
        print(
            "IMPOSSIBLE D'OUVRIR LE PORT SIMULE :",
            VIRTUAL_PORT
        )
        return

    # Démarrer le réseau réel (Windows) avec réessais
    if not demarrer_reseau_windows():
        reseau_pt.stop()
        print(
            "ECHEC APRES PLUSIEURS TENTATIVES : IMPOSSIBLE D'OUVRIR LE PORT WINDOWS :",
            HOST_PORT
        )
        return

    print("-----------------------------------")
    print("PONT UDP QOS ACTIF")
    print("VERSION :", VERSION)
    print("-----------------------------------")

    print(
        "Windows : 127.0.0.1:",
        HOST_PORT
    )

    print(
        "Server1 :",
        SERVER_IP,
        ":",
        SERVER_PORT
    )

    print("-----------------------------------")

    while True:
        sleep(0.05)


if __name__ == "__main__":
    main()