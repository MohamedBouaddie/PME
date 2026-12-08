# Chapitre 4 — Analyse des campagnes QoS

## Lecture des résultats

La campagne historique V1 couvre les 1–2 décembre 2026. La campagne finale Vf du 4 décembre fournit 30 runs valides par phase, à raison de 10 par scénario. Leurs mesures et critères d’admissibilité diffèrent. Les tableaux de bord les présentent séparément.

| Scénario final | Politique après | Débit moyen avant → après (Mbps) | Perte moyenne avant → après (%) | Moyenne des RTT P95 avant → après (ms) |
|---|---|---:|---:|---:|
| Faible | STANDARD | 0,149 → 0,078 | 0,00 → 0,00 | 357 → 1 281 |
| Moyen | PROTECT_CRITICAL | 0,199 → 0,079 | 0,00 → 2,67 | 774 → 4 070 |
| Fort | EMERGENCY | 0,167 → 0,061 | 13,00 → 78,33 | 2 955 → 4 766 |

Les trois scénarios finaux ont un débit reçu inférieur et un RTT plus élevé après activation. Les débits offerts et le nombre de générateurs correspondent entre phases. Dans le scénario fort, le générateur DEFAULT passe de 192.168.60.101 à 192.168.60.102. Les essais sont réalisés en campagnes distinctes. Les écarts mesurés sont descriptifs et l’effet causal de la QoS reste indéterminé.

Le journal brut final contient 59 tentatives avant, dont 9 en échec, et 40 après, toutes au statut opérationnel `ok`. Les extraits de 30 par phase utilisent le statut analytique et les scénarios retenus. Le taux de réussite des extraits concerne ces seules lignes. La disponibilité mesure la proportion de sondes reçues. Le RTT P95 affiché est une moyenne des P95 individuels, et non le P95 de toutes les sondes regroupées.

La V1 a notamment 4 runs réussis sur 28 en scénario fort après. Un verdict de synthèse porte sur les seuils de débit, de perte et de réussite du script et ne résume pas le RTT. Les p-values Mann–Whitney bilatérales sont exploratoires et leur calcul dépend de SciPy.

## Utilisation

Depuis la racine extraite, Python suffit pour consulter les résultats et le moteur. Matplotlib est requis pour régénérer les quatre PNG.

```sh
python -m pip install matplotlib
python generer_dashboards.py
python tests_comparatifs_Vf/tests_comparatifs_Vf/codes/view_dataset.py
python tests_comparatifs_Vf/tests_comparatifs_Vf/codes/view_comparison.py
python tests_comparatifs_Vf/tests_comparatifs_Vf/codes/generer_extractions.py --sources data --sortie extractions
```

L’extraction ci-dessus reprend les CSV finaux fournis dans le dossier `data` de Vf. Elle ne relance pas le banc de mesure. Pour le moteur, ouvrir le dossier `Quality_of_Service/Task_3&4_PME/task_4_unzipped/`, puis exécuter `python main.py --all` et `python -m unittest -v`. Le moteur consomme une condition catégorielle et propose des commandes Cisco sous forme de texte. Les prédictions du CSV sont des exemples.

L’acquisition complète requiert Packet Tracer, ses modules `udp` et `realudp`, le pont Laptop0, les générateurs, le serveur Echo, le collecteur Windows et une campagne isolée désignée par `QOS_CAMPAGNE` pour Vf. La régénération des PNG utilise les mesures livrées. Le simulateur n’a pas été exécuté et le contenu du projet binaire reste à confirmer dans Packet Tracer. Le chapitre ne contient pas de convertisseur entre débit prédit en Mbps et condition de congestion.

## Modifications et vérifications

- Chemins Vf corrigés vers les dossiers frères `data`, `campagnes` et `livrable`. Les afficheurs V1 lisent leurs CSV depuis leur propre dossier.
- Les afficheurs calculent leurs moyennes sur les runs admissibles et affichent un tiret quand la mesure manque. Ils écartent les valeurs non finies.
- L’extracteur résout les sources relatives depuis la racine Vf, refuse un effectif non positif et signale une phase demandée sans run valide avant d’écrire.
- Les synthèses HTML traitent l’écart nul comme neutre visuellement. Le texte définit le P95 agrégé et précise le périmètre du verdict. Les calculateurs distinguent un RTT zéro d’une valeur absente.
- Les notices corrigent le changement de générateur, la présence de V1 dans le ZIP, les références à l’adaptateur IA absent et le nombre de fichiers Packet Tracer.
- Les CSV fournis ont été conservés à l’identique. Quatre PNG ont été générés. Les quatre afficheurs ont été exécutés, l’extraction Vf a livré 30 lignes par phase et les 24 tests du moteur ont réussi.

## Inventaire complet

Les chemins des tableaux ci-dessous sont relatifs au dossier indiqué par chaque titre.

### Racine

| Fichier | Rôle |
|---|---|
| `DOCUMENTATION_CHAPITRE_4.md` | Analyse, commandes, corrections et rôle de chaque fichier. |
| `generer_dashboards.py` | Régénère les graphiques à partir des synthèses et des décisions du moteur. |

### Tests_comparatifs_v1

