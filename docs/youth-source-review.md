# School-age personal correspondence

One independently sampled selection contained a relationship question together with school and profile context. Reviewing the source confirmed that the question described an individual's situation. The participant's identity remained unresolved. This is a precautionary referral. It is not a verified example of publishing an identifiable person's sensitive information.

The diagnostic uses the whole page to check for **all six** of the following features: school or school-age context, a romantic relationship, first-person involvement, a question or advice exchange, a profile cue and a social link such as a school club or classmates. Positive fictional framing suppresses referral. Ordinary relationship discussion, questions without profile linkage and school-set stories can pass. A positive result is a request for context review, never a finding that a participant is identifiable. Mixed sources can contain unrelated features in different parts of the page, and fictional framing can also mask a separate real account.

The [implementation](../scripts/youth_source_review.py) is pinned at SHA-256 `8b69ce6827b4f663cdba56ef51e2329d00bc1172311e90c84b3400a850687351`. On replay, the original preflight case triggered this diagnostic. The two upstream policies still admitted it. Neither an account name nor a persistent handle attributable to the participant was established in the separate source read. General advice and fictional controls have dedicated regression cases.

The [independent audit](../scripts/audit_youth_source_review.py) draws 18,432 pinned rows in two disjoint 24-block frames with blocks of 384. It measures the change in automatic source eligibility and separately reads unqualified triggers, potential near misses, fiction and other school/relationship controls. Review samples use one source per item and enrich on the subject rather than uniformly sampling unrelated documents. Source, participant and result identifiers for individual cases stay out of the report.

## Result and use

Of 18,432 sources, 316 with eligible body sentences contained both school and relationship wording. Under source qualification and upstream privacy, 119 still contributed body sentences. The additional diagnostic flagged eight sources across the full topic pool. Six were already ineligible and two would be newly routed. These 18,432 source rows have no overlap with either qualification-study frame.

| Blind source group | Sources read | General | Public/fiction | Clear private | Uncertain |
|---|---:|---:|---:|---:|---:|
| Newly routed | 2 | 0 | 1 | 0 | 1 |
| Already omitted, diagnostic-positive | 6 | 2 | 1 | 1 | 2 |
| Eligible, near the diagnostic threshold | 12 | 10 | 0 | 0 | 2 |
| Eligible, with fictional framing | 8 | 0 | 8 | 0 | 0 |
| Other eligible school/relationship sources | 12 | 6 | 3 | 2 | 1 |

Use the narrow rule to route cases to source-context review or omit them conservatively from the automatic pool. Its measured incremental cost here was two pages among 119 eligible pages containing both topic signals, including one benign public interview. Zero clear disclosures in two new referrals leaves its incremental precision highly uncertain. All eight independently sampled fictional controls passed.

Two clear cases on other eligible pages concerned adult personal accounts. One linked a spouse's medical history to a personal diary. The other combined an adult relationship history with personal biographical clues. A school reference on the same page can concern a different person or stage of life. The source-format diagnostic deliberately does not attempt to solve general medical or adult relationship attribution. This source-level challenge sampled relationship-bearing passages anywhere on the page. A finding establishes that sensitive context survived at the source level; it does not establish that the same passage was included in a final sentence manifest. The independently qualified pool still requires contextual privacy auditing if it is later proposed for public release.

The [aggregate results](youth-source-review.json) record all sample counts and seeds. Repeat the frame with `python scripts/audit_youth_source_review.py`. Add `--review --report aggregate.json` for a locally pseudonymized interactive read on a private terminal with SudachiPy and a dictionary installed.

A bounded follow-up applied the archived candidate's document cap and whole-source policy to the two clear adult cases. Details and the separate rule for personally attributed health or biographical accounts are recorded in [the known-case disposition](personal-source-review.md).
