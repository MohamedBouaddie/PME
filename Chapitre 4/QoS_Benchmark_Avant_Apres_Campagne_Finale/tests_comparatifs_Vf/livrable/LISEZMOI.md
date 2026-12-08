# Livrable — expériences QoS AVANT / APRÈS

Campagne finale du 04/12/2026 : même topologie, mêmes scénarios, même serveur
Echo (192.168.99.11). Les phases se distinguent par les profils QoS. Dans le
scénario fort, le générateur DEFAULT passe de 192.168.60.101 à 192.168.60.102.
Cette différence limite l’attribution des écarts à la QoS seule.

| Fichier | Lignes | Runs valides |
|---------|--------|--------------|
| `01_AVANT_sans_qos.csv` | 30 | 30 |
| `02_APRES_avec_qos.csv` | 30 | 30 |
| `03_COMPARATIF.csv` | 6 | — |
| `03_COMPARATIF.html` | 6 | — |

## Scénarios

| Scénario | Débit offert | Générateurs | Politique AFTER |
|----------|--------------|-------------|-----------------|
| faible | 0,225 Mbps | 3 | STANDARD |
| moyen | 0,35 Mbps | 5 | PROTECT_CRITICAL |
| fort | 0,40 Mbps | 8 | EMERGENCY |

BEFORE utilise `policy_id = sans_qos` pour les trois scénarios.
Chaque scénario contient 10 répétitions valides dans chaque phase.

## Fichiers

- `01_AVANT_sans_qos.csv` : une ligne par expérience, phase before.
- `02_APRES_avec_qos.csv` : une ligne par expérience, phase after.
- `03_COMPARATIF.csv` : moyennes, écarts after - before, p-values et verdict.
- `03_COMPARATIF.html` : même comparaison, version colorée.

Les colonnes principales sont : `debit_mesure_mbps`, `packet_loss_pct`,
`latency_avg_ms`, `latency_p95_ms`, `availability_pct`, `policy_id`, ainsi que
les débits et pertes par classe QoS.

## Comparatif

Aucun fichier de comparaison final propre aux extraits du 04/12 n'existait
dans le projet. `03_COMPARATIF.csv` a été calculé à partir des 60 lignes
finales avec la fonction officielle `preparer_dataset.ecrire_synthese()`,
sans nouvelle mesure et sans modifier les fichiers de résultats.

## Remarque

Le livrable historique des 01–02/12/2026 figure séparément dans
Tests_comparatifs_v1. Il ne fait pas partie des résultats ci-dessus.
