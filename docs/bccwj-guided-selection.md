# BCCWJ-guided selection of Japanese web text

Use the half-weight BCCWJ core to guide the mix of the whole web selection. Cleaning handles duplicate text, interface labels and sentence-boundary artifacts. Thinning can reduce the influence of perfectly readable but overrepresented web prose. For example, an ordinary product description still has a chance of selection. The decision depends on the other expressions in the passage and how well its kind of writing is represented.

A later trial applied the same weighting to sentences that had already passed the production cleaning rules. It compared 30,295 eligible sentences with guided and equal-size random subsets across 60,000 source pages, including spellings that never appear in the BCCWJ sample. [Production comparison](production-lexical-thinning.md)

A second trial restored sentences until every observed kanji pair, katakana run and tracked cue still appeared on at least four sites, or on all its original sites if it had fewer than four. That retained 28,468 of 30,295 sentences. The kanji-pair distribution moved closer to BCCWJ. On the broader reference vocabulary, the katakana distribution stayed close to that of the full selection. The production candidate keeps the larger pool. If a smaller annotation set is drawn from it, fix its sentence IDs before assigning readings and record the coverage of that particular set. [Site-support comparison and replay](restored-thinning-breadth.md)

## Katakana as a second signal

In the same 384 web documents, the targeted cleaning rules left **17,121 occurrences of katakana runs**, compared with **17,284** before cleaning. All 5,368 distinct runs remained represented. The half-weight BCCWJ core contained **32,794 weighted occurrences**. Raw and filtered web shared 49 of their top 50 runs. Filtered web and BCCWJ shared 18.

| Katakana run | Filtered FineWeb2 per 10,000 runs | BCCWJ per 10,000 runs | Web documents | BCCWJ excerpts |
| --- | ---: | ---: | ---: | ---: |
| サイト | 91.7 | 22.1 | 55 | 54 |
| サイズ | 67.2 | 11.0 | 40 | 27 |
| ランキング | 28.0 | 5.0 | 25 | 14 |
| アメリカ | 11.7 | 52.0 | 10 | 75 |
| テロ | 0.6 | 37.5 | 1 | 60 |
| インターネット | 12.3 | 45.9 | 13 | 67 |

These examples occur across multiple sources on the higher-frequency side. The comparison captures vocabulary associated with commerce and page navigation, and also differences in subject and period. The spelling インターネット itself was more frequent in the core despite the web origin of FineWeb2.

Count a maximal consecutive run of at least two katakana characters, requiring a katakana letter. Normalize width and attached voicing marks inside each katakana span, preserve small kana and the prolonged sound mark, and break at middle dots and other scripts. For example, ﾚﾋﾞｭｰ and レビュー count together, and オンラインショップ contributes one run. A run may cross a word boundary. These figures use katakana-run occurrences as their denominator, while the kanji-pair pilot used adjacent kanji positions. [Kanji-pair comparison](kanji-pair-balance.md) · [Kana and numeral replay](../scripts/kana_balance.py)

## Trial of BCCWJ-guided thinning after cleaning

This first trial used the narrow filter. The [strict web selection trial](strict-web-selection.md) reruns the weighting on the smaller pool after additional noise removal.

The trial started with the same **16,946** eligible fragments. Split the 384 original documents into even and odd positions in the seeded draw. Estimate web frequencies on one half and sample the fragments of the other, then swap halves. The BCCWJ reference gives white papers and newspapers weight 0.5 and other registers weight 1. Use all positions in each script family to compute rates. A spelling can lower a fragment’s probability only if it appears in at least six training web documents and five BCCWJ excerpts. This keeps an unfamiliar spelling or an expression absent from the core from triggering a penalty on its own.

For each eligible spelling, measure the relative excess as `max(0, 1 − BCCWJ rate / training web rate)`. Average the excess across all kanji-pair positions and separately across all katakana runs in the fragment, with zero for unmatched spellings. Average the available family means. The trial retention probability is `1 − 0.65 × mean excess`, giving a theoretical floor of 35%. A fragment with no scored positions is retained. The factor and support thresholds were fixed for this pilot. Production sampling rates can be chosen after measuring coverage.

The guided draw retained **15,791 fragments (93.18%)**, from all 384 documents. For comparison, draw the same number uniformly in each held-out half, using 20 independent random controls per fold. Measure total variation distance to BCCWJ on the training-supported spellings and one remaining category, separately for each script. Zero means the compared shares are identical. The figures below are means of the two held-out fold distances, with equal weight per fold.

| Distribution distance to BCCWJ | Before thinning | Uniform thinning, same size (mean) | Guided thinning |
| --- | ---: | ---: | ---: |
| Adjacent kanji pairs | 0.1351 | 0.1354 | 0.1216 |
| Katakana runs | 0.0598 | 0.0598 | 0.0492 |

