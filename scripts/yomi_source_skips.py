"""Keep source text intact when applying deterministic annotation skips."""

import re


KANGXI_RADICAL = re.compile(r"[\u2f00-\u2fd5]")
KANGXI_SKIP_KIND = "kangxi_radical"
KANGXI_SKIP_NOTE = "原文に康熙部首文字が含まれています。"


def mark_kangxi_radical_skips(doc):
    """Skip existing annotations while keeping them available for restoration."""
    skipped = []
    for row in doc["sentences"]:
        if row["status"] in {"draft", "boundary_review"} and KANGXI_RADICAL.search(row.get("text", "")):
            row.update(status_before_skip=row["status"], status="skip_source", source_skip_note=KANGXI_SKIP_NOTE)
            skipped.append(row["number"])
    return skipped
