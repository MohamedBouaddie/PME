"""
Extraction explicite des 10 derniers runs valides par scénario et par phase.

Génère deux fichiers CSV distincts :
- before.csv : 10 derniers runs valides (statut_analyse=ok) par scénario, phase=before
- after.csv  : 10 derniers runs valides (statut_analyse=ok) par scénario, phase=after

Utilisation explicite uniquement :
    python codes/generer_extractions.py --sources data --sortie extractions

Ne modifie aucun fichier existant, ne lance aucune collecte.
"""

import argparse
import csv
import math
import statistics
import sys
from pathlib import Path
from collections import defaultdict, Counter

# Configuration QoS (copiée de config.py pour éviter import circulaire)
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


# Seuils identiques à preparer_dataset.py
FENETRE_MESURE_MIN_S = 5.0
SEUIL_PERTE_NOTABLE_PCT = 5.0

STATUTS_ECHEC = [
    "echec_stop_ack",
    "echec_begin_ack",
    "echec_generateurs",
    "echec_stats",
    "echec_interruption",
    "echec_autre",
]


def nombre(valeur):
    if valeur is None or valeur == "":
        return None
    try:
        return float(valeur)
    except (ValueError, TypeError):
        return None


def entier(valeur):
    r = nombre(valeur)
    return 0 if r is None else int(r)


def entier_ou_vide(valeur):
    if valeur is None or valeur == "":
        return ""
    return entier(valeur)


def percentile95(valeurs):
    if not valeurs:
        return ""
    valeurs_triees = sorted(valeurs)
    n = len(valeurs_triees)
    pos = 0.95 * (n - 1)
    idx_inf = int(math.floor(pos))
    idx_sup = int(math.ceil(pos))
    if idx_inf == idx_sup:
        return valeurs_triees[idx_inf]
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


def analyser_validite(ligne):
    """Reproduit la logique de preparer_dataset.analyser_validite."""
    statut = ligne.get("statut") or "ok"

    if statut != "ok":
        return "echec_operationnel"

    envoye = entier(ligne.get("packets_sent"))
    offert = nombre(ligne.get("debit_offert_mbps"))
    sans_charge = offert == 0 and not (ligne.get("generators") or "").strip()

    if sans_charge:
        if nombre(ligne.get("availability_pct")) is None:
            return "echec_operationnel"
        perte_sonde = nombre(ligne.get("packet_loss_pct"))
        if perte_sonde is not None and perte_sonde >= SEUIL_PERTE_NOTABLE_PCT:
            return "ok"
        return "ok"

    if envoye <= 0:
        return "echec_operationnel"

    defauts = []
    fenetre = nombre(ligne.get("fenetre_mesure_s"))
    # Tolérance pour données historiques : si fenetre absente mais duree_controle ou
    # transfer_duration presente, on ne considere pas comme defaut bloquant.
    if fenetre is None:
        duree_controle = nombre(ligne.get("duree_controle_s"))
        transfer_duree = nombre(ligne.get("transfer_duration_s"))
        if duree_controle is None and transfer_duree is None:
            defauts.append("fenetre de mesure absente")
    elif fenetre < FENETRE_MESURE_MIN_S:
        defauts.append(f"fenetre trop courte ({fenetre:.1f} s)")

    if entier(ligne.get("packets_sent_estimes")):
        defauts.append("compteurs d'envoi estimes")

    if defauts:
        return "ok_degrade"

    return "ok"