On the pooled held-out material, 商品 fell from 33.6 to 28.6 occurrences per 10,000 kanji pairs, 記事 from 28.4 to 18.9 and 紹介 from 25.7 to 24.2. 日本 stayed close to its starting rate (27.6 to 27.8). Per 10,000 katakana runs, サイト fell from 91.7 to 74.7 and サイズ from 67.2 to 57.9. A single web document supplied 109 occurrences of 掲示 before thinning and 108 afterward. Repetition concentrated on one page needs its own cleaning rule. The improvement measures agreement with the chosen lexical reference. Diversity of genres and correctness of readings require their own checks.

The draw retained **993 of 1,055** digit-plus-counter or calendar-unit fragments from **250 of 252** contributing documents. It retained **2,068 of 2,232** Japanese/Latin mixed-script fragments from **284 of 289** documents. The two adult-vocabulary markers 熟女 and 人妻 remained in 105 of 106 marked fragments from all five contributing documents. Those two markers cannot establish subject coverage. All **1,971** fragments with neither a kanji pair nor a katakana run survived, increasing their share from 11.63% to 12.48%. Check that group for both useful short or kana-only utterances and residual navigation.

For the full selection, first inventory the cleaned population across all shards. Estimate common-feature rates globally, set domain coverage and per-site limits, then sample using stable source IDs and a recorded seed before freezing the selection. Compare proposed mixtures against a uniform web sample and the half-weight BCCWJ on lexical diversity, document diversity and difficult reading cases. Give product reviews, modern technical writing, adult/erotic writing and other poorly represented target categories explicit coverage checks. The printed number conventions and historical topics of BCCWJ warrant separate checks as well. Keep an independent uniform web sample so that these checks can also reveal what the guided selection misses. Reproduce the trial with `python3 scripts/thinning_pilot.py --bccwj-core /path/to/core_SUW.zip`. [Thinning replay](../scripts/thinning_pilot.py) · [Results by fold and random draw](thinning-pilot.json)

## Why 二十 was absent from the first sample

The first 384 intact web documents had zero literal occurrences of 二十. The digit spelling 20 or ２０ occurred 84 times in 58 of those documents. The released text also had no instances of 二〇, 廿, はたち or ハタチ in that first draw. An additional draw from the same pinned Japanese training split found **157 occurrences in 75 of 12,000 documents**, spread across **22 of 24 blocks**. The check searched the released text before sentence splitting, cleaning, character normalization or sampling based on the BCCWJ reference. This establishes that the release contains this spelling.

| Spelling in the additional 12,000 documents | Occurrences | Documents |
| --- | ---: | ---: |
| 二十 anywhere, including longer strings | 157 | 75 |
| 20 as a digit run, including full-width digits | 3,489 | 1,930 |
| 二十歳 | 13 | 13 |
| 20歳, including full-width digits | 115 | 85 |
| 二十代 | 8 | 8 |
| 20代, including full-width digits | 431 | 241 |

The specific age expressions illustrate a difference in spelling. The two broad rows have different matching rules. 二十一 contains 二十, while 120 and 2020 do not satisfy the digit-run test. A run of digits spelling 20 can also be part of a date, decimal or time. The narrower rows overlap with the broad rows.

At the additional sample’s document frequency of 75/12,000 (0.625%), the illustrative chance of zero hits in a simple random draw of 384 documents is `(1 − 75/12000)^384 ≈ 9.0%`. This is a plug-in estimate. The 12,000 documents were sampled in blocks, and the true frequency in the entire release is unknown. To reproduce the check, divide the 400,138,563 training rows, in the original sorted file order, into consecutive blocks of 500. Draw 24 block indices with `random.Random(20261120).sample(range((400138563 + 499) // 500), 24)`. All sampled blocks were complete and disjoint from the original 384 documents. Search each intact document. Count 20 as ASCII or full-width 2 followed by ASCII or full-width 0, with no ASCII or full-width digit on either side. [Pinned Japanese training split](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2/tree/af9c13333eb981300149d5ca60a8e9d659b276b9/data/jpn_Jpan/train)

In BCCWJ, the earlier kanji-pair count used the original-text field. It contains **461** literal occurrences of 二十 (**287** after weighting). The normalized token surface alone would have given 2,278 unweighted occurrences because the corpus converts numbers for morphological analysis. Of the 461 original-text matches, 348 came from newspapers, 81 from publishing books, 30 from magazines and two from blogs. Across registers, 313 matches were immediately followed by a kanji digit from 一 to 九. In the newspaper stratum, 202 of 348 (58%) matched 二十 followed by an optional digit 一–九 and then 日, as in a day of the month or a duration. BCCWJ’s own Yahoo! Q&A and blog excerpts together contained **two** instances of 二十 versus **66** digit runs spelling 20. Both the small web draw and the composition of the reference help explain the original contrast. [BCCWJ number transformation](https://clrd.ninjal.ac.jp/bccwj/dvd-index.html)
