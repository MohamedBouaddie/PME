# Task 4.1 – QoS & Optimization Engine

**Version 2 – Python Decision Engine and Cisco QoS Configuration**

This project implements a QoS decision engine that receives a network traffic prediction, selects an appropriate QoS profile, and generates the corresponding Cisco configuration commands.

The objective is to adapt network traffic treatment according to the predicted network condition.

## Architecture

```text
AI Model → Prediction → Decision Engine → QoS Profile → Cisco Commands
(teammate)   (dict)    decision_engine.py  qos_policies.py   (manual application)
```

**Important:** Python generates the Cisco commands but does not connect to the switch or execute them automatically. The commands must be applied manually in Cisco Packet Tracer.

The project documentation targets a Catalyst 3560-24PS switch. Actual traffic classification and performance improvements still need to be validated through the team's network scenarios.

## Requirements

- Python 3.8+
- Python standard library only (this folder)
- No additional packages required for the engine or its tests

## How to run

Run these commands from inside the project folder:

```bash
python main.py              # Report for the last row of sample_predictions.csv
python main.py --row 3      # Report for row 3 (1 = first data row)
python main.py --all        # Summary of every prediction
python main.py --csv x.csv  # Use another CSV file with the same columns
```

### CSV format

| Column                | Required | Accepted values                                        |
| --------------------- | -------- | ------------------------------------------------------ |
| `predicted_condition` | yes      | `normal`, `high_congestion`, `severe_congestion`, `unavailable` (case and surrounding spaces ignored) |
| `confidence`          | no       | number between 0 and 1; below `0.5` triggers `SAFE_DEFAULT`; empty means "trusted" |
| `horizon_minutes`     | no       | positive number, integer or float (e.g. `15` or `15.5`) |
| `timestamp`           | no       | any text; displayed only, never used by the engine      |

Extra columns are ignored. Empty optional cells are treated as "not given".

## How to run the tests

```bash
python -m unittest -v
```

Alternatively:

```bash
python test_decisions.py
```

## Project files

| File                     | Purpose                                                                                           |
| ------------------------ | ------------------------------------------------------------------------------------------------- |
| `main.py`                | Entry point: loads predictions, calls the decision engine and displays the QoS decision report.   |
| `decision_engine.py`     | Validates predictions and selects the appropriate QoS profile using `select_profile(prediction)`. |
| `qos_policies.py`        | Defines traffic classes, QoS profiles and their corresponding Cisco commands.                     |
| `test_decisions.py`      | Unit tests for the decision engine.                                                               |
| `sample_predictions.csv` | Sample network predictions used to test the engine.                                               |

## Decision rules

The decision engine maps each predicted network condition to a QoS profile:

| Predicted condition                           | Selected profile   | Purpose                                                         |
| --------------------------------------------- | ------------------ | --------------------------------------------------------------- |
| `normal`                                      | `STANDARD`         | Normal network operation.                                       |
| `high_congestion`                             | `PROTECT_CRITICAL` | Reduces the bandwidth allocation for visitor traffic.           |
| `severe_congestion`                           | `EMERGENCY`        | Gives greater bandwidth allocation to critical medical traffic. |
| Missing, invalid or low-confidence prediction | `SAFE_DEFAULT`     | Uses a fallback QoS profile.                                    |

### Prediction validation

The engine checks that:

- The prediction is a dictionary.
- `predicted_condition` is present and recognized.
- `confidence` is within the range 0–1.
- `horizon_minutes` is a positive number.

Invalid predictions result in `SAFE_DEFAULT`, with an explanation of the reason.

**Confidence threshold:** Predictions with a confidence lower than `0.5` are considered unreliable and trigger `SAFE_DEFAULT`. This threshold is defined by `MIN_CONFIDENCE` in `decision_engine.py` and can be adjusted with the ML teammate.

## Cisco QoS implementation

The Cisco configuration uses four main elements:

1. **ACL (Access Control List):** Identifies packets using their source and destination IP addresses.
2. **Class-map:** Groups packets that match an ACL.
3. **Policy-map:** Defines how each traffic class is treated, including its bandwidth allocation.
4. **Service-policy:** Attaches a QoS policy to a switch interface.

### Implemented traffic classification

The Packet Tracer configuration uses the following ACLs and class-maps:

| Cisco class-map    | Identified traffic                   | VLANs             |
| ------------------ | ------------------------------------ | ----------------- |
| `CM-NON-ESSENTIAL` | Visitor traffic                      | VLAN 20           |
| `CM-CRITICAL`      | Medical department traffic           | VLANs 30, 40, 50  |
| `CM-ADMIN`         | Administrative traffic               | VLAN 10           |
| `class-default`    | Traffic not matched by another class | Remaining traffic |

