# Aggressive noise filtering before BCCWJ balancing

This pilot tests one approach to the [sentence selection goal](sentence-selection-goal.md). Apply it after the original within-page cleaning and before estimating lexical frequencies or thinning. The experiment uses the same pinned 384-document FineWeb2 Japanese pilot. The original texts stay intact while eligibility is assessed.

## Eligibility rules

| Remove a fragment when… | Matching rule |
| --- | --- |
| It has no Japanese letters or kanji | Require a hiragana or katakana letter, including half-width katakana, a unified/compatibility ideograph, or 〇. Punctuation and a prolonged sound mark alone do not qualify. Kanji-only and mixed-script writing can qualify. The script test can also admit Chinese text containing these characters. |
| It trails off with an ellipsis | Match a final … or ‥, three or more ASCII/full-width periods, or three or more 。. Allow following punctuation and closing quotes or brackets, as in …。」. An ellipsis followed by more prose is fine. Also drop a fragment ending in 、, ， or an ASCII comma, optionally before closing quotes or brackets. A first review found a long clause cut at a comma. Some intentional pauses are lost. |
| It contains conspicuous spacing | Match four or more internal whitespace runs, or one run of three or more consecutive whitespace characters. Spaces, full-width spaces and tabs count. Ignore indentation and trailing whitespace. |
| It is short and lacks a sentence ending | At most 24 nonspace characters, counting punctuation and other visible characters. Accept 。, ｡, ．, ., ！, !, ？ and ? before optional closing quotes or brackets. A short question or exclamation can therefore survive. |
| Its whole surface looks like web layout | Match a stand-alone comment heading with an optional bullet, modifier or count, e.g. 人気のコメント(10). Also remove a row enclosed in vertical bars with at least three bars. Embedded references to comments are eligible. |
| Its opening place name is a variable in a repeated commercial phrase | Check the site's confirmed heading or inventory commercial fragments up to 120 characters. Group by hostname and otherwise identical width-normalized wording. Require three distinct apparent place names paired with three distinct page paths. Repeated lines, query variants and crawl copies of one path cannot supply the three pages. Remove the matched fragment only. |

The tutoring question in the reviewed sample was a confirmed heading. The publisher used exactly the same question on its あきる野市, 羽村市 and 西東京市 directory pages. The Akiruno page also had local education information. The verified rule is limited to that host, its city directory path and the price question. Across the random pilot, 15 fragments had a possible commercial locality pattern, each with a different host-and-wording combination. The sample yielded zero additional confirmed families. The larger inventory can supply evidence that a 384-document draw cannot. [あきる野市](https://web.archive.org/web/20190822035118id_/https://kateikyoushi.kuraveil.jp/area/city_2675/) · [羽村市](https://web.archive.org/web/20190823164649id_/https://kateikyoushi.kuraveil.jp/area/city_2674/) · [西東京市](https://web.archive.org/web/20190822035504id_/https://kateikyoushi.kuraveil.jp/area/city_2676/)

## Effect on the pilot

| Stage in selection order | Remaining fragments | Source documents |
| --- | ---: | ---: |
| After the earlier narrow cleaning | 16,946 | 384 |
| After strict cleaning | 11,846 | 384 |
| After fitting BCCWJ weights again on the cleaner material and thinning | 11,046 | 384 |

Strict cleaning removed **5,100 fragments (30.1%)**. The individual rules overlap. Short fragments without terminal punctuation matched 4,259, lack of Japanese script 533, spacing 407, terminal ellipses 379, trailing commas 318, pipe tables 108, comment labels 8 and the verified local heading 1. Of the old 15,791 already-thinned fragments, 11,027 pass the new rules. The 11,046 in the table come from running the stages in the intended order. All 379 sampled hostnames remain represented.

With the other rules fixed, changing the short cutoff from 24 to 16 kept 12,830 eligible fragments. Raising it to 32 kept 11,334. In the original 100-fragment review, 24 removed 39, including the two lone hyphens, the comment counter, the scrambled shopping lists, and the city price question. A readable comment ending in （笑） was lost. The unpunctuated sentence about butter at #32 survived at 24 and was lost at 32. The keyword insertion in #12 survived all three thresholds. This review informed the rules.

| Coverage check | After narrow cleaning | After strict cleaning | After lexical thinning |
| --- | ---: | ---: | ---: |
| Digit plus counter/calendar unit, fragments | 1,055 | 762 | 726 |
| Japanese with Latin letters, fragments | 2,232 | 1,498 | 1,382 |
| Japanese quotation marks, fragments | 1,586 | 1,342 | 1,275 |
| No sentence end under the strict definition, fragments | 5,626 | 976 | 899 |
| Adult-vocabulary markers, fragments (source documents) | 106 (5) | 69 (4) | 65 (4) |

The adult markers are 熟女 and 人妻. They give a narrow check on coverage and one source is lost on that measure. Keep separate subject checks for the full inventory. Short dialogue, expressive punctuation and mixed technical writing also warrant review when expanding the run.

## Fresh review of what passes and fails

The final audit drew 24 fragments from the 11,046 surviving both steps and 24 from the 5,100 removed by strict cleaning, using seed 2026111904. The draw excluded the original 100 examples and the earlier review that suggested the trailing-comma rule. One rejected fragment was replaced by the next random reserve for privacy. The retained side spans 23 source documents and the rejected side spans 19. Each fragment was assessed for usefulness as a standalone Japanese reading target, consulting adjacent text when needed. These are exploratory judgments by one reviewer.

| Review assessment | Final retained sample | Strictly filtered sample |
| --- | ---: | ---: |
| Usable | 17 | 3 |
| Clear noise, truncation or unrelated text joined together | 5 | 19 |
| Uncertain | 2 | 2 |

Two surviving fragments illustrate a limitation shared by the simple rules. One ended in かもしれ and the next line completed it with ない。 Another retained only しております。 after a line break. A title containing !! was split in its middle. Among the usable material lost were an unpunctuated line about S3 object locking, a colloquial remark, and an expressive ending in ……。. Further improvement should evaluate neighboring lines and punctuation inside names or titles. Raising the minimum length alone also removes short, complete writing.

## Reproducing the counts

Run `python3 scripts/strict_selection.py` for eligibility counts. Use `--short-limit 16` or `--short-limit 32` to reproduce the cutoff comparison. For strict cleaning followed by the original two-fold weighting and draw, run `python3 scripts/thinning_pilot.py --strict-cleaning --bccwj-core /path/to/core_SUW.zip`. Each command builds the locality catalog first and then streams the pilot again to apply it. At full scale, build the catalog across privacy-screened shards before final selection and partition it by hostname. [Aggregate measurements](strict-web-selection.json) · [Eligibility rules](../scripts/strict_selection.py) · [Locality templates](../scripts/locality_templates.py) · [Original lexical experiment](bccwj-guided-selection.md)
