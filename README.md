# PME — Project overview

This repository documents a simulated clinic network and a four-part study of its architecture, monitoring, traffic prediction, and quality of service (QoS). It contains a Cisco Packet Tracer topology, measurement scripts and datasets, a trained machine-learning model, a QoS decision prototype, and before/after experiment results. Most detailed guides and data labels are in French.

## Repository map

| Folder | What it contains | Where to start |
| --- | --- | --- |
| `Chapitre 1/` | Clinic topology in Packet Tracer (`Clinique_Architecture.pkt`), architecture document, and screenshots of VLANs, routing, services, security, Wi-Fi, telephony, and connectivity checks. | `Architecture_Clinique.docx` and `Clinique_Architecture.png` |
| `Chapitre 2/` | Windows and Packet Tracer measurement scripts, the 126-observation dataset, Prometheus import files, and a Grafana dashboard. | `Collect_Mesures/00_Lire_moi.txt`, `Prometheus/Guide_Prometheus.txt`, and `Grafana/LIRE_EN_PREMIER.txt` |
| `Chapitre 3/` | Prepared training, validation, and test CSVs; feature engineering and model scripts; serialized model; metrics and plots. The target is Echo throughput in the next time window. | `resultats/resultats_generaux.txt`, `resultats/metriques.json`, and `requirements.txt` |
| `Chapitre 4/` | QoS policy decision engine, historical and final before/after benchmark campaigns, CSV and HTML comparisons, and generated charts. | `DOCUMENTATION_CHAPITRE_4.md` |

## Project images

### Network topology

![Cisco Packet Tracer clinic network topology, showing the core, access switches, clinical departments, servers, and external network](Chapitre%201/Clinique_Architecture.png)

### Monitoring dashboard

![Grafana dashboard summarizing the 126 retained observations across normal, timeout, and restoration phases](Chapitre%202/Grafana/Dashboard/Apercu_Dashboard_126.png)

### Throughput prediction

![Predicted versus observed Echo throughput for the Huber regression model](Chapitre%203/resultats/predictions_vs_reel.png)

### Final QoS campaign

![Before and after QoS comparison of throughput, packet loss, latency, and availability across three load scenarios](Chapitre%204/dashboards/campagne_finale_vf.png)

## How the parts fit together

1. **Network simulation:** `Chapitre 1/Clinique_Architecture.pkt` provides the clinic network used in Packet Tracer.
2. **Observation:** Chapter 2 collects network measurements across normal, outage, and restoration phases. Its supplied dataset has 126 observations, with 42 per phase. The dataset is also supplied in a format that can be imported into Prometheus and viewed through Grafana.
3. **Prediction:** Chapter 3 uses prepared network features to estimate the next window's Echo throughput in Mbps. The supplied result selects `Huber_Linear`; its reported global test MAE is about 0.497 Mbps. The persistence baseline has a slightly lower test MAE (about 0.468 Mbps).
4. **QoS decisions and evaluation:** Chapter 4 maps categorical conditions (`normal`, `high_congestion`, `severe_congestion`) to `STANDARD`, `PROTECT_CRITICAL`, and `EMERGENCY` profiles. It generates Cisco commands for manual application and includes separate historical and final QoS comparison campaigns.

The saved throughput model does **not** currently feed the QoS engine directly: the engine accepts a categorical `predicted_condition` from a CSV, and the repository does not include an adapter that converts the model's Mbps output to that condition. Generating Cisco commands does not apply them to Packet Tracer automatically.

## Useful entry points

- **Explore the topology:** open `Chapitre 1/Clinique_Architecture.pkt` with Cisco Packet Tracer.
- **Inspect monitoring data:** start with `Chapitre 2/dataset_final_126.csv`, then follow the Prometheus and Grafana guides in Chapter 2 if you want to view the dashboard. The scripts for a new collection run are in `Chapitre 2/Collect_Mesures/` and require the simulated network and a Windows host.
- **Inspect ML results:** read `Chapitre 3/resultats/resultats_generaux.txt` and `Chapitre 3/resultats/metriques.json`. From the repository root, install `Chapitre 3/requirements.txt` and run `python "Chapitre 3/codes/02_modelisation.py"` to retrain using the supplied split CSVs. The preparation script additionally needs `Chapitre 3/donnees/dataset_ia_clean.csv`, which is not included here.
- **Try the QoS engine:** from `Chapitre 4/Quality_of_Service/Task_3&4_PME/task_4_unzipped/`, run `python main.py --all`; `python -m unittest -v` runs its unit tests. This part uses Python's standard library.
- **Read the final benchmark:** open `Chapitre 4/QoS_Benchmark_Avant_Apres_Campagne_Finale/tests_comparatifs_Vf/livrable/LISEZMOI.md` and the adjacent `03_COMPARATIF.html`. `Chapitre 4/DOCUMENTATION_CHAPITRE_4.md` explains the historical and final campaigns in more detail.

## Interpreting the results

The final QoS campaign contains 30 selected valid runs before and 30 after activation, with 10 per load scenario in each phase. Its measured received throughput is lower and its latency is higher after activation in all three scenarios; packet loss also rises in the medium and high scenarios. These are descriptive results from separate campaigns and do not establish a causal effect of QoS. The high-load scenario also changes one generator's IP address between phases. Keep the historical V1 and final Vf campaigns separate because their measurement and inclusion criteria differ.

The Packet Tracer project, Windows collection scripts, Prometheus/Grafana setup, and ML scripts have different runtime requirements. See each chapter's guide before attempting a full reproduction. No repository-wide one-command setup is provided.
