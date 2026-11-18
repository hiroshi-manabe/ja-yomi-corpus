# Retained alternatives to the six technical and news losses

The precision-stage inventory retains examples from other sites of desktop software, website plugins, Japanese text input, monetary-policy commentary and the interpretation of political reporting. The early frame supplied no matching sentence about setting up a Raspberry Pi. All counts describe the three early shards studied here. [Six losses in context](matched-precision-coverage.md)

| Search in retained sentences and their neighbors | Matching sentences | Source pages | Coarse sites |
| --- | ---: | ---: | ---: |
| Desktop software | 49 | 43 | 39 |
| Website plugins or website platforms | 12 | 9 | 9 |
| Browser or website extension term in the sentence | 6 | 4 | 4 |
| Computer or network setup | 21 | 20 | 19 |
| Raspberry Pi, Raspbian or NOOBS with setup vocabulary | 0 | 0 | 0 |
| Japanese input methods | 3 | 2 | 2 |
| Monetary policy | 24 | 17 | 13 |
| Monetary policy near reporting, prediction or announcement terms | 10 | 8 | 7 |
| Politics with analytical or media vocabulary | 40 | 32 | 31 |
| Politics near press or media references | 13 | 11 | 11 |

The counts are lexical matches from pages that cleared whole-source checks. Categories overlap. Each site count groups related hostnames. A review of 26 complete sentence occurrences from 25 pages found the following distinctions.

- **Desktop and setup.** One passage explains that print-management software can run on the client and work with existing applications and printers. Its neighbor explains the system-tray icon. Another discusses installing a 3D application on a Linux-capable Chromebook. Other setup matches covered subjects such as renting a mobile router.
- **Website plugins.** One website operator discusses the drawbacks of adding too many WordPress plugins. A separate technical explanation describes how native HTML video replaced a browser plugin requirement. Two broader WordPress matches concerned abandoned blogs or site migration. Another center repeated a book title directly against its description and had an awkward boundary.
- **Japanese input.** Both sites supplied genuine examples. One compared the strokes required for kana input with the consonant-and-vowel sequence in romanized input. The other discussed a Japanese input system and conversion errors in informal prose. The exact small-computer installation context remains unverified here.
- **Monetary policy.** One sustained market analysis linked expectations about US interest rates and other central banks’ policies to currency movements. A second commentary discussed central-bank purchases and real-estate investment trusts. The narrower reporting pattern also picked up an unrelated historical price conversion and advice to examination candidates. One broader candidate had a visibly malformed explanation of central-bank operations.
- **Political commentary.** One author compared the impression given by an election headline with the seat arithmetic in the report. Another interpreted the press coverage of a legislative vote. These are coherent examples of people analyzing media and politics.

## Frame and replay

The study used the 20 lowest-numbered groups in the precision policy's assessed frame on each of shards 0, 1 and 2. Before reading sources it set aside four whole groups used for other contextual panels. In the remaining 56 groups, with 56,000 source documents, it checked 28,844 saved precision-stage sentences from 13,662 documents after excluding earlier study rows, sites of all five original losses and unknown sites. A positive match had to clear the pinned whole-source qualification and both privacy passes, have no withheld fragment anywhere in the page, and recover the original UTF-8 digest. The contextual screen used the center with up to two neighboring sentences on either side. The table uses each occurrence once per category. It precedes the final duplicate cap.

Within each category we ranked the occurrences reproducibly and inspected up to three centers from different sites, seeing the original preceding and following sentences. The narrower extension and monetary-reporting searches were added after reading the broader results. The recorded 25 source rows let both final review pools exclude exactly the pages that were shown. The remaining keyword matches were counted automatically.

```sh
python -B scripts/technical_news_survivors.py "$POLISHED_DIR" "$PRECISION_DIR" "$GUARDED_DIR" /tmp/technical-news-replay.json
```

Use the pinned production selection environment. Add `--show` to inspect the same privacy-cleared original contexts locally. The result file holds only aggregate counts and the reviewed public source rows. [Saved counts and reviewed rows](technical-news-survivors.json) · [Search patterns and deterministic sampling](../scripts/technical_news_survivors.py)

The complete inventory will also count eleven literal spellings in the selected centers, including 日本語入力, かな入力, ローマ字入力, プラグイン, 金融政策 and the three Raspberry Pi spellings. Each count includes the number of contributing documents and site support up to four. A spelling can occur across word boundaries. These corpus-wide counts test whether the early scarcity persists. The matched-control study keeps its originally declared marker set. [Complete coverage procedure](reference-spelling-survey.md)
