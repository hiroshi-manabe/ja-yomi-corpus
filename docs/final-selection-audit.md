# Quality review of the selected occurrences

The final audit verifies the complete inventory of all 175 shards, then draws a simple random sample without replacement from the FineWeb2 sentence occurrences on pages eligible for a fresh review. A whole-page review makes every sentence on that page ineligible for this draw. This covers all 63 pages containing the 65 approved web additions. The audit records the total retained population, the number of occurrences on reserved pages, and the remaining eligible population. Seed 20261119613 chooses occurrences from that last population. For each sampled sentence, the reviewer sees the original and up to two neighboring fragments on either side. Hidden context has a visible placeholder. [Approved web additions and page counts](reviewed-web-additions.json)

The four external works have their own exhaustive review. The report binds their content digest, occurrence count and source count to the same final inventory. The approved web additions carry their earlier whole-page review, and all 42 expressive additions also received an independent contextual judgment. [External review](external-context-review.json) · [Expressive-ending reviews](expressive-ending-selection.md) · [Rare-vowel reviews](rare-terminal-vowels.md)

The final rejection draw uses a separate frame. Seed 20261119601 chooses one production group per shard. The audit removes previously reviewed pages and conservatively reserved neighborhoods before sampling 12 eligible documents per group. It draws occurrences from the resulting 2,100 documents with seed 20261119602. Differing cluster sizes, page lengths and selection probabilities limit extrapolation to other rejected occurrences.

The earlier preflight used seed 20261119551 for its group selection. The prospective review sampled eight documents per shard, with seeds 20261119631 and 20261119632. The final groups are distinct from both of those draws. In the short last shard the prospective group also supplied the older register panel, whose 24 documents were held out of the prospective draw.

### Check against known prior reviews

The audit reserves 174,738 source documents across the pinned Japanese snapshot. Some were read directly. Where a historical review recorded only its sampling frame, the reservation includes the surrounding candidate pages. The coverage census counts every selected sentence, including those on previously reviewed pages. [Historical context reviews](context-review-history.md) · [Topic and register discovery frames](supplement-review-frames.md)

On the completed polished inventory, 23,315 of 3,497,082 occurrences lay on reserved pages. That left 3,473,767 eligible for an independent test draw. A second implementation read the saved occurrences sequentially and reproduced all 120 sampled positions in order. The test used seed 20261119943 and opened no source text. In the actual fixed rejection frame, all 175 groups had 1,000 eligible positions and the 2,100 sampled documents had zero overlap with reserved pages. Final retained and rejected quality verdicts require the assembled selection and a separate contextual review. [Population counts and inventory fingerprints](fresh-review-frame-preflight.json)

Sources failing the whole-document privacy qualification contribute aggregate counts only. Their text and locators do not enter rejected review records. The audit replays original eligibility and the document cap from the exact archived base scripts and checks the results against saved base entries in the assessed frame. The rejection groups identify where a public occurrence left selection.

| Review pool | Evidence |
| --- | --- |
| Quality excluded | The original body rules or the later refinement exclude this public occurrence. |
| Document cap omitted | The occurrence passed the body and refinement checks but was absent from the original per-document cap. Its counterfactual outcome under subsequent stages is unknown. |
| Downstream quality excluded | The capped occurrence failed the polished source or sentence checks. |
| Precision quality excluded | The occurrence survived polishing, then failed the precision checks. |
| Line wrap excluded | The saved precision occurrence was removed by the verified original-neighbor boundary rule. |
| Locality excluded | The occurrence survived the boundary rule, then matched the corroborated campaign. |
| Identical surface omitted | The occurrence survived the earlier checks and lost its place under the global repetition limit. |

The preflight uses the same independently chosen source documents and original-rule replay. It samples provisional retained occurrences only within this small frame. A final audit requires the finished saved selection and its actual input. The report stores aggregate counts and fingerprinted nonprivate verdicts. If a draw contains a privacy referral, that entire panel retains only aggregate verdict counts. Publishing the other ranks could identify a withheld sentence by subtraction. Independent replay checks a single hash of the whole ordered draw, the source frame and the aggregate size for these panels. It cannot reconstruct their individual verdicts. Other panels also support source verification of every fingerprint.

The audit runner accepts `--base`, `--base-rules`, `--pre-cap`, `--stage-rules` and `--model`. It verifies the entire qualified-stage policy, including semantic model files, rule hashes and runtime versions. A separate interpreter for those pinned libraries can be supplied with `--stage-python`. A finished selection also requires `--final`. The `--show` option prints one pool for local review. `--labels` and `--output` save the completed verdicts. `--review` replays and checks each saved result. [Audit runner](../scripts/audit_final_selection.py) · [Isolated base-rule replay](../scripts/audit_base_eligibility.py)

