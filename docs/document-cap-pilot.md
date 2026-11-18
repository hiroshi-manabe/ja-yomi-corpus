# Sampling up to three sentences per source document

On a held-out frame of 384 FineWeb2 Japanese documents, a few long pages contributed enough corrupted text to materially change the sample. The ordinary hybrid passage policy retained 10,122 sentences from 368 documents. The ten documents with the most eligible sentences supplied 2,878 (28.4%). In a context review, five of those documents contained sentences with unrelated words repeatedly substituted for Japanese nouns or expressions. Together those five supplied **1,268 of 10,122 eligible sentences (12.5%)**. With a cap of three, their combined contribution was **15 of 1,094 (1.37%)**. Both page-exposure figures follow exactly from the selection counts. Some sentences on those pages were coherent.

| Per-document cap | Sentences drawn | Represented documents, cap / uniform | Sentences from top ten, cap / uniform | Distinct kanji pairs, cap / uniform | Distinct katakana runs, cap / uniform |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 368 | 368 / 164 | 10 / 105 | 1,390 / 1,232 | 336 / 298 |
| 3 | 1,094 | 368 / 269 | 30 / 313 | 3,195 / 2,872 | 821 / 737 |
| 8 | 2,612 | 368 / 335 | 80 / 743 | 5,730 / 5,304 | 1,514 / 1,404 |

The uniform comparator draws the same number of sentences without replacement from the same 10,122. Capped draws choose up to the specified number uniformly without replacement within **each** eligible document. Means are rounded across 100 reproducible draws. At cap three, the middle 95% of simulated differences were +153 to +542 distinct kanji pairs and +21 to +143 katakana runs. This variation comes from the sentence draw and excludes uncertainty about the source population.

## What the review found

I inspected 114 eligible sentence centers with neighboring text in 38 documents. The review included all ten highest-output articles, eight random articles from ranks 11–40 and twenty random articles from the remaining 328. Each article contributed three random eligible centers. I judged the center in context. Technical terminology, commercial writing, informal dialogue and adult writing were eligible. The 114 labels comprised 87 usable, 12 clear keyword substitutions or incoherent rewrites, seven links or interface fragments, four broken or layout-dependent fragments and four uncertain cases.

All 12 clear cases of incoherent rewriting occurred in the five high-output documents. One article substituted graphics-card names into unrelated accounts of fishing, seasonal changes and sports. Another applied renovation vocabulary to sentences where it did not fit. An informal conversation thread contributed 835 eligible sentences and its three inspected centers were coherent. Long pages also included a political speech and property-management advice. The cap reduces the contribution from those legitimate sources as well.

In an additional context check of four actual draws per arm at cap three, the capped draw included a valid repair description and a shopping instruction split from its object. The uniform draw included conversational laughter notation, a translated rental description, a cycling-sock caption, and a malformed passage about freelance work. The eight examples illustrate residual issues. Their spans are recorded separately from the 114 rate-estimation centers.

| Sentence-level estimate | Uniform | Cap 1 | Cap 3 | Cap 8 |
| --- | ---: | ---: | ---: | ---: |
| Clear keyword substitution or incoherent rewriting | 9.45% | 1.09% | 1.10% | 1.23% |
| All clear defects, including interface text and broken fragments | 18.04% | 15.14% | 15.27% | 16.64% |

These estimates weight each reviewed document by its selection contribution and the inverse probability of document review. The cap-three change for keyword corruption was −8.36 percentage points. For all clear defects it was −2.76 points, with a within-frame bootstrap interval of −8.90 to +5.27. A stratified document-and-sentence bootstrap gave −11.16 to −5.42 points for keyword corruption, conditional on observed issues. There were zero observed keyword-corruption centers outside the top ten, so resampling cannot describe missed corruption in those other documents. One assistant reviewed only three sentences per sampled page. The audit used 12 source blocks and does not establish a FineWeb2-wide prevalence or guarantee cleaner individual sentences.

## Which written forms lose support

Total variety rose while some individual forms became harder to sample. For forms present in at least five eligible documents, the cap-three draw averaged 1,209 of 1,350 supported kanji, 873 of 1,104 pairs and 149 of 195 katakana runs. The equal-size uniform draw averaged 1,184, 828 and 141 respectively.

For each supported form we calculated its exact probability of appearing at least once, from the number of containing sentences per document. At cap three, **60 kanji, 88 pairs and 19 katakana runs** lost at least 20 percentage points of inclusion probability. Gains of at least 20 points affected 98, 184 and 37 forms respectively. For example, the chance of including 〈流行〉 moved from 74.7% to 20.6%, 〈半分〉 from 68.2% to 20.1%, and 〈ダメ〉 from 79.9% to 24.4%. These forms can be sought in independent clean sources when constructing the final balance.

The earlier narrow adult-content proxy (熟女 or 人妻) occurred in 49 eligible sentences from just five source documents. At cap three the matched draws averaged 3.90 marker sentences versus 5.53 uniform. At cap eight the means were 6.75 versus 12.77. This concentration warrants explicit adult-domain coverage checks. Counts for two words alone cannot measure a genre. Cap three is a candidate for an independent trial alongside the passage quality filters, conditional on auditing lost forms and source diversity.

## Reproduce the trial

The study uses the pinned [FineWeb2 source](streaming-and-freeze.md), the 12 reserved 32-document blocks from frame seed `2026111921`, the privacy-screened hybrid policy, draw seed `2026111927` and context-review seed `2026111928`. The eligible-span fingerprint, exact probability changes, draw intervals and private-text-free review coordinates are recorded with the results. The study uses no geographic veto. [Results](document-cap-pilot.json) · [Review spans and labels](document-cap-review.json) · [Experiment code](../scripts/document_cap_pilot.py)

```sh
uv run --with pyarrow==18.1.0 --with requests==2.34.2 python -B \
  scripts/document_cap_pilot.py --review docs/document-cap-review.json --output /tmp/document-cap-replay.json
```

The review labels are `p` for usable prose, `s` for incoherent rewrites or substituted keywords, `a` for navigation/interface/link-list text, `f` for a damaged or layout-dependent sentence, and `?` for uncertain. The replay checks the saved coordinates and digests before using the labels.
