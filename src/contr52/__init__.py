"""Contr52: a bridge robot for the Brill daily events, built on Creole."""

import os
from pathlib import Path

__version__ = "0.1.0"
ROOT = Path(__file__).resolve().parents[2]
MODELS = Path(os.environ.get("CONTR52_MODELS", ROOT / "models"))
