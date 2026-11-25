# Specialist-first spam recall

The audit starts with the pool rejected by the broad FineWeb2 filter. Each panel randomly draws 500 sentence occurrences without an overlapping specialist flag. Reviewed source sites, rows, and identifiable related groups are withheld. The screen is frozen before the panel is reviewed. Any confirmed spam in the selected span counts as a miss, including examples of already documented mechanisms. Adjacent noise, ordinary quality issues, and uncertain cases have their own labels.

The experimental rules add targeted evidence for fake marketplace reviews and ratings, source-snippet joins, regional doorways, affiliate testimonies, and lexical substitutions. The regional comparison uses reviewed source pages and ordered clause matches across different locality routes. The copy comparison requires reuse of a reviewed spam passage, supported by a second shared clause in its vicinity. These signals are review flags.

The whole-pool general scorer was set aside after an exploratory draw. The first six completed panels ran without it. The table begins with draw 2. Draw 1 was exploratory. The optional fallback first checks the named family gates. Only a passage with no applicable family can reach the general scorer. A low score inside an applicable family leaves the passage with that family.

| Panel | Sentences reviewed | Confirmed missed spam spans | Uncertain |
| --- | ---: | ---: | ---: |
| Hand-written specialist revision | 500 | 25 | 15 |
| Additional cues and regional witnesses | 500 | 25 | 20 |
| Expanded cues and campaign-copy witnesses | 500 | 35 | 18 |
| Separate catalog, source-join, affiliate and rewrite scorers | 500 | 17 | 18 |
| Wider family gates and regional archive corroboration | 500 | 11 | 13 |
| Family thresholds at 45% of their fitted values | 500 | 9 | 13 |
| Family thresholds at 35%, with fallback on unrouted passages | 500 | 3 | 9 |
| Three dedicated checks for the previous misses | 500 | 1 | 11 |
| Dedicated diary republication cue | 500 | 3 | 14 |
| Engagement wall, copied finance footer, and regional dating cues | 500 | 2 | 17 |
| Copied paywall, headline feed, and footer filler cues | 500 | 2 | 9 |
| Place-slot and sports-catalog contamination cues | 500 | 3 | 10 |
| Forum-feed, supplement pitch, and rotating catalog cues | 500 | 3 | 11 |
| More sensitive rewrite specialist and three targeted cues | 500 | 5 | 11 |
| Diary-wrapper variant and targeted content-splice cues | 500 | 3 | 12 |
| Fiction filler, copied sports report, and racing signup cues | 500 | 3 | 10 |
| Product insertion, off-site market report sales, and story mirror cues | 500 | 3 | 12 |
| Cinema mirror and affiliate diary fillers, plus a 0.012 unrouted threshold | 500 | 4 | 9 |
| More sensitive rewrite specialist and four targeted cues | 500 | 2 | 12 |
| Same-site reprint corroboration and headline montage cue | 500 | 3 | 13 |
| Fake-review bait, unanswered-query, and uncredited mirror cues | 500 | 1 | 19 |
| Broadcast transcript cue and supplemental unrouted scoring | 500 | 0 | 16 |

Most of the confirmed cases in the first six panels belonged to known families. Examples include cosmetics and loan vocabulary inserted into unrelated grammatical slots, catalogs wrapped around copied articles, and generic promotions shared across municipality routes. The counts come from separate source frames.

The named scorers are fitted separately on reviewed examples assigned to each family and on non-spam controls that enter the same family. They run only when the page satisfies the corresponding evidence gate. In the first scored panel they added 1,006 review flags among 2,644 remaining candidates. Several confirmed misses lacked the evidence required to enter the relevant gate. The later regional comparison can search unlabelled cached siblings on the same host for aligned clauses on distinct locality routes.

In the first panel with the scoped fallback, the specialist checks flagged 3,565 of the 7,195 broadly rejected candidates left after prior-review exclusions. The fallback flagged 2,507 more, leaving 1,123 eligible. These figures measure review volume within the already rejected pool.

Dedicated checks from the later panels cover several kinds of evidence.

- Repeated locality and service terms inserted into unrelated grammatical slots. Examples include regional dating and company formation.
- Product names forced into copied clinic prose, a baseball article and its tables, a personal essay, or the heading above a fiction excerpt. Some campaigns rotate both the product and the copied article.
- Reused source wrappers around diaries, news, forum openings, reviews, and stories. The strongest evidence includes recurring formatting across multiple pages, an original publisher’s paywall and repeated seam, or a copied passage paired with a recurring promotion.
- Lead-generation and manipulation cues such as forced social engagement, a translated market report with matching off-site sample and purchase links, and an affiliate pitch padded with unrelated diary text.
- Span-level quality defects recorded independently of spam. One example is a stock literary placeholder appended after a site footer.

A development replay of earlier misses showed that using 20% of the fitted threshold for the rewrite specialist would have flagged nine of eleven cases that entered a named family. That setting left the other family thresholds in place. The fresh evaluation still found five misses, all outside the existing scoring-family gates. The specialist checks were extended for those mechanisms.

The targeted checks alone now match the selected spans of all 31 confirmed misses from draws 8–18 on replay. Those examples informed the checks. A separate replay scored nine earlier misses outside the named gates. Seven exceeded the trial fallback threshold of 0.012, compared with the previous threshold of 0.0194. Those cases informed the threshold trial. In the fresh trial, specialists flagged 10,125 of 19,466 rejected candidates after prior-review exclusions. The unrouted fallback flagged another 8,260, leaving 1,081 available for sampling. The panel still found four misses. Three entered the existing rewrite gate and scored above 15% of that specialist's fitted threshold. The other was a raw forum mirror with preserved account and reply markup. All four now have targeted checks. The fresh panel at that rewrite threshold found two misses, a reprinted diary and an article permalink filled with alternating headlines and outlet names. The next revision adds a specialist that corroborates third-party reprint wrappers against same-site archived pages, plus a dedicated headline montage cue. The subsequent panel found revised forms of affiliate review bait, an unanswered query followed by an unrelated offer, and short borrowed news. These have their own new checks. The next panel narrowed the observed misses to one copied broadcaster transcript, identified through same-host corroboration. A dedicated cue now checks for the original broadcast attribution and preserved video markup. An additional local scorer was trained on 80 confirmed spam and 9,361 non-spam examples outside all named families. A 500-sentence panel kept out of training informed the trial threshold. The scorer flagged two of three confirmed misses and 83 of the 493 unrouted cases in that panel. The new scorer is evaluated only on cases that reach the unrouted fallback and receive no existing flag.

The final draw was the first with zero confirmed misses. Three reviewers examined 500 sentences across 499 related source groups, with 16 uncertain cases. The full audit comprised 22 completed draws and 11,000 unique sentences. Among the 27,212 broadly rejected candidates left after holding out previously reviewed sources in the final frame, the named checks flagged 14,207, the existing unrouted scorer flagged 11,584, and the supplemental scorer flagged 221. The final settings flagged 26,012 candidates for review (95.6%), leaving 1,200 eligible for the draw. These results apply to that residual pool.

Use `draw_spam_novelty_audit.py --help` for the campaign-witness and named-family review options. The optional reprint specialist reads a local SQLite index of captured pages, keyed by normalized host, to find other pages that use the same third-party attribution format. The draws, local models, specialist receipts, reviewers’ evidence, and source frames are in the private `spam-recall-audit-20261120` audit directory. No paid API calls were made.
