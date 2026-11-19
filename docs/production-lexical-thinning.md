# BCCWJ-guided thinning after precision selection

**Keep the full precision selection available.** When an annotation budget requires a smaller sample, the earlier BCCWJ-guided sampler gave better lexical balance and retained more distinct spellings than random sampling at the same size. Applying it to the entire selection would also discard coverage. In this trial it removed 3,685 of 30,295 eligible sentences, including the only observed support for 日本語入力 and 漢字変換. [Aggregate results](production-lexical-thinning-first60.json) · [Original thinning method](bccwj-guided-selection.md)

## Balance at equal volume

The fixed frame was one previously designated group in each of the first 60 completed FineWeb2 shards, comprising 60,000 source pages. It contained 30,324 saved precision centers. The completed line-wrap masks removed 29. The exact locality matcher on the original pages and the two signed occurrence exclusions removed zero. The resulting 30,295 centers came from 14,354 pages on 9,155 coarse sites, before supplementation and the global repetition cap. No new contexts were presented for judgment. [Matched-group definition](../scripts/compare_precision_coverage.py) · [Production filters](reproduce-selection.md#select-and-assemble-the-sentences)

The fit used one shard parity and sampled the other, then reversed the two groups of 30 shards. Only features present on at least six training pages and in at least five BCCWJ samples could lower a sentence’s retention probability. Newspaper and white-paper reference occurrences received half weight. Each of 20 independent uniform controls retained exactly as many sentences as the guided draw in **each held-out group**, for a total of 26,610. All distances below are total variation, where zero means agreement on the measured distribution. Within each fold, the vocabulary is fixed from the training arm, and other forms share one bin. [Weighting and probability formula](../scripts/thinning_pilot.py)

| Held-out shards and feature family | Full | Guided | Equal-size uniform, median [range] |
| --- | ---: | ---: | ---: |
| Even, adjacent kanji pairs | .2073 | .1902 | .2086 [.2075–.2107] |
| Odd, adjacent kanji pairs | .2095 | .1930 | .2105 [.2080–.2121] |
| Even, whole katakana runs | .1127 | .0930 | .1130 [.1085–.1173] |
| Odd, whole katakana runs | .1144 | .0956 | .1152 [.1121–.1190] |

A second comparison used a single vocabulary across the 60 groups, including **every** form supported by five BCCWJ samples, regardless of its web training support. Guided versus full distance changed from .2356 to .2225 for pairs and .1685 to .1650 for katakana runs. The improvement for katakana is smaller on this broader vocabulary. The controls’ medians were .2373 and .1697.

| Written form | Weighted BCCWJ rate | Full count | Guided count | Full rate | Guided rate | Uniform median rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 商品 | 7.26 | 264 | 222 | 18.03 | 17.08 | 18.18 |
| 紹介 | 5.68 | 219 | 192 | 14.95 | 14.78 | 14.88 |
| 購入 | 5.14 | 351 | 273 | 23.97 | 21.01 | 23.95 |
| 日本 | 46.81 | 577 | 530 | 39.40 | 40.79 | 39.20 |
| サイト | 22.11 | 184 | 133 | 62.04 | 50.12 | 61.71 |
| サイズ | 10.98 | 119 | 88 | 40.13 | 33.16 | 39.56 |
| サービス | 53.82 | 184 | 164 | 62.04 | 61.81 | 61.97 |

Rates use occurrences per 10,000 adjacent kanji-pair positions or per 10,000 whole katakana runs, respectively. The full and guided samples had 146,452 and 129,947 pair positions, and 29,657 and 26,534 runs. The reference denominators were 252,820.5 weighted pairs and 32,794 weighted runs. Katakana width is normalized within a run and a middle dot separates runs. 商品 moved modestly and 紹介 barely changed after accounting for the smaller sample. [Original-surface extraction](../scripts/kana_balance.py)

## Coverage costs

Guided sampling retained 30,024 of 31,588 distinct kanji pairs and 9,175 of 9,668 distinct katakana runs. The equal-size controls retained medians of 29,176 pairs and 8,875.5 runs. Overall site coverage was 8,785 sites under guidance, within the uniform range of 8,764–8,829. The following counts track forms originally observed on **exactly one** coarse site, including forms absent from BCCWJ. A form that fell from one site to zero counts as lost.

| One-site forms in the full frame | Full forms | Guided forms still present | Guided forms lost | Uniform median still present |
| --- | ---: | ---: | ---: | ---: |
| All kanji pairs | 20,146 | 18,615 | 1,531 | 17,790.5 |
| Pairs absent from the reference | 12,603 | 11,597 | 1,006 | 11,137 |
| All katakana runs | 6,848 | 6,361 | 487 | 6,068.5 |
| Runs absent from the reference | 5,544 | 5,145 | 399 | 4,917 |

Across forms originally on one to three sites, guided sampling reduced kanji form–site pairs from 34,211 to 31,571 and katakana form–site pairs from 10,480 to 9,717. Among forms originally on at least four sites, 4,995 of 5,350 kanji pairs and 1,162 of 1,244 katakana runs kept four-site support. Equal-size control medians were 4,842 and 1,123. For those originally widespread katakana runs, however, the guided draw retained 13,319 of the original 15,051 form–site combinations, below the uniform range of 13,343–13,462. More runs retained four sites even as the common runs collectively lost more site coverage. The receipt gives each starting site-support band separately. Site support is counted across the full frame, with each form–site combination counted once.

| Cue or exact spelling | Sentences, full → guided | Sites, full → guided | Equal-size uniform median sites |
| --- | ---: | ---: | ---: |
| Dialogue cues | 3,912 → 3,482 | 2,272 → 2,072 | 2,061.5 |
| Informal cues | 1,007 → 918 | 559 → 514 | 501.5 |
| Commercial cues | 800 → 654 | 543 → 468 | 486.5 |
| Technical cues | 115 → 99 | 99 → 88 | 88 |
| 半導体 | 7 → 7 | 6 → 6 | 6 |
| 日本語入力 | 1 → 0 | 1 → 0 | 1 |
| 漢字変換 | 1 → 0 | 1 → 0 | 1 |
| 脚本 | 7 → 5 | 5 → 4 | 5 |

Both guided and uniform sampling can erase a singleton. The 60-group frame had no examples of データベース監査 or セル・ライブラリ, whose verified examples occur elsewhere. All five adult-topic cue sentences survived in this small draw. Such matches establish the presence of written forms. They supply little information about genre balance or the quality of the removed text. An offline comparison found zero exact matches between the 30,324 input precision centers and 300 published individual contextual-quality verdicts. The two cross-fitted halves and the 20 random controls describe this prefix. They do not estimate the full corpus's spam rate, usable-sentence loss or population uncertainty. [Specialist witnesses](reserved-specialist-spellings.md) · [Cue definitions](../scripts/register_audit.py)

## Replay

Use the pinned selection environment, licensed 2011 core archive and completed line-wrap masks for these shards. The command uses one low-priority source reader and saves only aggregate results and a membership commitment. [Replay code](../scripts/production_lexical_thinning.py)

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
python="$state/runtime/selection-py311/bin/python"
/usr/bin/nice -n 12 "$python" -B scripts/production_lexical_thinning.py \
  "$state/candidate-05-precision/candidates" "$state/release-candidate-02/line-wrap-masks" \
  --bccwj-core "$HOME/Software/bccwj/core_SUW.zip" --output /tmp/production-lexical-thinning-first60.json
cmp /tmp/production-lexical-thinning-first60.json docs/production-lexical-thinning-first60.json
```
