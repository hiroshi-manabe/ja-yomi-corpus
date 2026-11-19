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

## Which malformed sentences survived?

Two assistant reviewers independently reread the same 60 centers in their original mixed order, with the surrounding fragments visible. They assigned their judgments before seeing the other reader’s answers or the new language-model scores. They agreed on 35 of 36 retained occurrences and 22 of 24 precision omissions. The retained group included 32 sentences both judged usable, one broken at a line boundary, and two both judged malformed. The remaining disagreement concerned a long travel description. The original review preserved only its panel totals, so an item-by-item comparison with that first reader is unavailable.

In one of the two malformed sentences, the clause about mistaking empathy for weakness lacked the verb it needed. In the other, the writer described accepting a privacy trade-off as carrying out a transaction. The surrounding technology prose supported the literal interpretation. These judgments concern the Japanese on the page. The original authorship and translation process are unknown.

Both pages had enough neighboring prose to score. Neither triggered the repeated-word condition used to detect spam. The later line-wrap check caught the separate broken sentence. Each malformed surface occurred just once in the entire polished input and was absent from the 65 approved web additions. Both original occurrences would therefore survive the existing line-wrap, locality and three-copy limits.

We tested whether the existing Japanese language model could identify these cases by scoring the sentence itself. Two measures ranked the same 60 centers by average token prediction loss. One used all center tokens and the other used only hiragana grammar tokens. At a fixed budget of six flags per measure, **neither measure found any of the five sentences both reviewers judged malformed**. For each measure, five flagged centers had been judged usable by both readers and the sixth had a disputed judgment. The production selection therefore omits the two confirmed occurrences individually. The disputed travel description remains eligible. [Agreement tables and score results](preflight-sentence-fluency.json) · [Exact occurrence fingerprints](reviewed-malformed-omissions.json)

We ran assembly twice on the same 133,210 candidates in the first six shards. The original rules retained 132,768 occurrences. Adding the two reviewed omissions retained 132,766. The two confirmed sentences accounted for the entire difference. This check includes the original line-wrap rule, the locality check, 32 previously approved additions and the three-copy limit within these shards. The full run applies its own repetition limit across all 175 shards and has a separate fresh quality review. [Six-shard comparison and replay](reviewed-omission-prefix.md)

## Replay

Run from the project root with the pinned selection interpreter. The `--verify` command checks the two saved panels, both policy fingerprints, source boundaries and aggregate counts. It retrieves the sampled groups into memory. For a new blind assessment, use `--review` with a fresh output path. [Selection environment](reproduce-selection.md)

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
"$state/runtime/selection-py311/bin/python" -B scripts/precision_preflight.py \
  "$state/candidate-04-polished/candidates" "$state/candidate-05-precision/candidates" \
  --verify docs/precision-production-preflight.json
```

To repeat both sentence-level rankings on the same original centers, run the command below. The public report preserves reader agreement and flag counts. Reproducing the original cross-tabulation from individual verdicts would also require the original two rating vectors. A new blinded reading can produce different judgments.

```sh
"$state/runtime/selection-py311/bin/python" -B scripts/preflight_sentence_fluency.py "$state" \
  --model-directory "$state/models/rinna-gpt2-xsmall-int8" --scores-only --output "$state/diagnostics/preflight-scores.json"
```
