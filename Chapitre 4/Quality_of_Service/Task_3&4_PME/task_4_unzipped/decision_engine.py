"""
decision_engine.py
==================
Turns a network prediction into a logical QoS profile choice.

This module knows NOTHING about the ML model. It only expects a plain
dictionary like this (the same columns as sample_predictions.csv):

    {
        "predicted_condition": "high_congestion",   # required
        "confidence": 0.87,                         # optional, 0.0 - 1.0
        "horizon_minutes": 15,                      # optional, > 0
        "timestamp": "2026-11-15T09:00:00",         # optional, informational
    }

When the real model is ready, convert its output into this dictionary and
call select_profile(). Nothing else needs to change.

Safety rule: if the prediction is missing, unreadable or not trusted, the
engine returns SAFE_DEFAULT, which never restricts traffic.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from qos_policies import (
    EMERGENCY,
    PROTECT_CRITICAL,
    SAFE_DEFAULT,
    STANDARD,
    QoSProfile,
    get_profile,
)

# Which profile each known condition maps to.
CONDITION_TO_PROFILE = {
    "normal": STANDARD,
    "high_congestion": PROTECT_CRITICAL,
    "severe_congestion": EMERGENCY,
}

# The model (or a wrapper) may explicitly say it has no usable prediction.
UNAVAILABLE = "unavailable"

# ASSUMPTION (adjustable): predictions with a confidence below this value are
# not trusted and lead to SAFE_DEFAULT. This number is a starting point, not
# a verified value - tune it once the real model's confidence is understood.
MIN_CONFIDENCE = 0.5


@dataclass
class Decision:
    """Result of the decision engine."""

    profile: QoSProfile   # the selected logical QoS profile
    condition: str        # normal / high_congestion / severe_congestion /
                          # unavailable / invalid / low_confidence
    explanation: str      # why this profile was chosen
    used_fallback: bool   # True when SAFE_DEFAULT was chosen as a fallback


def select_profile(prediction: Optional[Any]) -> Decision:
    """
    Choose a QoS profile from one prediction.

    Never raises an exception: any problem with the input results in the
    SAFE_DEFAULT profile plus an explanation of what was wrong.
    """
    # 1. Is there a prediction at all, and is it a dictionary?
    if prediction is None:
        return _fallback("unavailable", "No prediction was provided.")
    if not isinstance(prediction, dict):
        return _fallback(
            "invalid",
            f"Prediction must be a dictionary, got {type(prediction).__name__}.",
        )

    # 2. Read and validate the predicted condition.
    raw_condition = prediction.get("predicted_condition")
    if raw_condition is None:
        return _fallback("invalid", "Missing field 'predicted_condition'.")
    if not isinstance(raw_condition, str):
        return _fallback(
            "invalid",
            "'predicted_condition' must be text, "
            f"got {type(raw_condition).__name__}.",
        )

    # Ignore capital letters / spaces so "High_Congestion " still works.
    condition = raw_condition.strip().lower()

    if condition == UNAVAILABLE:
        return _fallback("unavailable", "The model reported 'unavailable'.")
    if condition not in CONDITION_TO_PROFILE:
        known = ", ".join(CONDITION_TO_PROFILE)
        return _fallback(
            "invalid",
            f"Unknown condition '{raw_condition}'. Expected one of: {known}.",
        )

    # 3. Validate the optional fields (only if they are present).
    confidence = prediction.get("confidence")
    horizon = prediction.get("horizon_minutes")

    if confidence is not None:
        if not _is_number(confidence) or not 0.0 <= confidence <= 1.0:
            return _fallback(
                "invalid",
                f"'confidence' must be a number between 0 and 1, got {confidence!r}.",
            )
    if horizon is not None:
        if not _is_number(horizon) or not horizon > 0:
            return _fallback(
                "invalid",
                f"'horizon_minutes' must be a positive number, got {horizon!r}.",
            )

    # 4. Do we trust the prediction enough to act on it?
    if confidence is not None and confidence < MIN_CONFIDENCE:
        return _fallback(
            "low_confidence",
            f"Confidence {confidence:.2f} is below the minimum "
            f"{MIN_CONFIDENCE:.2f}, so the '{condition}' prediction is not trusted.",
        )

    # 5. Everything is valid: pick the matching profile.
    profile_name = CONDITION_TO_PROFILE[condition]
    details = []
    if confidence is not None:
        details.append(f"confidence {confidence:.2f}")
    if horizon is not None:
        details.append(f"horizon {horizon} min")
    detail_text = f" ({', '.join(details)})" if details else ""

    explanation = (
        f"Predicted condition '{condition}'{detail_text} "
        f"-> profile {profile_name}."
    )
    return Decision(get_profile(profile_name), condition, explanation, False)


def _fallback(condition: str, reason: str) -> Decision:
    """Build the SAFE_DEFAULT decision with an explanation."""
    explanation = (
        f"{reason} Using {SAFE_DEFAULT}: traffic is not restricted "
        "because of missing or untrusted data."
    )
    return Decision(get_profile(SAFE_DEFAULT), condition, explanation, True)


def _is_number(value: Any) -> bool:
    """True for int/float. bool is excluded because True would count as 1."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)
