# Kanji-pair frequencies before morphological analysis

In the 384-document FineWeb2 Japanese pilot, the targeted selection filter removed **580 of 67,504 adjacent kanji-pair occurrences (0.86%)**. All **17,226 distinct pairs** still occurred in the retained material. Of the 50 most frequent pairs, **49** were shared between the raw and filtered web samples. **22** were shared between the filtered sample and the half-weight BCCWJ core. On this measure, the difference between sources was much larger than the effect of this cleaning pass. [Random draw and selection rules](fineweb2-random-pilot.md)

| Measure | FineWeb2 as released | FineWeb2 after targeted filtering | Half-weight BCCWJ core |
| --- | ---: | ---: | ---: |
| Source documents or excerpts | 384 | 384 | 1,980 |
| Candidate fragments (weighted for BCCWJ) | 17,173 | 16,946 | 37,227 |
| Adjacent kanji-pair occurrences | 67,504 | 66,924 | 252,820.5 |
| Occurrences consisting of a complete run of exactly two kanji | 30,504 | 30,307 | 95,904.5 |

## Differences between sources

![Occurrences per 10,000 adjacent kanji pairs in filtered FineWeb2 and the adjusted BCCWJ core. 商品 and 記事 lead the differences toward FineWeb2. 日本 and 平成 lead the differences toward BCCWJ.](kanji-pair-frequency.png)

商品 appeared in 57 web documents, 記事 in 80, and 紹介 in 81. The higher web rates are consistent with product descriptions and references to articles. Each occurrence would need context to identify its genre. In the other direction, 平成 is especially sensitive to the reference design. Of its 387 weighted BCCWJ occurrences, 346.5 came from white papers even after half-weighting. The web sample had six occurrences in five documents. Using BCCWJ as a frequency target for 平成 would import this feature of the reference into the web selection.

The chart shows the five largest differences in each direction, measured per 10,000 adjacent pair positions in each corpus. On the higher-frequency side, a displayed pair must occur in at least ten documents or excerpts, and one source may supply at most 25% of that side’s occurrences. These conditions apply only to the display. A value of zero for 二十 refers to the 384 sampled web documents. A [separate 12,000-document check](bccwj-guided-selection.md#why-二十-was-absent-from-the-first-sample) found 157 literal occurrences. Counting only complete runs of exactly two kanji gives 26 shared pairs among the two sources’ top 50. 商品, 記事, 紹介, 日本 and 事業 all retain their direction of difference under that definition.

## Following up on cleaning and coverage

- **What the filter removes.** 相談 dropped from 137 occurrences to 111, the largest absolute drop, while it remained in all 36 contributing web documents. 治療 fell from 79 to 63, still across the same 17 documents. Inspect the removed lines in context to determine whether they were redundant labels or useful prose.
- **Repetition that survives.** The retained sample contained 132 occurrences of 掲示 across eight documents. A single document supplied 109. Such concentrations identify pages to inspect for repeated navigation, listings, or sustained discussion of one topic.
- **Coverage across documents.** 熟女 occurred 123 times, but in only three documents, with 106 occurrences in one. Its raw frequency would give a misleading impression of how broadly adult or erotic writing is represented. Assess that subject across independent sources and check examples in context. A single character pair cannot supply a genre label.

For sentence selection, use the raw-to-filtered comparison to find what each cleaning rule removes. Use the comparison with BCCWJ to identify writing styles or topics worth inspecting. Kana-only navigation, Latin-only text and punctuation can all disappear without moving any kanji-pair count. Retain the sentence- and script-level checks alongside this measure.

## Counting method

Work on the original surface before morphological analysis. Count overlapping adjacent Unicode CJK unified or compatibility ideographs inside each candidate fragment. Whitespace, kana, punctuation, iteration marks such as 々, and missing source spans break a run. Preserve the written forms. For 社会保障, the adjacent pairs are 社会, 会保, and 保障. It contributes zero to the separate count of complete runs of exactly two kanji. A character pair can cross a word boundary, and the spelling alone does not identify its reading.

The inputs are the pinned FineWeb2 Japanese training sample and the 2011 BCCWJ core used for the balance study. Reconstruct each core excerpt from unique original offset ranges. There are 191 gaps, and keeping them separate prevents 16 spurious adjacent pairs before weighting. Count each white-paper and newspaper occurrence at 0.5 and each other occurrence at 1. Count distinct contributing documents or source excerpts without weights. Rank by frequency, breaking ties by the literal pair. Reproduce the aggregate tables and rankings with `python3 scripts/kanji_pair_pilot.py --bccwj-core /path/to/core_SUW.zip`. [Replay script](../scripts/kanji_pair_pilot.py) · [BCCWJ reference design](bccwj-and-benchmark.md#a-weighted-reference-for-fineweb2) · [Pinned FineWeb2 training data](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2/tree/af9c13333eb981300149d5ca60a8e9d659b276b9/data/jpn_Jpan/train)
