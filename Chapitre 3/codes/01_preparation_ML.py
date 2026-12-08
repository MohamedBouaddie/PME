from pathlib import Path
import pandas as pd

# Résolution automatique des chemins (fonctionne depuis la racine ou codes/)
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "donnees"
DATA_DIR.mkdir(exist_ok=True)

raw_path = DATA_DIR / "dataset_ia_clean.csv"
if not raw_path.exists():
    raise FileNotFoundError(
        f"Fichier source introuvable : {raw_path}. "
        "Note : les fichiers déjà découpés (train_ML.csv, validation_ML.csv, test_ML.csv) "
        "sont déjà disponibles dans donnees/."
    )

donnees = pd.read_csv(raw_path)

# 1. Définir la variable cible y (débit Echo de la fenêtre t+1)
y = donnees["cible_debit_echo_t_plus_1_mbps"]

# 2. Exclure les colonnes non prédictives / identifiants
colonnes_a_exclure = [
    "run_id",
    "fenetre",
    "partition",
    "cible_debit_echo_t_plus_1_mbps",
]

# 3. Définir X
X = donnees.drop(columns=colonnes_a_exclure)

print("\nDIMENSIONS DE X :", X.shape)
print("DIMENSIONS DE y :", y.shape)
print("\nVARIABLES UTILISEES DANS X :")
print(X.columns.tolist())

# 4. Séparer les données selon la partition prédéfinie
entrainement = donnees[donnees["partition"] == "entrainement"]
validation = donnees[donnees["partition"] == "validation"]
test = donnees[donnees["partition"] == "test"]

X_train = entrainement.drop(columns=colonnes_a_exclure)
y_train = entrainement["cible_debit_echo_t_plus_1_mbps"]

X_val = validation.drop(columns=colonnes_a_exclure)
y_val = validation["cible_debit_echo_t_plus_1_mbps"]

X_test = test.drop(columns=colonnes_a_exclure)
y_test = test["cible_debit_echo_t_plus_1_mbps"]

# 5. Vérifications d'intégrité
print("\n--- VERIFICATION DES DONNEES ---")
print("Entrainement :", X_train.shape, y_train.shape)
print("Validation   :", X_val.shape, y_val.shape)
print("Test         :", X_test.shape, y_test.shape)

assert X_train.columns.equals(X_val.columns) and X_train.columns.equals(X_test.columns), (
    "Incohérence des colonnes entre les partitions !"
)
assert (
    X_train.isnull().sum().sum() == 0
    and X_val.isnull().sum().sum() == 0
    and X_test.isnull().sum().sum() == 0
), "Valeurs manquantes détectées dans les partitions !"

# 6. Exporter les données préparées directement dans donnees/
X_train.assign(cible=y_train).to_csv(DATA_DIR / "train_ML.csv", index=False)
X_val.assign(cible=y_val).to_csv(DATA_DIR / "validation_ML.csv", index=False)
X_test.assign(cible=y_test).to_csv(DATA_DIR / "test_ML.csv", index=False)

print("\nPREPARATION TERMINEE — Fichiers exportés dans :", DATA_DIR)
