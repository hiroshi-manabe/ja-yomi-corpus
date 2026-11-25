"""Locate the private data used by the corpus tools."""
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def data_root():
    configured = os.environ.get("YOMI_DATA_DIR")
    if not configured:
        return ROOT / "local-data"
    return ROOT / Path(configured).expanduser()
