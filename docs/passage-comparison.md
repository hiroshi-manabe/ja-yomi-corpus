# Passage quality and spelling coverage

The first comparison used the same 384 random FineWeb2 Japanese documents as the earlier cleaning pilot. For a second comparison, 24 randomly chosen blocks of 64 documents supplied 1,536 new documents from the pinned source. Blocks can include related pages. The figures below describe this second sample. Each method received the same text, fragment boundaries and privacy screen. A separate draw provided the contextual audit. [Counts and coordinates](passage-comparison.json) · [Pinned snapshot](streaming-and-freeze.md)

| Passage rule | Retained fragments | Documents contributing |
| --- | ---: | ---: |
| Earlier fragment rules | 47,241 | 1,529 |
| Two adjacent sentences ending in `。` | 29,842 | 1,381 |
| Local window with at least 60% `。` endings | 29,543 | 1,339 |
| Complete middle fragment between `。` endings, plus its neighbors | 28,076 | 1,302 |
| Combined rules, including dialogue and adjacent unpunctuated lines | 34,846 | 1,469 |

The combined rules retained 4,368 mixed Latin–Japanese fragments, 1,510 fragments containing a question mark, and 165 fragments containing a term from the adult-topic indicator list. One fragment can count in several columns. These indicators locate material for review. Genre coverage still needs to be checked in context.

## What the geographic check contributed

A check built across both samples found 13 wording patterns witnessed with different places. Switching it on changed exactly two decisions among the combined-rule candidates. One was a matchmaking pitch repeated with 栃木 and 三重. The other was an ordinary sentence introducing a committee report, appearing with 長野県 and 東京都. In both cases, only the sentence with the recorded coordinate qualified on the other passage criteria. Many matches were already filtered headings or address fields. Neither sample lost additional neighboring sentences. This inventory only contains witnesses from the 1,920 sampled documents.

Use the combined rules without the geographic veto as the comparison baseline. Repeated wording can help identify a commercial template. Ordinary institutional reporting can also repeat a sentence with the prefecture changed. The benefit of a larger geographic inventory should be measured against other ways of removing spam. The research index retains fingerprints and witness coordinates without storing the source passages. [Index](../scripts/template_index.py)

## Contextual audit on new documents

Twelve additional 32-document blocks supplied 384 documents disjoint from both comparison samples. After privacy screening, the combined rules without the geographic veto retained 10,122 fragments and rejected 9,837. We drew 24 fragments uniformly from each side and read the preceding and following fragments. These judgments are an exploratory sample of this configuration.

| Side | Judgment | Sample positions |
| --- | --- | --- |
| Retained | 5 clear problems | 3, 8, 11, 21, 23 |
| Retained | 3 borderline for an intact, naturally written corpus | 6, 15, 19 |
| Retained | 16 usable | Remaining positions |
| Rejected | 3 usable as written | 5, 9, 16 |
| Rejected | 1 ambiguous trailing ellipsis | 10 |
| Rejected | 20 with a boundary, layout, keyword-spam or scope reason to omit | Remaining positions |

The clear problems included a grammatically punctuated paragraph with product keywords inserted into unrelated clauses, two physical lines split from the same sentence as a neighbor, a form prompt, and a heading fused to a company description. In the graduation diary, `終始笑顔の絶えない` modifies `楽しい卒業式でした` on the next line. On the rejected side, `元気でね` was a complete informal farewell. Unusual specialist vocabulary also survived in intelligible prose, including a review of fishing tackle. Retaining adjacent unpunctuated lines recovers real writing, but the physical line must still be checked as a possible part of a longer sentence.

To reproduce the first two samples, run `python scripts/compare_selection.py --output comparison.json` with the pinned reader dependencies. For the independent audit, run `python scripts/review_selection_sample.py --frame-seed 2026111921 --draw-seed 2026111922 --count 24 --display-context` in a private terminal. Omitting the last flag prints coordinates only. Rejected samples cover all privacy-eligible fragments, including navigation and isolated fragments that failed the earlier baseline. Privacy-excluded fragments cannot enter either draw. The contextual screen is heuristic, so recheck privacy before sharing any source text.

## Which written forms disappeared

Among forms present in at least five distinct documents after the earlier fragment rules, the combined rules kept at least one example of all 2,032 single kanji and all 1,078 exact katakana runs. Two of 4,685 overlapping kanji pairs disappeared. Every occurrence of `位商` in these samples came from a repeated `ランキング上位商品↑` promotional fragment. All five fresh baseline documents with `県名` used the sequence across the boundary in `愛知県名古屋市`, including an address list and a complete corporate announcement. Neither observation establishes the fate of the word 県名 meaning “prefecture name.”

Exact katakana runs below the five-document threshold need their own checks. `セックス` occurred in 15 fresh baseline documents on 15 hosts and survived in 13 on 13 hosts. `レイプ` occurred in one, with no retained example. `熟女` survived in 7 of 9 documents and `人妻` in 10 of 12. These counts motivate a targeted search for clean material in additional documents. Account for the meaning of a form and its spread across independent sites before deciding whether supplementation is needed.

A separate draw of 12,000 documents recovered the exact katakana run `レイプ` in 22 candidate spans on 19 hosts under the combined rules. Contextual review confirmed two intact examples on independent film criticism sites. The same draw yielded nine candidate spans with `県名` on seven hosts. Two used the word for a prefecture name, one in spreadsheet instructions and one in personal commentary. The other seven crossed a word boundary. All 80 privacy-eligible occurrences of `位商` in this draw came from the same ranking banner, distributed across 69 hosts. In 72,000 more documents there were no occurrences of `位商` outside that same banner. This gives us a reason to keep removing the banner, without trying to restore its spelling by admitting a fragment as noise. [Source coordinates, counts, and sampling seeds](selection-spelling-witnesses.json)

The figures above describe development comparisons and one contextual audit. To reproduce the original five-rule counts and the 48 judgments, use Git revision `9b073fc`. The later written-form search also measured the refined boundary rule. The all-shard survey uses `--method hybrid --templates none --seed 2026111917 --stride 1000000` with `scripts/collect_selection.py select`. This draws a single row group from each of the 175 shards to measure how much quality varies elsewhere in the source. This survey assessed exactly 175,000 documents and produced 4,005,443 candidate spans. The other 399,963,563 documents were outside the survey frame.
