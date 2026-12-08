import csv
import math

from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent
DATASET_CSV_PAR_PHASE = {
    phase: DATA_DIR / f"resultats_{phase}.csv" for phase in ("before", "after")
}


def lire_resultats():
    lignes = []

    for chemin in DATASET_CSV_PAR_PHASE.values():
        with open(chemin, "r", encoding="utf-8-sig") as f:
            lignes.extend(csv.DictReader(f, delimiter=";"))

    return lignes


def nombre(valeur):
    try:
        resultat = float(valeur)
        return resultat if math.isfinite(resultat) else None
    except (TypeError, ValueError):
        return None


def texte(valeur, motif="{:.4f}"):
    resultat = nombre(valeur)
    return "-" if resultat is None else motif.format(resultat)


r = lire_resultats()

print("=" * 150)
print(
    "{:<10} | {:<8} | {:<6} | {:>3} | {:>7} | {:>6} | {:>7} | {:>7} | {:<22} | {}".format(
        "Run ID", "Scenario", "Phase", "Rep",
        "Debit", "Perte%", "RTT moy", "RTT P95", "Statut", "Generateurs"))
print("=" * 150)

for x in r:
    print(
        "{:<10} | {:<8} | {:<6} | {:>3} | {:>7} | {:>6} | {:>7} | {:>7} | {:<22} | {}".format(
            x["run_id"][:8], x["scenario"], x["phase"], x["repetition"],
            texte(x["debit_mesure_mbps"]),
            texte(x["packet_loss_pct"], "{:.1f}"),
            texte(x["latency_avg_ms"], "{:.0f}"),
            texte(x["latency_p95_ms"], "{:.0f}"),
            x.get("statut", ""), x["generators"]))

print("=" * 150)
print("Total :", len(r), "runs")

print("\n=== RESUME PAR SCENARIO / PHASE ===")

for scenario in ["faible", "moyen", "fort"]:
    for phase in ["before", "after"]:
        subset = [
            x for x in r
            if x["scenario"] == scenario and x["phase"] == phase
        ]

        if not subset:
            continue

        ok = [x for x in subset if x.get("statut_analyse", x.get("statut")) == "ok"]

        debits = [
            nombre(x["debit_mesure_mbps"])
            for x in ok
            if nombre(x["debit_mesure_mbps"]) is not None
        ]

        pertes = [
            nombre(x["packet_loss_pct"])
            for x in ok
            if nombre(x["packet_loss_pct"]) is not None
        ]

        debit = sum(debits) / len(debits) if debits else None
        perte = sum(pertes) / len(pertes) if pertes else None

        print(
            "{:8} {:6} | {:2} runs | ok: {:2} | echecs: {:2}"
            " | debit moy: {} Mbps | perte moy: {}%".format(
                scenario, phase, len(subset), len(ok),
                len(subset) - len(ok), texte(debit), texte(perte, "{:.2f}")))
