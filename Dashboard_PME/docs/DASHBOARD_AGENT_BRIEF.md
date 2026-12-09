# Agent brief: monitoring and decision-support dashboard (v2, based on the delivered files)

## 1. Context

This is a student project (ENSAM Rabat, INDIA program). The project title is
"Conception et optimisation intelligente d'un réseau local pour une PME". A clinic in
Rabat is the inspiration.

You build the **Person 3** deliverable. The dashboard connects three items:

- the measurements,
- the predictions of the AI model,
- the optimization actions.

You do **not** train or tune models. You do **not** design QoS policies. You do **not**
run network tests. Other team members own these tasks. Treat their outputs as inputs.

### 1.1 Delivered items (real data, use it now)

| Source | Status |
|---|---|
| Raw measurements (`mesures_brutes.csv`) | **Delivered** |
| ML dataset (`dataset_ia_clean.csv`) | **Delivered** |
| Trained model (`modele_final.pkl`) + results text | **Delivered** |

### 1.2 Items not delivered yet (use clear synthetic placeholders)

| Source | Status |
|---|---|
| QoS optimization actions log | **Not delivered** |
| Before/after QoS measurements and comparison | **Not delivered** |

Pages 1 and 2 must use real data from the first day. Pages 4 and 5 depend on the missing
files. Build them against the contracts in section 7. Use synthetic data. **Label the
synthetic data in the UI** (see section 7.3).

## 2. Real measurement setup (this section shapes every design choice)

The files `protocole.txt` and the Lot 2 README give these facts:

- The measurements come from a **local UDP test bench on one machine**. The client and the
  server run on `127.0.0.1`. The data is **not** live Packet Tracer traffic. The team used
  Packet Tracer only to check the topology and the addressing.
- The flow is *hospitalisation → clinic server*. There is **one flow**. The real data has
  **no VLAN, service, or per-device columns**.
- The server applies a **response cap of 4 Mbit/s**. The queue holds **32 packets**. A
  packet is 1,200 bytes. When the queue is full, the server drops new packets.
- The campaign has **6 sessions × 24 windows = 144 windows**. Each window sends for 1 s.
  Consecutive windows start about **1.3 s apart**. The timestamps cover about 3 minutes
  (2026-11-07, 14:18 to 14:21 UTC).
- There are three load scenarios. Each scenario lasts 4 consecutive windows. Each scenario
  repeats two times in a session:

| Scenario | Meaning | Offered (Mbit/s) | Echo (Mbit/s) | RTT mean (ms) | Loss (%) |
|---|---|---|---|---|---|
| `faible` | low load | 0.80 to 1.07 | 0.80 to 1.07 | 0.30 to 0.75 | 0 |
| `moyen` | medium load | 2.59 to 3.23 | 2.59 to 3.23 | 0.30 to 0.97 | 0 |
| `fort` | overload, link saturated | 5.11 to 6.32 | 3.78 to 4.32 | 67 to 79 | 21.6 to 32.3 |

**Results for the dashboard:**

- Use the scenario names `faible`, `moyen`, and `fort`. Do not use `normal`, `congested`,
  or `critical`.
- Do not use per-VLAN views. The dimensions are **session (`run_id`)**, **scenario**, and
  **time**.
- "Throughput" means `debit_echo_mbps`. "Latency" means `rtt_moyen_ms` and `rtt_p95_ms`.
  "Packet loss" means `perte_echo_pct`.
- The setup does **not** measure availability. Derive it (see section 6.3). Label it as
  derived.
- Show the 4 Mbit/s cap with a horizontal line on every throughput chart.
- The permanent "Data & Limitations" page must state that the data comes from a
  single-machine simulation (see section 10).

## 3. Input files and their location

Copy the delivered files into the project as follows:

| Source file (in the team zips) | Copy to |
|---|---|
| `group/01. Methode1_collecte_clinique/campagne_reference/mesures_brutes.csv` | `data/raw/mesures_brutes.csv` |
| `group/99. AI_next_group/dataset_ia_clean.csv` | `data/raw/dataset_ia_clean.csv` |
| `group/01. Methode1_collecte_clinique/campagne_reference/resultats.md` | `data/reference/resultats.md` (reference numbers for tests) |
| `group/01. Methode1_collecte_clinique/campagne_reference/protocole.txt` | `data/reference/protocole.txt` |
| `Livrables_IA/modele/modele_final.pkl` | `models/modele_final.pkl` |
| `Livrables_IA/resultats/resultats generale.txt` | `models/resultats_generale.txt` |

