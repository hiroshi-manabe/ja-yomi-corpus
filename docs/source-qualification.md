# Historical whole-source qualification experiment

The counts and rules below describe the earlier selection. Current candidates are selected on sentence quality and enter [disclosure review during reading annotation](reading-and-review.md#sensitive-disclosures-at-annotation-time).

The upstream private pool retains the source-context privacy screen with SHA-256 `7c2557207feda6da8c98bfa9e9460fbe015c2925b543b67fc70306ed91e9b3b4`. Its blind contextual audit found clear disclosures on five of 41 separately reviewed sources, including one chosen outside its risk-enriched stratum. [Upstream privacy adjudication](privacy-adjudication.md)

The additional gate evaluates the **whole original page** before its selected spans or source locators can enter the automatic selection. Medical, reproductive, intimate, criminal and severe financial subjects trigger further qualification. The page is withheld if it is written as an individual account, advice exchange, testimonial or case report, or if a private party could be linked with it. This includes a named or pseudonymous secondary party on an otherwise public page. On sensitive subjects the gate requires affirmative signs of education, policy, scientific or clinical guidance, or discussion of a creative work. The upstream eligibility rules continue to apply to every candidate.

The implementation is [source_qualification.py](../scripts/source_qualification.py), SHA-256 `67f8dd7578e51e252c8455f12f5a9bea3808bd5c075b93cc25cf95432a98399d`. A caller can invoke `qualifies_source(original_text)` before emitting any row. False withholds all fragments from automatic selection. A supplement can supply comparable public guidance, fiction or other vetted examples in an underrepresented genre. It requires its own explicit source-context assessment.

## Bounded audit

The [audit program](../scripts/audit_source_qualification.py) reconstructs the original 41 blinded passages and draws an independent sample from three new pinned FineWeb2 frames of 512 documents each. Both stages use the full eligibility pool produced by the upstream body and source-context filters, before length filtering, per-document capping, or final balancing. This permits widening the test to sources outside a smaller proposed release.

The independent frame draws a simple random sample of 48 qualified sources. It separately draws up to 16 further qualified sources whose pages contain markers of sensitive subjects and 16 randomly chosen withheld sources. All draws use one randomly chosen eligible passage per source. The information exposed to the reader includes adjacent fragments, the page opening and a passage found by stronger clinical or identity cues. The reader can expand the neighboring and distant contexts. Names and precise numbers are masked locally. Pool assignment is hidden until verdicts are submitted. The published record retains aggregates only.

## Decision and cost

Apply the pinned whole-source gate to the automatic base selection. It withheld all five previously observed clear disclosures, including the case outside the old cue stratum, and all three previously uncertain sources. It also withheld 18 of the 33 ordinary, public or fictional sources in the same development review. Fifteen previously acceptable sources still qualified.

| Independent blind draw | Ordinary/general | Public role/fiction | Clear private | Uncertain |
|---|---:|---:|---:|---:|
| 48 random qualified sources | 42 | 6 | 0 | 0 |
| 16 additional qualified sources with sensitive-topic markers | 14 | 2 | 0 | 0 |
| 16 random withheld sources | 14 | 0 | 1 | 1 |

The independently withheld draw included a page offering imagery of identifiable people in intimate circumstances and a first-person account where the status of a potentially sensitive personal history was uncertain. Many of the rejected sources were safe to use on contextual inspection. No risky source locators, example passages or per-source verdicts are retained.

| Marker anywhere on the source | Upstream sources | Qualified sources | Upstream body spans | Qualified body spans |
|---|---:|---:|---:|---:|
| All | 915 | 708 | 8,510 | 5,323 |
| Health | 189 | 27 | 2,236 | 188 |
| Intimate or reproductive subject | 55 | 6 | 928 | 110 |
| Legal or financial subject | 29 | 7 | 980 | 78 |
| Educational language | 263 | 192 | 4,075 | 2,130 |
| Creative work | 108 | 72 | 1,646 | 718 |
| Public office or science | 60 | 38 | 1,153 | 330 |

These are overlapping source-level text markers. An ordinary page can mention an institution or a work without belonging to that genre. The gate particularly reduces access to clinical and intimate accounts. Only one of 52 intimate-marker sources qualified in the separate development frame. Keep this deficit visible in downstream balancing and use separately vetted adult fiction, general sexual-health education, legal explanation, and aggregate reporting where the final inventory shows shortages.

The 48 uniformly sampled sources were distinct documents drawn from a frame of 48 sampled blocks across three source draws. Multiple reviewed sources may share a block. With zero observed cases in 48, the illustrative exact one-sided 95% bound is 6.05% under an independent-document binomial model. Shared sites and block effects, one assessor, masked identifiers and limited page windows increase uncertainty about the full crawl. The 16 additional topic-enriched qualified sources have a separate sampling distribution. Source sensitivity and linguistic quality are distinct, and private attribution can be missed when it is expressed indirectly.

The [aggregate results](source-qualification.json) contain the frame seeds, sample sizes, before/after coverage counts and blinded verdict totals. Reproduce the frame and totals with `python scripts/audit_source_qualification.py independent`. For an independent read on a private terminal with SudachiPy and a local dictionary installed, add `--review --report aggregate.json`. The displayed source context is transient. Repeated reads can produce different judgments.

A separate preflight of 120 retained selections referred one instance of personalized adolescent relationship advice with school and profile cues for precautionary privacy review. The referral was not adjudicated as a clear identifiable disclosure. It illustrates how sensitive personal circumstances can be implied without the expressions recognized by this gate.

Two optional source-level holds were evaluated after this audit. The [youth correspondence check](youth-source-review.md) uses several independent cues before routing a personal school relationship question. The [personal biography and family-health check](personal-source-review.md) addresses risks found on otherwise eligible source pages. A broader contextual review remains necessary before drawing publication-wide conclusions from any of the small samples. Six context-verified [supplemental passages](qualified-topic-supplements.json) from six publishers preserve reproductive, relationship, legal, financial and medical writing.
