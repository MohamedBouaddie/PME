import sys
from pathlib import Path

# Résolution automatique des chemins (fonctionne depuis la racine ou codes/)
BASE_DIR = Path(__file__).resolve().parent.parent
CODES_DIR = BASE_DIR / "codes"
DATA_DIR = BASE_DIR / "donnees"
MODEL_DIR = BASE_DIR / "modele"
RES_DIR = BASE_DIR / "resultats"
MODEL_DIR.mkdir(exist_ok=True)
RES_DIR.mkdir(exist_ok=True)

if str(CODES_DIR) not in sys.path:
    sys.path.insert(0, str(CODES_DIR))

import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import (
    RandomForestRegressor,
    ExtraTreesRegressor,
    GradientBoostingRegressor,
)
from sklearn.linear_model import HuberRegressor, Ridge
from sklearn.model_selection import TimeSeriesSplit, cross_val_score
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from features import NetworkFeatureEngineer


# 1. Chargement des données
train = pd.read_csv(DATA_DIR / "train_ML.csv")
validation = pd.read_csv(DATA_DIR / "validation_ML.csv")
test = pd.read_csv(DATA_DIR / "test_ML.csv")

X_train, y_train = train.drop(columns=["cible"]), train["cible"]
X_val, y_val = validation.drop(columns=["cible"]), validation["cible"]
X_test, y_test = test.drop(columns=["cible"]), test["cible"]

logs = []
def log(msg=""):
    print(msg)
    logs.append(str(msg))

log("=== 1. DIMENSIONS DES JEUX DE DONNEES ===")
log(f"Train : {X_train.shape} | Validation : {X_val.shape} | Test : {X_test.shape}\n")


# 2. Comparaison de modèles robustes aux valeurs aberrantes
candidates = {
    "ExtraTrees_L1": Pipeline([
        ("fe", NetworkFeatureEngineer()),
        ("reg", ExtraTreesRegressor(
            n_estimators=300,
            criterion="absolute_error",
            max_depth=6,
            min_samples_leaf=2,
            max_features=0.8,
            random_state=42,
        )),
    ]),
    "RandomForest_L1": Pipeline([
        ("fe", NetworkFeatureEngineer()),
        ("reg", RandomForestRegressor(
            n_estimators=300,
            criterion="absolute_error",
            max_depth=6,
            min_samples_leaf=2,
            max_features=0.7,
            random_state=42,
        )),
    ]),
    "GradientBoosting_Huber": Pipeline([
        ("fe", NetworkFeatureEngineer()),
        ("reg", GradientBoostingRegressor(
            n_estimators=150,
            loss="huber",
            alpha=0.85,
            learning_rate=0.05,
            max_depth=3,
            min_samples_leaf=3,
            subsample=0.8,
            random_state=42,
        )),
    ]),
    "Huber_Linear": Pipeline([
        ("fe", NetworkFeatureEngineer()),
        ("scaler", StandardScaler()),
        ("reg", HuberRegressor(alpha=1.0, max_iter=1000)),
    ]),
}

# Validation chronologique sous réserve de l’ordre des CSV
for alpha in [0.1, 1.0, 10.0, 100.0]:
    candidates[f"Ridge_alpha_{alpha:g}"] = Pipeline([
        ("fe", NetworkFeatureEngineer()),
        ("scaler", StandardScaler()),
        ("reg", Ridge(alpha=alpha)),
    ])
for alpha in [0.01, 0.1, 10.0]:
    candidates[f"Huber_alpha_{alpha:g}"] = Pipeline([
        ("fe", NetworkFeatureEngineer()),
        ("scaler", StandardScaler()),
        ("reg", HuberRegressor(alpha=alpha, max_iter=5000)),
    ])

# Deux lignes de garde réduisent le chevauchement des retards aux frontières.
# La chronologie entre runs reste à vérifier avec les identifiants source.
cv = TimeSeriesSplit(n_splits=5, gap=2)
comparaison = []
best_name = None
best_val_mae = float("inf")
best_val_rmse = float("inf")

log("=== 2. SELECTION DU MODELE (TIMESERIES CV 5-FOLDS + VALIDATION) ===")
for name, pipe in candidates.items():
    cv_scores = -cross_val_score(pipe, X_train, y_train, cv=cv, scoring="neg_mean_absolute_error", error_score="raise")
    cv_mae = cv_scores.mean()
    pipe.fit(X_train, y_train)
    pred_val = pipe.predict(X_val)
    val_mae = mean_absolute_error(y_val, pred_val)
    val_rmse = np.sqrt(mean_squared_error(y_val, pred_val))
    log(f"- {name:24s} | TS-CV MAE: {cv_mae:.4f} | Val MAE: {val_mae:.4f} | Val RMSE: {val_rmse:.4f}")

    comparaison.append({"modele": name, "cv_mae": cv_mae, "cv_ecart_type": cv_scores.std(), "validation_mae": val_mae, "validation_rmse": val_rmse})

    if val_mae < best_val_mae:
        best_val_mae = val_mae
        best_val_rmse = val_rmse
        best_name = name


