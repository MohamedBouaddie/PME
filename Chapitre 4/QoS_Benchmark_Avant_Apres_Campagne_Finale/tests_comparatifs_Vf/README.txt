tests_comparatifs_Vf — Expérience QoS AVANT / APRÈS
=====================================================

Campagne finale du 04/12/2026. Les mesures CSV livrées sont conservées.
Cette édition corrige les chemins des scripts et les notes de lecture. Les résultats sont ceux des 30 derniers runs valides
(10 par scénario) pour chaque phase.

CONTENU
-------
codes/
    Les scripts Python réellement utilisés : collecteur Windows, générateur
    Packet Tracer, serveur Echo, pont Laptop0, préparation du dataset,
    extraction des résultats et petits afficheurs console. Tous les scripts
    sont dans le même dossier, donc les imports fonctionnent comme dans le
    projet d'origine.

data/
    raw_probes_before.csv, raw_load_by_source_before.csv, raw_runs_before.csv
        Données brutes de la campagne BEFORE (calib_2026_12_04_B), échecs
        conservés.
    raw_probes_after.csv, raw_load_by_source_after.csv, raw_runs_after.csv
        Données brutes de la campagne AFTER (campagne_2026_12_04_after).
    resultats_before.csv / resultats_after.csv
        Extraits finaux : 30 runs valides par phase, 10 par scénario.
    synthese_before_after.csv / .html
        Comparaison calculée sur les 60 lignes finales.

livrable/
    01_AVANT_sans_qos.csv : résultats définitifs BEFORE.
    02_APRES_avec_qos.csv : résultats définitifs AFTER.
    03_COMPARATIF.csv : comparaison BEFORE / AFTER.
    03_COMPARATIF.html : version colorée de la comparaison.
    LISEZMOI.md : description courte du livrable.

BEFORE / AFTER
--------------
BEFORE : aucune QoS, policy_id = sans_qos.
AFTER  : QoS active, STANDARD (faible), PROTECT_CRITICAL (moyen) et
         EMERGENCY (fort).

Les deux phases utilisent les mêmes scénarios (faible, moyen, fort), les
mêmes débits offerts (0,225 / 0,35 / 0,40 Mbps) et les mêmes nombres de
générateurs (3 / 5 / 8).

SCRIPT PRINCIPAL
----------------
collecteur_windows.py pilote les sondes et les générateurs, puis écrit les
fichiers raw_*.csv. preparer_dataset.py agrège ces fichiers en dataset final
et produit la synthèse. generer_extractions.py a produit les extraits
before.csv / after.csv (10 derniers runs valides par scénario et par phase).

CSV
---
Les fichiers sont en UTF-8 avec BOM et séparateur « ; ». Ils s'ouvrent
directement dans Excel ou avec pandas (sep=';', encoding='utf-8-sig').

LIMITES ET POINTS D'ATTENTION
-----------------------------
- Aucun comparatif final préexistant pour les extraits du 04/12 : il a été
  calculé avec la fonction officielle preparer_dataset.ecrire_synthese().
- Le dossier logs/ du projet était vide : pas de journal supplémentaire.
- Les modules Packet Tracer udp et realudp ne sont pas fournis.
- Scénario fort : le générateur DEFAULT est 192.168.60.101 en BEFORE et
  192.168.60.102 en AFTER (même classe QoS, différence signalée).
- Les runs en échec restent dans les fichiers bruts ; ils sont exclus des
  moyennes finales.
- Le comparatif montre une baisse de débit et une hausse de perte/latence
  sur cette campagne ; les mesures sont restituées telles quelles.

VÉRIFICATIONS
-------------
- 30 lignes BEFORE et 30 lignes AFTER, toutes avec statut_analyse = ok.
- Tous les CSV sont non vides et ont un en-tête lisible.
- Aucun __pycache__, venv, .pyc ou fichier temporaire.
