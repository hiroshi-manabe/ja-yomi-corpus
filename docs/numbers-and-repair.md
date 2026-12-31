# Numerals, ruby and local repairs

## Confirmed display decisions

| In context | What the reader sees | What the reviewer can do |
| --- | --- | --- |
| A plain number such as `123` | The original digits, with no ruby. | Confirm that leaving the number unannotated is intentional. |
| Digits in a name such as `サイボーグ｜009` | The split starts with no ruby on `009`. | Tap `∅` to choose `ぜろぜろないん` for this occurrence. Tap again to omit it. |
| `1人` meaning one person | Ruby `ひとり` over the entire `1人`, including the digit. | Select or correct the reading on the whole expression. |
| A digit-by-digit kanji sequence such as `二〇二六` | Preserve the run without assigning a benchmark reading or displaying ruby. | Mark it intentionally unannotated. Use context to identify lexical exceptions. |
| A lexical exception such as the celebration `七五三` or the given name in `加藤一二三` | Annotate the lexical reading, such as `しちごさん` or `ひふみ`. | Confirm the reading in context and use the ordinary alignment policy to determine its ruby bases. |

These decisions describe the visible annotation. A bare number may have several perfectly ordinary spoken readings. The corpus does not ask the reviewer to supply one for every occurrence. The `1人` decision covers lexicalized expressions whose reading belongs to the combination. For a regular expression such as `1本`, keep the split and the source readings when BCCWJ and Sudachi agree. A digit next to a counter does not by itself require review or whole-span ruby. The lexicalized `1つ（ヒトツ）` has ruby `ひと` on the digit, followed by the visible kana `つ`.

When splitting a name, the editor offers a numeric reading only if it can recover the sound from the original reading. Long-press the reading to request detailed review. In detailed review, enter kana for a digit-only unit or leave it empty. This also works for fullwidth digits. A confirmed reading applies to the selected occurrence and any linked copies of the same name. The full name can be registered with internal boundaries. The digits alone do not become a dictionary entry or a default for other numbers.

For new annotations, split ordinary Arabic numerals from following text at a numeral's end, keeping the other Sudachi boundaries. This gives `23｜万｜円` and `1｜度` even if Sudachi joins the digits to `万` or has an entry for `1度（イチド）`. Also separate a digit run that follows a kanji place-value character, as in `２｜万（まん）｜７１９１｜件（けん）`. Use `1｜度｜に` for `1度に` as well. Preserve width, decimal points and thousands separators within the numeral. The digit portion gets no ruby. Keep English ordinals such as `1st`, `3rd` and `21st` as single units, even if Sudachi splits them. Treat the suffix as part of the ordinal during alphabet screening.

Keep a digit-and-letter word such as `3D（スリーディー）` together when it is registered in the reviewed Sudachi dictionary. For other forms encountered during annotation, use accepted boundary corrections as evidence in the regular dictionary-candidate workflow.

Standalone designations consisting of one capital Latin letter and one to three digits, with an optional hyphen, bypass alphabet screening. Fullwidth forms follow the same rules. Keep generic unhyphenated codes such as `T｜3` split unless Sudachi has a matching entry. Split unknown hyphenated forms at the hyphen and protect those cuts during boundary correction. This gives `E（イー）｜-｜3`, `Low｜-｜E（イー）`, and `20｜-｜SMA`. Digits and the hyphen receive no ruby.

For hyphenated Latin and alphanumeric words, look up the entire spelling in the annotation dictionary even when Sudachi chose separate tokens. A kana reading keeps the word together, supplies its prepared reading, and exempts it from alphabet screening. This covers `non-no`, `7-Eleven`, `Wi-Fi`, and `Blu-ray`. Look up `℃-ute` and `°C-ute` as equivalent spellings. Keep the original characters and exempt the leading symbol from splitting only if the whole word has a dictionary reading. Only use the fallback readings for `K-POP`, `J-POP`, and `G-SHOCK` when no usable dictionary reading exists. Tournament names such as `M-1グランプリ` use a contextual exception for `M-1`. Ordinary model numbers with the same spelling still split. Width and hyphen variants share the same rules, and the source text is preserved.