| Fichier | Rôle |
|---|---|
| `collecteur_windows.py` | Orchestre les essais sur l’hôte Windows, enregistre les sondes, charges et statuts. |
| `config.py` | Définit chemins, schémas CSV, scénarios et paramètres partagés. |
| `data/raw_load_by_source.csv` | Volumes et compteurs de charge par source dans la campagne historique. |
| `data/raw_probes.csv` | Sondes individuelles, RTT et pertes dans la campagne historique. |
| `data/raw_runs.csv` | Journal des tentatives et statuts dans la campagne historique. |
| `data/resultats_after.csv` | Détail des runs après activation, une ligne par run. |
| `data/resultats_before.csv` | Détail des runs avant activation, une ligne par run. |
| `data/synthese_before_after.csv` | Agrégats par scénario et phase, écarts, tests et verdict. |
| `data/synthese_before_after.html` | Présentation HTML des agrégats comparatifs. |
| `data/view_comparison.py` | Compare les métriques avant et après dans le terminal. |
| `data/view_dataset.py` | Affiche les résultats par run puis un résumé par scénario et phase. |
| `generateur_pc.py` | Émet la charge UDP d’essai depuis un poste simulé. |
| `laptop0_pont_pt.py` | Fait le pont entre le collecteur Windows et les équipements simulés. |
| `livrable/01_AVANT_sans_qos.csv` | Copie livrable du détail avant. |
| `livrable/02_APRES_avec_qos.csv` | Copie livrable du détail après. |
| `livrable/03_COMPARATIF.csv` | Copie livrable de la synthèse CSV. |
| `livrable/03_COMPARATIF.html` | Copie livrable de la synthèse HTML. |
| `livrable/LISEZMOI.md` | Notice du livrable de la campagne. |
| `preparer_dataset.py` | Agrège les observations brutes, calcule les indicateurs et produit les synthèses. |
| `server1_echo_pt.py` | Répond aux sondes Echo et produit les statistiques de réception. |

### tests_comparatifs_Vf/tests_comparatifs_Vf

| Fichier | Rôle |
|---|---|
| `README.txt` | Guide de la campagne finale et de ses données. |
| `codes/collecteur_windows.py` | Orchestre les essais sur l’hôte Windows, enregistre les sondes, charges et statuts. |
| `codes/config.py` | Définit chemins, schémas CSV, scénarios et paramètres partagés. |
| `codes/generateur_pc.py` | Émet la charge UDP d’essai depuis un poste simulé. |
| `codes/generer_extractions.py` | Sélectionne les derniers runs valides par phase et scénario. |
| `codes/laptop0_pont_pt.py` | Fait le pont entre le collecteur Windows et les équipements simulés. |
| `codes/preparer_dataset.py` | Agrège les observations brutes, calcule les indicateurs et produit les synthèses. |
| `codes/server1_echo_pt.py` | Répond aux sondes Echo et produit les statistiques de réception. |
| `codes/view_comparison.py` | Compare les métriques avant et après dans le terminal. |
| `codes/view_dataset.py` | Affiche les résultats par run puis un résumé par scénario et phase. |
| `data/raw_load_by_source_after.csv` | Volumes et compteurs de charge par source après activation. |
| `data/raw_load_by_source_before.csv` | Volumes et compteurs de charge par source avant activation. |
| `data/raw_probes_after.csv` | Sondes individuelles, RTT et pertes après activation. |
| `data/raw_probes_before.csv` | Sondes individuelles, RTT et pertes avant activation. |
| `data/raw_runs_after.csv` | Journal des tentatives et statuts après activation. |
| `data/raw_runs_before.csv` | Journal des tentatives et statuts avant activation. |
| `data/resultats_after.csv` | Détail des runs après activation, une ligne par run. |
| `data/resultats_before.csv` | Détail des runs avant activation, une ligne par run. |
| `data/synthese_before_after.csv` | Agrégats par scénario et phase, écarts, tests et verdict. |
| `data/synthese_before_after.html` | Présentation HTML des agrégats comparatifs. |
| `livrable/01_AVANT_sans_qos.csv` | Copie livrable du détail avant. |
| `livrable/02_APRES_avec_qos.csv` | Copie livrable du détail après. |
| `livrable/03_COMPARATIF.csv` | Copie livrable de la synthèse CSV. |
| `livrable/03_COMPARATIF.html` | Copie livrable de la synthèse HTML. |
| `livrable/LISEZMOI.md` | Notice du livrable de la campagne. |

### Quality_of_Service/Task_3&4_PME

| Fichier | Rôle |
|---|---|
| `AGENTS.md` | Consignes techniques de maintenance du moteur. |
| `Clinique_clinique_com_ACL_OFF_TEST.pkt` | Topologie binaire de la clinique, à ouvrir dans Cisco Packet Tracer. |
| `task_4_unzipped/README.md` | Décrit le moteur, son contrat CSV et les profils proposés. |
| `task_4_unzipped/decision_engine.py` | Valide la prédiction, choisit le profil et déclenche le repli si besoin. |
| `task_4_unzipped/main.py` | Charge les prédictions CSV et affiche les décisions et commandes proposées. |
| `task_4_unzipped/qos_policies.py` | Définit STANDARD, PROTECT_CRITICAL, EMERGENCY et SAFE_DEFAULT. |
| `task_4_unzipped/sample_predictions.csv` | Sept prédictions d’exemple pour tester le moteur. |
| `task_4_unzipped/test_decisions.py` | 24 tests du choix de profil, du repli, du CSV et des commandes. |

### dashboards

| Fichier | Rôle |
|---|---|
| `campagne_finale_classes.png` | Débits et pertes par groupe de trafic dans Vf. |
| `campagne_finale_vf.png` | Vue d’ensemble des mesures de la campagne finale Vf. |
| `campagne_historique_v1.png` | Vue d’ensemble des mesures historiques V1. |
| `moteur_decisions.png` | Profils calculés pour les sept prédictions d’exemple. |
