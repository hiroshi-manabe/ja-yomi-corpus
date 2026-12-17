# Testing and adding a kana boundary rule

## Diagnose the ambiguity

1. Save the full sentence, the target occurrence and its source offsets. Compare raw Sudachi B, the units after deterministic postprocessing and the result of the normal API boundary check. In the original case, Sudachi read the stem in `説明はいりません` as `入る`, and postprocessing produced `説明｜はいりません`. In context the intended segmentation was `説明｜は｜いりません`.
2. Collect real occurrences of the same kana pattern and label the intended boundary in context. Add focused controls where the **same written form** needs the opposite decision, plus uncommon conjugations, multiple occurrences in one sentence, and examples with insufficient context. Count occurrences separately from sentences.
3. Compare the current pipeline with the proposed change on the same examples. Count errors that pass without a flag, automatic repairs, regressions and cases sent to a reviewer. If comparing dictionary costs or a forced boundary, test both directions. A fix for `説明｜はいりません` can break `2人で｜はいりたい`. Evaluate new rules on fresh examples before using the sample scores as evidence of broader accuracy.

The `はいる` trial found 25 joined occurrences in 24 sentences within a local 100,000-sentence FineWeb2 sample. Five required a split and 20 were genuine uses of `入る`. The general API workflow repaired all five with the existing segmentation and rejoined all 20 when given forced splits. Adding an explicit instruction about kana verbs and particles to the forced-split workflow caused six missed re-joins. The direct spelling check got 25/25 on the real occurrences and 18/18 on the constructed controls. On three additional ambiguous probes, it returned `UNSURE` twice and `YES` once. These are targeted pilot results.

## Test a direct spelling question

Mark one occurrence in the full sentence and propose a kanji spelling that distinguishes one interpretation. Change only the relevant prefix and preserve the conjugation. For `はいる`, replace the initial `はい` with `入` in the proposal. The question is whether that spelling preserves the intended word and meaning.

| Marked occurrence | Proposed spelling | Expected verdict |
| --- | --- | --- |
| もう説明⟦はいりません⟧ね。 | 入りません | `NO` |
| 日差しがたっぷり⟦はいって⟧きて | 入って | `YES` |
| 兄⟦はいった⟧。「来年も会おう」。 | 入った | `NO` |
| コーヒーには砂糖⟦はいれません⟧。 | 入れません | `NO` |
| この鍵⟦はいる⟧？ | 入る | `UNSURE` is reasonable |

Use the [English prompt and shared API cache](../scripts/yomi_kana_boundary.py). Save the exact prompt and inputs, model, verdict and human judgment for each occurrence. Keep the corpus excerpts and raw receipts in ignored storage. The original pilot scripts and results are under `local-data/diagnostics/hairu-cost/forced-split/` when that directory is available. Production runs write a `09-kana-boundary.json` receipt with per-occurrence verdicts and API call records.

## Add a rule and verify review

1. Add the candidate pattern, split offset and spelling substitution to [the kana boundary stage](../scripts/yomi_kana_boundary.py). Restrict the pattern to inflections for which the alternative spelling and split are both meaningful. Use automatic splitting only when rejecting the spelling implies that exact boundary within the candidate set. Include lookalike non-candidates when testing a new rule.
2. Keep the original text and concatenated kana reading intact. The spelling proposal is API input only. The [annotation pipeline](../scripts/yomi_annotation_pipeline.py) checks joined visible-kana units after the main review passes, including drafts saved for unskipping. It keeps `YES` joined, splits `NO` at the rule's offset, and preserves `UNSURE` for human review. A response that still fails validation after retries also goes to human review.
3. Use the [Pages builder](../scripts/build_yomi_pages.py) to expose the existing split suggestion. In bulk review an unresolved occurrence starts at `?`. The reviewer selects `=` to keep it joined or `/` to split it. The browser saves the choice by occurrence and blocks issue preparation while an active occurrence is unresolved. [Issue intake](../scripts/apply_yomi_review_issue.py) independently enforces the requirement. Skipped or excluded material is exempt while out of review. Unskipping a sentence with a pending choice brings it back into review.
4. Verify the correction end to end with a local bundle. Check both explicit choices, rejection of an approval containing `?`, unchanged source and kana, and occurrence-local behavior when the same unit repeats. Verify that a restored skipped draft still shows its pending choice and that a flagged row remains visible under the changed-sentences filter. Reprocess affected documents and rebuild their Pages data when publishing, since the unresolved state is stored with the document.

Run the current Pages and issue-intake regression tests from the repository root using the project's Python environment.

```sh
PYTHONPATH=scripts python -m unittest test_yomi_pages_exclusions
node --check review-app/review.js
```

### Blind confirmation after kana boundaries

The annotation pipeline records Sol's independent judgments in `10-blind-reading.json`.
It sends just numbered sentences with a bracketed target, grouped by ambiguity family
(方, 行って/行った, 通って/通った, 表す, 何か, 開く, 入れる, 辛い and はいる, including inflections).
For はいる only a confident JOIN can confirm a retained whole form. A mandatory
boundary choice stays mandatory. For 何｜か the bracket covers both units and the
confirmation belongs to 何.

An exact match records `blind_confirmation` on the unit. Bulk review hides the
automatic ambiguity cue and ordinary Sudachi reading difference for that reading.
Other reasons remain intact. Disagreement, abstention and invalid responses after
retries leave the usual review behavior in place. This step never changes the
reading or segmentation.