pd.DataFrame(comparaison).to_csv(RES_DIR / "comparaison_modeles.csv", index=False)

# 3. Ré-entraînement du meilleur modèle sur Train + Validation
X_train_full = pd.concat([X_train, X_val], axis=0).reset_index(drop=True)
y_train_full = pd.concat([y_train, y_val], axis=0).reset_index(drop=True)
n_train_full = len(X_train_full)

final_model = candidates[best_name]
final_model.fit(X_train_full, y_train_full)


# 4. Évaluation finale sur Test (non vu)
y_pred_test = final_model.predict(X_test)
test_mae = mean_absolute_error(y_test, y_pred_test)
test_rmse = np.sqrt(mean_squared_error(y_test, y_pred_test))
test_r2 = r2_score(y_test, y_pred_test)

# Métrique hors sauts brusques de régime (|cible - debit_echo_t| <= 2.0 Mbps)
steady_mask = (y_test - X_test["debit_echo_mbps"]).abs() <= 2.0
steady_mae = mean_absolute_error(y_test[steady_mask], y_pred_test[steady_mask])
steady_rmse = np.sqrt(mean_squared_error(y_test[steady_mask], y_pred_test[steady_mask]))
steady_r2 = r2_score(y_test[steady_mask], y_pred_test[steady_mask])

log("\n=== 3. RESULTATS FINAUX SUR TEST ===")
log(f"Modele retenu               : {best_name}")
log(f"Train + Validation          : {n_train_full} observations ({len(X_train)} + {len(X_val)})")
log(f"Test Global (n={len(y_test)})         : MAE = {test_mae:.4f} | RMSE = {test_rmse:.4f} | R2 = {test_r2:.4f}")
log(f"Regime Stable (n={steady_mask.sum()}/{len(y_test)})    : MAE = {steady_mae:.4f} | RMSE = {steady_rmse:.4f} | R2 = {steady_r2:.4f}")


baseline = X_test["debit_echo_mbps"].to_numpy()
baseline_mae = mean_absolute_error(y_test, baseline)
log(f"Référence persistance Test : MAE = {baseline_mae:.4f} | RMSE = {np.sqrt(mean_squared_error(y_test, baseline)):.4f} | R2 = {r2_score(y_test, baseline):.4f}")
pd.DataFrame({"reel_mbps": y_test, "prediction_mbps": y_pred_test, "persistance_mbps": baseline, "residu_mbps": y_test.to_numpy()-y_pred_test, "stable_diagnostic": steady_mask}).to_csv(RES_DIR / "predictions_test.csv", index=False)
import json
(RES_DIR / "metriques.json").write_text(json.dumps({"modele": best_name, "validation_mae": best_val_mae, "validation_rmse": best_val_rmse, "test_mae": test_mae, "test_rmse": test_rmse, "test_r2": test_r2, "stable_mae": steady_mae, "stable_rmse": steady_rmse, "stable_r2": steady_r2, "stable_n": int(steady_mask.sum()), "persistance_mae": baseline_mae}, indent=2), encoding="utf-8")

# 5. Sauvegarde du modèle et des rapports texte (fichiers non exécutables : sans numéro)
model_path = MODEL_DIR / "modele_final.pkl"
joblib.dump(final_model, model_path)

with open(RES_DIR / "resultats_generaux.txt", "w", encoding="utf-8") as f:
    f.write(f"MODELE RETENU : {best_name}\n\n")
    f.write("AMELIORATIONS APPLIQUEES :\n")
    f.write("- Ingenierie de variables reseau securisee (efficacite, deltas, moyenne glissante, debit/flux)\n")
    f.write("- Validation croisee temporelle (TimeSeriesSplit) avec gap=2, sous hypothese d’ordre temporel fourni\n")
    f.write("- Fonction de perte robuste aux outliers (L1 / Huber)\n")
    f.write(f"- Re-entrainement final sur Train + Validation ({n_train_full} observations)\n\n")
    f.write("RESULTATS SUR VALIDATION :\n")
    f.write(f"MAE = {best_val_mae:.4f}\n")
    f.write(f"RMSE = {best_val_rmse:.4f}\n\n")
    f.write("RESULTATS SUR TEST (GLOBAL) :\n")
    f.write(f"MAE = {test_mae:.4f}\n")
    f.write(f"RMSE = {test_rmse:.4f}\n")
    f.write(f"R2 = {test_r2:.4f}\n\n")
    f.write(f"RESULTATS SUR TEST (REGIME STABLE - {steady_mask.sum()}/{len(y_test)} points) :\n")
    f.write(f"MAE = {steady_mae:.4f}\n")
    f.write(f"RMSE = {steady_rmse:.4f}\n")
    f.write(f"R2 = {steady_r2:.4f}\n\n")
    f.write("MODELE SAUVEGARDE :\n")
    f.write("modele/modele_final.pkl\n")

