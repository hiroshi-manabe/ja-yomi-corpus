# Blind quality check on the first six completed precision shards

Of 36 sentences sampled from the saved precision selection, 32 were usable for reading annotation. Two had malformed or awkwardly translated Japanese, one had lost an introductory phrase to a line break, and one travel description was hard to judge. Of 24 sentences sampled from the polished selection that the precision stage omitted, 20 were usable. All 43 omitted occurrences in the sampled frame came from pages that contributed no surviving occurrence. [Aggregate results](precision-production-preflight.json)

| Contextual verdict | Retained by precision | Omitted by precision |
| --- | ---: | ---: |
| Usable | 32 | 20 |
| Malformed writing | 2 | 3 |
| Broken sentence boundary | 1 | 0 |
| Catalog field or interface text | 0 | 1 |
| Uncertain | 1 | 0 |
| Spam, encoding damage, non-sentence or privacy referral | 0 | 0 |
| Total occurrences / distinct documents | 36 / 35 | 24 / 16 |

The retained selection included an explanation of apartment elevators and a description of two orchids growing in the same place. One retained fragment began after a physical line break had separated it from a qualifying phrase. Among the usable omissions were a camera color-temperature setting and an explanation of why a coaster absorbs condensation. A removed catalog entry stated an appraisal figure in templated copy with an unfilled field nearby. The verdict covers the sentence in its original context. A grammatical promotional claim or informal reply could qualify.

## Sampling and interpretation

The first six completed shards provided 12 groups. In each shard, a source-bound seed selected two groups after reserving the earlier survey, register, preflight, prospective, final rejection, and matched-coverage groups, the first assessed group and the relevant executor parity groups. A second seed selected 64 distinct documents per group before reading their text. The 768 document coordinates had zero overlap with the 29,442 checked development and control rows. None of the twelve groups supplied targets to the contemporary literary rating audit. The original group geometry and both saved inventories agreed.

These rows supplied 420 polished occurrences, of which 377 survived precision. Fresh whole-source and fragment privacy checks screened occurrences and masked neighboring context. No occurrence in the 420 triggered an additional hold. The reviewer saw the 60 uniformly sampled centers mixed together, labeled by blind rank, with up to two original fragments on each side. A single assistant reviewer assigned each verdict before seeing the selection outcome. The evidence retains whole-panel commitments, distinct-document counts and aggregate verdicts. The final global audit now excludes all 768 document rows. The final rejection groups were reserved before this check. [Sampler](../scripts/precision_preflight.py) · [Final audit](../scripts/audit_final_selection.py)

The earlier prospective polished check found 75 usable centers and four spam cases among 90. On its replayed public subset, the later fluency rule left six clear defects and zero spam among 69 survivors. Here three clear defects remained among 36 actual survivors. The six-shard frame and the single contextual reviewer limit inference. Zero observed spam cannot establish its absence in the remaining shards. The 20 usable omissions also show why independent coverage measurements matter when a rule can remove an entire page. [Earlier panels](final-selection-audit.md) · [Same-frame fluency comparison](general-fluency-study.md)

## Replay

Run from the project root with the pinned selection interpreter. The `--verify` command checks the two saved panels, both policy fingerprints, source boundaries and aggregate counts. It retrieves the sampled groups into memory. For a new blind assessment, use `--review` with a fresh output path. [Selection environment](reproduce-selection.md)

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
"$state/runtime/selection-py311/bin/python" -B scripts/precision_preflight.py \
  "$state/candidate-04-polished/candidates" "$state/candidate-05-precision/candidates" \
  --verify docs/precision-production-preflight.json
```