Selection verdicts concern intact boundaries, spam, interface text, encoding, privacy and natural prose. The future reading benchmark will measure accuracy per kanji correction unit separately.

## Preflight on the qualified candidate rules

The fresh frame covered 2,100 original source documents. Whole-source qualification withheld 429 before any rejection sample was constructed. Of the remaining public material, 1,142 spans survived the pinned qualified policy and original document cap, 1,380 were eligible before the document cap and 61,255 failed the public quality checks. No final identical-surface cap or supplements were present in this replay.

| Pool | Inspected | Distinct documents | Clearly usable | Other context verdicts |
| --- | ---: | ---: | ---: | --- |
| Provisionally retained | 120 | 109 | 102 | 5 boundary, 5 uncertain, 2 malformed, 2 heading/list, 1 interface, 1 spam, 1 garbled encoding, 1 unresolved privacy referral |
| Quality exclusions | 48 | 47 | 17 | 12 non-sentence, 10 boundary, 5 interface, 3 spam, 1 privacy referral |
| Document-cap omissions | 36 | 26 | 32 | 2 boundary, 1 malformed, 1 uncertain |

One assistant scored the original centers and their adjacent context. Natural informal utterances, quoted writing, recipes, specialist prose, historical discussion and public records all appeared in the retained draw. Defects included a visibly garbled page, a page with place and recruitment keywords substituted into repeated slots, attached quotation continuations and a numbered heading. One referral involved a personal school-age Q&A, with reasonable identifiability unresolved. In the quality exclusions, the visible retry/quotation interface appeared alongside ordinary technical prose, colloquial travel writing and official speech. The larger number of usable cap omissions reflects sampling among otherwise eligible sentences.

The source, immutable base and qualified-stage rules were replayed independently. The complete qualified-stage identity begins `830cdfedeb009` and includes both the whole-source check and the six-reference semantic filter. The panel memberships matched a comparison omitting only the semantic filter on this frame. [Preflight scope, verdicts and privacy-safe receipts](preflight-qualified-quality.json)

For a candidate declaring `final_checks`, the isolated replay enables that exact flag and checks the archived campaign files, surface reasons, and rule hashes through the original recipe. The review screen also withholds the source-wide youth and personal-information referrals before drawing rejected occurrences. The finished audit compares the two actual saved memberships around the occurrence cap.

## Prospective review of the polished candidate

One reviewer inspected 90 retained centers and 40 public quality exclusions with original neighboring fragments. The new frame covered 1,400 documents across all 175 shards. The archived polished policy withheld 297 entire sources, left 798 provisionally selected spans, omitted 987 otherwise eligible spans at the per-document cap and excluded 39,115 public fragments on quality grounds.

| Review pool | Inspected | Documents | Clearly usable | Other verdicts |
| --- | ---: | ---: | ---: | --- |
| Provisionally retained | 90 | 82 | 75 | 5 malformed, 4 spam, 2 boundary, 2 privacy referrals, 1 conversion artifact, 1 uncertain |
| Quality excluded | 40 | 39 | 22 | 8 headings or list entries, 7 interface, 2 boundary, 1 spam |

The four spam occurrences came from three pages. One combined skin-care terms into contradictory or incomplete claims. The others repeatedly inserted a product or service into promotional slots. The boundary defects came from a question within a longer quoted construction and a speaker label attached to an interview turn. Intact informal exchanges, technical writing and genuine commercial passages survived. The usable exclusions included specialist reporting, informal commentary and a sentence embedded in a shop menu. Two selected sources warranted privacy review when read beyond the center. Reasonable personal identifiability remained unresolved for both. The labels and locators of individual retained occurrences are suppressed in the published review.

The prospective group used frame seed 20261119631, with draw seed 20261119632 for exclusions and 20261119643 for retained occurrences. The source hashes and counts bind the result to the polished policy at `0d611c12eb4a`. Its counts precede cross-document limits on identical spans and any supplements. The 90 retained judgments cover a clustered frame rather than a uniform draw from the complete assembled corpus. [Prospective scope, counts and privacy-safe receipts](prospective-polished-quality.json)

An assembled selection with a second precision pass uses `--pre-cap` for the first qualified stage, `--precision` for its saved successor and `--precision-rules` for that successor's archived scripts. The auditor compares both parent policy hashes and the second stage's saved copy of the first policy. It calls the second stage's privacy check on every otherwise public review source, including sources with zero qualified occurrences. It independently replays all assessed second-stage memberships, then draws a separate pool of up to 24 public occurrences removed there. Occurrences omitted by either sampling cap stay in their respective pools. Approved whole-source exceptions from an earlier policy still undergo the later privacy screen. An assembled manifest is required to open this audit.

