# BCCWJ words missing from 100,000 retained FineWeb2 sentences

These results describe the original privacy-screened draw (version 1). The [corrected same-frame comparison](selection-privacy-timing.md) uses the current private candidate pool.

**容疑 was the clearest gap.** Among 2,570 content-word keys appearing in at least 20 separate BCCWJ core excerpts, 2,562 were present in the web sample. Of the eight absent keys, only 容疑 also lacked any occurrence of its spelling even after Unicode width normalization. The sample file on the project PC is `local-sample/retained-100000.txt`, with one numbered Japanese sentence per line. [Complete word counts and zero lists](bccwj-vocabulary-gaps-100k.json) · [Raw-page comparison](bccwj-source-literal-100k.md)

## Where the gaps are

| Minimum distinct BCCWJ excerpts per word | BCCWJ word keys | Seen in 100,000 retained sentences | Missing |
| ---: | ---: | ---: | ---: |
| 10 | 4,992 | 4,960 | 32 |
| 20 | 2,570 | 2,562 | 8 |
| 30 | 1,693 | 1,689 | 4 |
| 50 | 888 | 886 | 2 |
| 100 | 288 | 288 | 0 |

- **容疑** occurred 215 times across 39 BCCWJ excerpts, including 190 occurrences in newspapers. After half-weighting newspapers and white papers it counts as 119 occurrences. The literal text appeared on 973 of the 240,000 original web pages and in zero of the final 100,000 sentences, including inside longer words. In an earlier, larger precision-stage selection of 267,747 sentences, the character pair did appear three times. The privacy rules consider allegations associated with identifiable people. We did not trace the individual decisions on those 973 pages, which also include pages that could contribute a sentence on a different subject. [Earlier spelling check](bccwj-word-coverage.md) · [Privacy rules](privacy-context.md)
- **共同** was missing only under the proper-noun analysis. The spelling appeared in 77 selected sentences and the tokenizer counted 80 tokens of 共同 as a common noun. The named usage remains unverified.
- The other **six** missing keys were full-width strings associated with web addresses. They were ｈｔｔｐ, ｊｐ (two noun analyses), ｙａｈｏｏ, ｈｔｍｌ and ｃｏｍ. All five written forms appeared at least once as substrings after normalizing character width. [Source counts](bccwj-source-literal-100k.md)

At the **ten-excerpt** cutoff, additional genuine spelling gaps included **退院** (16 BCCWJ excerpts, 873 original web pages), **官房** (16, 350), **白書** (12, 279) and **公判** (13, 104). In each case the final sample had zero literal matches. Two other gaps have well-attested alternatives. BCCWJ assigns ファクス and ファックス to one dictionary lemma, and likewise 講ずる and 講じる. MeCab counted ファックス four times and 講じる 23 times in the sample. This preserves evidence for each word family while leaving the exact forms uncovered.

Several gaps in the previous 11,695 sentences resolved at this size. The new sample contains 入院 (16 tokens), 文学 (27), 合意 (31) and 判決 (12). 逮捕 occurs once. The counts for 整備 and 障害 are 158 and 68. [Earlier comparison](bccwj-word-coverage.md)

## Frequent in a small number of excerpts

As a second definition of frequent, 1,216 reference keys had at least **50 weighted occurrences**, regardless of how many excerpts supplied them. Eight had no exact web match. Three were already in the primary list (容疑, ｈｔｔｐ and common-noun ｊｐ). The others were 少年院, ひびく and three proper-name keys (正夫, 瞳子 and 志津). 少年院 had 52 weighted occurrences in four excerpts, with 103 original tokens in white papers and one in a newspaper.

The apparent gap for ひびく illustrates a tokenizer error. Of its 68 BCCWJ tokens under MeCab, 65 had the surface ひびき in one magazine excerpt. Matching those token spans to BCCWJ’s own annotation identifies all 65 as a given name. The three remaining tokens are annotated as the verb 響く. The 100,000 web sentences supplied 52 MeCab verb tokens with the kanji base form 響く.

## What counts as a word or a gap

Both corpora were analyzed with the same local MeCab 0.996 and UTF-8 IPADIC dictionary. A word key consists of its dictionary base form, part of speech and proper-noun status. Unknown words retain their surface spelling. The comparison covers content nouns, independent verbs and adjectives, and adverbs. Particles, auxiliary verbs and most affixes are outside this vocabulary. These counts measure written word forms. Verifying a particular reading requires the sentence in context.

Before counting the web words, we defined a common BCCWJ word as one occurring in at least **20 distinct excerpts** out of the core’s 1,980. Repetition within an excerpt counts once toward that threshold. Frequency ranks give newspaper and government white-paper occurrences half weight and the other four registers full weight. The primary inventory contains 2,570 word keys. The results also cover cutoffs of 10, 30, 50 and 100 excerpts.

An exact-key zero means the tokenizer found no matching word in this sample. We also checked for a token after Unicode width and compatibility normalization (NFKC), and for the literal spelling anywhere inside a sentence. A substring can occur in a longer compound. Neither test establishes a word’s reading or sense.

The sample contained 911,666 content-word occurrences. It included 995 of the 1,000 most frequent weighted core keys and 4,882 of the top 5,000. Its 26,450 matched keys represent 63.1% of all 41,917 distinct core keys and 93.2% of the weighted core content-word occurrences. This comparison measures the final draw. It does not assign gaps to individual processing stages.

## Sample frame and replay

We chose 240 groups across all 105 Japanese source shards with completed precision-stage inventories. Those 105 shards account for approximately 71.5% of the pages in the 175-shard snapshot. The 240 sampled groups contained 240,000 pages. We dropped fragments identified as broken across lines and verified template copies, applied the three-copy limit across this frame, and applied the same display checks as in the earlier sample. We drew 100,000 of the resulting 115,377 occurrences uniformly using a fixed seed. The groups used in the previous 1,000-sentence and 11,695-sentence samples were excluded. The new file contains 99,626 distinct sentence texts from 52,150 pages on 29,626 grouped sites. The text occupies 12.9 MB locally. Rebuilding the sample read 1.58 GB of public byte ranges without a model API or cloud upload. [Group IDs, seeds, counts and checksums](retained-100000-frame.json)

Run these historical commands from a checkout of `b42053e888ea036b070c347130f3a1643a449922`. The first recreates the version 1 private numbered sample from its pinned inputs. The second runs its gap analysis. The source-page comparison has its own [offline verification instructions](bccwj-source-literal-100k.md).

```sh
py="$HOME/Library/Application Support/ja-yomi-corpus/runtime/selection-py311/bin/python"
"$py" -B scripts/sample_retained_100k.py
"$py" -B scripts/bccwj_vocabulary_gaps.py --core "$HOME/Software/bccwj/core_SUW.zip" \
  --sample local-sample/retained-100000.txt
```
