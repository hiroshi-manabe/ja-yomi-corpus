# Historical experiment with privacy screening before selection

This page records the earlier screen and its evaluation. For current datasets, the LLM and human assess a disclosure during reading annotation. [Current policy](reading-and-review.md#sensitive-disclosures-at-annotation-time)

A short sentence can disclose little by itself while its source link points to an identifiable person's treatment, criminal allegation or intimate history. The new privacy pass reads a complete source document transiently. The original report, person-specific details and the coordinates of a suspected disclosure are omitted from its output.

The initial contact and sensitive-information checks still apply. The added pass considers kana names and handles, profile information, references to family and associates, privately attributed events, individual health and financial accounts, and combinations such as birth details and education. A personal narrative linking a person with a sensitive event can withhold the entire page. A less certain biographical passage can withhold a smaller range. The screen also tests for generic educational discussion, explicitly fictional scenes and public officials acting in an official capacity. A public figure elsewhere on the same page does not make an allegation about a private associate appropriate for selection.

Run the screen on the original source before assessing passage support and applying a per-document cap. The excluded intervals interrupt neighboring passages. The three suspected cases in the earlier candidate audit were used in development; the final pass withheld all three, with two whole-page exclusions and one more localized exclusion. This count is a diagnostic on known cases and cannot estimate an error rate.

[Context-screen implementation](../scripts/privacy_context.py) · [Constructed regression cases](../scripts/test_privacy_context.py) · [Earlier candidate audit](actual-candidate-audit.json)

## Two independent source frames

These figures describe the initial source-context policy with fingerprint `6fbba55738d0ea86419e01a9dbd952d79dcd217465b55d2af3d55a34f6760d11`. A later blinded reading of the flagged passages and a new uniform sample led to further repairs. [Contextual adjudication](privacy-adjudication.md)

Each frame contains 16 randomly chosen blocks of 32 pinned FineWeb2 Japanese documents. The two 512-document frames are disjoint. The comparison starts with candidates from the body policy after its original privacy checks. The added screen removes source spans before the same body selector recomputes eligibility. All counts were replayed a second time.

| Measure | First frame | Second frame |
|---|---:|---:|
| Body candidates before → after | 3,155 → 2,876 | 3,187 → 3,094 |
| Contributing documents before → after | 322 → 310 | 334 → 325 |
| Documents with any newly withheld passage, out of 512 | 27 | 20 |
| Documents newly withheld in full | 23 | 17 |
| Contributing documents with health or illness vocabulary | 39 → 33 | 27 → 25 |
| Contributing documents with fiction or arts vocabulary | 33 → 31 | 47 → 43 |
| Contributing documents with an official-role title | 8 → 7 | 8 → 8 |

The topic measures count explicit words and can overlap. They show that relevant material survived in both samples. They say little about uncommon subjects within those groups. Both frames happened to lose only directly withheld body candidates.

For each frame an on-device model received 32 uniformly sampled retained passages, 32 removed passages and 32 retained passages from pages mentioning one of the sensitive topics. It saw excerpts of the page and returned only a category. In the two uniform retained samples it flagged 20 of 64 for a possible real private disclosure, judged 41 ordinary, and gave no usable response for three. On the removed side it flagged 30 of 64, judged 27 ordinary, gave two ambiguous responses and five unavailable responses. The removed draws covered seven and eight documents respectively, so fragments from a few pages strongly affect these results.

The model incorrectly classified a fictional arrest as a real private disclosure in a small constructed check. Its flags and disagreements therefore remain unresolved. These figures do not measure the share of safe or unsafe sentences. The actual early candidate review also relied on fragment-limited context. Neither review supplies privacy clearance for the complete selection. Suspected passages can be adjudicated in a restricted environment without retaining or publishing their coordinates or text.

[Aggregate diagnostics](privacy-context-pilot.json) · [Audit implementation](../scripts/audit_privacy_context.py)
