# Livrable — expériences QoS

Campagne : même topologie et mêmes paramètres avant/après, seule la
politique QoS change.

## Ce que contient ce dossier

| Fichier | Lignes | Runs ok | Échecs |
|---------|--------|---------|--------|
| `01_AVANT_sans_qos.csv` | 31 | 28 | 3 |
| `02_APRES_avec_qos.csv` | 48 | 24 | 24 |
| `03_COMPARATIF.csv` | 6 | — | — |
| `03_COMPARATIF.html` | 6 | — | — |

`03_COMPARATIF.csv` et `03_COMPARATIF.html` contiennent les mêmes chiffres :
le HTML est la version colorée (double-clic → navigateur).

## Ordre de lecture

1. `01_AVANT_sans_qos.csv` — référence, aucune politique QoS.
2. `02_APRES_avec_qos.csv` — même topologie, politique QoS active.
3. `03_COMPARATIF.csv` — moyennes, dispersions, écarts et verdict par scénario.

## Les trois scénarios

| Scénario | Débit offert (Mbps) | Générateurs | Politique après |
|----------|---------------------|-------------|-----------------|
| faible | 0.225 | 3 | STANDARD |
| moyen | 0.35 | 5 | PROTECT_CRITICAL |
| fort | 0.4 | 8 | EMERGENCY |

## Colonnes des fichiers de détail (`01`, `02`)

Une ligne = une expérience (une répétition).

| Colonne | Signification |
|---------|---------------|
| `run_id` | identifiant unique de l'expérience |
| `timestamp` | date et heure de la mesure |
| `scenario` | faible / moyen / fort |
| `phase` | before (sans QoS) / after (avec QoS) |
| `repetition` | numéro de répétition dans le scénario |
| `active_clients` | nombre de générateurs de charge |
| `debit_offert_mbps` | débit total injecté |
| `debit_mesure_mbps` | débit réellement reçu par le serveur |
| `latency_avg_ms` | latence moyenne des sondes (RTT) |
| `latency_min_ms` | latence minimale |
| `latency_max_ms` | latence maximale |
| `latency_p95_ms` | 95e percentile de la latence |
| `packet_loss_pct` | perte de sondes, en % |
| `availability_pct` | disponibilité du service, en % |
| `packets_sent` | paquets de charge envoyés |
| `packets_received` | paquets de charge reçus |
| `bytes_transferred` | octets reçus |
| `transfer_duration_s` | durée réelle de la charge |
| `source_ip` | PC sonde |
| `destination_ip` | serveur (192.168.99.11) |
| `policy_id` | politique QoS active |
| `generators` | liste des générateurs |
| `statut` | `ok` ou code d'échec (voir ci-dessous) |
| `detail` | message d'erreur éventuel |

## Valeurs de `statut`

| Statut | Sens |
|--------|------|
| `ok` | mesure complète et exploitable |
| `echec_generateurs` | un générateur ne s'est pas enregistré |
| `echec_begin_ack` | le serveur n'a pas confirmé le démarrage |
| `echec_stop_ack` | le serveur n'a pas confirmé l'arrêt |
| `echec_stats` | statistiques serveur non reçues |
| `echec_interruption` | collecte interrompue (Ctrl+C) |
| `echec_autre` | autre erreur, voir `detail` |

Les lignes en échec n'ont pas de débit ni de latence : elles sont
conservées pour la traçabilité, mais exclues des moyennes.

## Colonnes du comparatif (`03`)

`runs` / `runs_ok` / `runs_echec` / `taux_reussite_pct` : volume et
fiabilité de l'échantillon.
`echec_*` : détail des échecs par type.
`debit_*` / `perte_*` / `rtt_*` : moyenne, médiane, min, max et écart-type
sur les runs ok.
`taux_utilisation_pct` : débit mesuré / débit offert.
`delta_*` : écart après − avant.
`p_value_debit`, `p_value_perte`, `p_value_p95` : p-value du test de
Mann-Whitney U bilatéral entre les runs avant et après, pour le débit, la
perte et le P95. Les échantillons sont indépendants (répétitions
différentes), d'où ce test non paramétrique.
`test_statistique` : nom du test utilisé.
`verdict` : gain net, neutre, dégradation ou non concluant.

Seuils du verdict : gain si débit ≥ +5 % et perte ≤ −1 pt ; dégradation si
débit ≤ −5 % ou perte ≥ +1 pt ; non concluant si moins de 80 % de runs ok.

Lecture des p-values : plus la valeur est petite, moins l'écart observé est
compatible avec l'absence d'effet de la QoS. Sous 0.05, l'écart est
considéré comme statistiquement significatif. Les p-values ne sont
calculées que sur les runs `ok`, et les petits échantillons (FORT after :
4 runs) donnent des tests peu puissants.

## Régénération

```cmd
python preparer_dataset.py
```

Le dossier `livrable/` est réécrit à chaque exécution.
