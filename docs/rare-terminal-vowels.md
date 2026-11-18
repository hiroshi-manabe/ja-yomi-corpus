# Terminal ぃ, ぅ and ぉ in the reserved source sample

Two readers accepted eight complete sentences from eight coarse sites. Each sentence contains kanji. Three sites are new among the 57 previously approved supplemental occurrences. The selection includes a firefly observer wondering how long the insects will be visible (ねぃ), directions to a fishing site (ありますぅ), and two playful exclamations ending in ぞぉ. In one television review the final おぃ is a parenthetical aside following a complete sentence. Those uses give different kinds of reading context.

| Ending | Original fragments | Original documents | Registered fragments | Registered documents | Model-eligible fragments (sites) | Read in context | Accepted |
|---|---:|---:|---:|---:|---:|---:|---:|
| ぃ | 32 | 29 | 28 | 25 | 11 (7) | 6 | 3 |
| ぅ | 56 | 44 | 49 | 39 | 16 (10) | 8 | 3 |
| ぉ | 60 | 42 | 46 | 38 | 15 (6) | 5 | 2 |

The denominator is all 11,104 original rows in the previously reserved primary and additional cohorts. The first two columns count a literal final glyph after the project's trailing punctuation, quotation and laughter handling. The registered form requires a hiragana followed by one or more small vowels at the end. No registered fragment was already in the sampled Q5 inventory. Only 6, 12 and 17 registered occurrences respectively belonged to a page with any retained Q4 occurrence.

The review searched whole sources up to 4,500 characters. It preferred unused sites, pages with fewer than three occupied slots, kanji-bearing centers, sources up to 2,400 characters and pages with original Q4 evidence, in that order. Ties use a seeded digest. Each site could contribute once across the three glyphs, with at most three accepted per glyph. The model-eligible site counts overlap. For ぉ the remaining eligible sites after accounting for those already accepted yielded only two suitable sources. Aggregate counts from these development cohorts do not estimate prevalence in the final corpus.

Across 19 reviewed centers, 11 were set aside. Four sources warranted conservative withholding, two centers were labels, two were fragments, one continued across the selected boundary and one added only a generic response. One further center was left unverified after its private display was interrupted. Reviewers retained no rejected source coordinates. An independent second reader confirmed all eight proposals in a shuffled source-bound context review using seed `20261119990` and order SHA-256 `be30a873c14657f9a441f3b39d3957ea3a1da7157fec5c5935bc27f85173cdb8`.

## Reproduction

Run these from the repository using the pinned source inventories and both local model directories specified in the selection runbook. The first command prints only aggregate counts. The second independently reopens the eight proposed sources, validates their complete source and span digests, runs polished-stage qualification and uses the assembly reader to replay precision, privacy and both pre-cap checks. Both read the inventories without modifying them.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
python311="$state/runtime/selection-py311/bin/python"
"$python311" -B scripts/rare_terminal_vowels.py "$state"
"$python311" -B scripts/rare_terminal_vowels.py "$state" --verify
```

The review budget, rank and inputs are fixed in the script. The opt-in candidate file's canonical SHA-256 is `5f3b69543d3ee71e6a6e4f34faccbf223e61b333d5d86e60d532a754f0b95165`. [Eight candidate receipts](rare-terminal-vowel-candidates.json) · [Stage counts and judgments](rare-terminal-vowel-review.json) · [Independent source and assembly replay](rare-terminal-vowel-replay.json)
