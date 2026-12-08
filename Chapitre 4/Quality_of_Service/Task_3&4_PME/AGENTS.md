# AGENTS.md

Student deliverable (ENSAM Rabat): intelligent network for a private clinic. This folder contains the independent QoS engine and one Packet Tracer topology. There is no git repo, CI, linter, `requirements.txt`, or package structure — do not add them.

```
task_4_unzipped/          Python QoS decision engine (stdlib only, flat imports)
Clinique_clinique_com_ACL_OFF_TEST.pkt   Cisco Packet Tracer (binary, manual use)
```

The single Packet Tracer file is stored next to task_4_unzipped/.

## QoS engine (`task_4_unzipped/`)

Flat modules, no package, so **run from inside that directory**:

```bash
python main.py            # report for the last row of sample_predictions.csv
python main.py --row 3    # 1-based data row
python main.py --all      # one-line summary per row
python main.py --csv x.csv
python -m unittest -v     # full suite
```

Pipeline: `main.py` loads CSV → `decision_engine.select_profile(prediction)` → `qos_policies` profile → report text. `select_profile` **never raises**: anything invalid returns `SAFE_DEFAULT` (fallback). Keep that invariant.

Input contract (keys, not ML-native):
- `predicted_condition` required, one of `normal`, `high_congestion`, `severe_congestion`, `unavailable` (case/space insensitive).
- `confidence` optional 0–1; below `MIN_CONFIDENCE` (0.5) → `SAFE_DEFAULT`.
- `horizon_minutes` optional > 0.
- `SAFE_DEFAULT` must never restrict traffic — a test enforces this.

Known state you will otherwise misread:
- The suite is green (24 tests). `test_no_invented_numeric_values` asserts the numeric QoS fields stay `None`; `test_generated_commands_switch_profiles_safely` asserts each block detaches all four known policies before attaching. Do not empty `cisco_commands`.
- CSV input: only `predicted_condition` is required; `confidence`, `horizon_minutes` (parsed as `float`) and `timestamp` are optional.
- Numeric QoS fields (`bandwidth_percent`, `dscp`, `police_rate_kbps`, `queue_limit_packets`) are intentionally `None`. The percentages in `README.md` describe the **Packet Tracer** config, not Python values.
- Python only prints Cisco commands; nothing is applied to a device. Don't write code that pretends to configure the switch.

## ML pipeline

Livrables_IA and an ML adapter are outside this archive. The engine consumes a categorical condition. A throughput prediction in Mbps needs a separate mapping before use.
