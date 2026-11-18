# Source-linked health information in otherwise ordinary content

A technical-question control in the earlier source comparison included an ordinary author's own injury and its effect on daily physical function. A persistent author account linked the disclosure to the writer. The review did not establish a real-world legal identity or a diagnosis. The source group was outside the production frame. An exact replay with the archived base rules, semantic model and final policy found that all three capped occurrences would have survived. One directly described the injury. The source qualification admitted the page and the fragment screen withheld none of it. [Earlier blinded comparison](correspondence-review.md)

The optional source check looks for three kinds of evidence together. First, the page has a signed author, profile or account marker in a personal publication or question format. Second, a nearby first-person account describes a loss of physical function and names the relevant part of the body in the same clause. Third, the passage describes an experienced episode with time-course or treatment evidence. The surrounding passage is checked for fictional, hypothetical or general advisory framing. A whole-source referral also covers an unrelated sentence from the same page. In a multiperson question index, a page-level profile marker may belong to someone other than the speaker, so the result is a conservative referral.

The checks specifically distinguish a runner reporting ordinary soreness, a product review about comfort and a technical feature that stopped working. All three pass the check in regression examples. The source check does not require a particular illness name, and the test suite includes invented examples of a signed account and a patient question that continues on to an unrelated topic. [Source check](../scripts/linked_health_review.py) · [Examples](../scripts/test_linked_health_review.py)

## Independent check

The rule, including all thresholds, was set before drawing one new group from each of 16 different shards. The groups were disjoint from the earlier 20,000-source study, the large target frame and the initial survey. Among 16,000 documents, 12,511 passed the earlier source qualifications and both approved youth checks. The new rule matched two pages. One was already held. The other would add a hold on one source out of 12,511, or 0.008%. The earlier technical review triggered this rule on its exact source bytes. That example was used in designing the rule and is excluded from the independent counts. [Aggregate counts and rule fingerprint](linked-health-review.json)

| Overlapping source proxy in the new frame | Previously qualified | Additional sources held |
| --- | ---: | ---: |
| Profile, physical or clinical terms and treatment or function vocabulary | 6 | 1 |
| Sport and ordinary discomfort | 13 | 0 |
| Technical articles or questions with a profile and bodily or clinical terms | 46 | 0 |
| Public educational content or fiction with bodily and clinical terms | 39 | 1 |

A reviewer read both matched pages and 20 distinct controls in random order without knowing which rule had selected the page. Five controls came from each source proxy. In those contexts, ordinary physical discomfort, product safety, technical discussions, public work and fictional events remained distinguishable from a private clinical account. The public or fictional focal contexts in both matches prompted a separate check of the exact phrase that satisfied the rule. These source-type proxies overlap and depend on vocabulary. Five controls from each proxy do not establish recall or genre-wide balance.
