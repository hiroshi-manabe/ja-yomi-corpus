# BCCWJ vocabulary in the retained Japanese web text

The original 1,000 and 11,695 sentences on this page were selected under the historical policy. [Current 100,000-sentence comparison](selection-privacy-timing.md)

The reference is the 2011 BCCWJ core, comprising 1,980 excerpts in six registers. Newspaper and government white-paper occurrences receive half weight. The other four registers receive full weight. [Reference and weighting](bccwj-and-benchmark.md)

The subsequent [100,000-sentence study](bccwj-vocabulary-gaps-100k.md) checks words that occurred in many separate BCCWJ excerpts and had zero matches in a fresh web sample.

## Whole words in the retained sentences

We used the same local MeCab 0.996 and UTF-8 IPADIC dictionary on the reconstructed BCCWJ text and two FineWeb2 selections. We counted content nouns, independent verbs and adjectives, and adverbs. A word is identified by its written base form, part of speech, and proper-noun status. Unknown words use the surface form. Inflections can therefore count together, while different spellings can remain separate. The comparison does not determine which pronunciation occurs.

| Compared with the full weighted core | First 1,000 retained sentences shown | Separate 11,695 retained sentences |
| --- | ---: | ---: |
| Content-word occurrences in the web sample | 10,464 | 106,836 |
| Of the 100 most frequent BCCWJ words, present | 97 | 100 |
| Of the 1,000 most frequent BCCWJ words, present | 812 | 978 |
| Of the 5,000 most frequent BCCWJ words, present | 2,213 | 4,368 |
| Distinct BCCWJ words present out of 41,917 | 3,814 (9.1%) | 13,518 (32.2%) |
| Share of weighted BCCWJ content-word occurrences accounted for by those words | 55.6% | 81.5% |

The broader selection contained all 288 words found in at least 100 separate BCCWJ excerpts. It contained only 2,349 of the 21,160 words found in a single excerpt. Proper nouns contribute to that long tail. Excluding proper nouns raises weighted occurrence coverage to 85.1% in the broader sample. [Aggregate results and counts by reference frequency](bccwj-word-coverage.json)

**How much coverage would the same amount of BCCWJ text achieve?** We split core excerpts into two disjoint sets within each register. Both web samples and twelve independently seeded BCCWJ control samples were evaluated against the same 991-excerpt reference. At 106,836 content-word occurrences, the broader web sample accounted for 81.8% of that reference. The BCCWJ controls had a median of 84.8% (range 84.7–85.0%). At 10,464 content-word occurrences, the first web sample covered 55.8% against a BCCWJ median of 60.4%. Matching by sentence count instead gives BCCWJ medians of 83.4% and 55.0%, respectively. The selected web sentences contain more content words per sentence. The control ranges describe variation across the twelve draws.

**Which words account for the difference?** 整備 appeared 18 times in the broader selection, compared with about 103 at the weighted BCCWJ rate. 障害 appeared 6 times against about 91. The broader sample contained no matching word entries for 文学, 入院, 逮捕 or 判決. The larger 267,747-sentence scan below found their literal character pairs 89, 21, 8 and 13 times, respectively, including occurrences inside compounds. The discrepancy can reflect the source mix, privacy or quality filtering, segmentation, and the size of each draw. Attributing a particular word’s scarcity to filtering requires measuring it before and after selection on the same pages.

## Written forms in a larger selection

A separate check covered 267,747 precision-selected sentences from 126,404 source pages in twelve FineWeb2 shards. Each reference form had to occur in at least five BCCWJ excerpts. A form counted as covered if it appeared anywhere in the web sample.

| Reference form | Forms seen in the web sample | Share of distinct reference forms | Share of weighted reference occurrences covered |
| --- | ---: | ---: | ---: |
| Individual kanji | 2,169 / 2,171 | 99.9% | >99.99% |
| Adjacent kanji pairs | 7,328 / 7,507 | 97.6% | 99.36% |
| Whole katakana runs | 896 / 902 | 99.3% | 99.61% |

The pairs can cross word boundaries. These measurements describe exposure to the original spelling before final duplicate removal. The two missing characters were 摑 and 鉉. BCCWJ uses 摑 in spellings of verbs that also occur in kana or with other kanji. [Glyph evidence](reference-glyph-gaps.md) · [Coverage measurement](../scripts/coverage_final.py)

The stored pair counts in these twelve shards also give three occurrences of 容疑. The subsequent [100,000-sentence draw](bccwj-vocabulary-gaps-100k.md) had none.

Comparing the same source groups in shards 0–2 isolates the effect of the final precision pass. It reduced 75,788 selected sentences to 66,657. Of the weighted reference occurrences in the table’s vocabulary, coverage changed from 97.65% to 97.16% for kanji pairs and from 98.87% to 98.41% for katakana runs. The lost forms in those shards included 閣僚 and パトロール. A small loss by total frequency can matter for a specific word.

Frequency and position also matter. In a separate 30,295-sentence selection, 購入 accounted for 23.97 occurrences per 10,000 kanji-pair positions, compared with 5.14 in the weighted core. In the twelve-shard selection, the automatic filter retained zero sentences ending in hiragana っ, a length mark after hiragana, or a small vowel after hiragana, under the studied definition. All three occur in BCCWJ. The separately reviewed supplements include examples of these endings. [Vocabulary frequencies](production-lexical-thinning.md) · [Endings in both corpora](expressive-ending-reference.md) · [Reviewed examples](expressive-ending-selection.md)

## Sample and calculation

The broader draw covered 24,000 source pages in 24 groups from twelve of the first 105 completed shards. Shard 0, which supplied the first 1,000 examples, was excluded. The saved precision stage retained 11,990 occurrences. Five failed the line-break check, and text-display checks withheld a further 290. The batch-wide three-copy limit removed none. The remaining 11,695 came from 5,476 pages on 3,742 grouped sites. The draw does not exhaust the Japanese snapshot or include the separately reviewed supplements. Only aggregate measurements were kept for the broader draw. No model API was used.

The chosen shard and group numbers, in source order, were `6 (27,2595)`, `16 (1560,2348)`, `26 (579,1989)`, `34 (343,1732)`, `35 (1734,2295)`, `51 (410,799)`, `55 (1264,2405)`, `61 (1622,2141)`, `76 (1901,1963)`, `81 (1259,1564)`, `89 (1408,1701)` and `99 (2075,2688)`. The result file pins the reference, input and dictionary hashes. The comparison program accepts one or more numbered UTF-8 sentence files. [Comparison program](../scripts/compare_core_vocabulary.py)
