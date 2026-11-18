# What the spelling 六倍 represents in the selection

The initial FineWeb2 passage survey contained the literal pair 六倍 twice, in two documents on two sites. The licensed BCCWJ core contained the pair in six separate samples. A check of the whole numeric expressions found three decimal multipliers (1.6, 2.6 and 3.6), two ranges or approximations (three to six and five or six), and one unqualified sixfold multiplier. A literal adjacent-character count therefore overstates the frequency of the exact multiplier. [Initial survey](reference-spelling-survey.json)

## The two previously cleared web pages

We replayed the same 350,000 documents used for lexical rescue, covering two groups per Japanese source shard. Five documents contained the literal pair. Two passed the original whole-source qualification and privacy screens. The other three contribute only to the aggregate count. Both initially cleared pages also passed the additional source and correspondence checks used for this follow-up.

| Cleared source | Source length | What the only matching fragment contained | Decision |
| --- | ---: | --- | --- |
| Parliamentary-proceedings mirror | 52,199 characters | A complete 57-character sentence about the relative price of electricity for lighting in Britain. The historical speaker gives the ratio as 一・〇六倍 (1.06×). | The compact search omitted the long page. The figure in the sentence is not sixfold. |
| Video community listing | 1,709 characters | A 31-character gaming video title containing 六倍速. It ends without sentence punctuation amid other listing material. | The title refers to sixfold speed. It did not supply an intact prose sentence. |

Both pages fall outside candidate-04’s declared sampling frame. The preliminary coverage check of its first three shards recorded zero matches. Occurrence counts for the rest of the selected inventory await the complete coverage run. This review preserves aggregate results for the two pages. [Original lexical rescue](spelling-rescue.json)

An 11,000-document check of the pre-existing baseline group on every seventeenth shard found six documents with the complete numeric expression 6倍, one with ６倍 and none with 六倍. The counter treats immediately joined decimal, range and enumeration components as part of the preceding number. These counts suggest that digit spelling contributes to the scarcity of kanji in this sample. They do not estimate the distribution across all Japanese writing. [Reproducible counting procedure](../scripts/sixfold_coverage.py)

## A verified public nonfiction sentence

宮本百合子’s 『私たちの建設』 reports an announcement comparing household utility prices in April 1946. One complete sentence reports a twelvefold increase for water and a sixfold increase for gas. The original uses 六倍 for the latter. Its immediate paragraph is part of a public discussion of postwar prices. The work discusses women’s history, wartime policy and household economics, with historical public actors and aggregate social conditions. Reading the surrounding discussion and checking the entire work’s provenance established the public historical setting. The selected words contain no personal disclosure. The full sentence matched none of the 1,980 BCCWJ core samples after NFKC normalization. [Original essay](https://www.aozora.gr.jp/cards/000311/files/3254_10898.html)

Aozora’s official catalogue lists 宮本百合子 as the author, gives her date of death as 21 January 1951 and marks both author and work copyright flags なし. The Japanese work is public domain in Japan. Aozora identifies 実業之日本社’s April 1946 publication as the first edition. 柴田卓治 transcribed and 米田進 proofread the electronic edition from the fourth printing of 新日本出版社『宮本百合子全集　第十五巻』 (1986). The manifest credits the selected bibliographic fields to Aozora Bunko under CC BY 4.0. [Aozora bibliographic card](https://www.aozora.gr.jp/cards/000311/card3254.html) · [Aozora reuse terms](https://www.aozora.gr.jp/guide/kijyunn.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

| Original Aozora member | Verified occurrence |
| --- | --- |
| Work and file | 003254, 3254_ruby_10899.zip, watashitachino_kensetsu.txt |
| Unicode code points | [51942, 51965) |
| Shift_JIS bytes | [103300, 103346) |
| BLAKE2b-128 of the UTF-8 sentence | 6940a73995543dd92fbdb0a89de1a9bb |

The compressed bytes from Aozora’s live work download matched the archive at the project’s pinned Git revision. Replay confirmed the whole-work digest, full paragraph digest, both coordinate systems and catalogue rights record. The separate essay receipt has canonical SHA-256 `f2214a10f6b818fa0aaf32eca3bea37de00afbd5475ea2c692173cb7d72609d7`. The combined file adds the essay to the two previously approved works by Akutagawa and 熊三蔵. All three original texts replayed. The publisher’s EPUB separately confirmed the modern novel’s passage. [Independent essay receipt](aozora-sixfold-supplement.json) · [Combined three-work selection](external-selection-v3.json) · [Pinned original essay archive](https://github.com/tknf/aozorabunko/blob/e15e8593ab4a17ff97c42f6bd795f9c5ef4b0e5b/cards/000311/files/3254_ruby_10899.zip)

To reproduce the numeric counts or inspect the approved sentences, run the appropriate command. The first command uses the locally licensed BCCWJ archive. The two FineWeb commands use the existing source frame. The last command checks all three original sources and the additional EPUB edition.

```sh
python3 scripts/sixfold_coverage.py --core /path/to/core_SUW.zip
uv run --python 3.11.13 --with pyarrow==18.1.0 --with requests==2.34.2 python scripts/sixfold_coverage.py --digits-only
uv run --python 3.11.13 --with pyarrow==18.1.0 --with requests==2.34.2 python scripts/sixfold_coverage.py --replay-web
python3 scripts/external_selection.py docs/external-selection-v3.json --show --check-publisher
```

The three-work manifest has canonical SHA-256 `75908386ad6440988442ed64aad55087db914960b25ef1a8159a8f128e471a43`. Regenerate it from the unchanged two-work selection and the independent essay receipt with the following command.

```sh
python3 scripts/external_selection.py docs/external-selection-v2.json \
  --add-aozora docs/aozora-sixfold-supplement.json --write-merged docs/external-selection-v3.json --replay
```
