"""
Preparation du dataset QoS.

Entree (campagne isolee, QOS_CAMPAGNE obligatoire) :
    campagnes/<campagne>/raw_probes.csv        (sondes : RTT, perte)
    campagnes/<campagne>/raw_load_by_source.csv (charge : debit, paquet par generateur)
    campagnes/<campagne>/raw_runs.csv          (journal des runs)

Sortie :
    campagnes/<campagne>/resultats_before.csv
    campagnes/<campagne>/resultats_after.csv
    campagnes/<campagne>/synthese_before_after.csv (moyennes par scenario et par phase)
    livrables/<campagne>/                       (copie prete a transmettre)

Une ligne du dataset final correspond a une experience.
data/ et livrable/ historiques ne sont jamais modifies.
"""

import csv
import math
import shutil
import statistics

from collections import Counter, defaultdict

from config import (
    CAMPAGNE,
    RAW_CSV,
    DATASET_CSV_PAR_PHASE,
    SYNTHESE_CSV,
    SYNTHESE_HTML,
    SYNTHESE_COLUMNS,
    LIVRABLE_DIR,
    RAW_COLUMNS,
    DATASET_COLUMNS,
    LOAD_SOURCE_CSV,
    LOAD_SOURCE_COLUMNS,
    RUNS_CSV,
    CSV_SEPARATOR,
    CLASSES_QOS,
    CLASSES_QOS_PAR_RESEAU,
    CLASSE_QOS_DEFAUT,
    creer_dossiers,
)


def nombre(valeur):
    """Convertit une valeur CSV en float ou retourne None."""

    if valeur is None or valeur == "":
        return None

    try:
        return float(valeur)
    except (ValueError, TypeError):
        return None


def entier(valeur):
    """Convertit une valeur CSV en int, 0 si invalide."""

    resultat = nombre(valeur)

    if resultat is None:
        return 0

    return int(resultat)


def entier_ou_vide(valeur):
    """Comme entier(), mais garde la case vide si la valeur est absente."""

    if valeur is None or valeur == "":
        return ""

    return entier(valeur)


def percentile95(valeurs):
    """
    Calcule le percentile 95 avec interpolation lineaire (methode standard).
    Equivalent a numpy.percentile(valeurs, 95) ou statistics.quantiles(..., n=100)[94].
    """

    if not valeurs:
        return ""

    valeurs_triees = sorted(valeurs)
    n = len(valeurs_triees)

    # Position pour P95 (0-indexed)
    pos = 0.95 * (n - 1)
    idx_inf = int(math.floor(pos))
    idx_sup = int(math.ceil(pos))

    if idx_inf == idx_sup:
        return valeurs_triees[idx_inf]

    # Interpolation lineaire
    poids = pos - idx_inf
    return valeurs_triees[idx_inf] * (1 - poids) + valeurs_triees[idx_sup] * poids


def moyenne(valeurs):
    if not valeurs:
        return ""

    return statistics.mean(valeurs)


def minimum(valeurs):
    if not valeurs:
        return ""

    return min(valeurs)


def maximum(valeurs):
    if not valeurs:
        return ""

    return max(valeurs)


