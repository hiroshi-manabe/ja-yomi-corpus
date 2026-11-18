# Individually reviewed length marks and small vowels

These optional FineWeb2 supplements are drawn from the previously reserved expressive-ending trial. Every proposed center comes from the version that passed the guarded document rules, whole-source checks, both pre-cap screens and the original three-per-document ranking. A reviewer then read each proposed page in full to check its purpose and the exact sentence boundaries. The original spelling and character offsets are preserved. [Trial](expressive-ending-trial.md)

The draw used seed `20261119948`. For each spelling, it removed sites already represented in the earlier nine proposals, existing occurrences, pages longer than 4,500 Unicode characters and centers without kanji. It preferred pages with room under three in the existing selection, then room in the original polished source and shorter pages. Hashes fixed the ordering of sites and choices before the first contextual review. The procedure takes at most one passage per grouped hostname per spelling and at most one per source page. A later sweep can consider a different complete sentence on a site whose first center was unsuitable. Pages referred for privacy are withheld from subsequent display. The two source cohorts were reserved before final QA.

## Findings

| Final spoken spelling | Cap-three candidates | Short-source sites available after excluding earlier coverage | Centers inspected | Centers approved / distinct sites | Approved pages that already had three selected centers |
|---|---:|---:|---:|---:|---:|
| Hiragana followed by ー／〜／～ | 57 | 28 | 25 | 12 / 12 | 5 |
| Hiragana followed by a small vowel | 25 | 10 | 13 | 7 / 7 | 2 |

Across the 38 center-and-page inspections, 11 were withheld for privacy, four continued into another sentence fragment, three belonged to repetitive advertising or assembled product reviews, and one came from badly malformed prose. A source can be inspected twice when the first center fails its boundary check. The small-vowel cohort exhausted the eligible sites. Each of the 19 approved centers contains kanji, and all are on different grouped hostnames. Twelve fit within the existing three-per-page allowance. The remaining seven would be explicit fourth occurrences on their pages if these additions are used; all seven met the alternate grammar and document-cap ranking in the separate trial. [Aggregate review counts](reviewed-expressive-endings-audit.json) · [Approved coordinates and source descriptions](reviewed-expressive-endings.json)

The selected settings include modifying a guitar, experimenting with a beacon receiver, reviewing a train-map app, waiting for a plant to flower, and diagnosing an error after a software upgrade. Length marks cover all three spellings: four ー, three 〜 and five ～. All seven selected small vowels are ぁ. This set therefore provides several independent sites for ぁ; the earlier set also has ぇ. These selections do not establish corpus coverage of final ぃ, ぅ or ぉ. The additions share two hostnames with the separately reviewed terminal っ additions, under different ending labels. These 19 share no source documents or identical sentence surfaces with the original 23 web additions or either earlier expressive proposal. All three expressive proposal files together supply 36 distinct occurrences on 31 coarse sites. [Earlier nine](colloquial-ending-candidates.json) · [Terminal っ](additional-terminal-tsu-candidates.json)

## Replay

Use the production state layout, including the local Rinna model. This input is separate from the running assembly. The verifier reconstructs the expressive spelling and three-per-document membership, compares previous additions, then calls the ordinary assembly verifier with the whole-source, original model, line-wrap and corroborated locality checks.

```sh
"$py" -B scripts/review_ending_supplements.py "$state" docs/reviewed-expressive-endings.json --verify
```

To include these approved centers, add `--supplements docs/reviewed-expressive-endings.json` to the assembly command for a separate destination. The canonical content SHA-256 is `bd4b86c78384a9923ec6515c563376f6a6af92bc8734bfa4a48aab059a4aaeaa`.
