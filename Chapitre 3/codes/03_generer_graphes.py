import sys
from pathlib import Path

# Résolution automatique des chemins (fonctionne depuis la racine ou codes/)
BASE_DIR = Path(__file__).resolve().parent.parent
CODES_DIR = BASE_DIR / "codes"
DATA_DIR = BASE_DIR / "donnees"
MODEL_DIR = BASE_DIR / "modele"
RES_DIR = BASE_DIR / "resultats"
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
from sklearn.metrics import mean_absolute_error, r2_score

# Import nécessaire pour désérialiser le Pipeline contenant NetworkFeatureEngineer
from features import NetworkFeatureEngineer  # noqa: F401


# 1. Chargement des données et du modèle entraîné
train_df = pd.read_csv(DATA_DIR / "train_ML.csv")
val_df = pd.read_csv(DATA_DIR / "validation_ML.csv")
test_df = pd.read_csv(DATA_DIR / "test_ML.csv")

model = joblib.load(MODEL_DIR / "modele_final.pkl")
model_name = type(model.named_steps["reg"]).__name__

X_test = test_df.drop(columns=["cible"])
y_test = test_df["cible"]
y_pred = model.predict(X_test)

test_mae = mean_absolute_error(y_test, y_pred)
steady_mask = (y_test - X_test["debit_echo_mbps"]).abs() <= 2.0
steady_mae = mean_absolute_error(y_test[steady_mask], y_pred[steady_mask])
steady_r2 = r2_score(y_test[steady_mask], y_pred[steady_mask])

# Graphique 1 : Distribution de la variable cible
plt.figure(figsize=(8, 4.5))
sns.histplot(train_df["cible"], color="steelblue", label=f"Train (n={len(train_df)})", alpha=0.55, bins=12)
sns.histplot(val_df["cible"], color="seagreen", label=f"Validation (n={len(val_df)})", alpha=0.65, bins=12)
sns.histplot(y_test, color="darkorange", label=f"Test (n={len(y_test)})", alpha=0.65, bins=12)
plt.xlabel("Débit Echo cible à t+1 (Mbps)")
plt.ylabel("Fréquence")
plt.title("Distribution de la variable cible (Train / Validation / Test)")
plt.legend()
plt.grid(True, linestyle=":", alpha=0.5)
plt.tight_layout()
plt.savefig(RES_DIR / "distribution_cible.png", dpi=300)
plt.close()

# Graphique 2 : Prédictions vs Valeurs réelles (Régression)
fig, ax = plt.subplots(figsize=(6.5, 5.5))
ax.scatter(
    y_test[steady_mask], y_pred[steady_mask],
    color="steelblue", s=65, alpha=0.85, edgecolors="k",
    label=f"Régime stable (MAE={steady_mae:.2f}, R²={steady_r2:.2f})"
)
if (~steady_mask).any():
    ax.scatter(
        y_test[~steady_mask], y_pred[~steady_mask],
        color="crimson", marker="X", s=95, edgecolors="k",
        label="Variations supérieures à 2 Mbps"
    )

lims = [min(y_test.min(), y_pred.min()) - 0.1, max(y_test.max(), y_pred.max()) + 0.1]
ax.plot(lims, lims, "k--", lw=1.8, label="Prédiction parfaite (y = x)")
ax.set_xlabel("Valeurs réelles (Mbps)")
ax.set_ylabel("Prédictions (Mbps)")
ax.set_title(f"Prédictions vs Réel — {model_name} (MAE Global={test_mae:.2f})")
ax.legend(loc="upper left", fontsize=8.5)
ax.grid(True, linestyle=":", alpha=0.5)
plt.tight_layout()
plt.savefig(RES_DIR / "predictions_vs_reel.png", dpi=300)
plt.close()

# Graphique 3 : Suivi temporel et résidus sur Test
residuals = y_test.values - y_pred
fig, axes = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
axes[0].plot(y_test.values, "o-", color="black", label="Réel (Test)")
axes[0].plot(y_pred, "s--", color="steelblue", label=f"Prédit ({model_name})")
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

# Graphique 4 : Importance des variables (25 features après NetworkFeatureEngineer)
reg = model.named_steps["reg"]
feat_names = model.named_steps["fe"].get_feature_names_out()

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
    plt.title(f"Top 12 Variables Importantes ({model_name})")
    plt.xlabel(xlabel_txt)
    plt.grid(True, axis="x", linestyle=":", alpha=0.5)
    plt.tight_layout()
    plt.savefig(RES_DIR / "importance_variables.png", dpi=300)
    plt.close()

print("Graphiques régénérés avec succès dans resultats/.")
