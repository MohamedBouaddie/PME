"""Génère les tableaux de bord PNG à partir des fichiers du chapitre."""
from pathlib import Path
import csv
import subprocess
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parent
HIST = ROOT / "Tests_comparatifs_v1"
FINAL = ROOT / "tests_comparatifs_Vf/tests_comparatifs_Vf"
ENGINE = ROOT / "Quality_of_Service/Task_3&4_PME/task_4_unzipped"
OUTPUT = ROOT / "dashboards"
SCENARIOS = ["Faible", "Moyen", "Fort"]
COLORS = ["#24518C", "#BC4D22"]
plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": "#142940",
                     "axes.labelcolor": "#142940", "axes.edgecolor": "#DCE6EE"})


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, delimiter=";"))


def bars(ax, rows, key, title, digits):
    x = np.arange(3)
    for i, phase in enumerate(("before", "after")):
        values = [float(rows[s.lower(), phase][key]) for s in SCENARIOS]
        bars = ax.bar(x + (i - 0.5) * 0.35, values, 0.34, color=COLORS[i])
        ax.bar_label(bars, labels=[f"{v:.{digits}f}".replace(".", ",") for v in values],
                     padding=3, fontsize=9, color="#142940")
    ax.set_xticks(x, SCENARIOS)
    ax.set_title(title, loc="left", fontweight="bold", fontsize=11, pad=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25)
    ax.set_axisbelow(True)
    ax.set_ylim(0, max(ax.get_ylim()[1] * 1.24, 0.01))


def dashboard(folder, title, subtitle, metrics, note, name):
    rows = {(r["scenario"], r["phase"]): r
            for r in read(folder / "data/synthese_before_after.csv")}
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), facecolor="#F5F8FC")
    fig.subplots_adjust(left=.085, right=.955, bottom=.12, top=.77, hspace=.65, wspace=.28)
    fig.text(.085, .93, title, fontsize=23, fontweight="bold")
    fig.text(.085, .883, subtitle, fontsize=11)
    from matplotlib.patches import Patch
    fig.legend([Patch(color=c) for c in COLORS], ["Avant · sans QoS", "Après · avec QoS"],
               loc="upper left", bbox_to_anchor=(.075,.863), ncol=2, frameon=False)
    for ax, metric in zip(axes.flat, metrics):
        bars(ax, rows, *metric)
    fig.text(.085, .047, note, fontsize=9, linespacing=1.35)
    fig.savefig(OUTPUT / name, dpi=175)
    plt.close(fig)


def engine_dashboard():
    report = subprocess.check_output([sys.executable, str(ENGINE / "main.py"), "--all"], text=True)
    data = read_engine_report(report)
    fig, ax = plt.subplots(figsize=(12, 5.4), facecolor="#F5F8FC")
    ax.axis("off")
    fig.text(.085, .90, "Moteur de décision QoS", fontsize=23, fontweight="bold")
    fig.text(.085, .84, "Sept prédictions d’exemple et profils sélectionnés", fontsize=11)
    table = ax.table(cellText=data, colLabels=["Ligne", "Condition", "Confiance", "Profil choisi"],
                     cellLoc="left", colLoc="left", colWidths=[.09,.30,.15,.31],
                     bbox=[0,.03,1,.84])
    table.auto_set_font_size(False)
    table.set_fontsize(11)
    for (row, _), cell in table.get_celld().items():
        cell.set_edgecolor("#E1E9F1")
        cell.set_facecolor("#163654" if row == 0 else ("white" if row % 2 else "#EAF0F8"))
        cell.get_text().set_color("white" if row == 0 else "#142940")
    fig.text(.085,.044,"Source : sample_predictions.csv. Simulation de sélection, sans application de commandes Cisco.",fontsize=9)
    fig.savefig(OUTPUT / "moteur_decisions.png", dpi=175)
    plt.close(fig)


def read_engine_report(report):
    with (ENGINE / "sample_predictions.csv").open(newline="", encoding="utf-8") as stream:
        predictions = list(csv.DictReader(stream))
    decisions = [line.split()[3] for line in report.splitlines()[2:] if line.strip()]
    return [[i, p["predicted_condition"], p["confidence"], label]
            for i, (p, label) in enumerate(zip(predictions, decisions, strict=True), 1)]


def main():
    OUTPUT.mkdir(exist_ok=True)
    metrics = [
        ("debit_moyen_mbps", "Débit reçu moyen (Mbps)", 3),
        ("perte_moyenne_pct", "Perte moyenne (%)", 2),
        ("rtt_p95_ms", "Moyenne des P95 par run (ms)", 0),
        ("runs_ok", "Runs réussis dans la synthèse", 0),
    ]
    dashboard(HIST, "QoS · Campagne historique V1", "Campagne des 1–2 décembre 2026",
              metrics, "Fort après : 4 runs réussis sur 28. Les moyennes portent sur les runs admissibles.\n"
              "Source : synthèse V1. Le verdict historique repose sur le débit, la perte et la réussite.",
              "campagne_historique_v1.png")
    dashboard(FINAL, "QoS · Campagne finale", "4 décembre 2026 · 10 runs valides par scénario et par phase",
              [*metrics[:3], ("dispo_moyenne_pct", "Disponibilité moyenne (%)", 2)],
              "Source : synthèse Vf. Scénario fort : le générateur DEFAULT passe de .101 à .102.\n"
              "Les 60 runs sélectionnés ne représentent pas toutes les tentatives de la campagne.",
              "campagne_finale_vf.png")
    dashboard(FINAL, "QoS · Résultats par classe", "Campagne finale · mêmes scénarios et échantillons que la synthèse Vf",
              [("debit_essentiel_moyen_mbps","Essentiel · débit reçu (Mbps)",3),
               ("perte_essentielle_moyenne_pct","Essentiel · perte (%)",2),
               ("debit_non_essentiel_moyen_mbps","Non essentiel · débit reçu (Mbps)",3),
               ("perte_non_essentielle_moyenne_pct","Non essentiel · perte (%)",2)],
              "Source : colonnes par classe de la synthèse Vf. Le groupe essentiel inclut DEFAULT dans le calcul fourni.",
              "campagne_finale_classes.png")
    engine_dashboard()


if __name__ == "__main__":
    main()
