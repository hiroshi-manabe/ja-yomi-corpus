# A second contemporary writer in the external literary selection

The v4 companion adds one sentence from 琴里和水’s 2013 science-fiction romance *月の影踏み地を歩く*. In chapter 11 the middle-aged narrator, アンツ, reflects on his love for ユヴュ and on their different lives. He describes why he cannot possess the person he loves, even as he hopes the other will return. The original sentence is **「愛しても、愛しても、あなたを私のものには出来ない。」** The outer quotation marks here delimit the excerpt. The 25 characters between them occupy one complete line in each checked edition. Its prose conveys affection directly and provides readings for 愛, 私 and 出来. [Publisher’s chapter](https://slib.net/22323#chapter11) · [Author’s independent chapter on BLove](https://blove.jp/novel/5523/28965/)

The work identifies アンツ as middle-aged. Chapter 6 describes ユヴュ as physically adult and distinguishes adulthood from the responsibility of heading a household. His age in years is unspecified. Both are fictional men. The broader story includes a coercive encounter the characters understand differently. The approved line expresses the older narrator’s feelings and stands on its own. An earlier review considered a chapter-one line describing someone standing up. Only the chapter-eleven occurrence is registered in v4. [Full novel and genre review](independent-fiction-option.md) · [Earlier candidate receipt](independent-fiction-option.json)

## Source, license and credits

The archived Hoshizora work page credits 琴里和水 and applies CC BY 4.0 to this edition. The selection retains the title, credited author, source and license URLs, and the notice **原文の表記を保って一文を抜粋。付随する読みは本コーパスによる注記。** These fields are in the assembled companion and the resolved annotation row. A redistribution of the resolved sentence should carry this attribution object alongside it. The independent BLove edition confirms the text. The licensed source site for the occurrence is Hoshizora. [Archive and license panel](https://web.archive.org/web/20160714114333id_/http://slib.net:80/22323) · [CC BY 4.0 terms](https://creativecommons.org/licenses/by/4.0/) · [Four-work companion](external-selection-v4.json)

| Verified representation | Half-open character range | Half-open UTF-8 byte range | Additional check |
| --- | --- | --- | --- |
| Hoshizora archived HTML, 2016-07-14 | 167195–167220 | 433633–433708 | Whole capture, selected chapter and original surrounding paragraph |
| Official EPUB, chapter 11 XHTML | 14886–14911 | 36278–36353 | Whole ZIP, chapter member, original surrounding paragraph and all 14 chapter bodies |
| Author’s edition on BLove | One whole indented paragraph | Edition rendered as HTML | All 676 chapter paragraphs, bound by digest independently of site navigation and advertisements |

The sentence’s UTF-8 BLAKE2b-128 digest is `e10bdbd9a7828730e6dc95ecd156cfe8`. The BLove chapter fingerprint is `76a148d885d7e99ae93972f63a4bc7c24feb5873bb28487bf53416307333544d`. It covers decoded paragraph text in reading order with LF separators. The canonical digest of the complete v4 companion, including credit and changes, is `9c6bfa082188538cd5024f4448ea68cf894132f214d7000f57023147c4353b8c`. [Official EPUB](https://slib.net/22323.epub) · [Author’s chapter listing](https://blove.jp/novel/5523/)

V4 preserves all three v3 occurrences. It has four sentences from four works by four authors, on the same two licensed source sites, aozora.gr.jp and slib.net. Replaying the external-coverage calculation on the actual v4 companion finds two occurrences of 愛 and one of 出来 in this newly selected center. Each receives one work and one site of support. The previously selected 六倍 still has one occurrence. These figures concern the external stratum. [Earlier companion](external-selection-v3.json) · [Coverage accounting](reference-spelling-survey.md)

## Assembly and checks

Use a checkout containing v4 for assembly, coverage, the final audit and source replay. Use the original pinned rules and models for the upstream FineWeb2 stages. Starting with the private paths and variables in the reproduction guide, run the following with a fresh destination. Existing v3 destinations retain their original policy and evidence. [Upstream reproduction guide](reproduce-selection.md)

```bash
v4=$(git rev-parse --show-toplevel)
final="$work/assembled-v4"
"$py" -B "$v4/scripts/external_selection.py" "$v4/docs/external-selection-v4.json" --replay --check-publisher
"$py" -B "$v4/scripts/assemble_selection.py" "$precise" "$final" \
  --max-identical 3 --seed 2026111947 --model-directory "$rinna" \
  --supplements "$precision/docs/genre-supplements.json" \
  --supplements "$precision/docs/qualified-topic-supplements.json" \
  --supplements "$precision/docs/spelling-supplements.json" \
  --external-selection "$v4/docs/external-selection-v4.json"
"$py" -B "$v4/scripts/coverage_final.py" "$final" --bccwj-core "${YOMI_BCCWJ_CORE:?Set the path to core_SUW.zip}" \
  --workers 7 --coalesce --checkpoints "$work/coverage-checkpoints" --output "$work/coverage-v4.json"
```

The coverage code uses the same reference, spelling probes and FineWeb2 block calculations, and replays the four selected centers for the assembled totals. Final review must bind the digest of the actual assembled policy and its v4 companion. The external inventory contributes four to `total_sentences`. The web stratum’s `sentences` field still covers FineWeb2 and its in-source supplements.