with open(RES_DIR / "resultats_execution.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(logs) + "\n")


# 6. Génération des 4 graphiques de résultats (fichiers images non exécutables : sans numéro)
# Graphique 1 : Distribution de la variable cible (Train vs Validation vs Test)
plt.figure(figsize=(8, 4.5))
sns.histplot(y_train, color="steelblue", label=f"Train (n={len(y_train)})", alpha=0.55, bins=12)
sns.histplot(y_val, color="seagreen", label=f"Validation (n={len(y_val)})", alpha=0.65, bins=12)
sns.histplot(y_test, color="darkorange", label=f"Test (n={len(y_test)})", alpha=0.65, bins=12)
plt.xlabel("Débit Echo cible à t+1 (Mbps)")
plt.ylabel("Fréquence")
plt.title("Distribution de la variable cible (Train / Validation / Test)")
plt.legend()
plt.grid(True, linestyle=":", alpha=0.5)
plt.tight_layout()
plt.savefig(RES_DIR / "distribution_cible.png", dpi=300)
plt.close()

# Graphique 2 : Prédictions vs Valeurs réelles
fig, ax = plt.subplots(figsize=(6.5, 5.5))
ax.scatter(
    y_test[steady_mask], y_pred_test[steady_mask],
    color="steelblue", s=65, alpha=0.85, edgecolors="k",
    label=f"Régime stable (MAE={steady_mae:.2f}, R²={steady_r2:.2f})"
)
if (~steady_mask).any():
    ax.scatter(
        y_test[~steady_mask], y_pred_test[~steady_mask],
        color="crimson", marker="X", s=95, edgecolors="k",
        label="Variations supérieures à 2 Mbps"
    )

lims = [min(y_test.min(), y_pred_test.min()) - 0.1, max(y_test.max(), y_pred_test.max()) + 0.1]
ax.plot(lims, lims, "k--", lw=1.8, label="Prédiction parfaite (y = x)")
ax.set_xlabel("Valeurs réelles (Mbps)")
ax.set_ylabel("Prédictions (Mbps)")
ax.set_title(f"Prédictions vs Réel — {best_name} (MAE Global={test_mae:.2f})")
ax.legend(loc="upper left", fontsize=8.5)
ax.grid(True, linestyle=":", alpha=0.5)
plt.tight_layout()
plt.savefig(RES_DIR / "predictions_vs_reel.png", dpi=300)
plt.close()

# Graphique 3 : Suivi temporel et résidus sur le jeu de Test
residuals = y_test.values - y_pred_test
fig, axes = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
axes[0].plot(y_test.values, "o-", color="black", label="Réel (Test)")
axes[0].plot(y_pred_test, "s--", color="steelblue", label=f"Prédit ({best_name})")
axes[0].set_ylabel("Débit Echo (Mbps)")
axes[0].set_title("Suivi temporel des prédictions et erreurs résiduelles (Test)")
axes[0].legend(loc="best")
axes[0].grid(True, linestyle=":", alpha=0.5)

colors_res = ["crimson" if not s else "teal" for s in steady_mask]
axes[1].bar(range(len(residuals)), residuals, color=colors_res, edgecolor="k", alpha=0.85)
axes[1].axhline(0, color="black", lw=1.2)
axes[1].set_xlabel("Index de fenêtre temporelle (Test)")
axes[1].set_ylabel("Résidu (Réel - Prédit)")
axes[1].grid(True, linestyle=":", alpha=0.5)
plt.tight_layout()
plt.savefig(RES_DIR / "analyse_residus.png", dpi=300)
plt.close()

# Graphique 4 : Importance des variables (compatible arbres ET modèles linéaires)
reg = final_model.named_steps["reg"]
feat_names = final_model.named_steps["fe"].get_feature_names_out()

if hasattr(reg, "feature_importances_"):
    imp = pd.Series(reg.feature_importances_, index=feat_names).sort_values().tail(12)
    xlabel_txt = "Importance relative (arbres)"
elif hasattr(reg, "coef_"):
    imp = pd.Series(np.abs(reg.coef_), index=feat_names).sort_values().tail(12)
    xlabel_txt = "Importance absolue des coefficients standardisés (|coef|)"
else:
    imp = None

if imp is not None:
    plt.figure(figsize=(8.5, 5.2))
    imp.plot(kind="barh", color="teal", edgecolor="k")
    plt.title(f"Top 12 Variables Importantes ({best_name})")
    plt.xlabel(xlabel_txt)
    plt.grid(True, axis="x", linestyle=":", alpha=0.5)
    plt.tight_layout()
    plt.savefig(RES_DIR / "importance_variables.png", dpi=300)
    plt.close()

log("\nGraphes et rapports générés dans resultats/.")
