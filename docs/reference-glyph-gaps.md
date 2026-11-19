# Two BCCWJ kanji missing from the first twelve precision shards

Of the 2,171 single kanji present in at least five BCCWJ core samples, 2,169 appeared in the 267,747 precision-selected FineWeb2 sentences from shards 0–11. The two missing characters were **摑** (U+6451) and **鉉** (U+9249). Each crosses the reference threshold at exactly five of 1,980 samples. The web count covers 126,404 contributing documents before final assembly.

| Original glyph | Occurrences | Distinct samples | Weighted occurrences | Register breakdown, occurrences / samples |
|---|---:|---:|---:|---|
| 摑 | 6 | 5 | 5.5 | Books 3/2, magazines 2/2, newspapers 1/1 |
| 鉉 | 5 | 5 | 3.0 | Magazines 1/1, newspapers 3/3, white papers 1/1 |

Sample support is unweighted. Occurrences receive weight 0.5 in newspapers and white papers, and 1 elsewhere.

**摑 is a verb spelling.** Three occurrences have the BCCWJ lemma 掴む, with written base forms 摑む (2) and 摑める (1). Three have the lemma 捕まる and written base form 摑まる. All six short units carry the general-verb label. The same two lemmas have other spellings in this edition. For 掴む, the base forms つかむ and つかめる account for 33 and 9 short units, and 掴む and 掴める for 3 and 1. For 捕まる, the other base forms are 捕まる (17), つかまる (2) and 捉まる (1). These are lexical groupings in BCCWJ. The exact alternative character 掴 (U+63B4) appears in four samples, below the coverage vocabulary’s five-sample minimum, so the twelve stored checkpoints do not measure its web frequency.

**鉉 is part of a given name in all five occurrences.** Four short units have the original spelling 武鉉 and the recorded pronunciation ブゲン. One has 世鉉 and セゲン. All five are annotated as personal given names. The pronunciation field applies to the entire short unit. These data establish exposure to two written names while leaving their preferred pronunciation in a new source to be checked there.

NFC and NFKC preserve 摑 and 掴 as different code points, and both preserve 鉉. Collapsing graphic variants or counting by lemma would hide the distinction between exposure to the written character and exposure to the verb. A zero in this twelve-shard census applies only to the exact character in a selected center.

## Reproducing the counts offline

Use the licensed 2011 core table and the first twelve existing precision coverage checkpoints. The [core table and archive hashes](reproduce-selection.md) and the [shard commitments, policy and original coverage plan](local-allocation-tax-first12.json) identify the inputs.

1. Group the 25-column `core_SUW.txt` by register and sample. Reconstruct original text from columns 3–4 and 24 (one-based), preserving one copy of each original span. Count occurrences and samples per character. The [reference counter](../scripts/coverage_final.py) uses these same surfaces. For the short-unit checks, compare written surface (23) with original surface (24), and tabulate lemma (13), part of speech (17), written base (22) and surface pronunciation (25). The two surface fields agree on every counted target unit.
2. For each shard 0–11, verify the local Q5 manifest summary against its completed receipt. Read the matching [coverage checkpoint](../scripts/coverage_final.py) under plan `90d22e9c7ded437c8d4df106251b8be2eb7c2ac060858199133dfda968ef647e` and verify its statistics checksum and shard binding. Sum the `kanji/` occurrence counters and compare them with the reconstructed five-sample reference vocabulary. The ordered shard logical-hash commitment is `a2ffb180526a584cd97654e738a7bf72ca8c26c5cb38203f0be91fb8f8f75bc7`.
