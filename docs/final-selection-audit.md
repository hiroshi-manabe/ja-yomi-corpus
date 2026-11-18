# Quality review of the selected occurrences

The retained draw for a finished candidate uses a simple random sample without replacement over the FineWeb2 Japanese stratum, including approved in-source supplements. An external literary stratum, when present, has its own exhaustive review. The audit binds its separate canonical content digest, occurrence count and source count to the same candidate inventory. The audit first verifies the complete inventory of all 175 shards. A randomly chosen ordinal identifies a saved occurrence in that inventory. The code checks its source digest and original boundaries, then displays the center and up to two neighboring fragments on either side. Hidden context has a visible placeholder. The policy and full inventory hashes bind the review to that particular candidate.

The rejected draw uses a separate frame. For the preflight, seed 20261119551 selects one production row group per shard, excluding both the first survey group and the previously audited register group. A separate prospective draw uses seeds 20261119631 and 20261119632, eight rows per shard, and a third group separated from both the preflight and final groups. In the short last shard the third group also supplied the older register panel, so all 24 documents previously drawn there are removed from its sampling population. The actual final rejection audit uses frame seed 20261119601 and draw seed 20261119602. It additionally excludes the preflight group in every shard and rows from the earlier bounded tuning panels. Its global retained draw uses the independent seed 20261119613. If an earlier-reviewed row occurs, the tool records the overlap count and retries the entire random draw with the next predetermined seed. Such a retry samples conditionally on avoiding the previously studied sources. The same generator selects 12 source documents in that group. The study draws random occurrences from the pooled, eligible review population in those 2,100 documents. Differing cluster sizes, page lengths and within-shard selection probabilities limit extrapolation to other rejected occurrences.

Sources failing the whole-document privacy qualification contribute aggregate counts only. Their text and locators do not enter rejected review records. The audit replays original eligibility and the document cap from the exact archived base scripts and checks the results against saved base entries in the assessed frame. The rejection groups identify where a public occurrence left selection.

| Review pool | Evidence |
| --- | --- |
| Quality excluded | The original body rules or the later refinement exclude this public occurrence. |
| Document cap omitted | The occurrence passed the body and refinement checks but was absent from the original per-document cap. Its counterfactual outcome under subsequent stages is unknown. |
| Downstream quality excluded | The capped, qualified occurrence was absent from the actual input to the identical-surface cap. |
| Identical surface omitted | The occurrence was saved immediately before the identical-surface cap and absent from the final saved selection. |

The preflight uses the same independently chosen source documents and original-rule replay. It samples provisional retained occurrences only within this small frame. A final audit requires the finished saved selection and its actual input. The report stores aggregate counts and fingerprinted nonprivate verdicts. If a draw contains a privacy referral, that entire panel retains only aggregate verdict counts. Publishing the other ranks could identify a withheld sentence by subtraction. Independent replay checks a single hash of the whole ordered draw, the source frame and the aggregate size for these panels. It cannot reconstruct their individual verdicts. Other panels also support source verification of every fingerprint.

The audit runner accepts `--base`, `--base-rules`, `--pre-cap`, `--stage-rules` and `--model`. It verifies the entire qualified-stage policy, including semantic model files, rule hashes and runtime versions. A separate interpreter for those pinned libraries can be supplied with `--stage-python`. A finished selection also requires `--final`. The `--show` option prints one pool for local review. `--labels` and `--output` save the completed verdicts. `--review` replays and checks each saved result. [Audit runner](../scripts/audit_final_selection.py) · [Isolated base-rule replay](../scripts/audit_base_eligibility.py)

An explicitly approved supplemental center on an otherwise excluded source can be audited in isolation if its whole-source approval is bound to the manifest. All other context from that source stays hidden. Selection verdicts concern intact boundaries, spam, interface text, encoding, privacy and natural prose. The future reading benchmark will measure accuracy per kanji correction unit separately.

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