**Do not use** these files (they are in the team zips, but they are out of scope):

- `group/03. Methode2_Datasets_packettracer/`: a different Packet Tracer experiment. It
  predicts *link unavailability* with other features. It does not match the delivered
  model. Do not mix it with the throughput model.
- `group/02…`, `04…`, `05…`: Packet Tracer scripts, the Grafana/Prometheus import pack,
  and report exports.
- `Livrables_IA/donnees/*_ML.csv`: the same 126 rows as `dataset_ia_clean.csv`, but
  without `run_id` and `fenetre`. You cannot join them to timestamps.

## 4. Real file schemas

### 4.1 `mesures_brutes.csv` (comma-separated, CRLF line endings, 144 rows)

```
run_id, fenetre, debut_utc, scenario, duree_s, debit_cible_mbps, flux_udp,
paquets_envoyes, echos_recus, debit_offert_mbps, debit_echo_mbps,
rtt_moyen_ms, rtt_p95_ms, perte_echo_pct, cpu_client_pct_un_coeur, serveur
```

- `run_id`: a 32-character hex id of the session (6 values).
- `fenetre`: the window index in the session, 0 to 23.
- `debut_utc`: ISO 8601 with timezone, for example `2026-11-07T14:18:39.014421+00:00`.
- `scenario`: `faible`, `moyen`, or `fort`.

### 4.2 `dataset_ia_clean.csv` (comma-separated, CRLF, 126 rows, 22 columns)

```
run_id, fenetre, partition,
<18 model features>,
cible_debit_echo_t_plus_1_mbps
```

- `partition`: `entrainement` (84 rows), `validation` (21), `test` (21). A partition
  contains whole sessions: 4 sessions for training, 1 for validation, 1 for test. The team
  does not shuffle rows.
- `fenetre` is the window **t**. It starts at 2 because the model needs two lags. It ends
  at 22 because the target needs window t+1. This gives 21 rows for each session.
- **The file has no timestamp and no scenario column.** Get them from `mesures_brutes.csv`
  (see section 5.2).

### 4.3 The 18 model features (exact names and order)

```
debit_offert_mbps, debit_offert_mbps_moins_1, debit_offert_mbps_moins_2,
debit_echo_mbps,   debit_echo_mbps_moins_1,   debit_echo_mbps_moins_2,
rtt_moyen_ms,      rtt_moyen_ms_moins_1,      rtt_moyen_ms_moins_2,
rtt_p95_ms,        rtt_p95_ms_moins_1,        rtt_p95_ms_moins_2,
perte_echo_pct,    perte_echo_pct_moins_1,    perte_echo_pct_moins_2,
flux_udp,          flux_udp_moins_1,          flux_udp_moins_2
```

`_moins_1` and `_moins_2` are the values 1 and 2 windows before t. The loaded model
exposes this list as `model.feature_names_in_`. Use that attribute as the source of truth.
Check that your feature frame has exactly these columns in this order.

## 5. Model integration

### 5.1 The model

- File: `modele_final.pkl`. Load it with `joblib.load`.
- Type: scikit-learn **`RandomForestRegressor`** (`n_estimators=100`, `max_depth=None`,
  `min_samples_leaf=1`, `random_state=42`).
- The team saved the model with **scikit-learn 1.9.1**. The pickle stores this version.
  Pin `scikit-learn==1.9.1` in `requirements.txt`. If the installation fails on your
  Python version, report it. Do not loosen the pin. If the installed version is different
  from the pickle version, show a warning in the UI.
- **Target:** the **echo throughput of the next window, in Mbit/s**
  (`cible_debit_echo_t_plus_1_mbps`). It is not a percentage and not a saturation
  probability.
- Binome 3 delivered **no `model_card.json`**. Create `models/model_card.json` from the
  facts in this section and `resultats_generale.txt`. Mark it
  `"authored_by": "Person 3, from Binome 3's results file"`.
- Load pickles from the team files only. Do not unpickle a file from an end user.

### 5.2 Join logic (for timestamps and scenarios)

For a row of `dataset_ia_clean.csv` with `(run_id, fenetre = t)`:

- The **features window** is the raw row `(run_id, fenetre = t)`. It gives `debut_utc` and
  `scenario` of the **current** window.
- The **target window** is the raw row `(run_id, fenetre = t+1)`. It gives
  `target_debut_utc` and `target_scenario`. Plot the predictions at the **target** window
  time. That is the moment the model predicts.
