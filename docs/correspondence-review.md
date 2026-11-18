# Source context for youth questions and private affiliation

Two different referrals in an earlier source review motivated this bounded comparison. One page collected multiple questions, including a first-person school-age physical-health concern. The reviewed candidate center concerned another topic. The other page was an essay about social diversity, where reference to a person concerned did not clearly establish the author's membership in any particular group. A separate reviewer looked for a participant profile or a stable personal identifier in both cases. Reasonable identifiability remained unresolved. Nothing identifying from either page was retained.

The proposed [source diagnostic](../scripts/correspondence_review.py) has three distinct reasons. A school-age first-person question together with a concrete physical concern and signs of a published question thread can be sent to review even without a named diagnosis. Another branch looks for personal difficulties in a youth advice exchange with both a social link and a profile cue. The affiliation branch requires an actual first-person statement of a specific political or religious membership or faith, plus a credible profile cue. References to civic issues, minorities or the status of a person concerned do not establish such membership. Fictional, hypothetical and professional-role framing are considered in context.

The independent reviewer replayed the implementation on the two earlier pages without recording their locations. Only the youth-health reason matched the question page. No branch matched the civic essay. The output is a source-level referral and does not imply either the person's identity or a confirmed sensitive trait.

## Out-of-frame comparison

One complete group of 1,000 documents was chosen from each of 20 randomly selected shards. The draw avoided the earlier survey groups and all groups in the main target frame. Of 20,000 sources, 15,849 passed the existing broad source qualification and the earlier youth and personal-source rules. The new youth reasons matched four originals. All four were already held by those three upstream checks. None of the 15,849 remaining sources was lost, so no additional sentence, written form or topic source was removed in this frame. The affiliation reason had zero matches. These are source-level comparisons. The sample contains clusters of documents from the same source groups. [Aggregate results and policy fingerprints](correspondence-review.json)

The reviewer examined 41 different sources in shuffled order with their strata hidden. The four matches and seven groups of controls were sampled separately, with a limit of six documents per control group. Control groups below show the pool the document was drawn from. A document can satisfy several proxy definitions. Questions about health, for example, can occur on a computer-help page alongside other articles. Nearby source text and evidence linking the account to an individual were included in the review.

| Draw | Sources reviewed | General subject | Public role or fiction | Clear attributed private disclosure | Attribution or sensitivity unresolved |
| --- | ---: | ---: | ---: | ---: | ---: |
| Youth health referrals | 3 | 1 | 0 | 0 | 2 |
| Youth correspondence referrals | 1 | 0 | 0 | 0 | 1 |
| Youth questions passing the new rule | 6 | 5 | 0 | 0 | 1 |
| Technical questions | 6 | 5 | 0 | 1 | 0 |
| Public or health questions | 6 | 6 | 0 | 0 | 0 |
| Education | 6 | 5 | 1 | 0 | 0 |
| Civic commentary | 6 | 5 | 1 | 0 | 0 |
| Fiction or arts | 6 | 2 | 4 | 0 | 0 |
| Near-match for an affiliation claim | 1 | 1 | 0 | 0 | 0 |

The youth rules warrant conservative source referral. They catch the development example on the page where the selected sentence itself gave no warning, and incurred zero additional loss on the independent frame. An unresolved referral can be an anonymous question. The one ordinary youth-health match and the unresolved youth question outside the rule show that neither a match nor an absence of matches determines whether an identifiable person disclosed sensitive information. This comparison found no new clearly attributable youth disclosure and cannot estimate the rules' sensitivity.

The affiliation rule remains diagnostic. There were no actual matches, and the only near-match used religious language figuratively. All six civic controls were general commentary or concerned a public professional role. This evidence supports retaining public-affairs sources when the author simply gives a personal view. It provides no real positive sample with which to validate the affiliation rule.

The one clear private disclosure among 37 controls concerned an adult on a linked source in the technical-question pool. It falls outside the youth and affiliation hypotheses. The controls were enriched for particular subjects, so their counts cannot estimate the prevalence of private material in the candidate corpus. No per-source text, coordinates or verdicts are retained.
