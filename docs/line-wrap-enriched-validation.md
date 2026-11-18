# Second independent review of Japanese line continuations

Across 36 rule-positive centers from 36 groups, nine shards and 33 coarse sites, both assistant reviewers judged **33 to be continuations of the preceding line**. They judged two to be valid independent sentences. For one further center, one reviewer saw a continuation and the other saw a different textual defect. The rule and sampling plan were frozen before opening the source. No human judgment is included. [Preregistration](line-wrap-enriched-plan.md) · [Aggregate results](line-wrap-enriched-validation.json)

| Sampling group | Eligible occurrences / distinct documents | Reviewed documents / coarse sites | Both dependent | Both independent |
|---|---:|---:|---:|---:|
| Frozen rule matched | 69 / 68 | 36 / 33 | 33 | 2 |
| Heading or label cues | 1,031 / 1,008 | 7 / 6 | 1 | 6 |
| Turn cues | 1,110 / 959 | 6 / 6 | 0 | 5 |
| Other case particle or connective | 312 / 308 | 7 / 7 | 5 | 2 |

The 176 fixed production groups contained 88,215 q5 occurrences in 41,660 documents. Sixty documents with a transition candidate were withheld during renewed whole-source privacy checks. One of the six turn controls had different independent/other-defect judgments. The reviewers agreed on dependency for 55 of 56 centers, and neither referred a center for privacy.

The jointly confirmed proportion was 33/36 (91.7%). The nominal two-sided 95% exact binomial interval is 77.5%–98.2%. The two confirmed false removals represent 5.6% (nominal interval 0.7%–18.7%). These intervals do not account for the group-balanced design, repeated sites, model-review uncertainty or coverage beyond the nine completed shards. Six of 20 deliberately close controls also required joining; such controls do not give a corpus-wide sensitivity estimate.

During the independent rating, the second reviewer received a topic and heading clue for one other-case/connective control. No dependency verdict was communicated. Both reviewers rated that control independent after a heading. Excluding it leaves all 36 rule-positive cases intact and six jointly dependent centers in 19 controls. The primary reviewer had no such advance information. The two independent rule matches both followed **こんにちは**, a complete greeting whose final は is not a topic marker.

The final review reserves 3,424 raw source rows in 50 groups, using 64-row neighborhoods only around the reviewed documents. None of these groups is a reserved final rejection group. No individual source locator, blind ordinal, text, URL or item-level verdict is persisted. [Coarse reservation](line-wrap-enriched-reservation.json)

To repeat the two-person review, start the following in the repository using the pinned selection Python. Two private local sockets become available in order, each disappearing when its complete judgments lock.

```sh
private_dir=$(mktemp -d /tmp/yomi-transition-review.XXXXXXXX)
python -B scripts/validate_line_wrap_enriched.py "$q5" --private-dir "$private_dir" \
  --output "$private_dir/report.json" --reservation "$private_dir/reservation.json"
```

Each reviewer opens the corresponding socket with `nc -U "$private_dir/review1.sock"` or `nc -U "$private_dir/review2.sock"`, then types `start`. Raw passages remain in the local review session.

## Exact greeting replay after the two reviews

A separate replay counted literal whole preceding fragments, with the 176 groups, eligible documents, positive class and all 56 original verdicts held fixed. Three of the 69 positive occurrences followed exactly `こんにちは`; two were in the 36 reviewed documents, precisely the two jointly independent cases. None followed exactly `こんばんは`. Exempting only the observed standalone `こんにちは` leaves 66 eligible occurrences in this frame. Of the 34 remaining reviewed positives, 33 were jointly dependent and one had a dependency/other-defect disagreement. This is a retrospective correction informed by the same ratings. Actual precision after the exception requires a fresh review. [Replay counts](line-wrap-enriched-greetings.json) · [Exact-match program](../scripts/check_line_wrap_greetings.py)