**Note:** The ACLs identify traffic based on IP subnets, not individual applications. For example, `CM-CRITICAL` identifies traffic involving the medical VLANs; it does not distinguish between specific medical applications.

The Python traffic categories and Cisco class-maps serve related but different purposes. They should not be considered a one-to-one mapping.

### Configured QoS profiles

The following bandwidth allocations are documented for Packet Tracer:

| QoS profile        | Critical | Admin | Visitors | Class-default |
| ------------------ | -------: | ----: | -------: | ------------: |
| `STANDARD`         |        — |     — |      10% |           65% |
| `PROTECT_CRITICAL` |       50% |     — |       5% |           65% |
| `EMERGENCY`        |      40% |   10% |       5% |           10% |
| `SAFE_DEFAULT`     |        — |     — |      10% |           65% |

A dash means that the class is not explicitly defined in that particular policy.

The `PROTECT_CRITICAL` critical allocation (50%) was re-verified on the switch: the policy-map contains `CM-CRITICAL` with `bandwidth percent 50`. The other percentages in this table come from earlier documentation and must be re-checked in Packet Tracer before they are quoted as fact.

The command `bandwidth percent` defines a bandwidth allocation for a class within the QoS policy. It does not guarantee a fixed throughput or automatically limit traffic to that percentage.

### Interface application

The QoS policies are attached to the physical interfaces of the core switch:

- `FastEthernet 0/1`: Connection toward the access switch.
- `FastEthernet 0/2`: Connection toward the server-room switch.

Example:

```cisco
interface fastEthernet 0/1
 service-policy output EMERGENCY
```

The `output` keyword means that the policy applies to traffic leaving the specified interface.

When changing profiles, the currently attached service-policy must first be removed before attaching the new one. The generated blocks in `qos_policies.py` do this automatically: for each interface they issue `no service-policy output <name>` for all four known profiles, then attach the selected one. That makes the block safe to apply while another profile is already active.

## Python and Cisco integration

The Python engine and Cisco configuration work together through generated commands:

1. The engine receives a network prediction.
2. It validates the prediction.
3. It selects a QoS profile.
4. The corresponding Cisco commands are generated and displayed in the report.
5. The user or network administrator manually applies the commands to the switch.

**Automatic configuration is not implemented.** Python does not communicate directly with Cisco Packet Tracer.

## Tests and verification

The following Python execution scenarios have been checked:

| Prediction          | Confidence | Expected result    |
| ------------------- | ---------: | ------------------ |
| `normal`            |       0.95 | `STANDARD`         |
| `high_congestion`   |       0.82 | `PROTECT_CRITICAL` |
| `high_congestion`   |       0.30 | `SAFE_DEFAULT`     |
| `severe_congestion` |       0.88 | `EMERGENCY`        |

The tested commands successfully produced the expected profiles and corresponding Cisco command output.

`python -m unittest -v` runs 24 tests covering profile selection, fallback behaviour, the CSV loader, and the generated command blocks; all 24 pass.

The project notes list the following Packet Tracer configuration elements. This revision did not validate them in the simulator:

- ACLs 120, 130 and 131.
- Class-maps for visitor, critical medical and administrative traffic.
- The four QoS policy-maps.
- Service-policy attachment to `FastEthernet 0/1` and `FastEthernet 0/2`.

**Remaining validation:** The team must test the different network scenarios and verify that the intended traffic is correctly classified and that the QoS policies produce the expected network behavior. Performance comparisons and before/after measurements are part of the team's scenario testing.

## Connecting the real ML model

The engine itself stays independent of the ML model: it only consumes a dictionary with the expected fields.

This archive does not include Livrables_IA or an ML adapter. Connecting a throughput model requires a separate mapping from Mbps and current measurements to the categorical prediction contract. The example uses explicit sample values.

```python
from decision_engine import select_profile

prediction = {
    "predicted_condition": "high_congestion",
    "confidence": 0.87,
    "horizon_minutes": 15,
}

decision = select_profile(prediction)

print(decision.profile.name)
print(decision.explanation)
```

Expected profile:

```text
PROTECT_CRITICAL
```

If the ML model uses different labels or field names, they can be adapted through a conversion function before calling `select_profile()` — that is what the adapter above does.

## Possible future improvements

1. Run the adapter and `main.py` in one workflow so the report is produced from live measurements.
2. Validate traffic classification through the team's network scenarios.
3. Compare network behavior under different QoS profiles.
4. Explore automatic Cisco configuration through a suitable network management interface.

---

**Project:** Intelligent Network Implementation for a Private Clinic  
**Task:** 4.1 – QoS & Optimization Engine  
**Institution:** ENSAM Rabat