When the sentence provides clear motor-racing context, keep `F1（エフワン）` as one unit and send that reading through the regular dictionary-candidate workflow if it is missing. Uses such as the keyboard shortcut stay `F｜1`.

## Kanji place values

For fresh annotations, group a kanji digit with an immediately following `十`, `百`, or `千`. Keep `万`, `億`, and `兆` separate. Apply this after Sudachi B and before boundary review. Give each resulting unit its own reading target. A proposed boundary edit can change the view sent for rechecking while the stored numeric boundaries stay fixed.

| Source | Prepared units |
| --- | --- |
| 二十一 | 二十｜一 |
| 一万円 | 一｜万｜円 |
| 二十三万三千五百六十七 | 二十｜三｜万｜三千｜五百｜六十｜七 |
| 二十人 | 二十｜人 |
| 二十一回 | 二十｜一｜回 |

Require the full numeric run to align with Sudachi number tokens. Also recognize a final `十人（ジュウニン）` or `一回（イッカイ）` when an earlier numeral continues into that token. Leave lexical entries such as `二十歳` intact. Allow contextual correction for potential place names such as `四万温泉`. Preserve Sudachi's cuts for mixed notation or irregular place order, including `一〇万円` and `十二三`.

Some dictionary names also denote quantities. If the normal reading pass resolves `三千年` as `サンゼンネン`, split it into `三千（サンゼン）｜年（ネン）` and preserve any search evidence over the full span. Keep `三千年（ミチトシ）`, verified names and unresolved readings together. The same reading check handles a digit plus a small place followed by `本` or `里`.

