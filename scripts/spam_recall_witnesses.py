"""Locate passages reused from the immediate context of confirmed spam."""

import hashlib
import json
from pathlib import Path

from spam_copy_provenance import CopyIndex, compact


class ReviewedCampaignCopies:
    def __init__(self, path):
        self.path = Path(path)
        data = json.loads(self.path.read_bytes())
        self.revision = data["revision"]
        self.witnesses = {item["row"]: item for item in data["witnesses"]}
        if len(self.witnesses) != len(data["witnesses"]):
            raise ValueError("Repeated campaign witness")

    def receipt(self):
        return {
            "witnesses": len(self.witnesses),
            "sha256": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in (
                self.path, Path(__file__), Path(__file__).with_name("spam_copy_provenance.py"))},
        }

    def overlays(self, records):
        index = CopyIndex(records, partial=True)
        copies = index.match(self.witnesses.items())
        output = {}
        for row, matches in copies.items():
            text = records[row]["text"]
            spans = set()
            for match in matches:
                witness = self.witnesses[match["row"]]
                reviewed = compact(witness["center"])
                supported = {
                    (lo, hi) for lo, hi in match["exact_spans"]
                    if len(reviewed) >= 30 and (
                        compact(text[lo:hi]) in reviewed or reviewed in compact(text[lo:hi]))
                }
                if supported:
                    spans.update(supported)
            if spans:
                output[row] = {"copy-of-reviewed-campaign-passage": sorted(spans)}
        return output