- Check that zero rows are unmatched. All 126 rows must match for both joins.

### 5.3 Published performance (from `resultats generale.txt` and `resultats.md`)

| Partition | Random Forest MAE (Mbit/s) | Persistence baseline MAE ("next = last observed") |
|---|---|---|
| Training (84) | 0.308 *(in-sample, computed on the same data it learned from)* | 0.569 |
| Validation (21) | **0.645** (RMSE 0.848) | **0.290** |
| Test (21) | **0.809** (RMSE 1.120) | **0.468** |

The linear regression of the model team scored MAE 0.739 and RMSE 1.036 on validation.

**The delivered Random Forest does not beat the trivial persistence baseline on validation
or test.** This result is real. It is not a bug. The dashboard must show it clearly on the
Predictions page. Show the baseline as a second line next to the model. Do not hide the
result. Do not tune it away. Do not retrain. Mark the training partition as "in-sample".

### 5.4 Prediction module (`src/model/`)

- `loader.py`: load the pickle one time (cached). Compare its sklearn version with the
  installed version. Expose `feature_names_in_`.
- `predict.py`: accept a DataFrame with the 18 columns and return predictions. Reject a
  frame with missing or reordered columns. Give a clear error.
- Also compute the **persistence baseline**. The baseline predicts that window t+1 equals
  `debit_echo_mbps` of window t. Compute both so the dashboard can plot and score them.
- Precompute the predictions for all 126 rows during the pipeline run. Store them. The
  dashboard reads them from the database.

## 6. Derived metrics and thresholds

All constants are in `config.yaml`. Do not hard-code them.

### 6.1 Link capacity

`link_capacity_mbps: 4.0` (from `protocole.txt`). Utilization = `debit_echo_mbps / 4.0 × 100`.
The echo throughput saturates near the cap (the maximum observed value is 4.32 Mbit/s). A
utilization slightly above 100% can occur in `fort`.

### 6.2 Alert thresholds (initial values from the observed scenario ranges; the user can edit them)

| Metric | Warning | Critical | Why |
|---|---|---|---|
| Utilization (actual or **predicted** echo throughput) | ≥ 75% | ≥ 90% | `moyen` peaks near 81%, `fort` is always ≥ 94% |
| RTT mean (ms) | ≥ 5 | ≥ 30 | `faible`/`moyen` stay under 1 ms mean; `fort` is 67 to 79 ms |
| Packet loss (%) | ≥ 1 | ≥ 10 | `faible`/`moyen` have 0%; `fort` has 22 to 32% |

Show these rules and the reasons on the Alerts page. State that they are heuristics from
three scenario types. They are not validated service-level targets.

### 6.3 Availability (derived, not measured)

`availability_pct` = the share of windows where `perte_echo_pct < availability_loss_max_pct`.
The default is `availability_loss_max_pct: 50`. This value reuses the 0.5 unavailability
threshold of the group Packet Tracer dataset. Label this metric **"derived availability"**.
Add a tooltip that gives the definition. On the real data, the value is 100%, because the
maximum observed loss is about 32%. This result is correct.

## 7. Contracts for the not-yet-delivered inputs

Build and test these contracts with synthetic data. Validate the real files against the
same contracts. If a real file is different, change `src/schemas.py` only. Note the
deviation in the README.

### 7.1 `optimization_actions.csv` (Person 1, Trinome member 7)

| Column | Type | Description |
|---|---|---|
| `timestamp` | ISO 8601 datetime | When the action was decided |
| `condition` | string | Condition label from the decision engine (labels to be confirmed with Person 1) |
| `predicted_echo_mbps` | float, optional | Prediction that triggered it |
| `policy_id` | string | QoS policy applied |
| `qos_class` | string | e.g. `EF`, `AF31`, `BE`, `scavenger` |
| `bandwidth_limit_pct` | float | Limit applied to low-priority traffic |
| `applied` | bool | Whether it was applied in the test |
| `reason` | string | Short explanation |

### 7.2 Before/after QoS data (Person 2, Trinome member 8)

Preferred form: a **window-level file** `measurements_qos.csv` with the same columns as
`mesures_brutes.csv`, plus:

- `phase`: `before` (no QoS) or `after` (with QoS)
- `policy_id`: optional

