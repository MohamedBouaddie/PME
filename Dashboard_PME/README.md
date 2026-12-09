# Monitoring and Decision-Support Dashboard: PME Network (INDIA, ENSAM Rabat)

This dashboard connects three data sources:

- Real measurements from a local UDP test bench
- AI model predictions (Random Forest)
- QoS optimization actions and before/after campaign results

## Status

The pipeline is complete and all data is real. It executes these steps:

1. Ingest raw measurement files
2. Join ML samples to raw windows
3. Load the model and score every sample
4. Compute analysis (KPIs, alerts, before/after comparison)
5. Store results in SQLite

The Streamlit app displays all 6 pages with real data.

### Pages

1. **Overview** — Global KPIs, throughput/RTT/loss time series, scenario medians
2. **Predictions** — Model vs persistence scores, real vs predicted time series, residuals
3. **Alerts** — Configurable threshold alerts with counters and detailed table
4. **Optimisation** — QoS actions stacked by class, policy timeline (24 real actions)
5. **Avant / Après** — Grouped bars per QoS metric with p-values (52 real measurements, 12 summary rows)
6. **Données & Limites** — Test bench specs, model card, 7 explicit limitations, data lineage

### Quickstart

**Linux / macOS / Git Bash:**
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .                # makes the `src` package importable

python scripts/run_pipeline.py
streamlit run app/main.py
pytest -q
ruff check .
```

**Windows CMD:**
```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .

python scripts\run_pipeline.py
streamlit run app\main.py
pytest -q
ruff check .
```

**Windows PowerShell:**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install -e .

python scripts\run_pipeline.py
streamlit run app\main.py
pytest -q
ruff check .
```

## Repository Layout

```
.
├── README.md
├── LICENSE
├── pyproject.toml      # package metadata, ruff and pytest config
├── requirements.txt
├── requirements-dev.txt
├── requirements.lock.txt
├── config.yaml
├── .github/workflows/  # ci.yml: lint and test
├── docs/               # DASHBOARD_AGENT_BRIEF.md (specification), dashboard_rapport.pdf, dashboard_rapport.docx
├── app/                # Streamlit multipage app (layout only)
│   ├── main.py
│   └── pages/          # 1_Overview.py ... 6_Data_and_Limitations.py
├── src/                # all computation
│   ├── config.py
│   ├── schemas.py
│   ├── ingest/         # csv_loader.py, join.py, prometheus_client.py
│   ├── storage/        # database.py, repository.py
│   ├── model/          # loader.py, predict.py
│   ├── analysis/       # kpis.py, alerts.py, comparison.py
│   └── viz/            # charts.py
├── data/
│   ├── raw/            # real input files
│   ├── reference/      # resultats.md, protocole.txt (test oracles)
│   ├── sample/         # synthetic placeholders (unused when real data present)
│   └── processed/      # network.db, rejected_rows.csv
├── models/             # modele_final.pkl, resultats_generale.txt, model_card.json
├── scripts/            # run_pipeline.py, generate_placeholder_qos_data.py
└── tests/
```

## Setup

Use **Python 3.14** (matches the project environment). The package `scikit-learn==1.9.1` has wheels for it.

**Linux / macOS / Git Bash:**
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .

python scripts/run_pipeline.py
streamlit run app/main.py
```

**Windows CMD:**
```cmd
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pip install -e .

python scripts\run_pipeline.py
streamlit run app\main.py
```

**Windows PowerShell:**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install -e .

python scripts\run_pipeline.py
streamlit run app\main.py
```

The editable install (`-e .`) puts the `src` package on the path. Run it once per environment.

For a runtime-only environment, install `requirements.txt`.
For exact versions of the validated environment, install `requirements.lock.txt`.

## Data Contracts

- Real inputs and their location: see `config.yaml` and `src/ingest/csv_loader.py`
- Input schemas: defined in `src/schemas.py`
- The pipeline reads `data/raw/` when files are present; falls back to `data/sample/` otherwise
- Real files for Optimisation and Avant/Après are already present in `data/raw/`

## Model

The dashboard uses a pre-trained Random Forest model. It **never retrains or tunes** the model.

- **Type:** scikit-learn `RandomForestRegressor` with `n_estimators=100`, `max_depth=None`, `min_samples_leaf=1`, `random_state=42`
- **Target:** echo throughput of the next window, in Mbit/s (`cible_debit_echo_t_plus_1_mbps`)
- **Inputs:** 18 lag features (see `src/schemas.py`); `model.feature_names_in_` is the source of truth
- **Source:** `models/modele_final.pkl`, loaded by `src/model/loader.py` (cached). The loader verifies the scikit-learn version matches the pin (`scikit-learn==1.9.1`)
- **Baseline:** persistence rule ("next = last observed"). The dashboard computes it alongside the model

**Key result:** the Random Forest **does not beat** the persistence baseline out of sample. The dashboard shows this transparently. Training scores are in-sample only.

| Partition | n | RF MAE | RF RMSE | Baseline MAE |
|---|---:|---:|---:|---:|
| entrainement | 84 | 0.308 | 0.420 | 0.569 |
| validation | 21 | 0.645 | 0.848 | 0.290 |
| test | 21 | 0.809 | 1.120 | 0.468 |

## Development

- Lint: `ruff check .` (rules in `pyproject.toml`)
- Test: `pytest -q`
- CI: `.github/workflows/ci.yml` runs `ruff check .` and `pytest -q` on every push and PR

## Security

The app loads the model with `joblib`. Unpickling executes code from the file. Load the model from trusted sources only. Do not unpickle a file from an untrusted source.

## License

MIT. See [LICENSE](./LICENSE).