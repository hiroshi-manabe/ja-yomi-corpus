# Keeping earlier contextual readings out of final QA

The first FineWeb2 candidate review published masked verdicts and sentence fingerprints. Its 36 distinct rated retained documents were absent from the later QA reservations, even after adding every approved supplement page. Eight still contributed polished occurrences and five still contributed precision-stage occurrences. We verified this by resolving the fingerprints against the original selection records. Reusing another sentence from one of these pages would give the reviewer familiar context. [Original review](actual-candidate-audit.json) · [Original replay](../scripts/replay_candidate_audit.py)

The offline reservation covers the following earlier readings. The counts describe the sampling frames, which include uninspected neighbors where a smaller reservation would identify a private case or require fetching text.

| Prior reading | Reservation |
| --- | --- |
| Five panels in the first candidate review, including privacy referrals | Reproduce the 675 sampled documents in nine groups. The recorded group fingerprints and source geometry were cross-checked against the original candidate. |
| Commercial writing and business directories | Keep both reviewed groups in each of the first six polished shards. They contained 24 sampled centers in two panels. Also keep the one group from the separate 175-shard directory follow-up that intersects ordinary production. Three previously confirmed commercial review pages all contributed polished occurrences and none contributed precision occurrences. [Commercial study](commercial-context-sample.md) |
| Literary chapters | Keep the five groups where the 350-group initial publisher-URL search intersects production and the entire group containing the independently read adult-rated relationship drama. The latter group contains 1,000 documents. Its page had polished occurrences. Later title, rating and body matches made automatically do not amount to a contextual reading. [Chapter search](literary-chapter-search.md) · [Whole-story review](hoshizora-work-search.md) |
| Privacy, fluency and selection development | Reuse the existing development-frame helper, the source frames from the nine privacy-adjudication seeds, and the published semantic-control and document-cap review pools. The prospective 383-page fluency comparison drew from a previously reserved frame. The independent correspondence and linked-health studies drew their 36 groups entirely outside production. [Development helper](../scripts/precision_preflight.py) · [Adjudication](privacy-adjudication.json) · [Fluency comparison](general-fluency-study.md) |

The resulting union has **51,676 unique documents**, of which **19,894** belong to the ordinary web production frame. The SHA-256 of the canonical sorted row IDs is `44e2c8100dfc95e6743d4f389079b29af42437a92038fbf541c233194a968e4a`. Previously reserved primary register samples cover 4,200 source rows, and all 25 source pages from the technical/news substitute reading were separately reserved. The supplement-discovery frames have their own reservations. [Register audit](register-coverage-audit.md) · [Technical/news evidence](technical-news-survivors.json) · [Supplement review frames](../scripts/supplement_review_frames.py)

We checked the geometry of all 175 fixed rejection groups against these rows, the previous reservations and the 107,071-row register/topic supplement-discovery set. All 175 retained their 1,000 available document positions in this comparison. The check drew no final QA examples. Retention in q5 precedes the assembly filters and identical-surface cap.

Run the verification from the project root in the selection environment. It needs only repository files.

```sh
python -B -m unittest discover -s scripts -p test_context_review_history.py
```