Optional: a `comparison_summary.csv` from Person 2 with these columns:
`scenario, metric, before_mean, after_mean, improvement_pct, p_value`. **If the file
exists, display the numbers and the significance of Person 2. Do not compute your own
p-values.** If the file does not exist, compute the means and the relative changes from the
window-level file only. Label them "indicative, no significance test".

The scenarios must use `faible`, `moyen`, and `fort`. Confirm this with Person 2.

### 7.3 Synthetic placeholder data

The script `scripts/generate_placeholder_qos_data.py` creates a fake
`optimization_actions.csv` and a fake `measurements_qos.csv` in `data/sample/`. It uses a
fixed random seed. It uses the column contracts above. The "after" metrics are a little
better than the "before" metrics in `moyen` and `fort`. Every row from this file gets
`is_synthetic = true` in the database.

**Every page with synthetic rows must show this banner: "SYNTHETIC DEMO DATA, not
measured. Replace with Person 1/Person 2 deliverables."** The banner disappears only when
the data comes from real files in `data/raw/`.

## 8. Storage

Use a SQLite file at `data/processed/network.db` (standard library `sqlite3` or SQLAlchemy).
Use these tables:

| Table | Content |
|---|---|
| `raw_windows` | `mesures_brutes.csv` (144 rows) |
| `ml_samples` | `dataset_ia_clean.csv` joined to timestamps/scenarios, plus `rf_prediction`, `baseline_prediction`, `target_actual` |
| `optimization_actions` | section 7.1, with `is_synthetic` |
| `qos_measurements` | section 7.2 window-level, with `is_synthetic` |
| `comparison_summary` | Person 2 summary if provided |
| `ingest_log` | file, rows loaded, rows rejected, timestamp |

Requirements:

- Ingest is idempotent. A second run must not duplicate rows. Use the unique key
  `(run_id, fenetre)` for the real windows.
- Write rejected rows to `data/processed/rejected_rows.csv`. Add a reason.
- Print a summary for each run.

Validation rules for the real files:

- All required columns are present.
- `scenario` is `faible`, `moyen`, or `fort`.
- Loss is 0 to 100.
- Throughput, RTT, and counts are not negative.
- `debut_utc` is parseable.
- No duplicate `(run_id, fenetre)`.

## 9. Dashboard pages (Streamlit + Plotly)

Use a Streamlit multipage app. The page files contain layout only. All computation is in
`src/`.

Sidebar on every page:

- session selector (`run_id`, shown as "Session 1 to 6" in time order),
- scenario filter,
- partition filter where relevant,
- a data-status box (rows per table, last pipeline run, model type and sklearn version,
  synthetic-data warning).

**1. Overview (real data)**

- KPI cards for the selection: echo throughput, offered throughput, RTT mean and p95,
  packet loss, utilization %, derived availability.
- A time series of offered vs echo throughput. Show the **4 Mbit/s cap line** and shaded
  bands for each scenario. A second chart shows RTT (with a log-scale option) and loss.
- A scenario summary table (medians). **It must reproduce `resultats.md`:** `faible`
  offered 1.003, echo 1.003, RTT 0.457, loss 0.000. `moyen` 2.952, 2.952, 0.502, 0.000.
  `fort` 5.832, 4.291, 70.433, 27.285.

**2. Predictions (real data)**

- Actual next-window echo throughput vs **Random Forest prediction** vs **persistence
  baseline**, for each session.
- MAE and RMSE for the RF and the baseline, by partition. Match section 5.3 (RF test MAE
  0.809, validation 0.645, baseline test 0.468, validation 0.290).
- A clear callout. State that the RF does not beat the baseline out of sample. State that
  the training-partition scores are in-sample.
- A residual chart. Add markers for windows where the **predicted** utilization crosses the
  alert thresholds.
- A caveat: the model predicts echo throughput, which the link caps. The model can flag
  saturation (a prediction near 4 Mbit/s). It cannot say how far the offered load exceeds
  the capacity.

**3. Alerts (real data)**

- Rule-based alerts (section 6.2) on the actual metrics and on the predicted utilization.
  The table has these columns: timestamp, session, scenario, metric, value, threshold,
  level. Show the severity counts. Read the rule explanations from `config.yaml`.
- Mark the source of each alert: an **actual** reading or a **prediction**.

**4. Optimization (synthetic until Person 1 delivers)**

- A timeline of the QoS actions, the counts for each condition and policy, and the link
  between each action and the alert or prediction at that time. Show the synthetic banner.

**5. Before / After (synthetic until Person 2 delivers)**

