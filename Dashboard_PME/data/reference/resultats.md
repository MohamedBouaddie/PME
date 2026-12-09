# Résultats de la campagne

6 sessions indépendantes, 144 fenêtres brutes et 126 exemples avec cible future.

| Scénario | Fenêtres | Débit offert médian (Mbit/s) | Débit écho médian (Mbit/s) | RTT moyen médian (ms) | Pertes médianes (%) |
|---|---:|---:|---:|---:|---:|
| faible | 48 | 1.003 | 1.003 | 0.457 | 0.000 |
| moyen | 48 | 2.952 | 2.952 | 0.502 | 0.000 |
| fort | 48 | 5.832 | 4.291 | 70.433 | 27.285 |

| Partition | Exemples | Erreur absolue moyenne de la référence (Mbit/s) |
|---|---:|---:|
| entrainement | 84 | 0.569 |
| validation | 21 | 0.290 |
| test | 21 | 0.468 |

Écart médian entre le début des fenêtres t et t+1 : 1.302 s.
La référence prédit que le débit de la fenêtre suivante sera égal au dernier débit observé.
Les sessions sont séparées par ordre chronologique et aucun exemple ne chevauche deux sessions.
