# Keeping site coverage during BCCWJ-guided thinning

The repaired draw retained **28,468 of 30,295 sentences** from the 60 matched groups. It restored 1,858 of the 3,685 occurrences dropped by the initial guided draw, leaving **1,827 fewer sentences to annotate (6.03%)**. Every observed spelling and cue kept at least four contributing coarse sites, or all its sites when the full sample had fewer than four. This criterion covers 31,588 adjacent kanji pairs, 9,668 katakana runs and 33 observed reading or register cues. [Original experiment](production-lexical-thinning.md) · [Aggregate counts](restored-thinning-breadth-first60.json)

| Features below their original site target | Initial guided draw | Repaired draw | Equal-size uniform draws, min–max |
| --- | ---: | ---: | ---: |
| Kanji pairs | 2,918 | 0 | 2,051–2,311 |
| Katakana runs | 832 | 0 | 587–729 |
| Cues | 4 | 0 | 0–2 |

日本語入力 and 漢字変換 each occurred on one site in the full sample, disappeared in the guided draw, and returned in the repaired draw. 映画祭 returned to both of its original sites. Across all features, support beyond the four-site floor can still decline. For instance, the 9,668 katakana runs had 25,531 distinct spelling–site pairs in the full sample and 24,901 after repair. The repaired sentences came from 14,041 source pages and 8,990 coarse sites, compared with 14,354 pages and 9,155 sites in the full sample.

## Distances to the half-weight BCCWJ reference

Each row gives total variation. Smaller values indicate closer lexical frequencies. Each held-out fold uses the vocabulary fitted on the opposite shard parity. The pooled comparison uses all forms from at least five BCCWJ excerpts, with one bin for the remaining probability mass. The twenty controls draw the repaired count independently in each source group.

| Vocabulary | Full sample | Initial guided draw | Repaired draw | Equal-size uniform draws, min–max |
| --- | ---: | ---: | ---: | ---: |
| Even-shard held-out kanji | .207324 | .190225 | .195881 | .207154–.208999 |
| Odd-shard held-out kanji | .209517 | .193012 | .198711 | .208322–.211309 |
| Even-shard held-out katakana | .112652 | .093001 | .102680 | .110928–.114367 |
| Odd-shard held-out katakana | .114371 | .095557 | .104315 | .112209–.117966 |
| Pooled fixed-reference kanji | .235606 | .222453 | .225506 | .235575–.237540 |
| Pooled fixed-reference katakana | .168467 | .165032 | .168454 | .167921–.169760 |

This trade-off supports using the repaired draw when a modest reduction in annotation volume is worthwhile. The repair retains an advantage on both fitted vocabularies and in the broader kanji comparison. Broader katakana frequencies are practically as close to the reference as in the full pool. The site guarantee uses the observed feature inventory of these particular groups. The full Q5 selection remains available. No one assessed sentence quality, spam or actual genre in this experiment.

## Reproducing the repair

Start from the occurrence membership of the [original cross-fitted guided draw](../scripts/production_lexical_thinning.py). Count distinct coarse sites over the 60 groups together. Give each removed occurrence one point for each feature it would contribute on a new site while that feature is still below its target. Add the occurrence with the highest current score, breaking ties by original shard, row and sentence order. Recompute scores as needed until no target is unmet. The 1,858 restorations are the result of this greedy order. The minimum number of restorations may be smaller.

Feature extraction reuses the registered adjacent kanji pair, normalized whole katakana run and cue definitions. The katakana comparison requires a run of at least two characters and splits at the middle dot. Each occurrence can add only one site to any one feature. A term on fewer than four sites must retain every original contributing site. The replay verifies the original source membership and guided fold results, recounts every final site set and records aggregate results and membership digests. The frame uses Q5 after the boundary, locality and signed omission checks, ahead of final assembly, supplemental additions and the identical-surface cap. [Repair implementation](../scripts/restore_thinning_breadth.py)

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
python="$state/runtime/selection-py311/bin/python"
/usr/bin/nice -n 12 "$python" -B scripts/restore_thinning_breadth.py \
  "$state/candidate-05-precision/candidates" "$state/release-candidate-02/line-wrap-masks" \
  --bccwj-core "$HOME/Software/bccwj/core_SUW.zip" --output /tmp/restored-thinning-breadth-first60.json
cmp /tmp/restored-thinning-breadth-first60.json docs/restored-thinning-breadth-first60.json
```
