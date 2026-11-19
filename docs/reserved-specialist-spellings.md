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

Both reviewed occurrences are guaranteed to survive the configured assembly. Each was present in a committed Q5 block, passed its completed line-wrap mask, and passed a direct replay of the locality matcher on its original page. Across all 3,497,082 Q4 occurrences in 175 shards, each sentence’s exact surface digest occurred once. None of the 65 approved web additions shared either digest. Because Q5 selects from Q4, each digest therefore has at most one occurrence competing for the three available places. The frozen final inventory still needs to confirm actual membership. [Aggregate proof](reserved-specialist-preassembly-proof.json) · [Reproducible check](../scripts/specialist_preassembly_proof.py)

Run the check in the same environment as above. It reads local selection metadata and retrieves just the two previously approved pages.

```sh
/usr/bin/nice -n 10 "$python" -B scripts/specialist_preassembly_proof.py \
    "$state" --output /tmp/reserved-specialist-preassembly-proof.json
```
