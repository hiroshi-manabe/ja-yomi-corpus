# FineWeb2 rejected-sentence audit

The November 20 precision trial used 5,000 random sentence occurrences from 12,328 rejections in a fresh frame of 21,600 FineWeb2 pages. The sampling pool consisted of sentences that passed the initial document and sentence quality checks and were then rejected by the paired-copy, structural, spam-pattern or publisher checks. Rejections at earlier quality checks were outside the pool.

| Split | Sentences | Source rows | Spam | Non-spam | Uncertain |
| --- | ---: | ---: | ---: | ---: | ---: |
| Development | 3,500 | 2,584 | 255 | 3,143 | 102 |
| Held out | 1,500 | 1,089 | 88 | 1,371 | 41 |
| Total | 5,000 | 3,673 | 343 | 4,514 | 143 |

The split kept the same normalized host and any detected cross-page template pair together. Unrecognized copies or templates can still cross the split. The assistant screened the target text and opened surrounding text and page context when a case looked suspicious. Clear keyword substitution, regional doorway pages, and scraped passages embedded in unrelated listings counted as spam. Ordinary translations and coherent promotional material counted as non-spam. Visible defects such as a typo could also receive a separate quality flag. The labels are single-reviewer judgments with an explicit uncertain outcome.

## Held-out results

| Candidate | Confirmed spam still rejected | Non-spam still rejected | Non-spam restored | Uncertain restored |
| --- | ---: | ---: | ---: | ---: |
| Current filter | 88 | 1,371 | 0 | 0 |
| Rules, risk below 1 | 74 | 789 | 582 | 4 |
| Rules, risk below 2 | 43 | 58 | 1,313 | 37 |
| Local classifier, conservative threshold | 88 | 1,275 | 96 | 0 |
| Local classifier, development parity threshold | 76 | 158 | 1,213 | 9 |

The experiment preserved the independent spam checks and relaxed only the publisher requirement. The rule trials used page structure, URL shape, and textual evidence such as recycled catalog scaffolding. The local classifier averaged a character n-gram classifier and a classifier based on page structure, URL shape, and embedding similarity between the target and its context. Both model thresholds were computed with grouped cross-validation on the development set and fixed before looking at held-out predictions.

The conservative model restored 7.0% of held-out non-spam. The rule setting closest to equal rejection counts restored 45 of 88 confirmed spam occurrences. The broader model restored 12, including fluent quotations stitched into unrelated pages and text from a batch of location-specific used-car pages. The trial did not reach the stopping criterion. The current filter remains the default. The conservative model's zero observed misses applies to these 88 labeled occurrences, several of which came from the same source.

## Replay

Use the saved pre-publisher scan and the reference files from the sentence recall audit. The draw stores separate sentence IDs, source rows and original offsets, so that each verdict can be joined to its context.

```sh
python -B scripts/draw_spam_precision_audit.py "$precision/frame" "$output" \
  --seed 202611205002 --count 5000 \
  --reference "$recall/verified-sources-v3.json" \
  --source-scopes "$recall/source-scopes-v1.json"
```

The local `spam-precision-audit-20261120` directory contains `sample.json`, `review-labels.jsonl`, `frozen-candidate.json`, and `result.json`, along with the local model and the scripts used to fit and score it. The rule trials can be replayed with `--recover-source-below-risk` on the sentence draw or scan using the same reference files and spam-pattern settings. No paid API calls were made.
