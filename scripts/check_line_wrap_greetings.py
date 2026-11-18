"""Post-review exact standalone-greeting count in the unchanged enriched frame."""
import argparse
import json
from collections import Counter
from pathlib import Path

import line_wrap_enriched_frame as frame
import validate_line_wrap_enriched as study


def measure(directory):
    state, selected = study.prepare(directory)
    meta = state[0]
    reviewed = Counter(c.context[0][c.index - 1].text for _, c in selected["rule_positive"])
    return {"frame_sha256": meta["frame_sha256"], "rule_sha256": frame.RULE, "policy": meta["policy"],
            "source_documents": meta["counts"]["source_documents"],
            "saved_occurrences": meta["counts"]["saved_occurrences"],
            "cleared_rule_occurrences": meta["counts"]["rule_positive_occurrences"],
            "reviewed_rule_documents": len(selected["rule_positive"]),
            "forms": {form: {"cleared_occurrences": meta["counts"].get(f"postreview_standalone_{form}", 0),
                             "reviewed_documents": reviewed[form]} for form in ("こんにちは", "こんばんは")}}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--output", required=True, type=Path)
    args = cli.parse_args()
    args.output.write_text(json.dumps(measure(args.directory), ensure_ascii=False, indent=2, sort_keys=True) + "\n")
