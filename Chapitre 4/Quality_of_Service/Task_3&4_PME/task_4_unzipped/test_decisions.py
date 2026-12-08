"""
Tests for the QoS decision engine. Run with:

    python -m unittest -v
"""

import tempfile
import unittest
from pathlib import Path

from decision_engine import MIN_CONFIDENCE, select_profile
from main import SAMPLE_CSV, build_report, load_predictions
from qos_policies import (
    EMERGENCY,
    LEVEL_STANDARD,
    PROFILES,
    PROFILE_NAMES,
    PROTECT_CRITICAL,
    SAFE_DEFAULT,
    STANDARD,
    TrafficClass,
)


def make_prediction(condition, confidence=0.9, horizon=15):
    """Helper that builds a valid prediction dictionary."""
    return {
        "timestamp": "2026-11-15T09:00:00",
        "predicted_condition": condition,
        "confidence": confidence,
        "horizon_minutes": horizon,
    }


class TestProfileSelection(unittest.TestCase):
    def test_normal_selects_standard(self):
        decision = select_profile(make_prediction("normal"))
        self.assertEqual(decision.profile.name, STANDARD)
        self.assertFalse(decision.used_fallback)

    def test_high_congestion_selects_protect_critical(self):
        decision = select_profile(make_prediction("high_congestion"))
        self.assertEqual(decision.profile.name, PROTECT_CRITICAL)

    def test_severe_congestion_selects_emergency(self):
        decision = select_profile(make_prediction("severe_congestion"))
        self.assertEqual(decision.profile.name, EMERGENCY)

    def test_condition_is_case_and_space_insensitive(self):
        decision = select_profile(make_prediction("  High_Congestion "))
        self.assertEqual(decision.profile.name, PROTECT_CRITICAL)

    def test_optional_fields_may_be_absent(self):
        decision = select_profile({"predicted_condition": "normal"})
        self.assertEqual(decision.profile.name, STANDARD)


class TestFallbackToSafeDefault(unittest.TestCase):
    def assert_safe_default(self, prediction):
        decision = select_profile(prediction)
        self.assertEqual(decision.profile.name, SAFE_DEFAULT)
        self.assertTrue(decision.used_fallback)
        self.assertTrue(decision.explanation)  # always explains why

    def test_missing_prediction(self):
        self.assert_safe_default(None)

    def test_missing_condition_field(self):
        self.assert_safe_default({"confidence": 0.9})

    def test_unavailable_condition(self):
        self.assert_safe_default(make_prediction("unavailable"))

    def test_unknown_condition(self):
        self.assert_safe_default(make_prediction("super_duper_congestion"))

    def test_condition_wrong_type(self):
        self.assert_safe_default(make_prediction(123))

    def test_confidence_out_of_range(self):
        self.assert_safe_default(make_prediction("normal", confidence=1.5))
        self.assert_safe_default(make_prediction("normal", confidence=-0.1))

    def test_confidence_not_a_number(self):
        self.assert_safe_default(make_prediction("normal", confidence="high"))
        self.assert_safe_default(make_prediction("normal", confidence=True))

    def test_invalid_horizon(self):
        self.assert_safe_default(make_prediction("normal", horizon=0))
        self.assert_safe_default(make_prediction("normal", horizon="soon"))

    def test_low_confidence_is_not_trusted(self):
        low = MIN_CONFIDENCE - 0.01
        self.assert_safe_default(make_prediction("severe_congestion", confidence=low))


class TestInvalidInputDoesNotCrash(unittest.TestCase):
    def test_weird_inputs_return_a_decision(self):
        weird_inputs = [
            "", "normal", 42, 3.14, True, [], ["normal"], (), {}, set(),
            {"predicted_condition": None},
            {"predicted_condition": ["normal"]},
            {"predicted_condition": "normal", "confidence": float("nan")},
            {"predicted_condition": "normal", "confidence": float("inf")},
            {"predicted_condition": "normal", "horizon_minutes": float("nan")},
            object(),
        ]
        for value in weird_inputs:
            with self.subTest(value=value):
                decision = select_profile(value)  # must not raise
                self.assertIsNotNone(decision.profile)


class TestProfileDefinitions(unittest.TestCase):
    def test_every_profile_covers_every_traffic_class(self):
        for profile in PROFILES.values():
            for traffic_class in TrafficClass:
                self.assertIn(traffic_class, profile.treatments)

    def test_safe_default_never_restricts_traffic(self):
        safe = PROFILES[SAFE_DEFAULT]
        self.assertEqual(safe.treatments[TrafficClass.NORMAL].level, LEVEL_STANDARD)
        self.assertEqual(
            safe.treatments[TrafficClass.NON_ESSENTIAL].level, LEVEL_STANDARD)

    def test_no_invented_numeric_values(self):
        for profile in PROFILES.values():
            for treatment in profile.treatments.values():
                self.assertIsNone(treatment.bandwidth_percent)
                self.assertIsNone(treatment.dscp)
                self.assertIsNone(treatment.police_rate_kbps)
                self.assertIsNone(treatment.queue_limit_packets)

    def test_generated_commands_switch_profiles_safely(self):
        for profile in PROFILES.values():
            commands = profile.cisco_commands
            attach = f"service-policy output {profile.name}"
            self.assertEqual(commands[0], "configure terminal")
            self.assertEqual(commands[-1], "end")
            # Attached on both interfaces, after removing every known policy.
            self.assertEqual(commands.count(attach), 2)
            removals = [c for c in commands
                        if c.startswith("no service-policy output ")]
            self.assertEqual(len(removals), 2 * len(PROFILE_NAMES))


class TestMainHelpers(unittest.TestCase):
    def test_sample_csv_loads_and_has_required_conditions(self):
        predictions = load_predictions(SAMPLE_CSV)
        conditions = {row["predicted_condition"] for row in predictions}
        self.assertTrue(
            {"normal", "high_congestion", "severe_congestion"} <= conditions)

    def test_bad_csv_values_do_not_crash(self):
        csv_text = (
            "timestamp,predicted_condition,confidence,horizon_minutes\n"
            "t1,normal,abc,15\n"
            "t2,normal,0.9,\n"
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.csv"
            path.write_text(csv_text, encoding="utf-8")
            rows = load_predictions(path)
        self.assertEqual(select_profile(rows[0]).profile.name, SAFE_DEFAULT)
        self.assertEqual(select_profile(rows[1]).profile.name, STANDARD)

    def test_csv_with_missing_column_gives_clear_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.csv"
            path.write_text("timestamp,confidence\nt1,0.9\n", encoding="utf-8")
            with self.assertRaises(ValueError) as context:
                load_predictions(path)
        self.assertIn("predicted_condition", str(context.exception))

    def test_csv_without_timestamp_and_float_horizon(self):
        csv_text = (
            "predicted_condition,confidence,horizon_minutes\n"
            "normal,0.9,15.5\n"
        )
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "no_timestamp.csv"
            path.write_text(csv_text, encoding="utf-8")
            rows = load_predictions(path)
        self.assertIsNone(rows[0]["timestamp"])
        self.assertEqual(rows[0]["horizon_minutes"], 15.5)
        self.assertEqual(select_profile(rows[0]).profile.name, STANDARD)

    def test_report_works_for_missing_prediction(self):
        report = build_report(None, select_profile(None))
        self.assertIn(SAFE_DEFAULT, report)
        self.assertIn("Nothing has been applied", report)


if __name__ == "__main__":
    unittest.main()