A live check of the archived second stage used policy `b65df807d14d`, code revision `47ee5f1`, and the production interpreter and model assets. Seed 20261119719 selected 32 source documents from the first assessed group in each of two shards, numbered 0 and 2. All 64 source memberships matched independent replay, with 37 original qualified entries and 33 surviving the second refinement. A separate privacy-only replay supplied zero saved entries. The known youth-health context was withheld while the unresolved public-affairs context remained eligible for independent assessment. The final audit excludes all 64 smoke documents from its retained and rejected draws.

Use the saved polished and precision inventories to check the effect of the last page-level rule. Run `compare_precision_coverage.py POLISHED PRECISION --output matched-coverage.json` with the pinned selection interpreter for one predetermined group from every shard. The controls preserve both the number of pages and the number of sentences per group. Include the results for relevant gaps alongside the complete BCCWJ coverage and contextual review in the acceptance record. [Early comparison on 2,000 source documents](matched-precision-coverage.md)

For the acceptance review, add `--blind-review --output REVIEW.json` to the final audit command. It loads and verifies the source once, then mixes retained and rejected centers and displays eight at a time with their original neighbors. Each screen accepts one short verdict per center and supports going back to correct a page. The reviewer sees neither the selection decision nor the source coordinates. The report restores each verdict to its original panel and verifies the existing privacy and inventory checks before saving. A cancelled session writes no report. The separate external review covers each of the four companion occurrences. [External context verdicts](external-context-review.json)

The first six completed precision shards also contributed a blind production preflight. The final global draw excludes its entire 768-document frame. Its twelve groups are disjoint from the final rejection groups. [Production preflight and replay](precision-production-preflight.md)

For an assembly that applies the line-wrap screen, pass its private mask directory with `--line-wrap-masks`. The audit verifies the mask against the precision inventory, checks that every omitted occurrence is absent from the final list, and independently rechecks the original line transition for the sampled centers. It draws up to 24 occurrences uniformly from the complete set of boundary omissions after excluding earlier review documents. This rare category has a separate panel. The ordinary per-shard rejection sample still measures its local frequency and supplies the other rejection categories. The report includes the full omitted count, eligible draw size and seed. [Blinded validation across nine shards](line-wrap-enriched-validation.md)

Add `--registers` to the blinded review to measure writing form, dialogue, informal and specialist language, and clearly marked dialect on the same already-loaded usable centers. The second stage saves only counts per original pool and includes the earlier web and weighted BCCWJ comparisons. [Codes, denominators and interpretation](context-register-review.md)

## Corroborated locality campaign

For a final policy containing `pre_cap_locality`, supply `--locality-mask "$locality"` in addition to the existing audit arguments. When a line-wrap mask is also in the policy, supply both directories. The private locality ledger must cover the exact complete precision inventory. Its selection criterion is a verified five-sentence tutoring introduction with a substituted locality, plus four individually corroborated later sentences. Other promotional wording on the same page remains eligible.

The audit independently opens every gross locality omission in its real q5 block, verifies its absence from the assembled inventory, and replays the exact campaign matcher on the pinned page. It checks every saved q5 span on each of those pages, including other surviving centers, and reconciles the reason counts and the actual overlap with the boundary omissions by shard. In a sampled source document an earlier failure keeps its own disposition. Within q5, a boundary omission takes precedence over a locality omission; the repetition limit acts on the survivors.

The established boundary panel still draws up to 24 occurrences. A separate blinded locality panel draws up to 36 from the **fresh net omissions** and covers every such occurrence when there are at most 36. The report separates the nine previously reviewed campaign documents, other historical or conservatively reserved documents, boundary overlap, and the newly rated cases. A zero-sized fresh pool has zero new verdicts. The program binds a privacy-preserving reservation around prior campaign documents to the exact audit run. A release containing the locality rule excludes those neighborhoods from its other final panels, too. Earlier releases keep their original draws.

For acceptance, read `global_locality_draw` together with `panels.locality_excluded`. The former counts campaign evidence, overlap, prior exposure and the fresh population; only the latter contains new contextual quality judgments. Run the same command with `--review "$work/context-review.json"` in place of `--blind-review --registers --output "$work/context-review.json"` to verify the reviewed result. Publication and restore verify the public policy and aggregate reconciliation, including gross locality matches, overlap, net removals and repetition loss. Only the final accepted coordinates are archived. [Audit implementation](../scripts/audit_locality_selection.py)

To retain the actual reviewed JSON values with an explicit acceptance, use the [portable evidence and recovery recipe](portable-review-evidence.md).
