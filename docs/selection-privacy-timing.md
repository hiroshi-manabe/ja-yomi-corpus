# FineWeb2 selection with personal-disclosure review at reading annotation

The selector draws sentences from complete source pages using writing quality, contextual support, spam rules and sampling limits. Topics such as arrests, illness and hospitalization stay eligible. This also applies to nearby text used to interpret sentence boundaries, detect advertising campaigns and score fluency. The resulting samples are private candidates awaiting [annotation-time judgment](reading-and-review.md#sensitive-disclosures-at-annotation-time).

## Comparing the two 100,000-sentence samples

Both draws use the same 240,000 original pages in 240 source groups across 105 shards of the pinned Japanese FineWeb2 snapshot. The source groups, sampling seeds, target of 100,000, three-per-page limit and three-per-identical-surface limit are the same. The earlier sample screened for personal disclosures before and after some of those operations. We reran the selector on every original page. Restoring a fragment can change which other fragments have valid neighbors or win a place under a limit. A change in a word's frequency describes the two resulting draws, and does not identify which rule affected an individual occurrence.

The lexical comparison uses the same local MeCab/IPADIC analysis and BCCWJ core reference for both draws. A word key combines its base form, part of speech and proper-noun status. Literal presence counts sentences containing a spelling, including occurrences within a longer word. White papers and newspapers have half weight for reference frequency. A term's distinct-excerpt count counts each BCCWJ excerpt once. [Earlier sample and method](bccwj-vocabulary-gaps-100k.md)

The corrected run segmented 11,255,328 source fragments. The quality rules and page limit yielded 167,607 occurrences. Limiting identical sentences to three contexts removed 640, leaving **166,967** eligible for the uniform draw, compared with **115,377** previously. The new 100,000 sentences contain 99,648 distinct surfaces from 62,182 pages on 35,479 grouped sites. [Corrected frame and counts](retained-100000-v2-frame.json) · [Earlier frame](retained-100000-frame.json)

| Spelling | Earlier sentences containing it | Corrected sentences containing it | Earlier exact word tokens | Corrected exact word tokens |
| --- | ---: | ---: | ---: | ---: |
| 容疑 | 0 | 29 | 0 | 32 |
| 逮捕 | 1 | 39 | 1 | 40 |
| 退院 | 0 | 23 | 0 | 24 |
| 入院 | 15 | 69 | 16 | 72 |
| 判決 | 8 | 24 | 12 | 28 |
| 障害 | 51 | 202 | 68 | 244 |
| 公判 | 0 | 2 | 0 | 2 |
| 官房 | 0 | 1 | 0 | 1 |
| 白書 | 0 | 0 | 0 | 0 |

容疑 occurs on 973 original pages. The corrected sample has 29 sentences containing that spelling from 28 distinct pages. The literal counts on the unfiltered pages agree across both runs for all 4,966 reference spellings. [Word-key comparisons](bccwj-vocabulary-gaps-100k-v2.json) · [Source and selected-sentence counts](bccwj-source-literal-100k-v2.json)

Both samples contain **2,562 of the 2,570** word keys found in at least 20 BCCWJ excerpts. 容疑 returned, and 十二月 dropped from two literal matches to zero. The numeric spelling 12月 appears in 106 corrected sentences after width normalization. The six unobserved URL-related keys and the proper-noun analysis of 共同 were common to both draws. The spelling 共同 appears in 72 corrected sentences. At the ten-excerpt cutoff, coverage rose from 4,960 to **4,964 of 4,992** word keys. Both draws covered all 288 keys at the hundred-excerpt cutoff. [Common-word thresholds and complete gap lists](bccwj-vocabulary-gaps-100k-v2.json)

## Reproduce the private sample

From the repository root, use the pinned environment and locally installed Ruri and Rinna models. The collector downloads bounded ranges from the original source, checks every selected occurrence against its offsets, and writes an owner-only numbered text file to `local-sample/retained-100000-v2.txt`. It removes its temporary working directory on ordinary exit. The frame receipt contains hashes, source-group IDs and aggregate counts. The original-page reads transferred 1,579,226,331 bytes. Six registered campaign reference pages were fetched separately. All scoring ran locally using CPython 3.11.13, ONNX 1.17.0 and ONNX Runtime 1.23.2 on arm64 macOS. This replay used no paid API and uploaded no data. [Environment and models](reproduce-selection.md#prepare-the-environment) · [Current sample collector](../scripts/sample_retained_100k.py)

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
py="$state/runtime/selection-py311/bin/python"
"$py" -B scripts/sample_retained_100k.py --models "$state/models"
```

For a smaller reading copy with complete neighboring fragments and a blind linguistic review, see the [32 contextual examples](representative-filter-sample-v2.md). The two draws serve different purposes and have separate receipts. Raw source text and private annotated inputs stay outside Git.

To reproduce the BCCWJ word comparison, supply the local licensed core archive. The command checks that the numbered input matches the frame receipt. [Lexical analysis](../scripts/bccwj_vocabulary_gaps.py)

```sh
"$py" -B scripts/bccwj_vocabulary_gaps.py --core "$HOME/Software/bccwj/core_SUW.zip" \
  --sample local-sample/retained-100000-v2.txt --frame docs/retained-100000-v2-frame.json \
  --compare-earlier docs/bccwj-vocabulary-gaps-100k.json > local-sample/word-counts-v2.json
```