def lire_dataset(chemin):
    """Lit un CSV dataset et retourne la liste des lignes."""
    if not chemin.exists():
        return []
    with open(chemin, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        return list(reader)


def lire_raw_runs(chemin):
    """Lit un raw_runs.csv et convertit en format dataset."""
    if not chemin.exists():
        return []
    with open(chemin, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        lignes = []
        for row in reader:
            # Convertir raw_runs vers format dataset
            ligne = {
                "run_id": row.get("run_id", ""),
                "timestamp": row.get("timestamp", ""),
                "scenario": row.get("scenario", ""),
                "phase": row.get("phase", ""),
                "repetition": row.get("repetition", ""),
                "active_clients": row.get("active_clients", ""),
                "debit_offert_mbps": row.get("debit_offert_mbps", ""),
                "policy_id": row.get("policy_id", ""),
                "generators": row.get("generators", ""),
                "duree_totale_s": row.get("duree_totale_s", ""),
                "statut": row.get("statut", ""),
                "detail": row.get("detail", ""),
            }
            lignes.append(ligne)
        return lignes


def lire_source_complet(dossier):
    """
    Lit toutes les données d'une source (dossier data/ ou campagne/).
    Essaie d'abord les resultats_*.csv, sinon fusionne raw_*.csv.
    """
    base = Path(dossier)
    lignes = []
    run_ids_vus = set()

    # 1. Essayer resultats_before.csv / resultats_after.csv (format dataset complet)
    for phase in ("before", "after"):
        chemin = base / f"resultats_{phase}.csv"
        if chemin.exists():
            for ligne in lire_dataset(chemin):
                rid = ligne.get("run_id", "")
                if rid and rid not in run_ids_vus:
                    run_ids_vus.add(rid)
                    lignes.append(ligne)

    # 2. Fallback : fusionner raw_runs + raw_probes + raw_load_by_source
    #    pour les campagnes qui n'ont pas encore été traitées par preparer_dataset
    if not (base / "resultats_before.csv").exists() and not (base / "resultats_after.csv").exists():
        lignes_raw = fusionner_raw_fichiers(base, run_ids_vus)
        lignes.extend(lignes_raw)

    return lignes


def fusionner_raw_fichiers(base, run_ids_vus):
    """
    Fusionne raw_runs.csv, raw_probes.csv, raw_load_by_source.csv
    pour reconstruire des lignes au format dataset.
    """
    raw_runs_path = base / "raw_runs.csv"
    raw_probes_path = base / "raw_probes.csv"
    raw_load_path = base / "raw_load_by_source.csv"

    if not raw_runs_path.exists():
        return []

    # Lire raw_runs
    runs = {}
    with open(raw_runs_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            rid = row.get("run_id", "")
            if rid:
                runs[rid] = row

    # Lire raw_probes - grouper par run_id
    sondes_par_run = defaultdict(list)
    if raw_probes_path.exists():
        with open(raw_probes_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                rid = row.get("run_id", "")
                if rid:
                    sondes_par_run[rid].append(row)

    # Lire raw_load_by_source - grouper par run_id
    load_par_run = defaultdict(list)
    if raw_load_path.exists():
        with open(raw_load_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f, delimiter=";")
            for row in reader:
                rid = row.get("run_id", "")
                if rid:
                    load_par_run[rid].append(row)

    # Reconstituer les lignes dataset
    lignes = []
    for rid, run in runs.items():
        if rid in run_ids_vus:
            continue
        run_ids_vus.add(rid)

        sondes = sondes_par_run.get(rid, [])
        loads = load_par_run.get(rid, [])

        # Construire la ligne comme le ferait preparer_ligne
        ligne = construire_ligne_depuis_raw(rid, run, sondes, loads)
        if ligne:
            lignes.append(ligne)

    return lignes


def construire_ligne_depuis_raw(run_id, run, sondes, loads):
    """
    Reconstruit une ligne de dataset à partir des fichiers raw.
    Inspiré de preparer_ligne() de preparer_dataset.py.
    """
    if not sondes:
        # Pas de sonde : ligne d'échec
        return {
            "run_id": run_id,
            "timestamp": run.get("timestamp", ""),
            "scenario": run.get("scenario", ""),
            "phase": run.get("phase", ""),
            "repetition": run.get("repetition", ""),
            "active_clients": run.get("active_clients", ""),
            "debit_offert_mbps": run.get("debit_offert_mbps", ""),
            "policy_id": run.get("policy_id", ""),
            "generators": run.get("generators", ""),
            "duree_totale_s": run.get("duree_totale_s", ""),
            "statut": run.get("statut", ""),
            "detail": run.get("detail", ""),
        }

    premiere = sondes[0]

    total_sondes = len(sondes)
    sondes_recues = [s for s in sondes if s.get("probe_status") == "echo"]
    sondes_perdues = [s for s in sondes if s.get("probe_status") != "echo"]

    latences = [nombre(s.get("rtt_ms")) for s in sondes_recues]
    latences = [v for v in latences if v is not None]

    if total_sondes > 0:
        availability = (len(sondes_recues) / total_sondes) * 100
        packet_loss = (len(sondes_perdues) / total_sondes) * 100
    else:
        availability = ""
        packet_loss = ""

    # Agréger loads
    sources = loads

    duree_controle = None
    fenetre_mesure = None
    packets_sent_estimes = 0

    debit_non_essentiel = ""
    perte_non_essentielle = ""
    debit_essentiel = ""
    perte_essentielle = ""
    nb_non_essentiels = 0
    nb_essentiels = 0

    classes_qos_run = ""
    valeurs_classes = {}

    for classe in ("VOICE", "CRITICAL", "NONESSENTIAL", "ADMIN", "DEFAULT"):
        nom = classe.lower()
        valeurs_classes["nb_" + nom] = ""
        valeurs_classes["debit_" + nom + "_mbps"] = ""
        valeurs_classes["perte_" + nom + "_pct"] = ""

    if sources:
        packets_sent = sum(entier(s.get("packets_sent", 0)) for s in sources)
        packets_received = sum(entier(s.get("packets_received", 0)) for s in sources)
        bytes_received = sum(entier(s.get("bytes_received", 0)) for s in sources)

        durees = [nombre(s.get("duration_s", 0)) for s in sources if nombre(s.get("duration_s", 0)) is not None]
        duree_controle = max(durees) if durees else None

        fenetres = [nombre(s.get("fenetre_mesure_s")) for s in sources if nombre(s.get("fenetre_mesure_s")) is not None]
        fenetres = [f for f in fenetres if f > 0]

        if fenetres:
            fenetre_mesure = max(fenetres)
        else:
            debuts = [nombre(s.get("first_packet_at")) for s in sources if nombre(s.get("first_packet_at")) is not None]
            fins = [nombre(s.get("last_packet_at")) for s in sources if nombre(s.get("last_packet_at")) is not None]
            if debuts and fins and max(fins) > min(debuts):
                fenetre_mesure = max(fins) - min(debuts)

        duration = fenetre_mesure if (fenetre_mesure and fenetre_mesure > 0) else duree_controle

        packets_sent_estimes = sum(entier(s.get("packets_sent_estimated", 0)) for s in sources)

        # Séparation par classe ACL
        from config import CLASSES_QOS_PAR_RESEAU, CLASSE_QOS_DEFAUT

        def normaliser_ip(v):
            return v

        def classe_qos(ip):
            ip = str(ip or "")
            for prefixe, classe in CLASSES_QOS_PAR_RESEAU.items():
                if ip.startswith(prefixe):
                    return classe
            return CLASSE_QOS_DEFAUT

        totaux = {
            classe: {"nb": 0, "octets": 0, "paquets": 0, "recus": 0, "estime": False}
            for classe in ("VOICE", "CRITICAL", "NONESSENTIAL", "ADMIN", "DEFAULT")
        }

        for s in sources:
            source_ip = normaliser_ip(s.get("source_ip", ""))
            envoye = entier(s.get("packets_sent", 0))
            recu = entier(s.get("packets_received", 0))
            octets = entier(s.get("bytes_received", 0))
            estime = bool(entier(s.get("packets_sent_estimated", 0)))

            classe = classe_qos(source_ip)
            total = totaux[classe]
            total["nb"] += 1
            total["octets"] += octets
            total["paquets"] += envoye
            total["recus"] += recu
            total["estime"] = total["estime"] or estime

            if classe == "NONESSENTIAL":
                nb_non_essentiels += 1
            else:
                nb_essentiels += 1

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

        classes_qos_run = ",".join(c for c in ("VOICE", "CRITICAL", "NONESSENTIAL", "ADMIN", "DEFAULT") if totaux[c]["nb"] > 0)

        debit_non_essentiel = (
            valeurs_classes["debit_nonessential_mbps"]
        )
        debit_essentiel = (
            valeurs_classes["debit_critical_mbps"]
        )
        perte_non_essentielle = (
            valeurs_classes["perte_nonessential_pct"]
        )
        perte_essentielle = (
            valeurs_classes["perte_critical_pct"]
        )

        generators = ",".join(sorted(s.get("source_ip", "") for s in sources if s.get("source_ip")))
    else:
        # Fallback sur première sonde
        packets_sent = entier_ou_vide(premiere.get("load_packets_sent"))
        packets_received = entier_ou_vide(premiere.get("load_packets_received"))
        bytes_received = entier_ou_vide(premiere.get("load_bytes_received"))
        duration = nombre(premiere.get("load_duration_s"))
        duree_controle = duration
        fenetre_mesure = duration
        generators = premiere.get("source_ip", "")

    # Débit applicatif
    if bytes_received is not None and duration is not None and duration > 0:
        debit_mesure = (bytes_received * 8) / (duration * 1_000_000)
    else:
        debit_mesure = ""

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
        "packets_received": packets_received if packets_received is not None else "",
        "bytes_transferred": bytes_received if bytes_received is not None else "",
        "transfer_duration_s": duration if duration is not None else "",
        "fenetre_mesure_s": fenetre_mesure if fenetre_mesure is not None else "",
        "duree_controle_s": duree_controle if duree_controle is not None else "",
        "duree_totale_s": run.get("duree_totale_s", ""),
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
        "statut": run.get("statut", "ok"),
        "detail": run.get("detail", ""),
    }

    # Calculer statut_analyse
    ligne["statut_analyse"] = analyser_validite(ligne)
    ligne["categorie"] = "valide" if ligne["statut_analyse"] == "ok" else ("reseau" if ligne["statut_analyse"] == "ok_degrade" else "operationnel")
    ligne["motif_qualite"] = ""

    return ligne


def ecrire_csv(chemin, lignes, colonnes):
    """Écrit un CSV avec les colonnes données."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=colonnes, delimiter=";", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(lignes)


def extraire_derniers_valides(lignes, phase, nb_max=10):
    """
    Retourne les nb_max derniers runs valides pour chaque scénario de la phase donnée.

    Tri par timestamp décroissant (plus récent d'abord), puis par repetition décroissante.
    Ne garde que les lignes avec statut_analyse == "ok" (calculé à la volée).
    Exclut les scénarios "calibration" (runs à 1 générateur).
    """
    # Filtrer phase + valide (calcul à la volée car colonne absente des anciens CSV)
    valides = []
    for l in lignes:
        if l.get("phase") != phase:
            continue
        if l.get("scenario") == "calibration":
            continue  # Exclure les runs de calibration (1 seul générateur)
        if analyser_validite(l) == "ok":
            valides.append(l)

    # Grouper par scénario
    par_scenario = defaultdict(list)
    for l in valides:
        scenario = l.get("scenario", "").strip()
        if scenario in ("faible", "moyen", "fort"):
            par_scenario[scenario].append(l)

    # Pour chaque scénario : trier par timestamp desc, repetition desc, prendre les nb_max premiers
    resultat = []
    for scenario in ("faible", "moyen", "fort"):
        runs = par_scenario.get(scenario, [])
        runs_tries = sorted(
            runs,
            key=lambda x: (
                x.get("timestamp", ""),
                int(x.get("repetition", 0) or 0)
            ),
            reverse=True
        )
        resultat.extend(runs_tries[:nb_max])

    return resultat


def main():
    parser = argparse.ArgumentParser(
        description="Génère before.csv et after.csv (10 derniers runs valides par scénario)"
    )
    parser.add_argument(
        "--sources",
        nargs="+",
        required=True,
        help="Liste des dossiers sources (ex: data campagnes/calib_2026_12_04_B). "
             "Chaque dossier doit contenir resultats_*.csv ou raw_*.csv"
    )
    parser.add_argument(
        "--sortie",
        default=".",
        help="Dossier de sortie pour before.csv et after.csv (défaut: répertoire courant)"
    )
    parser.add_argument(
        "--nb",
        type=int,
        default=10,
        help="Nombre max de runs par scénario (défaut: 10)"
    )
    parser.add_argument(
        "--phase",
        choices=("before", "after", "both"),
        default="both",
        help="Phase à extraire (défaut: both)"
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Écraser les fichiers de sortie s'ils existent"
    )

    args = parser.parse_args()
    if args.nb <= 0:
        parser.error("--nb doit être strictement positif")

    base = Path(__file__).resolve().parent.parent

    # Lire et fusionner toutes les sources
    toutes_lignes = []
    run_ids_vus = set()

    for src in args.sources:
        src_path = base / src
        print(f"Source : {src} -> {src_path}")
        if not src_path.exists():
            print(f"  AVERTISSEMENT : dossier introuvable, ignoré")
            continue

        lignes_src = lire_source_complet(src_path)
        print(f"  {len(lignes_src)} runs lus")

        # Déduplication par run_id
        for ligne in lignes_src:
            rid = ligne.get("run_id", "")
            if rid and rid not in run_ids_vus:
                run_ids_vus.add(rid)
                toutes_lignes.append(ligne)
            elif rid:
                print(f"  Run dupliqué ignoré : {rid}")

    if not toutes_lignes:
        print("Aucune donnée à extraire.")
        return 1

    # Colonnes : union de toutes les colonnes rencontrées
    colonnes = set()
    for l in toutes_lignes:
        colonnes.update(l.keys())
    colonnes = sorted(colonnes)

    # Extraction (sélection de phase optionnelle)
    before_runs = extraire_derniers_valides(toutes_lignes, "before", args.nb) if args.phase in ("before", "both") else []
    after_runs = extraire_derniers_valides(toutes_lignes, "after", args.nb) if args.phase in ("after", "both") else []

    demandes = {"before": before_runs, "after": after_runs}
    phases = demandes if args.phase == "both" else (args.phase,)
    manquantes = [phase for phase in phases if not demandes[phase]]
    if manquantes:
        print("Aucun run valide pour : " + ", ".join(manquantes))
        return 1

    # Fichiers de sortie
    sortie_dir = Path(args.sortie).resolve()
    before_dst = sortie_dir / "before.csv"
    after_dst = sortie_dir / "after.csv"

    # Vérifier existence des seuls fichiers à écrire
    cibles = []
    if args.phase in ("before", "both"):
        cibles.append(before_dst)
    if args.phase in ("after", "both"):
        cibles.append(after_dst)
    for dst in cibles:
        if dst.exists() and not args.force:
            print(f"ERREUR : {dst} existe déjà. Utilisez --force pour écraser.")
            return 1

    # Écrire
    if args.phase in ("before", "both"):
        if before_runs:
            ecrire_csv(before_dst, before_runs, colonnes)
            print(f"  before.csv : {len(before_runs)} lignes -> {before_dst}")
        else:
            print("  before.csv : aucun run valide")

    if args.phase in ("after", "both"):
        if after_runs:
            ecrire_csv(after_dst, after_runs, colonnes)
            print(f"  after.csv  : {len(after_runs)} lignes -> {after_dst}")
        else:
            print("  after.csv  : aucun run valide")

    # Résumé par scénario
    for phase, runs in [("before", before_runs), ("after", after_runs)]:
        par_scenario = defaultdict(int)
        for r in runs:
            par_scenario[r.get("scenario", "")] += 1
        if par_scenario:
            print(f"  {phase} : " + ", ".join(f"{s}={n}" for s, n in sorted(par_scenario.items())))

    # Vérifier fichiers historiques intacts
    print("\nVérification fichiers historiques :")
    for src in args.sources:
        src_path = base / src
        for f in ["resultats_before.csv", "resultats_after.csv", "raw_runs.csv", "raw_probes.csv", "raw_load_by_source.csv"]:
            fpath = src_path / f
            if fpath.exists():
                stat = fpath.stat()
                print(f"  {fpath} : {stat.st_size} octets, mtime={stat.st_mtime:.0f}")

    print("Terminé.")
    return 0


if __name__ == "__main__":
    sys.exit(main())