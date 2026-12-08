"""
main.py
=======
Entry point. Loads a sample prediction, asks the decision engine for a QoS
profile and prints a readable report.

Usage:
    python main.py                 # use the LAST row of sample_predictions.csv
    python main.py --row 3         # use row 3 (1 = first data row)
    python main.py --all           # short summary of every row
    python main.py --csv my.csv    # use another CSV file
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from decision_engine import Decision, select_profile
from qos_policies import TrafficClass

SAMPLE_CSV = Path(__file__).with_name("sample_predictions.csv")
# "timestamp" is optional: the engine never reads it, it is only displayed.
REQUIRED_COLUMNS = ["predicted_condition", "confidence", "horizon_minutes"]


# --------------------------------------------------------------------------
# Loading sample data
# --------------------------------------------------------------------------
def load_predictions(csv_path: Path) -> List[Dict[str, Any]]:
    """
    Read predictions from a CSV file into a list of dictionaries.

    Numbers are converted to int/float. If a value cannot be converted it is
    kept as text, so the decision engine can report it as invalid instead of
    this loader crashing.
    """
    with open(csv_path, newline="", encoding="utf-8") as csv_file:
        reader = csv.DictReader(csv_file)
        found = reader.fieldnames or []
        missing = [col for col in REQUIRED_COLUMNS if col not in found]
        if missing:
            raise ValueError(
                f"CSV file is missing required column(s): {', '.join(missing)}"
            )
        return [_convert_row(row) for row in reader]


def _convert_row(row: Dict[str, Optional[str]]) -> Dict[str, Any]:
    """Convert the text values of one CSV row to proper types."""
    return {
        "timestamp": row.get("timestamp"),
        "predicted_condition": row.get("predicted_condition"),
        "confidence": _to_number(row.get("confidence"), float),
        "horizon_minutes": _to_number(row.get("horizon_minutes"), float),
    }


def _to_number(text: Optional[str], number_type: type) -> Any:
    """Convert text to int/float. Empty -> None. Unconvertible -> kept as text."""
    if text is None or text.strip() == "":
        return None
    try:
        return number_type(text.strip())
    except ValueError:
        return text.strip()


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------
def build_report(prediction: Optional[Dict[str, Any]], decision: Decision) -> str:
    """Build the full text report for one decision."""
    line = "=" * 70
    data = prediction if isinstance(prediction, dict) else {}
    profile = decision.profile

    lines = [
        line,
        " QoS DECISION REPORT  (logical decision, commands not applied)",
        line,
        "Prediction received",
        f"  Timestamp        : {data.get('timestamp', '-')}",
        f"  Condition        : {data.get('predicted_condition', '-')}",
        f"  Confidence       : {data.get('confidence', '-')}",
        f"  Horizon (min)    : {data.get('horizon_minutes', '-')}",
        "",
        "Decision",
        f"  Selected profile : {profile.name}",
        f"  Fallback used    : {'yes' if decision.used_fallback else 'no'}",
        f"  Explanation      : {decision.explanation}",
        f"  Profile summary  : {profile.description}",
        "",
        "Logical actions per traffic class",
    ]

    for traffic_class in TrafficClass:
        treatment = profile.treatments[traffic_class]
        lines.append(f"  {traffic_class.value:<14} -> {treatment.level}: "
                     f"{treatment.description}")
        lines.append(
            "      bandwidth %: "
            f"{_show(treatment.bandwidth_percent)} | DSCP: {_show(treatment.dscp)}"
            f" | police kbps: {_show(treatment.police_rate_kbps)}"
            f" | queue limit: {_show(treatment.queue_limit_packets)}"
        )

    lines.append("")
    if profile.cisco_commands:
        lines.append("Cisco IOS commands (verify before use):")
        lines.extend(f"  {command}" for command in profile.cisco_commands)
    else:
        lines.append(
            "Cisco IOS commands: none (not verified in Packet Tracer yet).")
    lines += [
        "",
        "NOTE: This is a LOGICAL decision. Nothing has been applied to any device.",
        line,
    ]
    return "\n".join(lines)


def build_summary_table(predictions: List[Dict[str, Any]]) -> str:
    """Build a short one-line-per-prediction summary."""
    header = f"{'timestamp':<21}{'condition':<19}{'confidence':<12}{'profile'}"
    rows = [header, "-" * 70]
    for prediction in predictions:
        decision = select_profile(prediction)
        rows.append(
            f"{str(prediction.get('timestamp', '-')):<21}"
            f"{str(prediction.get('predicted_condition', '-')):<19}"
            f"{str(prediction.get('confidence', '-')):<12}"
            f"{decision.profile.name}"
            f"{'  (fallback)' if decision.used_fallback else ''}"
        )
    return "\n".join(rows)


def _show(value: Optional[int]) -> str:
    """Display None as 'unset'."""
    return "unset" if value is None else str(value)


# --------------------------------------------------------------------------
# Program entry
# --------------------------------------------------------------------------
def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="QoS decision engine (Task 4.1)")
    parser.add_argument("--csv", default=str(SAMPLE_CSV),
                        help="predictions CSV file")
    parser.add_argument("--row", type=int,
                        help="1-based data row (default: last)")
    parser.add_argument("--all", action="store_true",
                        help="summarise every row")
    args = parser.parse_args(argv)

    try:
        predictions = load_predictions(Path(args.csv))
    except FileNotFoundError:
        print(f"Error: file not found: {args.csv}", file=sys.stderr)
        return 1
    except ValueError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1

    if args.all:
        print(build_summary_table(predictions))
        return 0

    if not predictions:
        # An empty file means "no prediction": the engine falls back safely.
        selected = None
    else:
        row_number = args.row if args.row is not None else len(predictions)
        if not 1 <= row_number <= len(predictions):
            print(f"Error: --row must be between 1 and {len(predictions)}.",
                  file=sys.stderr)
            return 1
        selected = predictions[row_number - 1]

    print(build_report(selected, select_profile(selected)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
