# Specialist spellings in an independent reserved frame

The control frame contained one naturally selected Q5 sentence with **データベース監査**, one with **セル・ライブラリ**, and two with **脚本** on two sites. The seven other exact spellings had zero matches, including **地方交付税**, **文字コード** and **時代考証**. A separate contextual review confirmed the substantive uses of the first two terms. One sentence classifies database safeguards and the other explains the effect of finer semiconductor process nodes on cell libraries. This check uses only historically reserved pages and estimates no corpus-wide prevalence. [Counts for all ten spellings and accepted occurrence commitments](reserved-specialist-spellings.json)

All 27 original groups on nine shards were disjoint from both the earlier 33-group discovery study and the final rejection groups. Removing 26 approved supplement pages left 6,886 of the original 6,912 reserved rows. Among those, 1,773 pages had 3,696 saved Q5 centers. The independent whole-page display checks admitted 1,734 pages and 3,616 centers across all 27 groups. Counts measure selected sentences containing the exact spelling, pages with a hit and coarse sites with a hit.

The display checks withheld 39 pages containing 80 saved centers because other text on those pages triggered the privacy screens. All 3,696 centers were checked against both original withheld character ranges and withheld fragment indices. None intersected either mask. Replaying the full pinned Q4 and Q5 selectors on all 39 pages reproduced their saved ordered decisions exactly.

Run the following from the repository root. Each center is verified against its original offsets and surface digest. The aggregate includes only the two accepted centers’ stable identifier hashes. The optional `--show データベース監査 セル・ライブラリ` mode replaces `--output FILE` and displays their checked contexts in the terminal for authorized review.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
python="$state/runtime/selection-py311/bin/python"
/usr/bin/nice -n 10 "$python" -B scripts/reserved_specialist_spellings.py \
    "$state" --output /tmp/reserved-specialist-spellings.json
```

After freeze, the existing offline witness checker can test either accepted occurrence for membership in a verified final inventory. Pass the `confirmed_sentence_id_sha256` values as single-element tuples to `find_observed(directory, inventory, witnesses)`. It checks the logical shard hashes and reads only local occurrence metadata. [Source replay](../scripts/reserved_specialist_spellings.py) · [Offline membership check](../scripts/publisher_witness_retention.py)

## Survival under the configured assembly

Each reviewed sentence was present in a committed Q5 block, passed its completed line-wrap mask, and passed the locality matcher on its original page. Each exact surface occurred once among all 3,497,082 Q4 occurrences and had zero matches in the 65 approved web additions. Q5 selects from Q4, so each sentence has at most one occurrence competing for the three places under the repetition cap. [Original proof](reserved-specialist-preassembly-proof.json)

The production assembly at `82027b49b763c0e8c85b7855d23be3f9404f86e8` adds a check for two individually reviewed malformed occurrences. Neither signed omission shares an occurrence ID or surface digest with either specialist witness. Both original Q5 entries passed the production omission check. These results guarantee that the configured recipe keeps both specialist sentences. The completed inventory will provide the final membership check described above. [Reviewed omissions](reviewed-malformed-omissions.json) · [Production assembly order](reproduce-selection.md#select-and-assemble-the-sentences)

To reproduce the original receipt, use revision `8deb1d424cc8ad95cb1f147f87d0197c694fd022`. The verifier checks the assembler's exact file hash. It scans local selection metadata and retrieves the two previously approved pages. Run from the repository root with `state` and `python` set as above.

```sh
replay=$(mktemp -d)
git archive 8deb1d4 scripts docs | tar -x -C "$replay"
/usr/bin/nice -n 10 "$python" -B "$replay/scripts/specialist_preassembly_proof.py" \
    "$state" --output "$replay/proof.json"
cmp "$replay/proof.json" "$replay/docs/reserved-specialist-preassembly-proof.json"
```

The additional check needs only the two sets of published occurrence hashes. It can be repeated offline.

```sh
git show 82027b4:docs/reviewed-malformed-omissions.json > "$replay/omissions.json"
"$python" - "$replay" <<'PYTHON'
import json
from pathlib import Path
import sys

folder = Path(sys.argv[1])
prior = json.loads((folder / "docs/reserved-specialist-spellings.json").read_bytes())
omissions = json.loads((folder / "omissions.json").read_bytes())
witnesses = set(prior["reviewed_positives"]["confirmed_sentence_id_sha256"].values())
removed = {entry["sentence_id_sha256"] for entry in omissions["entries"]}
assert prior["q5_policy"] == omissions["precision_policy_sha256"]
assert prior["source_revision"] == omissions["source_revision"]
assert len(witnesses) == len(removed) == 2 and witnesses.isdisjoint(removed)
print("Two specialist witnesses checked, zero occurrence overlaps.")
PYTHON
```