- For each scenario and metric: before vs after bars, `improvement_pct`, and the `p_value`
  marker of Person 2 (`< 0.05`) when the file provides it. Generate the headline sentences
  from the data. Example: "RTT in `fort`: 70.4 ms → X ms (−Y%)". Do not hard-code the
  result text. Show the synthetic banner.

**6. Data & Limitations**

- The facts of section 2 (single-machine UDP bench, 4 Mbit/s cap, 6 sessions, about 3
  minutes of data, one flow), the model facts of section 5, and the limitations of section
  10. Add a short data-lineage table (which file feeds which page and who owns it).

## 10. Limitations the UI must state (do not omit)

1. The data comes from a **local simulation on one machine**. It is not the clinic LAN and
   not live Packet Tracer traffic.
2. **Small sample:** 144 windows, about 3 minutes. The model trained on 84 samples. The
   test partition is a single 21-window session.
3. The Random Forest **does not beat the persistence baseline** on validation and test.
4. The scenario blocks are short and regular (4 windows each). The results may not
   generalize to real traffic.
5. The availability is derived, not measured.
6. The alert thresholds are heuristics from three scenarios.
7. The before/after page and the optimization page show synthetic data until the teammates
   deliver.

## 11. Optional: live Prometheus mode

Build this **after** everything else works. It is off by default (`prometheus.enabled: false`).

The team exporter `supervision.py` serves `/metrics` on `127.0.0.1:9108`. It exposes **only
the last window**. Prometheus scrapes every 1 s (`prometheus.yml`) and listens on
`127.0.0.1:9091`. The metric names and units are different from the CSV. Convert them at
ingestion:

| Prometheus metric | CSV column | Conversion |
|---|---|---|
| `clinique_offered_megabits_per_second` | `debit_offert_mbps` | none |
| `clinique_echo_megabits_per_second` | `debit_echo_mbps` | none |
| `clinique_rtt_mean_seconds` | `rtt_moyen_ms` | × 1000 |
| `clinique_rtt_p95_seconds` | `rtt_p95_ms` | × 1000 |
| `clinique_echo_loss_ratio` | `perte_echo_pct` | × 100 |
| `clinique_udp_flows` | `flux_udp` | none |
| `clinique_last_window_age_seconds` | n/a | freshness indicator |

Handle these caveats:

- A 1 s scrape of windows that start about 1.3 s apart gives repeated values. De-duplicate
  by detecting value changes.
- A live prediction needs three consecutive distinct windows for the lag features.
- If Prometheus is unreachable, use the database. Show a warning.
- The rest of the app must not know the data source.

## 12. Technology

Python, `pandas`, `numpy`, `scikit-learn==1.9.1`, `joblib`, `streamlit`, `plotly`,
`pyyaml`, `pytest`, and optional `requests` for Prometheus. Pin the versions in
`requirements.txt`. Use a Python version that scikit-learn 1.9.1 supports.

## 13. Repository structure

```
dashboard-project/
├── README.md
├── requirements.txt
├── config.yaml
├── app/
│   ├── main.py
│   └── pages/
│       ├── 1_Overview.py
│       ├── 2_Predictions.py
│       ├── 3_Alerts.py
│       ├── 4_Optimization.py
│       ├── 5_Before_After.py
│       └── 6_Data_and_Limitations.py
├── src/
│   ├── config.py
│   ├── schemas.py                # real schemas (section 4) and contracts (section 7)
│   ├── ingest/ (csv_loader.py, join.py, prometheus_client.py)
│   ├── storage/ (database.py, repository.py)
│   ├── model/ (loader.py, predict.py)
│   ├── analysis/ (kpis.py, alerts.py, comparison.py)
│   └── viz/charts.py
├── data/
│   ├── raw/          # the delivered real files (section 3)
│   ├── reference/    # resultats.md, protocole.txt (test oracles)
│   ├── sample/       # synthetic placeholders (section 7.3)
│   └── processed/    # database, rejected rows
├── models/           # modele_final.pkl, resultats_generale.txt, model_card.json
├── scripts/
│   ├── run_pipeline.py
│   └── generate_placeholder_qos_data.py
└── tests/
```

## 14. `config.yaml` (starting values)