def lire_sondes():
    """Lit le fichier des sondes brutes, groupe par run_id."""

    if not RAW_CSV.exists():
        raise FileNotFoundError(
            "Fichier introuvable : " + str(RAW_CSV)
        )

    groupes = defaultdict(list)

    with open(
        RAW_CSV,
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as fichier:

        reader = csv.DictReader(
            fichier,
            delimiter=CSV_SEPARATOR
        )

        colonnes = reader.fieldnames or []

        # Colonnes obligatoires (historiques) - les nouvelles sont optionnelles
        RAW_COLUMNS_REQUIRED = [
            "run_id", "timestamp", "probe_id", "scenario", "phase",
            "repetition", "active_clients", "debit_offert_mbps", "policy_id",
            "probe_status", "rtt_ms", "probe_size_bytes", "source_ip",
            "destination_ip", "load_packets_sent", "load_packets_received",
            "load_bytes_received", "load_duration_s"
        ]

        colonnes_manquantes = [
            colonne
            for colonne in RAW_COLUMNS_REQUIRED
            if colonne not in colonnes
        ]

        if colonnes_manquantes:
            raise ValueError(
                "Colonnes manquantes dans raw_probes.csv : "
                + ", ".join(colonnes_manquantes)
            )

        for ligne in reader:

            run_id = ligne.get("run_id")

            if not run_id:
                continue

            groupes[run_id].append(ligne)

    return groupes


def lire_stats_charge():
    """Lit le fichier des stats de charge par source, groupe par run_id."""

    if not LOAD_SOURCE_CSV.exists():
        return {}

    groupes = defaultdict(list)

    with open(
        LOAD_SOURCE_CSV,
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as fichier:

        reader = csv.DictReader(
            fichier,
            delimiter=CSV_SEPARATOR
        )

        for ligne in reader:

            run_id = ligne.get("run_id")

            if not run_id:
                continue

            groupes[run_id].append(ligne)

    return groupes


def lire_tentatives():
    """Lit le journal des runs (succes et echecs), dans l'ordre d'execution."""

    if not RUNS_CSV.exists():
        return []

    with open(
        RUNS_CSV,
        "r",
        newline="",
        encoding="utf-8-sig",
    ) as fichier:

        return [
            ligne
            for ligne in csv.DictReader(
                fichier,
                delimiter=CSV_SEPARATOR
            )
            if ligne.get("run_id")
        ]


def ligne_echec(tentative):
    """Ligne de dataset pour un run sans aucune sonde exploitable."""

    return {
        "run_id": tentative["run_id"],
        "timestamp": tentative.get("timestamp", ""),
        "scenario": tentative.get("scenario", ""),
        "phase": tentative.get("phase", ""),
        "repetition": tentative.get("repetition", ""),
        "active_clients": tentative.get("active_clients", ""),
        "debit_offert_mbps": tentative.get("debit_offert_mbps", ""),
        "debit_mesure_mbps": "",
        "latency_avg_ms": "",
        "latency_min_ms": "",
        "latency_max_ms": "",
        "latency_p95_ms": "",
        "packet_loss_pct": "",
        "availability_pct": "",
        "packets_sent": "",
        "packets_received": "",
        "bytes_transferred": "",
        "transfer_duration_s": "",
        "fenetre_mesure_s": "",
        "duree_controle_s": "",
        "duree_totale_s": tentative.get("duree_totale_s", ""),
        "packets_sent_estimes": "",
        "debit_non_essentiel_mbps": "",
        "perte_non_essentielle_pct": "",
        "debit_essentiel_mbps": "",
        "perte_essentielle_pct": "",
        "nb_non_essentiels": "",
        "nb_essentiels": "",
        "source_ip": "",
        "destination_ip": "",
        "policy_id": tentative.get("policy_id", ""),
        "generators": tentative.get("generators", ""),
    }


def preparer_ligne(run_id, sondes, stats_charge):
    """Calcule les indicateurs d'une experience."""

    premiere = sondes[0]

    total_sondes = len(sondes)

    sondes_recues = [
        ligne
        for ligne in sondes
        if ligne.get("probe_status") == "echo"
    ]

    sondes_perdues = [
        ligne
        for ligne in sondes
        if ligne.get("probe_status") != "echo"
    ]

    latences = [
        nombre(ligne.get("rtt_ms"))
        for ligne in sondes_recues
    ]

    latences = [
        valeur
        for valeur in latences
        if valeur is not None
    ]

    # Disponibilite observee pendant cette experience
    if total_sondes > 0:
        availability = (
            len(sondes_recues) / total_sondes
        ) * 100

        packet_loss = (
            len(sondes_perdues) / total_sondes
        ) * 100
    else:
        availability = ""
        packet_loss = ""

    # Aggregation stats charge depuis raw_load_by_source.csv
    sources = stats_charge.get(run_id, [])

    duree_controle = None
    fenetre_mesure = None
    packets_sent_estimes = 0

    debit_non_essentiel = ""
    perte_non_essentielle = ""
    debit_essentiel = ""
    perte_essentielle = ""
    nb_non_essentiels = 0
    nb_essentiels = 0

    # Detail par classe ACL ; vide si le run n'a pas de stats par source.
    classes_qos_run = ""
    valeurs_classes = {}

    for classe in CLASSES_QOS:
        nom = classe.lower()
        valeurs_classes["nb_" + nom] = ""
        valeurs_classes["debit_" + nom + "_mbps"] = ""
        valeurs_classes["perte_" + nom + "_pct"] = ""

    if sources:
        # Somme sur tous les generateurs
        packets_sent = sum(
            entier(s.get("packets_sent", 0))
            for s in sources
        )
        packets_received = sum(
            entier(s.get("packets_received", 0))
            for s in sources
        )
        bytes_received = sum(
            entier(s.get("bytes_received", 0))
            for s in sources
        )

        # Duree de controle (START->STOP), pour diagnostic seulement.
        durees = [
            nombre(s.get("duration_s", 0))
            for s in sources
            if nombre(s.get("duration_s", 0)) is not None
        ]

        duree_controle = max(durees) if durees else None

        # Fenetre reelle premiere->derniere reception. Les nouvelles
        # lignes la portent ; les anciennes sont reconstruites.
        fenetres = [
            nombre(s.get("fenetre_mesure_s"))
            for s in sources
            if nombre(s.get("fenetre_mesure_s")) is not None
        ]

        fenetres = [f for f in fenetres if f > 0]

        if fenetres:
            fenetre_mesure = max(fenetres)
        else:
            debuts = [
                nombre(s.get("first_packet_at"))
                for s in sources
                if nombre(s.get("first_packet_at")) is not None
            ]
            fins = [
                nombre(s.get("last_packet_at"))
                for s in sources
                if nombre(s.get("last_packet_at")) is not None
            ]

            if debuts and fins and max(fins) > min(debuts):
                fenetre_mesure = max(fins) - min(debuts)

        duration = (
            fenetre_mesure
            if fenetre_mesure and fenetre_mesure > 0
            else duree_controle
        )

        packets_sent_estimes = sum(
            entier(s.get("packets_sent_estimated", 0))
            for s in sources
        )

        # Separation critique / non essentiel (classe ACL du switch).
        octets_non_essentiel = 0
        octets_essentiel = 0
        paquets_non_essentiel = 0
        paquets_essentiel = 0
        recus_non_essentiel = 0
        recus_essentiel = 0
        estime_non_essentiel = False
        estime_essentiel = False

        # Detail par classe : raw_load_by_source.csv est indexe par IP du
        # generateur. La classe vient de cette IP source, jamais de l'IP
        # du serveur (les reponses ne sont pas des lignes de charge).
        totaux = {
            classe: {
                "nb": 0,
                "octets": 0,
                "paquets": 0,
                "recus": 0,
                "estime": False,
            }
            for classe in CLASSES_QOS
        }

        for s in sources:

            source = normaliser_ip(s.get("source_ip", ""))
            envoye = entier(s.get("packets_sent", 0))
            recu = entier(s.get("packets_received", 0))
            octets = entier(s.get("bytes_received", 0))
            estime = bool(entier(s.get("packets_sent_estimated", 0)))

            classe = classe_qos(source)
            total = totaux[classe]
            total["nb"] += 1
            total["octets"] += octets
            total["paquets"] += envoye
            total["recus"] += recu
            total["estime"] = total["estime"] or estime

            if classe == "NONESSENTIAL":
                nb_non_essentiels += 1
                octets_non_essentiel += octets
                paquets_non_essentiel += envoye
                recus_non_essentiel += recu
                estime_non_essentiel = estime_non_essentiel or estime
            else:
                nb_essentiels += 1
                octets_essentiel += octets
                paquets_essentiel += envoye
                recus_essentiel += recu
                estime_essentiel = estime_essentiel or estime

        for classe, total in totaux.items():
            nom = classe.lower()
            valeurs_classes["nb_" + nom] = total["nb"]
            valeurs_classes["debit_" + nom + "_mbps"] = (
                total["octets"] * 8 / duration / 1_000_000
                if duration and duration > 0 else ""
            )
            valeurs_classes["perte_" + nom + "_pct"] = (
                ""
                if total["estime"] or total["paquets"] <= 0
                else 100 * (total["paquets"] - total["recus"]) / total["paquets"]
            )

        classes_qos_run = ",".join(
            classe for classe in CLASSES_QOS if totaux[classe]["nb"] > 0
        )

        debit_non_essentiel = (
            octets_non_essentiel * 8 / duration / 1_000_000
            if duration and duration > 0 else ""
        )
        debit_essentiel = (
            octets_essentiel * 8 / duration / 1_000_000
            if duration and duration > 0 else ""
        )

        # Rapport final manquant : le nombre d'envois n'est qu'un minorant.
        # La perte est indeterminee, jamais calculee sur ce minorant.
        perte_non_essentielle = (
            ""
            if estime_non_essentiel
            else (
                100 * (paquets_non_essentiel - recus_non_essentiel)
                / paquets_non_essentiel
                if paquets_non_essentiel > 0 else ""
            )
        )
        perte_essentielle = (
            ""
            if estime_essentiel
            else (
                100 * (paquets_essentiel - recus_essentiel)
                / paquets_essentiel
                if paquets_essentiel > 0 else ""
            )
        )

        # Generateurs participants
        generators = ",".join(sorted(s.get("source_ip", "") for s in sources if s.get("source_ip")))
    else:
        # Fallback sur premiere sonde (ancien comportement)
        packets_sent = entier_ou_vide(
            premiere.get("load_packets_sent")
        )
        packets_received = entier_ou_vide(
            premiere.get("load_packets_received")
        )
        bytes_received = entier_ou_vide(
            premiere.get("load_bytes_received")
        )
        duration = nombre(
            premiere.get("load_duration_s")
        )
        duree_controle = duration
        fenetre_mesure = duration
        generators = premiere.get("source_ip", "")

    # Debit applicatif de charge mesure par Server1
    if (
        bytes_received is not None
        and duration is not None
        and duration > 0
    ):
        debit_mesure = (
            bytes_received * 8
        ) / (duration * 1_000_000)
    else:
        debit_mesure = ""

    # Adresse source et destination
    source_ip = premiere.get("source_ip", "")
    destination_ip = premiere.get("destination_ip", "")

    ligne = {
        "run_id": run_id,
        "timestamp": premiere.get("timestamp", ""),
        "scenario": premiere.get("scenario", ""),
        "phase": premiere.get("phase", ""),
        "repetition": premiere.get("repetition", ""),
        "active_clients": premiere.get("active_clients", ""),
        "debit_offert_mbps": premiere.get("debit_offert_mbps", ""),
        "debit_mesure_mbps": debit_mesure,
        "latency_avg_ms": moyenne(latences),
        "latency_min_ms": minimum(latences),
        "latency_max_ms": maximum(latences),
        "latency_p95_ms": percentile95(latences),
        "packet_loss_pct": packet_loss,
        "availability_pct": availability,
        "packets_sent": packets_sent if packets_sent is not None else "",
        "packets_received": (
            packets_received
            if packets_received is not None
            else ""
        ),
        "bytes_transferred": (
            bytes_received
            if bytes_received is not None
            else ""
        ),
        "transfer_duration_s": (
            duration
            if duration is not None
            else ""
        ),
        "fenetre_mesure_s": (
            fenetre_mesure
            if fenetre_mesure is not None
            else ""
        ),
        "duree_controle_s": (
            duree_controle
            if duree_controle is not None
            else ""
        ),
        "duree_totale_s": "",
        "packets_sent_estimes": packets_sent_estimes,
        "debit_non_essentiel_mbps": debit_non_essentiel,
        "perte_non_essentielle_pct": perte_non_essentielle,
        "debit_essentiel_mbps": debit_essentiel,
        "perte_essentielle_pct": perte_essentielle,
        "nb_non_essentiels": nb_non_essentiels,
        "nb_essentiels": nb_essentiels,
        "classes_qos": classes_qos_run,
        **valeurs_classes,
        "source_ip": source_ip,
        "destination_ip": destination_ip,
        "policy_id": premiere.get("policy_id", ""),
        "generators": generators,
    }

    return ligne


def normaliser_ip(valeur):
    """Compatibilite : aucune IP source n'est renommee ni fusionnee."""

    return valeur


def classe_qos(ip):
    """Classe ACL du generateur, d'apres le /24 de son IP source.

    Toute IP hors des reseaux classes tombe dans DEFAULT. Aucune IP
    n'est fusionnee avec une autre.
    """

    ip = str(ip or "")

    for prefixe, classe in CLASSES_QOS_PAR_RESEAU.items():
        if ip.startswith(prefixe):
            return classe

    return CLASSE_QOS_DEFAUT


def normaliser_ligne(ligne):
    """Alias d'IP appliques aux colonnes qui contiennent des adresses."""

    ligne = dict(ligne)

    for colonne in ("source_ip", "generators"):
        ligne[colonne] = normaliser_ip(ligne.get(colonne, ""))

    return ligne


# Un run peut avoir un handshake correct et des donnees de qualite
# insuffisante (fenetre absente, compteurs estimes). La perte, elle, est
# un resultat reseau : elle est classee, pas exclue.
FENETRE_MESURE_MIN_S = 5.0
SEUIL_PERTE_NOTABLE_PCT = 5.0


def analyser_validite(ligne):
    """Separe echec operationnel, donnees degradees et run valide.

    Retourne (statut_analyse, categorie, motif_qualite).

    - echec_operationnel : handshake/collecte en echec, ou aucune donnee.
    - ok_degrade : donnees non fiables (fenetre absente/courte, compteurs
      estimes) ; exclu des moyennes.
    - ok : mesure exploitable. Une perte elevee reste `ok` avec
      categorie `reseau` : c'est le resultat mesure, pas un defaut.
    """

    statut = ligne.get("statut") or "ok"

    if statut != "ok":
        return (
            "echec_operationnel",
            "operationnel",
            f"handshake/collecte: {statut}",
        )

    envoye = entier(ligne.get("packets_sent"))

    offert = nombre(ligne.get("debit_offert_mbps"))

    sans_charge = (
        offert == 0
        and not (ligne.get("generators") or "").strip()
    )

    # Sans charge : aucune mesure de debit n'est attendue. La validite
    # porte uniquement sur les sondes, ce n'est pas un echec.
    if sans_charge:

        if nombre(ligne.get("availability_pct")) is None:
            return (
                "echec_operationnel",
                "operationnel",
                "aucune sonde exploitable",
            )

        perte_sonde = nombre(ligne.get("packet_loss_pct"))

        if (
            perte_sonde is not None
            and perte_sonde >= SEUIL_PERTE_NOTABLE_PCT
        ):
            return (
                "ok",
                "reseau",
                f"perte sondes {perte_sonde:.1f}%",
            )

        return "ok", "valide", "sans charge"

    if envoye <= 0:
        return (
            "echec_operationnel",
            "operationnel",
            "aucun paquet de charge recu",
        )

    defauts = []

    fenetre = nombre(ligne.get("fenetre_mesure_s"))

    if fenetre is None:
        defauts.append("fenetre de mesure absente")
    elif fenetre < FENETRE_MESURE_MIN_S:
        defauts.append(f"fenetre trop courte ({fenetre:.1f} s)")

    if entier(ligne.get("packets_sent_estimes")):
        defauts.append("compteurs d'envoi estimes")

    if defauts:
        return "ok_degrade", "reseau", "; ".join(defauts)

    pertes = []

    perte_sonde = nombre(ligne.get("packet_loss_pct"))

    if (
        perte_sonde is not None
        and perte_sonde >= SEUIL_PERTE_NOTABLE_PCT
    ):
        pertes.append(f"perte sondes {perte_sonde:.1f}%")

    recu = entier(ligne.get("packets_received"))

    perte_charge = 100 * (envoye - recu) / envoye

    if perte_charge >= SEUIL_PERTE_NOTABLE_PCT:
        pertes.append(f"perte charge {perte_charge:.1f}%")

    if pertes:
        return "ok", "reseau", "; ".join(pertes)

    return "ok", "valide", ""


def verifier_schema_sortie(chemin, colonnes):
    """Refuse d'ecraser un CSV dont l'en-tete differe.

    Les anciens resultats n'ont pas les nouvelles colonnes : les ecraser
    detruirait les donnees historiques. Il faut une campagne isolee.
    """

    if not chemin.exists() or chemin.stat().st_size == 0:
        return

    with open(chemin, "r", encoding="utf-8-sig") as fichier:
        entete = fichier.readline().strip()

    if not entete:
        return

    if entete.split(CSV_SEPARATOR) != list(colonnes):
        raise RuntimeError(
            "Schema different de l'existant : "
            + str(chemin)
            + ". Definis QOS_CAMPAGNE pour une nouvelle campagne."
        )


def ecrire_dataset(lignes):
    """Ecrit un CSV par phase, en remplacant les anciens fichiers."""

    creer_dossiers()

    for phase, chemin in DATASET_CSV_PAR_PHASE.items():

        verifier_schema_sortie(chemin, DATASET_COLUMNS)

        with open(
            chemin,
            "w",
            newline="",
            encoding="utf-8-sig",
        ) as fichier:

            writer = csv.DictWriter(
                fichier,
                fieldnames=DATASET_COLUMNS,
                delimiter=CSV_SEPARATOR,
                extrasaction="ignore",
            )

            writer.writeheader()
            writer.writerows(
                normaliser_ligne(ligne) for ligne in lignes
                if ligne["phase"] == phase
            )


STATUTS_ECHEC = [
    "echec_stop_ack",
    "echec_begin_ack",
    "echec_generateurs",
    "echec_stats",
    "echec_interruption",
    "echec_autre",
]


def valeurs_ok(lignes, colonne):
    """Valeurs numeriques d'une colonne, runs ok uniquement."""
    return [
        float(l[colonne]) for l in lignes
        if l["statut"] == "ok" and l.get(colonne) not in ("", None)
    ]


def valeurs_valides(lignes, colonne):
    """Valeurs numeriques d'une colonne, runs valides uniquement.

    Un handshake reussi ne suffit pas : les runs degrades (perte elevee,
    fenetre absente, compteurs estimes) sont exclus des moyennes.
    """
    return [
        float(l[colonne]) for l in lignes
        if l.get("statut_analyse") == "ok"
        and l.get(colonne) not in ("", None)
    ]


def arrondi(valeur, decimales):
    valeur = round(valeur, decimales)
    return int(valeur) if decimales == 0 else valeur


def moyenne(valeurs, decimales=2):
    return arrondi(statistics.mean(valeurs), decimales) if valeurs else ""


def mediane(valeurs, decimales=2):
    return arrondi(statistics.median(valeurs), decimales) if valeurs else ""


def ecart_type(valeurs, decimales=2):
    return arrondi(statistics.pstdev(valeurs), decimales) if valeurs else ""


def nb_generateurs(lignes):
    return max(
        (
            len(l["generators"].split(","))
            for l in lignes
            if l.get("generators")
        ),
        default="",
    )


def synthese_scenario_phase(lignes):
    """Statistiques detaillees d'un couple scenario x phase (runs valides)."""

    echecs = Counter(l["statut"] for l in lignes if l["statut"] != "ok")

    debit = valeurs_valides(lignes, "debit_mesure_mbps")
    perte = valeurs_valides(lignes, "packet_loss_pct")
    rtt = valeurs_valides(lignes, "latency_avg_ms")
    p95 = valeurs_valides(lignes, "latency_p95_ms")
    dispo = valeurs_valides(lignes, "availability_pct")
    duree = valeurs_valides(lignes, "transfer_duration_s")
    offert = valeurs_valides(lignes, "debit_offert_mbps")
    paquets_envoyes = valeurs_valides(lignes, "packets_sent")
    paquets_recus = valeurs_valides(lignes, "packets_received")

    debit_non_essentiel = valeurs_valides(
        lignes, "debit_non_essentiel_mbps"
    )
    perte_non_essentielle = valeurs_valides(
        lignes, "perte_non_essentielle_pct"
    )
    debit_essentiel = valeurs_valides(
        lignes, "debit_essentiel_mbps"
    )
    perte_essentielle = valeurs_valides(
        lignes, "perte_essentielle_pct"
    )

    runs_ok = sum(1 for l in lignes if l["statut"] == "ok")
    runs_valides = sum(
        1 for l in lignes if l.get("statut_analyse") == "ok"
    )
    runs_degradees = sum(
        1 for l in lignes if l.get("statut_analyse") == "ok_degrade"
    )

    nb_gen = nb_generateurs(lignes)
    offre = moyenne(offert, 3)
    debit_moyen = moyenne(debit, 3)

    ligne = {
        "profil": lignes[0].get("policy_id", ""),
        "runs": len(lignes),
        "runs_ok": runs_ok,
        "runs_valides": runs_valides,
        "runs_degradees": runs_degradees,
        "runs_echec": len(lignes) - runs_ok,
        "taux_reussite_pct": round(100 * runs_ok / len(lignes), 1),
        "taux_valide_pct": round(
            100 * runs_valides / len(lignes), 1
        ),
        "debit_offert_mbps": offre,
        "debit_moyen_mbps": debit_moyen,
        "debit_median_mbps": mediane(debit, 3),
        "debit_min_mbps": arrondi(min(debit), 3) if debit else "",
        "debit_max_mbps": arrondi(max(debit), 3) if debit else "",
        "debit_ecart_type_mbps": ecart_type(debit, 3),
        "taux_utilisation_pct": (
            round(100 * debit_moyen / offre, 1)
            if offre != "" and debit_moyen != "" else ""
        ),
        "perte_moyenne_pct": moyenne(perte, 2),
        "perte_mediane_pct": mediane(perte, 2),
        "perte_min_pct": arrondi(min(perte), 2) if perte else "",
        "perte_max_pct": arrondi(max(perte), 2) if perte else "",
        "perte_ecart_type_pct": ecart_type(perte, 2),
        "rtt_moyen_ms": moyenne(rtt, 0),
        "rtt_median_ms": mediane(rtt, 0),
        "rtt_min_ms": arrondi(min(rtt), 0) if rtt else "",
        "rtt_max_ms": arrondi(max(rtt), 0) if rtt else "",
        "rtt_p95_ms": moyenne(p95, 0),
        "rtt_ecart_type_ms": ecart_type(rtt, 0),
        "dispo_moyenne_pct": moyenne(dispo, 2),
        "paquets_envoyes_total": int(sum(paquets_envoyes)) if paquets_envoyes else "",
        "paquets_recus_total": int(sum(paquets_recus)) if paquets_recus else "",
        "duree_charge_moyenne_s": moyenne(duree, 2),
        "nb_generateurs": nb_gen,
        "debit_par_generateur_mbps": (
            arrondi(offre / nb_gen, 3)
            if offre != "" and nb_gen != "" else ""
        ),
        "debit_non_essentiel_moyen_mbps": moyenne(
            debit_non_essentiel, 3
        ),
        "perte_non_essentielle_moyenne_pct": moyenne(
            perte_non_essentielle, 2
        ),
        "debit_essentiel_moyen_mbps": moyenne(debit_essentiel, 3),
        "perte_essentielle_moyenne_pct": moyenne(perte_essentielle, 2),
    }

    for statut in STATUTS_ECHEC:
        ligne[statut] = echecs.get(statut, 0)

    return ligne


def verdict(delta_debit, delta_perte, taux_reussite):
    """Conclusion lisible d'un ecart avant -> apres."""

    if taux_reussite < 80:
        return "non concluant (runs non valides)"

    if delta_debit in ("", None) or delta_perte in ("", None):
        return "non concluant"

    if delta_debit <= -5 or delta_perte >= 1:
        return "degradation"

    if delta_debit >= 5 and delta_perte <= -1:
        return "gain net"

    return "neutre"


def p_value(avant, apres):
    """Mann-Whitney bilateral : runs avant et apres independants."""

    if len(avant) < 2 or len(apres) < 2:
        return ""

    if len(set(avant) | set(apres)) == 1:
        return 1.0

    try:
        from scipy.stats import mannwhitneyu
    except ImportError:
        return ""

    resultat = mannwhitneyu(avant, apres, alternative="two-sided")

    if math.isnan(resultat.pvalue):
        return ""

    return round(float(resultat.pvalue), 6)


def ecrire_synthese(dataset):
    """CSV comparatif : une ligne par scenario et par phase."""
    lignes = []

    for scenario in ("faible", "moyen", "fort"):
        for phase in ("before", "after"):
            sous = [
                l for l in dataset
                if l["scenario"] == scenario and l["phase"] == phase
            ]

            if not sous:
                continue

            ligne = {"scenario": scenario, "phase": phase}
            ligne.update(synthese_scenario_phase(sous))
            lignes.append(ligne)

    # Ecarts after - before, seulement si les deux phases existent.
    index = {(l["scenario"], l["phase"]): l for l in lignes}

    for ligne in lignes:

        avant = index.get((ligne["scenario"], "before"))
        apres = index.get((ligne["scenario"], "after"))

        if ligne["phase"] != "after" or not avant or not apres:
            continue

        if avant["debit_moyen_mbps"] and apres["debit_moyen_mbps"]:
            ligne["delta_debit_pct"] = round(
                100 * (apres["debit_moyen_mbps"] - avant["debit_moyen_mbps"])
                / avant["debit_moyen_mbps"],
                1
            )

        if avant["perte_moyenne_pct"] != "" and apres["perte_moyenne_pct"] != "":
            ligne["delta_perte_pt"] = round(
                apres["perte_moyenne_pct"] - avant["perte_moyenne_pct"],
                1
            )

        for classe in ("non_essentiel", "essentiel"):
            feminin = {
                "non_essentiel": "non_essentielle",
                "essentiel": "essentielle",
            }[classe]

            avant_debit = avant.get(
                f"debit_{classe}_moyen_mbps", ""
            )
            apres_debit = apres.get(
                f"debit_{classe}_moyen_mbps", ""
            )
            avant_perte = avant.get(
                f"perte_{feminin}_moyenne_pct", ""
            )
            apres_perte = apres.get(
                f"perte_{feminin}_moyenne_pct", ""
            )

            if (
                avant_debit != ""
                and apres_debit != ""
                and avant_debit
            ):
                ligne[f"delta_debit_{classe}_pct"] = round(
                    100 * (apres_debit - avant_debit) / avant_debit,
                    1
                )

            if avant_perte != "" and apres_perte != "":
                ligne[f"delta_perte_{feminin}_pt"] = round(
                    apres_perte - avant_perte,
                    1
                )

        if avant["rtt_p95_ms"] != "" and apres["rtt_p95_ms"] != "":
            ligne["delta_p95_ms"] = int(round(
                apres["rtt_p95_ms"] - avant["rtt_p95_ms"]
            ))

        if (
            avant["taux_utilisation_pct"] != ""
            and apres["taux_utilisation_pct"] != ""
        ):
            ligne["delta_taux_utilisation_pt"] = round(
                apres["taux_utilisation_pct"] - avant["taux_utilisation_pct"],
                1
            )

        avant_runs = [
            l for l in dataset
            if l["scenario"] == ligne["scenario"] and l["phase"] == "before"
        ]
        apres_runs = [
            l for l in dataset
            if l["scenario"] == ligne["scenario"] and l["phase"] == "after"
        ]

        for nom, colonne in (
            ("p_value_debit", "debit_mesure_mbps"),
            ("p_value_perte", "packet_loss_pct"),
            ("p_value_p95", "latency_p95_ms"),
        ):
            ligne[nom] = p_value(
                valeurs_valides(avant_runs, colonne),
                valeurs_valides(apres_runs, colonne),
            )

        ligne["test_statistique"] = "Mann-Whitney U bilateral"

        ligne["verdict"] = verdict(
            ligne.get("delta_debit_pct", ""),
            ligne.get("delta_perte_pt", ""),
            ligne["taux_valide_pct"],
        )

    verifier_schema_sortie(SYNTHESE_CSV, SYNTHESE_COLUMNS)

    with open(SYNTHESE_CSV, "w", newline="", encoding="utf-8-sig") as fichier:

        writer = csv.DictWriter(
            fichier,
            fieldnames=SYNTHESE_COLUMNS,
            delimiter=CSV_SEPARATOR,
            extrasaction="ignore",
        )

        writer.writeheader()
        writer.writerows(lignes)

    ecrire_synthese_html(lignes)
    ecrire_livrable(dataset)


def couleur_ecart(valeur, mieux_si_negatif=False):
    """Vert si le changement va dans le bon sens, rouge sinon."""

    if valeur in ("", None, 0):
        return ""

    bon = valeur < 0 if mieux_si_negatif else valeur > 0

    return "bon" if bon else "mauvais"


def cellule(valeur, decimales=None, suffixe="", signe=False):
    """Cellule numerique alignee a droite."""

    if valeur in ("", None):
        return "<td class='num'>&mdash;</td>"

    if decimales is None:
        return "<td class='num'>%s%s</td>" % (valeur, suffixe)

    gabarit = ("+." if signe else ".") + str(decimales) + "f"

    return "<td class='num'>%s%s</td>" % (
        format(valeur, gabarit),
        suffixe,
    )


CLASSES_VERDICT = {
    "gain net": "bon",
    "neutre": "",
    "degradation": "mauvais",
    "non concluant (echecs)": "attention",
    "non concluant (runs non valides)": "attention",
    "non concluant": "attention",
}


def ecrire_synthese_html(lignes):
    """Version coloree et detaillee de la synthese."""

    noms = {
        "faible": "FAIBLE",
        "moyen": "MOYEN",
        "fort": "FORT",
    }

    entetes = [
        "Scénario",
        "Phase",
        "Profil QoS",
        "Runs",
        "OK",
        "Valides",
        "Dépr.",
        "Réussite",
        "Échecs",
        "Débit offert",
        "Débit moyen",
        "Médiane",
        "Min / max",
        "Écart-type",
        "Utilisation",
        "Perte moyenne",
        "Perte médiane",
        "Perte min / max",
        "RTT moyen",
        "RTT médian",
        "RTT P95",
        "Disponibilité",
        "Δ débit",
        "Δ perte",
        "Δ P95",
        "p débit",
        "p perte",
        "p P95",
        "Verdict",
    ]

    corps = []

    for l in lignes:

        echecs = sum(l.get(statut, 0) for statut in STATUTS_ECHEC)
        classe = "incomplet" if echecs or l.get("runs_degradees") else ""

        corps.append("".join([
            "<tr class='%s'>" % classe,
            "<td class='scenario'>%s</td>"
            % noms.get(l["scenario"], l["scenario"]),
            "<td>%s</td>" % l["phase"],
            "<td>%s</td>" % l["profil"],
            cellule(l["runs"]),
            cellule(l["runs_ok"]),
            cellule(l.get("runs_valides")),
            cellule(l.get("runs_degradees")),
            cellule(l["taux_reussite_pct"], 1, " %"),
            "<td class='%s'>%d</td>" % (
                "mauvais" if echecs else "bon", echecs
            ),
            cellule(l["debit_offert_mbps"], 3, " Mbps"),
            cellule(l["debit_moyen_mbps"], 3, " Mbps"),
            cellule(l["debit_median_mbps"], 3, " Mbps"),
            "<td class='num'>%s / %s</td>" % (
                format(l["debit_min_mbps"], ".3f")
                if l["debit_min_mbps"] != "" else "&mdash;",
                format(l["debit_max_mbps"], ".3f")
                if l["debit_max_mbps"] != "" else "&mdash;",
            ),
            cellule(l["debit_ecart_type_mbps"], 3, " Mbps"),
            cellule(l["taux_utilisation_pct"], 1, " %"),
            cellule(l["perte_moyenne_pct"], 2, " %"),
            cellule(l["perte_mediane_pct"], 2, " %"),
            "<td class='num'>%s / %s</td>" % (
                format(l["perte_min_pct"], ".2f") + " %"
                if l["perte_min_pct"] != "" else "&mdash;",
                format(l["perte_max_pct"], ".2f") + " %"
                if l["perte_max_pct"] != "" else "&mdash;",
            ),
            cellule(l["rtt_moyen_ms"], 0, " ms"),
            cellule(l["rtt_median_ms"], 0, " ms"),
            cellule(l["rtt_p95_ms"], 0, " ms"),
            cellule(l["dispo_moyenne_pct"], 2, " %"),
            "<td class='%s'>%s</td>" % (
                couleur_ecart(l.get("delta_debit_pct", "")),
                "%+.1f %%" % l["delta_debit_pct"]
                if l.get("delta_debit_pct", "") != "" else "&mdash;",
            ),
            "<td class='%s'>%s</td>" % (
                couleur_ecart(
                    l.get("delta_perte_pt", ""), mieux_si_negatif=True
                ),
                "%+.1f pt" % l["delta_perte_pt"]
                if l.get("delta_perte_pt", "") != "" else "&mdash;",
            ),
            "<td class='%s'>%s</td>" % (
                couleur_ecart(
                    l.get("delta_p95_ms", ""), mieux_si_negatif=True
                ),
                "%+.0f ms" % l["delta_p95_ms"]
                if l.get("delta_p95_ms", "") != "" else "&mdash;",
            ),
            cellule(l.get("p_value_debit", ""), 4),
            cellule(l.get("p_value_perte", ""), 4),
            cellule(l.get("p_value_p95", ""), 4),
            "<td class='%s'>%s</td>" % (
                CLASSES_VERDICT.get(l.get("verdict", ""), ""),
                l.get("verdict") or "&mdash;",
            ),
            "</tr>",
        ]))

    html = """<!doctype html>
<html lang="fr">
<meta charset="utf-8">
<title>Synthèse QoS avant / après</title>
<style>
  body { font-family: Segoe UI, Arial, sans-serif; margin: 24px; color: #1b1b1b; }
  h1 { font-size: 20px; margin-bottom: 4px; }
  p.note { color: #555; font-size: 12px; margin-top: 0; max-width: 900px; }
  div.zone { overflow-x: auto; }
  table { border-collapse: collapse; font-size: 12px; white-space: nowrap; }
  th { background: #1f3d6b; color: #fff; padding: 8px 10px; text-align: left; }
  td { border-bottom: 1px solid #dfe3e8; padding: 6px 10px; }
  td.num { text-align: right; font-variant-numeric: tabular-nums; }
  td.scenario { font-weight: 600; }
  tr.incomplet { background: #fff8e6; }
  td.bon { background: #e3f4e6; color: #1c6b2a; font-weight: 600; text-align: right; }
  td.mauvais { background: #fdeaea; color: #a12622; font-weight: 600; text-align: right; }
  td.attention { background: #fff1d6; color: #8a5a00; font-weight: 600; }
  tr:hover td { filter: brightness(0.97); }
</style>
<h1>Synthèse QoS — avant / après</h1>
<p class="note">
  Moyennes, médianes et dispersions calculées sur les runs au <strong>statut analytique ok</strong> uniquement
  (une ligne du détail = une expérience). Les échecs sont comptés à part.
  Delta = après − avant. Vert = amélioration, rouge = dégradation. Un écart nul reste sans couleur.
  RTT P95 = moyenne des P95 par run. Le verdict repose sur le débit, la perte et la réussite des runs.
</p>
<div class="zone">
<table>
<thead><tr>%s</tr></thead>
<tbody>
%s
</tbody>
</table>
</div>
</html>
""" % (
        "".join("<th>%s</th>" % e for e in entetes),
        "\n".join(corps),
    )

    with open(SYNTHESE_HTML, "w", encoding="utf-8") as fichier:
        fichier.write(html)


def ecrire_livrable(dataset):
    """Dossier pret a transmettre : 3 CSV numerotes, HTML et mode d'emploi."""

    # livrable/ est une sauvegarde historique : ecriture interdite.
    if not CAMPAGNE:
        raise RuntimeError(
            "Ecriture dans livrable/ refusee : definis QOS_CAMPAGNE "
            "pour ecrire dans livrables/<campagne>."
        )

    LIVRABLE_DIR.mkdir(parents=True, exist_ok=True)

    noms = {
        "before": "01_AVANT_sans_qos.csv",
        "after": "02_APRES_avec_qos.csv",
    }

    for phase, nom in noms.items():
        shutil.copyfile(
            DATASET_CSV_PAR_PHASE[phase],
            LIVRABLE_DIR / nom,
        )

    shutil.copyfile(SYNTHESE_CSV, LIVRABLE_DIR / "03_COMPARATIF.csv")
    shutil.copyfile(SYNTHESE_HTML, LIVRABLE_DIR / "03_COMPARATIF.html")

    resume = []

    for phase, nom in noms.items():
        sous = [l for l in dataset if l["phase"] == phase]
        valides = sum(
            1 for l in sous if l.get("statut_analyse") == "ok"
        )
        degradees = sum(
            1 for l in sous if l.get("statut_analyse") == "ok_degrade"
        )
        resume.append(
            "| `%s` | %d | %d | %d | %d |"
            % (nom, len(sous), valides, degradees, len(sous) - valides - degradees)
        )

    scenarios = []

    for scenario in ("faible", "moyen", "fort"):
        apres = [
            l for l in dataset
            if l["scenario"] == scenario and l["phase"] == "after"
        ]

        if not apres:
            continue

        s = synthese_scenario_phase(apres)
        scenarios.append(
            "| %s | %s | %s | %s |"
            % (
                scenario,
                s["debit_offert_mbps"],
                s["nb_generateurs"],
                s["profil"],
            )
        )

    texte = f"""# Livrable — expériences QoS

Campagne : même topologie et mêmes paramètres avant/après, seule la
politique QoS change.

## Ce que contient ce dossier

| Fichier | Lignes | Valides | Dépr. | Échecs |
|---------|--------|---------|-------|--------|
{chr(10).join(resume)}
| `03_COMPARATIF.csv` | 6 | — | — | — |
| `03_COMPARATIF.html` | 6 | — | — | — |

`03_COMPARATIF.csv` et `03_COMPARATIF.html` contiennent les mêmes chiffres :
le HTML est la version colorée (double-clic → navigateur).

## Ordre de lecture

1. `01_AVANT_sans_qos.csv` — référence, aucune politique QoS.
2. `02_APRES_avec_qos.csv` — même topologie, politique QoS active.
3. `03_COMPARATIF.csv` — moyennes, dispersions, écarts et verdict par scénario.

## Les trois scénarios

| Scénario | Débit offert (Mbps) | Générateurs | Politique après |
|----------|---------------------|-------------|-----------------|
{chr(10).join(scenarios)}

## Colonnes des fichiers de détail (`01`, `02`)

Une ligne = une expérience (une répétition).

| Colonne | Signification |
|---------|---------------|
| `run_id` | identifiant unique de l'expérience |
| `timestamp` | date et heure de la mesure |
| `scenario` | faible / moyen / fort |
| `phase` | before (sans QoS) / after (avec QoS) |
| `repetition` | numéro de répétition dans le scénario |
| `active_clients` | nombre de générateurs de charge |
| `debit_offert_mbps` | débit total injecté |
| `debit_mesure_mbps` | débit réellement reçu par le serveur |
| `latency_avg_ms` | latence moyenne des sondes (RTT) |
| `latency_min_ms` | latence minimale |
| `latency_max_ms` | latence maximale |
| `latency_p95_ms` | 95e percentile de la latence |
| `packet_loss_pct` | perte de sondes, en % |
| `availability_pct` | disponibilité du service, en % |
| `packets_sent` | paquets de charge envoyés |
| `packets_received` | paquets de charge reçus |
| `bytes_transferred` | octets reçus |
| `transfer_duration_s` | durée de la fenêtre de mesure utilisée pour le débit |
| `fenetre_mesure_s` | premier → dernier paquet de charge reçu |
| `duree_controle_s` | START → STOP, conservé pour diagnostic seulement |
| `duree_totale_s` | durée réelle du run, START → fin de collecte |
| `packets_sent_estimes` | 1 si le compteur d'envoi a été reconstruit |
| `debit_non_essentiel_mbps` | débit de la classe non essentielle |
| `debit_essentiel_mbps` | débit de tout ce qui n'est pas NONESSENTIAL |
| `classes_qos` | classes présentes parmi les générateurs (ex. `CRITICAL,NONESSENTIAL`) |
| `nb_<classe>` | nombre de générateurs de la classe |
| `debit_<classe>_mbps` | débit reçu des générateurs de la classe |
| `perte_<classe>_pct` | perte de charge de la classe, vide si compteurs estimés |
| `source_ip` | PC sonde |
| `destination_ip` | serveur (192.168.99.11) |
| `policy_id` | politique QoS active |
| `generators` | liste des générateurs |
| `statut` | résultat du handshake (`ok` ou code d'échec) |
| `detail` | message d'erreur éventuel |
| `statut_analyse` | `ok`, `ok_degrade` ou `echec_operationnel` |
| `categorie` | `valide`, `reseau` ou `operationnel` |
| `motif_qualite` | raison du classement (perte, fenêtre, etc.) |

## Valeurs de `statut`

Le `statut` ne décrit que le handshake START/STOP/stats. Un handshake
réussi ne prouve pas une mesure réseau valide : `statut_analyse` et
`categorie` portent le jugement expérimental.

| Statut | Sens |
|--------|------|
| `ok` | handshake complet |
| `echec_generateurs` | un générateur ne s'est pas enregistré |
| `echec_begin_ack` | le serveur n'a pas confirmé le démarrage |
| `echec_stop_ack` | le serveur n'a pas confirmé l'arrêt |
| `echec_stats` | statistiques serveur non reçues |
| `echec_interruption` | collecte interrompue (Ctrl+C) |
| `echec_autre` | autre erreur, voir `detail` |

`statut_analyse = ok_degrade` signale des données non fiables : fenêtre de
mesure absente ou < 5 s, ou compteurs d'envoi estimés. Ces runs restent
dans le CSV mais sont exclus des moyennes et des tests. Une perte élevée
n'est pas un défaut de données : le run reste `ok`, avec
`categorie = reseau` et la perte dans `motif_qualite`.

Un run **sans charge** (`debit_offert_mbps = 0`, aucun générateur) est
valide : sa validité porte sur les sondes, pas sur un débit de charge.

Quand le rapport final d'un générateur manque, `packets_sent` n'est qu'un
minorant et `packets_sent_estimes = 1` : la perte de charge est alors
laissée vide (indéterminée), jamais calculée sur ce minorant.

## Colonnes du comparatif (`03`)

`runs` / `runs_ok` / `runs_valides` / `runs_degradees` / `runs_echec` /
`taux_reussite_pct` / `taux_valide_pct` : volume, handshake et validité.
`echec_*` : détail des échecs opérationnels par type.
`debit_*` / `perte_*` / `rtt_*` : moyenne, médiane, min, max et écart-type
sur les runs valides (`statut_analyse = ok`).
`debit_non_essentiel_*` / `debit_essentiel_*` : séparation binaire
historique, NONESSENTIAL contre le reste.

Classes QoS (ACL de SW-L3-COEUR, 2026-12-03), par /24 de l'IP du
générateur : VOICE = VLAN70, CRITICAL = VLAN30/40/50, NONESSENTIAL =
VLAN20, ADMIN = VLAN10, DEFAULT = VLAN60 et toute IP hors classes.
La classe est celle du générateur (`source_ip` de
`raw_load_by_source.csv`), jamais celle du serveur : les réponses ne sont
pas des lignes de charge.
`taux_utilisation_pct` : débit mesuré / débit offert.
`delta_*` : écart après − avant.
`p_value_debit`, `p_value_perte`, `p_value_p95` : p-value du test de
Mann-Whitney U bilatéral entre les runs valides avant et après, pour le
débit, la perte et le P95. Les échantillons sont indépendants (répétitions
différentes), d'où ce test non paramétrique.
`test_statistique` : nom du test utilisé.
`verdict` : gain net, neutre, dégradation ou non concluant.

Seuils du verdict : gain si débit ≥ +5 % et perte ≤ −1 pt ; dégradation si
débit ≤ −5 % ou perte ≥ +1 pt ; non concluant si moins de 80 % de runs
valides.

Lecture des p-values : plus la valeur est petite, moins l'écart observé est
compatible avec l'absence d'effet de la QoS. Sous 0.05, l'écart est
considéré comme statistiquement significatif. Les p-values ne sont
calculées que sur les runs valides, et les petits échantillons donnent des
tests peu puissants.

## Régénération

```cmd
set QOS_CAMPAGNE=campagne_2026_12_03
python preparer_dataset.py
```

`QOS_CAMPAGNE` est obligatoire : les sorties vont dans
`campagnes/<campagne>/` et `livrables/<campagne>/`. Les dossiers
historiques `data/` et `livrable/` ne sont jamais modifiés.
"""

    with open(LIVRABLE_DIR / "LISEZMOI.md", "w", encoding="utf-8") as fichier:
        fichier.write(texte)


def main():
    print("--- PREPARATION DU DATASET QoS ---")

    # Sans campagne, les sorties iraient dans data/ et livrable/,
    # qui contiennent les resultats historiques a preserver.
    if not CAMPAGNE:
        print(
            "ERREUR : definis QOS_CAMPAGNE "
            "(ex: set QOS_CAMPAGNE=campagne_2026_12_03)."
        )
        print(
            "data/ et livrable/ sont laisses intacts."
        )
        return

    groupes_sondes = lire_sondes()
    stats_charge = lire_stats_charge()
    tentatives = lire_tentatives()

    if not groupes_sondes and not tentatives:
        print("Aucune experience trouvee.")
        return

    dataset = []
    vus = set()

    # 1. Une ligne par run journalise (succes comme echec)
    for tentative in tentatives:

        run_id = tentative["run_id"]

        if run_id in vus:
            continue

        vus.add(run_id)

        sondes = groupes_sondes.get(run_id)

        if sondes:
            ligne = preparer_ligne(run_id, sondes, stats_charge)
        else:
            ligne = ligne_echec(tentative)

        ligne["statut"] = tentative.get("statut") or "ok"
        ligne["detail"] = tentative.get("detail", "")
        ligne["duree_totale_s"] = tentative.get("duree_totale_s", "")

        # Le journal est la source de verite pour la liste des generateurs.
        # Le fallback sur la sonde ne doit pas faire passer un run sans
        # charge pour un run avec generateur.
        if "generators" in tentative:
            ligne["generators"] = tentative.get("generators") or ""

        (
            ligne["statut_analyse"],
            ligne["categorie"],
            ligne["motif_qualite"],
        ) = analyser_validite(ligne)

        dataset.append(ligne)

    # 2. Runs presents dans les sondes mais pas dans le journal (anciennes donnees)
    for run_id, sondes in groupes_sondes.items():

        if run_id in vus:
            continue

        ligne = preparer_ligne(run_id, sondes, stats_charge)
        ligne["statut"] = "ok"
        ligne["detail"] = ""

        (
            ligne["statut_analyse"],
            ligne["categorie"],
            ligne["motif_qualite"],
        ) = analyser_validite(ligne)

        dataset.append(ligne)

    ecrire_dataset(dataset)
    ecrire_synthese(dataset)

    echecs = sum(1 for ligne in dataset if ligne["statut"] != "ok")

    print("\nPreparation terminee.")
    print("Nombre d'experiences :", len(dataset))
    print("Dont echecs :", echecs)

    for phase, chemin in DATASET_CSV_PAR_PHASE.items():

        lignes_phase = [
            ligne for ligne in dataset
            if ligne["phase"] == phase
        ]

        print(
            f"  {phase:6} : {len(lignes_phase)} experiences"
            f" ({sum(1 for l in lignes_phase if l['statut'] != 'ok')} echecs)"
            f" -> {chemin}"
        )


if __name__ == "__main__":
    main()