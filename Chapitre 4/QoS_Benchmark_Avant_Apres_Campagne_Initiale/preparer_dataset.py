"""
Preparation du dataset QoS.

Entree :
    data/raw_probes.csv        (sondes : RTT, perte)
    data/raw_load_by_source.csv (charge : debit, paquet par generateur)

Sortie :
    data/resultats_before.csv
    data/resultats_after.csv
    data/synthese_before_after.csv (moyennes par scenario et par phase)

Une ligne du dataset final correspond a une experience.
"""

import csv
import math
import shutil
import statistics

from collections import Counter, defaultdict

from config import (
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
    ALIASES_IP,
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

        colonnes_manquantes = [
            colonne
            for colonne in RAW_COLUMNS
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
        # Durée = max des durées individuelles (goulot)
        durees = [
            nombre(s.get("duration_s", 0))
            for s in sources
            if nombre(s.get("duration_s", 0)) is not None
        ]
        duration = max(durees) if durees else None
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
        "source_ip": source_ip,
        "destination_ip": destination_ip,
        "policy_id": premiere.get("policy_id", ""),
        "generators": generators,
    }

    return ligne


def normaliser_ip(valeur):
    """Ramene les IP DHCP variables a l'IP canonique du generateur."""

    for ancienne, nouvelle in ALIASES_IP.items():
        valeur = valeur.replace(ancienne, nouvelle)

    return valeur


def normaliser_ligne(ligne):
    """Alias d'IP appliques aux colonnes qui contiennent des adresses."""

    ligne = dict(ligne)

    for colonne in ("source_ip", "generators"):
        ligne[colonne] = normaliser_ip(ligne.get(colonne, ""))

    return ligne


def ecrire_dataset(lignes):
    """Ecrit un CSV par phase, en remplacant les anciens fichiers."""

    creer_dossiers()

    for phase, chemin in DATASET_CSV_PAR_PHASE.items():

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
    """Statistiques detaillees d'un couple scenario x phase (runs ok)."""

    echecs = Counter(l["statut"] for l in lignes if l["statut"] != "ok")

    debit = valeurs_ok(lignes, "debit_mesure_mbps")
    perte = valeurs_ok(lignes, "packet_loss_pct")
    rtt = valeurs_ok(lignes, "latency_avg_ms")
    p95 = valeurs_ok(lignes, "latency_p95_ms")
    dispo = valeurs_ok(lignes, "availability_pct")
    duree = valeurs_ok(lignes, "transfer_duration_s")
    offert = valeurs_ok(lignes, "debit_offert_mbps")
    paquets_envoyes = valeurs_ok(lignes, "packets_sent")
    paquets_recus = valeurs_ok(lignes, "packets_received")

    runs_ok = sum(1 for l in lignes if l["statut"] == "ok")
    nb_gen = nb_generateurs(lignes)
    offre = moyenne(offert, 3)
    debit_moyen = moyenne(debit, 3)

    ligne = {
        "profil": lignes[0].get("policy_id", ""),
        "runs": len(lignes),
        "runs_ok": runs_ok,
        "runs_echec": len(lignes) - runs_ok,
        "taux_reussite_pct": round(100 * runs_ok / len(lignes), 1),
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
    }

    for statut in STATUTS_ECHEC:
        ligne[statut] = echecs.get(statut, 0)

    return ligne


def verdict(delta_debit, delta_perte, taux_reussite):
    """Conclusion lisible d'un ecart avant -> apres."""

    if taux_reussite < 80:
        return "non concluant (echecs)"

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
                valeurs_ok(avant_runs, colonne),
                valeurs_ok(apres_runs, colonne),
            )

        ligne["test_statistique"] = "Mann-Whitney U bilateral"

        ligne["verdict"] = verdict(
            ligne.get("delta_debit_pct", ""),
            ligne.get("delta_perte_pt", ""),
            ligne["taux_reussite_pct"],
        )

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
        classe = "incomplet" if echecs else ""

        corps.append("".join([
            "<tr class='%s'>" % classe,
            "<td class='scenario'>%s</td>"
            % noms.get(l["scenario"], l["scenario"]),
            "<td>%s</td>" % l["phase"],
            "<td>%s</td>" % l["profil"],
            cellule(l["runs"]),
            cellule(l["runs_ok"]),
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
  Moyennes, médianes et dispersions calculées sur les runs <strong>ok</strong> uniquement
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
        ok = sum(1 for l in sous if l["statut"] == "ok")
        resume.append(
            "| `%s` | %d | %d | %d |"
            % (nom, len(sous), ok, len(sous) - ok)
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

| Fichier | Lignes | Runs ok | Échecs |
|---------|--------|---------|--------|
{chr(10).join(resume)}
| `03_COMPARATIF.csv` | 6 | — | — |
| `03_COMPARATIF.html` | 6 | — | — |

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
| `transfer_duration_s` | durée réelle de la charge |
| `source_ip` | PC sonde |
| `destination_ip` | serveur (192.168.99.11) |
| `policy_id` | politique QoS active |
| `generators` | liste des générateurs |
| `statut` | `ok` ou code d'échec (voir ci-dessous) |
| `detail` | message d'erreur éventuel |

## Valeurs de `statut`

| Statut | Sens |
|--------|------|
| `ok` | mesure complète et exploitable |
| `echec_generateurs` | un générateur ne s'est pas enregistré |
| `echec_begin_ack` | le serveur n'a pas confirmé le démarrage |
| `echec_stop_ack` | le serveur n'a pas confirmé l'arrêt |
| `echec_stats` | statistiques serveur non reçues |
| `echec_interruption` | collecte interrompue (Ctrl+C) |
| `echec_autre` | autre erreur, voir `detail` |

Les lignes en échec n'ont pas de débit ni de latence : elles sont
conservées pour la traçabilité, mais exclues des moyennes.

## Colonnes du comparatif (`03`)

`runs` / `runs_ok` / `runs_echec` / `taux_reussite_pct` : volume et
fiabilité de l'échantillon.
`echec_*` : détail des échecs par type.
`debit_*` / `perte_*` / `rtt_*` : moyenne, médiane, min, max et écart-type
sur les runs ok.
`taux_utilisation_pct` : débit mesuré / débit offert.
`delta_*` : écart après − avant.
`p_value_debit`, `p_value_perte`, `p_value_p95` : p-value du test de
Mann-Whitney U bilatéral entre les runs avant et après, pour le débit, la
perte et le P95. Les échantillons sont indépendants (répétitions
différentes), d'où ce test non paramétrique.
`test_statistique` : nom du test utilisé.
`verdict` : gain net, neutre, dégradation ou non concluant.

Seuils du verdict : gain si débit ≥ +5 % et perte ≤ −1 pt ; dégradation si
débit ≤ −5 % ou perte ≥ +1 pt ; non concluant si moins de 80 % de runs ok.

Lecture des p-values : plus la valeur est petite, moins l'écart observé est
compatible avec l'absence d'effet de la QoS. Sous 0.05, l'écart est
considéré comme statistiquement significatif. Les p-values ne sont
calculées que sur les runs `ok`, et les petits échantillons (FORT after :
4 runs) donnent des tests peu puissants.

## Régénération

```cmd
python preparer_dataset.py
```

Le dossier `livrable/` est réécrit à chaque exécution.
"""

    with open(LIVRABLE_DIR / "LISEZMOI.md", "w", encoding="utf-8") as fichier:
        fichier.write(texte)


def main():
    print("--- PREPARATION DU DATASET QoS ---")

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

        dataset.append(ligne)

    # 2. Runs presents dans les sondes mais pas dans le journal (anciennes donnees)
    for run_id, sondes in groupes_sondes.items():

        if run_id in vus:
            continue

        ligne = preparer_ligne(run_id, sondes, stats_charge)
        ligne["statut"] = "ok"
        ligne["detail"] = ""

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