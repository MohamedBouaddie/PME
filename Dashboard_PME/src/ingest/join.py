"""Join ML samples to raw windows for timestamps and scenarios.

For a sample ``(run_id, fenetre = t)``:
- the **current** window ``(run_id, t)`` gives ``debut_utc`` and ``scenario``;
- the **target** window ``(run_id, t+1)`` gives ``target_debut_utc`` and
  ``target_scenario`` (predictions are plotted at the target window's time).

Raises ``ValueError`` if any row is unmatched. See brief section 5.2.
"""

from __future__ import annotations

import pandas as pd

_RAW_KEYS = ["run_id", "fenetre"]
_ADDED = ["debut_utc", "scenario", "target_debut_utc", "target_scenario"]


def join_ml_samples(raw: pd.DataFrame, ml: pd.DataFrame) -> pd.DataFrame:
    """Return ``ml`` with current- and target-window time/scenario attached."""
    # Own these columns: drop any pre-existing (e.g. empty placeholders in the DB)
    # so the merge cannot create _x/_y suffix collisions.
    ml = ml.drop(columns=[c for c in _ADDED if c in ml.columns])

    current = raw[[*_RAW_KEYS, "debut_utc", "scenario"]]

    target = raw[[*_RAW_KEYS, "debut_utc", "scenario"]].copy()
    target["fenetre"] = target["fenetre"] - 1  # sample t is predicted from row t+1
    target = target.rename(
        columns={"debut_utc": "target_debut_utc", "scenario": "target_scenario"}
    )

    out = ml.merge(current, on=_RAW_KEYS, how="left", validate="many_to_one")
    out = out.merge(target, on=_RAW_KEYS, how="left", validate="many_to_one")

    unmatched = out[["debut_utc", "target_debut_utc"]].isna().any(axis=1).sum()
    if unmatched:
        raise ValueError(f"join failed: {unmatched} of {len(out)} rows unmatched")
    return out