The digit-by-digit rule still applies to numeric sequences such as `二〇一〇`. The same written sequence can take a reading in a lexical use, such as `一二三` in the name `加藤一二三`. Preserve any BCCWJ source kana as evidence. An intentionally unannotated run does not count as a missing benchmark reading. For context, the reference project recognizes digit-style strings such as `二〇〇二` and handles unit-bearing strings such as `十三` on its ordinary lexical path. [Reference numeral tests](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_numeric_surfaces.py#L23-L58)

## Numerals with lexical readings

For new annotations, use the resolved reading of the exact expression to set its default boundary. Keep the full kana sequence unchanged. Both pieces of a kanji quantity receive ruby, including the numeral in `一｜日`. The separate rule for Arabic `1｜日` leaves the digit without ruby.

| Expression | One unit | Two units |
| --- | --- | --- |
| 一行 | イッコウ, ヒトクダリ | イチ｜ギョウ |
| 一幕 | ヒトマク | イチ｜マク |
| 一足 | ヒトアシ | イッ｜ソク |
| 一日 | ツイタチ, イッピ | イチ｜ニチ |
| 十分 | ジュウブン | ジュッ｜プン, ジッ｜プン |
| 万人 | バンニン, バンジン | マン｜ニン |

Use the same whole readings as the Arabic forms below for `二日` through `十日`, `十四日`, `二十日`, `二十四日`, and `一つ` through `九つ`. For example, join `二十｜四｜日` when the assigned kana concatenate to ニジュウヨッカ. Leave `二十一日` alone and keep `三日月` intact. For native counts, put ruby on the numeral only and keep the visible `つ` in the full unit reading.

If two adjacent units already give a listed lexical reading, bypass the counter cache for that pair. Finalize boundaries after reading review. Leave unresolved readings, verified names, and separately sourced readings on individual parts intact. The rule requires matching outer boundaries, so it cannot repair `十｜分間` in `十分間に合った`.

For `第一` (ダイ｜イチ), `一番` (イチ｜バン), `一時` (イチ｜ジ), `一杯` (イッ｜パイ), `一本` (イッ｜ポン), and `一円` (イチ｜エン), both layouts can have the same reading. Keep the incoming layout and offer `=` and `/` for that occurrence in bulk review. For example, a reviewer can keep `お腹一杯` and split `一｜杯のお茶` independently. The option itself adds no review point. Long-pressing the reading requests detailed review of the whole expression. Edits to the listed spellings and readings remain in the review history and do not set a global boundary preference.

## Special numeric reading units

The reference project explicitly lists the following 26 forms. Use this inventory for benchmark cases. It applies to half-width and full-width digits, preserving the original surface. A lexical reading can span multiple Sudachi B units. Keep the B boundaries, reading span and visible ruby range separately. [Reference inventory](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/src/yomi_corpus/yomi/numeric_compounds.py#L46-L75)

| Family | Whole-unit readings |
| --- | --- |
| Days 1–5 | `1日` イチニチ／ツイタチ／イッピ, `2日` フツカ, `3日` ミッカ, `4日` ヨッカ, `5日` イツカ |
| Days 6–10 | `6日` ムイカ, `7日` ナノカ, `8日` ヨウカ, `9日` ココノカ, `10日` トオカ |
| Other days | `14日` ジュウヨッカ, `20日` ハツカ, `24日` ニジュウヨッカ |
| People | `1人` ヒトリ, `2人` フタリ |
| Native counts 1–5 | `1つ` ヒトツ, `2つ` フタツ, `3つ` ミッツ／ミツ, `4つ` ヨッツ／ヨツ, `5つ` イツツ |
| Native counts 6–9 | `6つ` ムッツ, `7つ` ナナツ, `8つ` ヤッツ, `9つ` ココノツ |
| Star ratings | `3つ星` ミツボシ, `4つ星` ヨツボシ |

Before boundary screening, group native counts from one through nine when Sudachi tags two adjacent units as a numeral and the counter suffix `つ`. Treat `つ／ツ／ﾂ` as spelling variants and retain the source spelling. For example, join `ひと｜つ` and `４｜ツ` when both tags agree. Keep Sudachi's boundaries when it gives a different analysis, as in `い｜つつ`. Existing compound spans such as `一ツ橋` remain intact.

When Sudachi gives `1｜つめ` or `2｜つめ` with a single Arabic digit and a noun for the suffix, split the suffix at `つ｜め` and form `1つ｜め` or `2つ｜め`. The reading projects `ひと` or `ふた` onto the digit. Fullwidth digits and katakana variants follow the same rule. Verb forms such as `つめた` keep their existing analysis.

Use the numeric rules in the editor baseline. For example, `7日（ナノカ）` starts as one unit with that reading. The final numeric split of `1日（イチニチ）` also belongs to the baseline after its reading is settled.

Keep `、` as its own unit when Arabic digits sit immediately on both sides, including full-width and mixed-width digits. For example, save `34｜、｜5｜歳` even if a model proposes `34、5` as one unit. The proposal can still appear in the recheck and other corrections can take effect. Thousands separators and decimal points stay inside numbers such as `34,500` and `34.5`.

For new annotations, use `ニチ` when the last Arabic numeral of a list or range and `日` are separate units. For example, `2～5日間` becomes `2｜～｜5｜日（ニチ）｜間（カン）`. Keep the original API reply in the receipt. Standalone `14日間` still uses `14日（ジュウヨッカ）｜間（カン）`.

For `14日（ジュウヨッカ）`, the reading span covers the entire expression and the benchmark uses ジュウヨッカ. Preserve the original BCCWJ kana as evidence for the override. In durations, split between 日 and 間 even if Sudachi B joins them. Preserve existing compound units for ひとりひとり and ひとりぐらし. In lists and ranges such as `5、6日` and `2〜3日`, keep the last numeral and 日 separate and retain the ordinary source reading. Keep `1日` as one unit through boundary review and reading assignment, in both dates and durations. The reading step supplies the contextual reading for the whole unit. After the reading is accepted, convert イチニチ to `1｜日（ニチ）`, with the digit handled by the ordinary numeral rule. Keep `1日（ツイタチ）` together. Apply the same rule to `１日` while preserving source width. The spelling `1日` stays eligible for context-based reading review even when exact dictionary lookup gives it a single candidate. For `1つ（ヒトツ）`, the reading span covers both characters and ruby `ひと` goes on the digit. The visible `つ` supplies the remainder. For `3つ星` and `4つ星`, preserve the whole lexical reading and check the ruby placement around `つ` and the voiced reading of `星`. Ordinary counters such as `1｜本` follow their source readings. [Reference ruby projection tests](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_final_review.py#L2924-L2944)

The reference also lists measurement abbreviation alternatives for `kg` (キロ／キログラム), `km` (キロ／キロメートル), `mm` (ミリ／ミリメートル), and `cm` (センチ／センチメートル). These readings apply to the unit abbreviation. [Reference measurement rules](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/src/yomi_corpus/yomi/numeric_compounds.py#L77-L94)

## Cases to settle on the benchmark

The examples below come from the reference and identify choices to evaluate for this project. Only the display decisions above are settled.

| Family | Cases and question |
| --- | --- |
| Dates and durations | Contrast `1日` in a date and in a duration. The reference offers `ついたち`, `いちにち`, and `いっぴ`. For `3日間`, check whether `3日` carries the lexical reading and how the remaining `間` attaches. |
| Native counts and lexical compounds | Test `2人`, `1つ`, `3つ目`, `3つ星`, and full-width variants. The reference stores `1つ` as one reading unit and projects ruby onto the digit, leaving the kana suffix visible. In `3つ星`, both the first component's reading and the voicing of `星` matter. |
| Productive counters and units | Compare `3階`, `30分`, and `5kg`. If only the counter takes ruby, evaluate its contextual voicing. Track common shortened and formal readings of measurement abbreviations as alternatives. |
| Formatting and notation | Compare `2,035.28`, `＋１，０００．５`, malformed `2,03`, a range, and a trailing percentage or currency mark. Preserve punctuation and original character width. Decide which characters share an annotation span. |
| Numeral-like characters and words | Compare circled `①`, Roman numeral `Ⅲ`, letters `III`, the name `聖飢魔Ⅱ`, a zero in `二○二六`, and a placeholder `○○`. The same-looking mark can play different roles. |

The reference covers additional dates and people counters, short and long measurement readings, and separate displays for fused and compositional units. Its final split for `1日` can even depend on the accepted reading. These are test material for the new design. [Compound inventory](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/src/yomi_corpus/yomi/numeric_compounds.py#L46-L84) · [Ruby projections](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_final_review.py#L2924-L2944) · [Date finalization](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_numeric_compounds.py#L230-L252) · [Formatted numbers and circled numerals](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_numeric_surfaces.py#L9-L21)

## Rejection and repair at a numeric boundary

1. Suppose a model returns separate spans for `1` and `人`, with ruby `にん` on 人. The reviewer long-presses 人 to cancel that reading. The release of the long press must not also cycle to the next reading.
2. The immediately adjacent `1` becomes selectable. A tap on it extends the repair to `1人`. An untouched numeral on the other side stays outside the repair. The reviewer can change the selection before submission.
3. Submit the selected original range together with sentence context. A repair can propose `1人 → ヒトリ` and resegment within that range. Accept the result only if its pieces reproduce the exact selected source in order. A reviewer can confirm the proposal, edit it, or leave it unresolved.
4. Exercise the mirror case with the selected numeric token on the right and a kana bridge between two rejected spans. Selecting the same adjacent pieces in a different order must yield the same repair range. A deliberate decision to suppress ruby must not enqueue a repair.

Keep original source offsets independent of the clickable ruby. They let a reviewer start at one kanji, explicitly grow the range, and correct a boundary without changing ordinary per-kanji editing. The reference also tests joining `2` to `nd` to repair `2nd` as `セカンド`. [Reference gesture](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/web/review/app.js#L5711-L5740) · [Adjacent repair spans](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L3115-L3133) · [End-to-end repair fixture](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_final_review.py#L4467-L4495)

## Open storage convention

The reference serializes plain digits with an empty reading and many symbols with the original or normalized symbol repeated in the reading field. The project will evaluate an explicit representation for three independent decisions.

- **Reading** records the lexical kana, if supplied.
- **Ruby** records which original characters receive ruby, including an intentional decision to show none.
- **Review** records whether the reading or boundary is unresolved, accepted, or awaiting repair.

The [reading policy](reading-and-review.md#reading-targets-and-visible-kana) derives `マス` from kana-only `ます` and gives bare numbers and ordinary punctuation no assigned reading. Before adopting an encoding, round-trip `123`, `1人`, punctuation, `ます`, and a rejected reading through the editor and export. A consumer must be able to recover the exact original text and distinguish deliberate no-ruby from missing work. Keep this choice open until it also accounts for kaomoji and laughter markers. [Reference structural rules](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L2886-L2910)