```yaml
data:
  raw_dir: data/raw
  processed_dir: data/processed
  database: data/processed/network.db
model:
  path: models/modele_final.pkl
  card: models/model_card.json
network:
  link_capacity_mbps: 4.0
  queue_packets: 32
  availability_loss_max_pct: 50
alerts:
  utilization_pct:   {warning: 75, critical: 90}
  rtt_mean_ms:       {warning: 5,  critical: 30}
  packet_loss_pct:   {warning: 1,  critical: 10}
prometheus:
  enabled: false
  url: http://127.0.0.1:9091
dashboard:
  refresh_seconds: 30
  language: en
```

## 15. Tests (use the real numbers as oracles)

- **Ingestion:** `mesures_brutes.csv` loads 144 rows, 6 distinct `run_id`, 3 scenarios × 48
  windows. `dataset_ia_clean.csv` loads 126 rows split 84/21/21. Both joins match all 126
  rows. A second pipeline run gives identical row counts.
- **Schema validation:** a missing column fails. A loss outside 0 to 100 is rejected. An
  unknown scenario is rejected. A duplicate `(run_id, fenetre)` is rejected.
- **Scenario table:** the medians match `resultats.md` (section 9, page 1) to 3 decimals.
- **Model:** the loaded model has 18 features. `feature_names_in_` equals the list in
  section 4.3. The RF MAE is about 0.645 on validation and 0.809 on test (tolerance 0.002).
  The persistence baseline MAE is about 0.290 on validation and 0.468 on test. The training
  RF MAE is about 0.308.
- **Alerts:** the boundary values (at the warning value, at the critical value) classify
  correctly. A change in `config.yaml` changes the alerts.
- **Comparison:** `improvement_pct` has the correct sign. Use a positive sign for "higher is
  better" metrics (throughput) and for "lower is better" metrics (RTT, loss).
- **Synthetic flag:** rows from `data/sample/` always carry `is_synthetic = true` and
  trigger the banner.

## 16. Build order

1. Scaffold the repo, `requirements.txt`, `config.yaml`, and a README stub.
2. Write `schemas.py` and the loaders. Ingest the two real CSVs with validation and tests.
3. Implement the join (section 5.2) and store `ml_samples`.
4. Write the model loader, the predictor, the baseline, and `model_card.json`. Verify the
   numbers in section 5.3 before you build the UI.
5. Write the KPI, alert, and comparison functions with tests.
6. Write the placeholder generator for the Person 1/Person 2 data. Add the synthetic flag.
7. Write the sidebar and the main app. Then write page 1 and page 2 (real data), page 3,
   page 4 and page 5 (synthetic), and page 6.
8. Write the optional Prometheus mode (section 11).
9. Run the full test suite. Check every page by hand. Complete the README with the setup,
   the data contracts, and screenshots.

## 17. Run instructions (for the README)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python scripts/generate_placeholder_qos_data.py   # until Person 1/2 deliver
python scripts/run_pipeline.py
streamlit run app/main.py
```

## 18. Acceptance criteria

- [ ] The app runs end to end from the delivered real files plus the synthetic placeholders.
- [ ] Pages 1 to 3 and page 6 use only real data. Pages 4 and 5 show the synthetic banner
  until the real files exist.
- [ ] The scenario medians match `resultats.md`. The model scores match section 5.3.
- [ ] The Predictions page shows the RF **and** the persistence baseline. It states that the
  RF does not beat the baseline out of sample.
- [ ] The app loads the model from `models/`. It never retrains the model. The UI shows the
  model type and the sklearn version.
- [ ] If you copy the Person 1/Person 2 files into `data/raw/` and run the pipeline again,
  the pipeline replaces the synthetic data and removes the banner.
- [ ] A missing file, an empty table, or a missing model produces a UI message. It does not
  produce a traceback.
- [ ] `pytest -q` passes.

## 19. Open questions (ask the team, do not guess)

1. **Person 1 (member 7):** What condition labels, policy IDs, and QoS classes does the
   decision engine use? Will the actions include timestamps and the predicted value?
2. **Person 2 (member 8):** Will the before/after data use `faible`/`moyen`/`fort` and the
   same column names as `mesures_brutes.csv`? Will the team provide a
   `comparison_summary.csv` with p-values?
3. **Binome 3:** Is `modele_final.pkl` final? The model trails the persistence baseline on
   validation and test. Is a retrained version planned? (If the team replaces the pickle,
   only `models/` changes.)
4. **Binome 2:** Will a larger campaign or a live campaign replace the 144-window dataset?
5. **Team:** What is the UI language (English or French)?

## 20. Report back when finished

List the files you created. List every deviation from this brief and the reason. Give the
answers or the assumptions for section 19. Add a screenshot of each page.
