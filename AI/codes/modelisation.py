#1. Preparer environement ai
import pandas as pd
#demande de python d'utiliser la bibliotheque pandas(lire manipuler donnees), avec pd le nom de raccourci (remplacer un nom long par un nom plus court)

import numpy as np
#demande de python d'utiliser la bibliotheque numpy(calcul numerique), avec np le nom de raccourci 


#2. Charger les données 3 fichiers csv test_ML train_ML validation_ML()
train = pd.read_csv("train_ML.csv")
validation = pd.read_csv("validation_ML.csv")
test = pd.read_csv("test_ML.csv")
#variable_contient_donnees_lue = pd.read_csv("nom_de_fichier.csv")  (lire(read) un fichier csv par pandas(pd))


#3. Afficher les premieres lignes (vérifier que les donnees ont bien ete chargees)
print("\nDONNEES D'ENTRAINEMENT :")
print(train.head())
print("\nDONNEES DE VALIDATION :")
print(validation.head())
print("\nDONNEES DE TEST :")
print(test.head())
#head() affiche les 5 premieres lignes du tableau par défaut


#4. Separer X(entree : tout donnees - cible) et Y(cible) des 3 groupes train validation et test
X_train = train.drop(columns=["cible"]) 
y_train = train["cible"]

X_val = validation.drop(columns=["cible"])
y_val = validation["cible"]

X_test = test.drop(columns=["cible"])
y_test = test["cible"]


#5. Afficher les dimensions (verification que tout est correcte avant d'entrainer model)
print("\nDIMENSIONS DES DONNEES :")
print("X_train :", X_train.shape)
print("y_train :", y_train.shape)

print("X_val :", X_val.shape)
print("y_val :", y_val.shape)

print("X_test :", X_test.shape)
print("y_test :", y_test.shape)



#PREMIER MODEL : LINEAR REGRESSION
#1. Importer le modele Linear Regression (algorithme) depuis scikit-learn
from sklearn.linear_model import LinearRegression


#2. Creer le modele Linear Regression
modele_lr = LinearRegression() #LinearRegression est une classe de scikit-learn, modele_lr est une variable pour stocker modele (objet cree dans variable)



#3. Entrainer le modele
modele_lr.fit(X_train, y_train) #fit():methode permet d'entrainer modele : lui faire apprendre les relations entre les donnees 


#4. Faire des predictions sur les donnees de validation
predictions_lr = modele_lr.predict(X_val) #predict():methode demande modele entraine de faire des predictions, les stock dans prediction_lr
#X_val:donnees de validation que le modele n'a pas utilisees pour apprendre (modele doit etre capable de predire correctement tout les val)


#5. Afficher les predictions
print("\nPREDICTIONS LINEAR REGRESSION :")
print(predictions_lr)


#calculer les erreurs MAE et RMSE
#comparer entre prediction(prediction_lr) et vrais val de y (y_val) : plus diff petite plus modele meilleur
#6. Importer les outils d'evaluation
from sklearn.metrics import mean_absolute_error, mean_squared_error # calcul de MAE(absolute) et MSE(squared : donne unite carree => faire la racine)

#7. Calculer le MAE : moyenne d'erreur absolue
mae_lr = mean_absolute_error(y_val, predictions_lr)

#8. Calculer le RMSE : moyenne d'erreur quadratique
rmse_lr = np.sqrt(mean_squared_error(y_val, predictions_lr)) #np.sqrt() calcule la racine carree (RMSE : Root (racine carree) de MSE)

#9. Afficher les resultats
print("\nEVALUATION LINEAR REGRESSION :")
print("MAE :", mae_lr)
print("RMSE :", rmse_lr)



#DEUXIEME MODELE : RANDOM FOREST
#1. Importer Random Forest
from sklearn.ensemble import RandomForestRegressor #Regressor:car on veut predire un debit en Mbps qui est val numerique

#2. Creer le modele
modele_rf = RandomForestRegressor(n_estimators=100, random_state=42)
#RandomForestRegressor():cree le modele Random Forest
#n_estimators=100 : demande au modele de construire 100 arbres de decision
#random_state=42 : permet de rendre les resultats reproductibles (42 : nombre choisi pour fixer le hasard (graine aleatoire)
                  #RF use oprations aleatoires pendant constct de ses arbres,random_state :il utilise meme sequence de choix aleatoires a chaque execution

