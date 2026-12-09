"""Configuration loading.

Reads `config.yaml` (see docs/DASHBOARD_AGENT_BRIEF.md section 14) and exposes it to
the rest of the app. No constant should be hard-coded elsewhere.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.yaml"


def load_config(path: str | Path = CONFIG_PATH) -> dict[str, Any]:
    """Load and return the YAML configuration as a dictionary."""
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


__all__ = ["CONFIG_PATH", "load_config"]
