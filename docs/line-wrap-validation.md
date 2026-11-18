# Independent check of a proposed line-wrap filter

The frozen rule flagged **two of 3,740 saved sentences** (0.054%) in a new frame of 6,912 documents. They came from two different documents. Both reviewers independently judged that both centers belonged to the preceding line. This falls well short of the desired 25–40 independent positive examples and leaves the rule’s false-removal rate poorly measured. [Aggregate results](line-wrap-validation.json)

| Sampling group | Eligible occurrences / documents | Independently rated documents | Both reviewers judged dependent |
| --- | ---: | ---: | ---: |
| Rule matched | 2 / 2 | 2 | 2 |
| Heading or label cues | 38 / 38 | 6 | 0 |
| Quotation or turn cues | 50 / 40 | 6 | 0 |
| Other unpunctuated preceding line | 139 / 122 | 6 | 1 |
| Punctuated line or paragraph separation | 2,013 / 1,220 | 6 | 0 |

The two hits split a topic phrase from its predicate. Another unpunctuated control split a subject marked by a different case particle from its predicate. The reviewers agreed on the binary dependency question for all 26 centers. They occasionally differed on whether a grammatically independent control was a complete utterance, followed a heading or had another defect. No privacy referral arose in this review.

The 27 production groups were chosen from the first nine completed precision shards. Each contributed 256 uniformly sampled source rows before text was read. The frame avoided the earlier preflight and prospective groups, the final rejection groups, the register and matched-coverage panels, and documented development and literary review locations. Whole-page and fragment privacy checks ran again. Seventeen saved occurrences lacked a visible preceding fragment. The reviewers saw original context and the physical break, with selection classes and source coordinates hidden. They used different orders and recorded all judgments before comparing outcomes. Only group geometry and aggregate evidence are saved. The final global audit excludes all 6,912 source rows. [Frame reservation](line-wrap-validation-frame.json) · [Review program](../scripts/validate_line_wrap.py)

The earlier development panels had five matches among 452 sentences. That frequency materially overestimated the independent yield. A larger, separately reserved pool of positives would be needed to support a general filter. The discovery rule and both corpus selectors remained unchanged during validation. [Original discovery and frozen rule](line-wrap-study.md)