#3. Entrainer le modele
modele_rf.fit(X_train, y_train) #modele use 84 observations for constct ses arbres et apprendre les relations entre x et y d'entrainement

#4. Faire des predictions
predictions_rf = modele_rf.predict(X_val)

#5. Calculer MAE et RMSE
mae_rf = mean_absolute_error(y_val, predictions_rf)
rmse_rf = np.sqrt(mean_squared_error(y_val, predictions_rf))

#6. Afficher les resultats
print("\nEVALUATION RANDOM FOREST :")
print("MAE :", mae_rf)
print("RMSE :", rmse_rf)


#EVALUATION DE RANDOM FOREST (sur donnees de test)
#7. Faire les predictions sur les donnees de test
predictions_test_rf = modele_rf.predict(X_test)

#8. Calculer MAE et RMSE sur les donnees de test
mae_test_rf = mean_absolute_error(y_test, predictions_test_rf)
rmse_test_rf = np.sqrt(mean_squared_error(y_test, predictions_test_rf))

#9. Afficher les resultats finaux
print("\nEVALUATION FINALE RANDOM FOREST :")
print("MAE TEST :", mae_test_rf)
print("RMSE TEST :", rmse_test_rf)



#TROISIEME MODELE : K NEAREST NEIGHBORS

# 1. Importer les outils necessaires
from sklearn.neighbors import KNeighborsRegressor #l'algorithme KNN (predire une valeur numerique de debit future)
from sklearn.preprocessing import StandardScaler #normaliser les variables(les mettre sur echelle comparable) car KNN calcule distances entre obsrvs
from sklearn.pipeline import make_pipeline #mettre plusieurs etapes dans un seul processus (normalisation et KNN)

# 2. Tester plusieurs valeurs de K => choisir resultat depend du meilleur resultat
print("\nTest pour trouver meilleur K")
for k in [1, 3, 5, 7, 9, 11]:

    # Creer le modele avec normalisation
    modele_knn = make_pipeline( StandardScaler(), KNeighborsRegressor(n_neighbors=k))

    # Entrainer le modele
    modele_knn.fit(X_train, y_train)

    # Faire les predictions sur la validation
    predictions_knn = modele_knn.predict(X_val)

    # Calculer MAE et RMSE
    mae_knn = mean_absolute_error(y_val, predictions_knn)
    rmse_knn = np.sqrt(mean_squared_error(y_val, predictions_knn))

    # Afficher les resultats
    print("\nK =", k)
    print("MAE :", mae_knn)
    print("RMSE :", rmse_knn)
    print("----------------------") #quitte boucle



#amelioration de random forest (donnees qu'il n'a pas vue)
#1. Premiere methode : ameliorer les parametres de Random Forest
configurations = [(100, None, 1),(200, None, 1),(100, 5, 1),(200, 5, 1),(100, 3, 2),(200, 3, 2)]
#initialisation de meilleur val rmse et de modele (on a probleme de rmse)
meilleur_rmse = float("inf")
meilleur_modele_rf = None

for n, profondeur, feuille in configurations:

    modele = RandomForestRegressor(n_estimators=n,max_depth=profondeur,min_samples_leaf=feuille,random_state=42)
    modele.fit(X_train, y_train)
    predictions = modele.predict(X_val)
    mae = mean_absolute_error(y_val, predictions)
    rmse = np.sqrt(mean_squared_error(y_val, predictions))

    print("\nNombre d'arbres :", n)
    print("Profondeur :", profondeur)
    print("Taille minimale de feuille :", feuille)
    print("MAE :", mae)
    print("RMSE :", rmse)

    if rmse < meilleur_rmse:
        meilleur_rmse = rmse
        meilleur_modele_rf = modele

print("\nMEILLEUR MODELE RANDOM FOREST")
print("Meilleur RMSE :", meilleur_rmse)



#SAUVEGARD DE MEILLEUR MODELE (RANDOM FOREST)
import joblib #importe l'outil qui permet de sauvegarder un modele Python
joblib.dump(meilleur_modele_rf, "../resultats/modele_final.pkl") #oblib.dump():enregistre le modele dans un fichier avec son emplacement

#VERIFIER LE MODELE SAUVEGARDE
modele_charge = joblib.load("../resultats/modele_final.pkl")
prediction = modele_charge.predict(X_test)
print("Premieres predictions :", prediction[:5])
