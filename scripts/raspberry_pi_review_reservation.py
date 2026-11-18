"""Prior review reservation for one public device-setup source, bound before reading it."""
import hashlib
import json
from pathlib import Path

import source_snapshot as source


PATH = Path(__file__).resolve().parents[1] / "docs/raspberry-pi-review-reservation.json"
SHA256 = "74c271c3d0379a016b2b7638ffc18dfa12d45569da0e3ebd8d5161d0c38708ac"
POLICY = "b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6"


def load():
    raw = PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SHA256:
        raise ValueError("The pre-review Raspberry Pi reservation has changed")
    data = json.loads(raw)
    if (data["source"] != source.REVISION or data["precision"] != POLICY
            or data["format"] != "ja-yomi-verified-device-source-review-v1"
            or data["shortlisted_centers"] != 2 or not 0 < data["reserved_rows"] <= 32):
        raise ValueError("Unexpected Raspberry Pi review reservation")
    return data


def reserved_rows():
    data = load()
    start = data["first_reserved_row"]
    return frozenset(range(start, start + data["reserved_rows"]))
