"""Shortlist selected passages whose meanings do not fit their nearby text."""

import argparse
import hashlib
import json
from pathlib import Path

from semantic_spam_study import Encoder
from selection_manifest import _publish


def rank(rows, encoder):
    windows = []
    for row in rows:
        for span in row["passages"]:
            center = span["text"].strip()
            left = span["before"].strip()[-95:]
            right = span["after"].strip()[:95]
            if min(len(left), len(right)) >= 45 and 32 <= len(center) <= 260:
                windows.append((row["row"], span, (left, center, right)))
    distinct = list(dict.fromkeys(text for _, _, texts in windows for text in texts))
    vectors = {}
    for start in range(0, len(distinct), 480):
        batch = distinct[start:start + 480]
        vectors.update(zip(batch, encoder.encode(batch), strict=True))
    results = []
    for row, span, (l, c, r) in windows:
        left, center, right = (vectors[text] for text in (l, c, r))
        context_fit = max(float(left @ center), float(center @ right))
        results.append({
            "row": row,
            "span": span,
            "near": context_fit,
            "gap": float(left @ right) - context_fit,
        })
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draw", type=Path, help="Frozen local survivor draw")
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", type=Path, required=True, help="Pinned local Ruri model directory")
    args = parser.parse_args()
    raw = args.draw.read_bytes()
    results = rank(json.loads(raw), Encoder(args.model))
    receipt = {"input_sha256": hashlib.sha256(raw).hexdigest(), "scores": results}
    _publish(args.output, (json.dumps(receipt, ensure_ascii=False) + "\n").encode())
    print(f"Ranked {len(results)} selected passages from {len({r['row'] for r in results})} pages")


if __name__ == "__main__":
    main()
