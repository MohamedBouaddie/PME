
import pandas as pd

donnees = pd.read_csv("dataset_ia_clean.csv")

# 1.Définir la variable cible y
# y représente la valeur que notre modèle doit prédire.
# Ici, on veut prédire le débit Echo de la prochaine fenêtre.

y = donnees["cible_debit_echo_t_plus_1_mbps"]

# 2. On exclut les colonnes qui ne sont pas utiles

colonnes_a_exclure = [
    "run_id",
    "fenetre",
    "partition",
    "cible_debit_echo_t_plus_1_mbps"
]

# 3.Definir X

X = donnees.drop(columns=colonnes_a_exclure)


# 4.Vérifier X et y
# On affiche leurs dimensions et les colonnes utilisées.

print("\nDIMENSIONS DE X :", X.shape)
print("DIMENSIONS DE y :", y.shape)

print("\nVARIABLES UTILISEES DANS X :")
print(X.columns.tolist())

# 5.Séparer les données en trois groupes
entrainement = donnees[donnees["partition"] == "entrainement"]
validation = donnees[donnees["partition"] == "validation"]
test = donnees[donnees["partition"] == "test"]



# 6.Préparer X et y pour chaque groupe

# Groupe d'entraînement :

X_train = entrainement.drop(columns=colonnes_a_exclure)
y_train = entrainement["cible_debit_echo_t_plus_1_mbps"]


# Groupe de validation :

X_val = validation.drop(columns=colonnes_a_exclure)
y_val = validation["cible_debit_echo_t_plus_1_mbps"]


# Groupe de test :

X_test = test.drop(columns=colonnes_a_exclure)
y_test = test["cible_debit_echo_t_plus_1_mbps"]


# 7.Vérifier les dimensions des groupes

print("\n--- VERIFICATION DES DONNEES ---")
print("Entrainement :", X_train.shape, y_train.shape)
print("Validation :", X_val.shape, y_val.shape)
print("Test :", X_test.shape, y_test.shape)

# 8.Verification finale
# Vérifier que les trois groupes ont les mêmes colonnes
print("\nMEMES COLONNES :")
print(
    X_train.columns.equals(X_val.columns)
    and X_train.columns.equals(X_test.columns)
)

# Vérifier les valeurs manquantes
print("\nVALEURS MANQUANTES :")

print("Entrainement :", X_train.isnull().sum().sum())
print("Validation :", X_val.isnull().sum().sum())
print("Test :", X_test.isnull().sum().sum())

# Vérifier les dimensions finales
print("\nPREPARATION TERMINEE")
print("X_train :", X_train.shape)
print("X_val :", X_val.shape)
print("X_test :", X_test.shape)



#9.Exporter les données préparées

# Enregistrer les données d'entrainement
X_train.assign(
    cible=y_train
).to_csv("train_ML.csv", index=False)

# Enregistrer les données de validation
X_val.assign(
    cible=y_val
).to_csv("validation_ML.csv", index=False)

# Enregistrer les données de test
X_test.assign(
    cible=y_test
).to_csv("test_ML.csv", index=False)




